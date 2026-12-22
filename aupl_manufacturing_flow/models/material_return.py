from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
from datetime import date , datetime, timedelta

class MaterialReturn(models.Model):
    _name = 'mrp.material.return'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin', 'utm.mixin']
    _rec_name = 'name'
    _description = 'Material Return'
    _order = 'id desc'

    name = fields.Char(string="Reference", required=True, index=True, readonly=True, tracking=3, copy=False, default='New')
    picking_ids = fields.One2many('stock.picking', 'material_return_id', string="Transfers", copy=False)
    picking_count = fields.Integer(string="Transfers", copy=False, compute='_get_transfer_count', digits='MRP Decimal')

    requested_by = fields.Many2one('res.users', string="Return By", default=lambda self: self.env.user, copy=False)
    requested_on = fields.Datetime(string="Return Date",readonly=True, default=datetime.now(), copy=False)
    received_by = fields.Many2one('res.users', string="Received By", copy=False)
    received_on = fields.Datetime(string='Received Date', readonly=True, copy=False)

    mo_id = fields.Many2one(comodel_name='mrp.production', string='Manufacturing Order')
    # material_return_ids = fields.Many2one(comodel_name='mrp.production', string='Manufacturing Order')

    requisition_date = fields.Datetime(string='Requisition Date', readonly=True, default=datetime.now())
    terms_and_cond = fields.Text(string='Terms & Conditions')
    state = fields.Selection([
                    ('draft', 'Draft'),
                    ('awaiting_store_receipts', 'Awaiting Store Receipts'),
                    ('done','Done'),
                    ('cancel', 'Cancel'),
                ], string="Status", readonly=True, copy=False, index=True, tracking=3, default='draft')

    material_return_line_ids = fields.One2many('material.return.lines', 'material_return_id', string='Return Lines')
    material_return_detailed_line_ids = fields.One2many('material.return.detailed.lines', 'material_return_id', string='Return Detailed Lines')
    company_id = fields.Many2one('res.company', string="Company", related='mo_id.company_id')
    return_date = fields.Datetime(string='Return Date', readonly=True, default=datetime.now())
    received_date = fields.Datetime(string="Received Date")
    is_final_validation = fields.Boolean(string='Is Store Opration')
    direct_change = fields.Boolean(string='Change Direct Qty')
    inprogress_dt = fields.Date(string='Inprogress Date', copy=False)

    draft_process = fields.Boolean(copy=False)
    awt_process = fields.Boolean(copy=False)

    def cron_notify_long_running_material_return(self):
        company_id = self.env.company
        limit_date = fields.Date.today() - timedelta(days=3)
        cmp_days = 3
        if company_id.delay_mail_sent_days > 0:
            cmp_days = company_id.delay_mail_sent_days
            limit_date = fields.Date.today() - timedelta(days=company_id.delay_mail_sent_days)

        mos = self.search([
            ('state', '=', 'awaiting_store_receipts'),
            ('inprogress_dt', '<=', limit_date),
            ('inprogress_dt', '!=', False),
        ])

        if not mos:
            return

        group = self.env.ref(
            'aupl_manufacturing_flow.group_material_return_delay_notification',
            raise_if_not_found=False
        )

        if not group:
            return

        emails = group.users.filtered(
            lambda u: u.email
        ).mapped('email')

        if not emails:
            return

        rows = ""

        for mo in mos:
            days = (fields.Date.today() - mo.inprogress_dt).days

            rows += f"""
            <tr>
                <td style="border:1px solid #000; padding-left: 4px;">{mo.name}</td>
                <td style="border:1px solid #000; padding-left: 4px;">{mo.mo_id.name}</td>
                <td style="border:1px solid #000; padding-left: 4px;">{mo.mo_id.product_id.display_name}</td>
                <td align="center" style="border:1px solid #000;">{mo.inprogress_dt.strftime('%d-%m-%Y')}</td>
                <td align="center" style="border:1px solid #000;">{days}</td>
            </tr>
            """

        body = f"""
        <p>Hello,</p>

        <p>
        Following Material Return Orders are in <b>Awaiting Store Receipts</b> state for more than <b>{cmp_days} Days</b>.
        </p>

        <table style="border-collapse: collapse; width: 100%; border: 1px solid #000;">
            <thead>
                <tr style="background-color:#D9EAD3; text-align: center;">
                    <th style="border:1px solid #000;padding:8px;">MR Number</th>
                    <th style="border:1px solid #000;padding:8px;">MO Number</th>
                    <th style="border:1px solid #000;padding:8px;">Product</th>
                    <th style="border:1px solid #000;padding:8px;">Request Date</th>
                    <th style="border:1px solid #000;padding:8px;">Days Pending</th>
                </tr>
            </thead>
            <tbody>
                {rows}
            </tbody>
        </table>

        <br/>

        <p>
        <b>Total Material Return Pending Orders:</b> {len(mos)}
        </p>

        <p>Thanks.</p>
        """
        self.env['mail.mail'].create({
            'subject': f'Material Return Pending Orders ({len(mos)})',
            'body_html': body,
            'email_to': ','.join(emails),
        }).send()

    def action_open_mo(self):
        ###########################
        # This will Open Mrp record
        ###########################
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Manufacturing',
            'view_mode': 'form',
            'res_model': 'mrp.production',
            'res_id': self.mo_id.id,
            'context': "{'create': False}"
        }

    @api.model
    def create(self, vals):
        res = super().create(vals)
        # vals['name'] = self.env['ir.sequence'].next_by_code('mrp.material.return') or 'New'
        res.name = res.mo_id.picking_type_id.mr_return_seq_id.next_by_id()
        return res

    def _get_transfer_count(self):
        ###############################
        # This will count all transfers
        ###############################
        for production_delivery in self:
            production_delivery.picking_count = len(production_delivery.picking_ids.ids)

    def action_open_transfers(self):
        ##############################
        # THis will open all transfers
        ##############################
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("stock.action_picking_tree_all")

        if len(self.picking_ids) > 1:
            action['domain'] = [('id', 'in', self.picking_ids.ids)]
        elif self.picking_ids:
            form_view = [(self.env.ref('stock.view_picking_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state,view) for state,view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = self.picking_ids.id
        return action

    def _create_moves(self, to_stock_qty=False, to_prodution_qty=False, to_reject_qty=False, to_scrap_qty=False, to_vendor_ret_qty=False, picking_type_id=False, picking_id=False):
        location_id = picking_type_id.default_location_src_id.id
        location_dest_id = picking_type_id.default_location_dest_id.id
        line_ids = self.material_return_line_ids.filtered(lambda l: l.to_stock_qty > 0)
        if to_prodution_qty:
            pd_flor = self.mo_id.production_flor
            if pd_flor == 'IM':
                location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'IM-PD Floor')]).id
                if not location_dest_id:
                    raise UserError('[IM-PD Floor] location not found.')
            elif pd_flor == 'OM':
                location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'OM-PD Floor')]).id
                if not location_dest_id:
                    raise UserError('[OM-PD Floor] location not found.')
            elif pd_flor == 'UV-1':
                location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'UV-1-PD Floor')]).id
                if not location_dest_id:
                    raise UserError('[UV-1-PD Floor] location not found.')
            elif pd_flor == 'UV-2':
                location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'UV-2-PD Floor')]).id
                if not location_dest_id:
                    raise UserError('[UV-2-PD Floor] location not found.')
            else:
                location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'PD Floor')]).id
                if not location_dest_id:
                    raise UserError('[PD Floor] location not found.')
            line_ids = self.material_return_line_ids.filtered(lambda l: l.to_prodution_qty > 0)
        if to_reject_qty:
            location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'Prod-Rejection')]).id
            if not location_dest_id:
                raise UserError('[Prod-Rejection] location not found.')
            line_ids = self.material_return_line_ids.filtered(lambda l: l.to_reject_qty > 0)
        if to_scrap_qty:
            location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'Scrap')]).id
            if not location_dest_id:
                raise UserError('[Scrap] location not found.')
            line_ids = self.material_return_line_ids.filtered(lambda l: l.to_scrap_qty > 0)
        if to_vendor_ret_qty:
            location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'Vendor-Rejection')]).id
            if not location_dest_id:
                raise UserError('[Vendor-Rejection] location not found.')
            line_ids = self.material_return_line_ids.filtered(lambda l: l.to_vendor_ret_qty > 0)
        
        product_ids = list(set(line_ids.filtered(lambda l: l.total_return_qty > 0).mapped('product_id')))
        for product in product_ids:
            r_line_ids = line_ids.filtered(lambda l: l.product_id.id == product.id and l.to_stock_qty > 0)
            total_return_qty = sum(r_line_ids.mapped('to_stock_qty'))
            if to_prodution_qty:
                r_line_ids = line_ids.filtered(lambda l: l.product_id.id == product.id and l.to_prodution_qty > 0)
                total_return_qty = sum(r_line_ids.mapped('to_prodution_qty'))
            if to_reject_qty:
                r_line_ids = line_ids.filtered(lambda l: l.product_id.id == product.id and l.to_reject_qty > 0)
                total_return_qty = sum(r_line_ids.mapped('to_reject_qty'))
            if to_scrap_qty:
                r_line_ids = line_ids.filtered(lambda l: l.product_id.id == product.id and l.to_scrap_qty > 0)
                total_return_qty = sum(r_line_ids.mapped('to_scrap_qty'))
            if to_vendor_ret_qty:
                r_line_ids = line_ids.filtered(lambda l: l.product_id.id == product.id and l.to_vendor_ret_qty > 0)
                total_return_qty = sum(r_line_ids.mapped('to_vendor_ret_qty'))

            rnt_line = line_ids.filtered(lambda l: l.product_id.id == product.id)
            quantity = sum(line_ids.mapped('total_return_qty'))
            move_id = self.env['stock.move'].sudo().create({
                'name': self.name,
                'company_id': self.mo_id.company_id.id,
                'date': fields.Datetime.now(),
                'picking_type_id': picking_type_id.id,
                'location_id': location_id,
                'location_dest_id': location_dest_id,
                'product_id': product.id,
                'product_uom_qty': total_return_qty,
                # 'quantity': total_return_qty,
                'product_uom': rnt_line[0].uom_id.id,
                'picking_id': picking_id.id,
            })
            for line in r_line_ids:
                qty = line.to_stock_qty
                if to_prodution_qty:
                    qty = line.to_prodution_qty
                if to_reject_qty:
                    qty = line.to_reject_qty
                if to_scrap_qty:
                    qty = line.to_scrap_qty
                if to_vendor_ret_qty:
                    qty = line.to_vendor_ret_qty
                move_line_id = self.env['stock.move.line'].sudo().create({
                    'company_id': self.mo_id.company_id.id,
                    'date': fields.Datetime.now(),
                    'picking_type_id': picking_type_id,
                    'location_id': location_id,
                    'location_dest_id': location_dest_id,
                    'product_id': line.product_id.id,
                    'quantity': qty,
                    'product_uom_id': line.uom_id.id,
                    'lot_id': line.lot_id.id,
                    'picking_id': picking_id.id,
                    'move_id': move_id.id,
                })

    def create_submt_to_store(self):
        ########################################################
        # This will create and validate picking based on request
        ########################################################
        if self.draft_process:
            raise ValidationError('Draft already processed. Please refresh the page. \n\n Validation: Connection lost. Please check your connection.')
        
        accepted_qty_lines = self.material_return_line_ids.filtered(lambda l:l.total_return_qty > 0)
        if not accepted_qty_lines:
            raise UserError(_('You are not entering return qty.'))
        
        for material_return in self:
            picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',material_return.company_id.id),('name','=','Production Material Return')])
            if not picking_type_id:
                raise UserError('Please create picking type for [Production Material Return]')
            
            location_id = picking_type_id.default_location_src_id.id
            location_dest_id = picking_type_id.default_location_dest_id.id
            picking_id = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type_id.id,
                'location_id': location_id,
                'location_dest_id': location_dest_id,
                'move_type': 'direct',
                'user_id': self.env.uid,
                'company_id': material_return.mo_id.company_id.id,
                'origin': material_return.name,
                'material_return_id': material_return.id,
            })
            # product_ids = list(set(material_return.material_return_line_ids.filtered(lambda l: l.total_return_qty > 0).mapped('product_id')))
            # for product in product_ids:
            #     line_ids = material_return.material_return_line_ids.filtered(lambda l: l.product_id.id == product.id)
            #     quantity = sum(line_ids.mapped('total_return_qty'))
            #     move_id = self.env['stock.move'].sudo().create({
            #         'name': material_return.name,
            #         'company_id': material_return.mo_id.company_id.id,
            #         'date': datetime.now(),
            #         'picking_type_id': picking_type_id.id,
            #         'location_id': location_id,
            #         'location_dest_id': location_dest_id,
            #         'product_id': product_id.id,
            #         'product_uom_qty': quantity,
            #         'quantity': quantity,
            #         'product_uom': line_ids[0].uom_id.id,
            #         'picking_id': picking_id.id,
            #     })
            #     for line in line_ids.filtered(lambda l: l.to_stock_qty > 0):
            #         move_line_id = self.env['stock.move.line'].sudo().create({
            #             'company_id': material_return.mo_id.company_id.id,
            #             'date': datetime.now(),
            #             'picking_type_id': picking_type_id,
            #             'location_id': location_id,
            #             'location_dest_id': location_dest_id,
            #             'product_id': line.product_id.id,
            #             'quantity': line.to_stock_qty,
            #             'product_uom_id': line.uom_id.id,
            #             'picking_id': picking_id.id,
            #             'move_id': move_id.id,
            #         })
            #     for line in line_ids.filtered(lambda l: l.to_prodution_qty > 0):
            #         move_line_id = self.env['stock.move.line'].sudo().create({
            #             'company_id': material_return.mo_id.company_id.id,
            #             'date': datetime.now(),
            #             'picking_type_id': picking_type_id,
            #             'location_id': location_id,
            #             'location_dest_id': location_dest_id,
            #             'product_id': line.product_id.id,
            #             'quantity': line.to_prodution_qty,
            #             'product_uom_id': line.uom_id.id,
            #             'picking_id': picking_id.id,
            #             'move_id': move_id.id,
            #         })
            #     for line in line_ids.filtered(lambda l: l.to_reject_qty > 0):
            #         move_line_id = self.env['stock.move.line'].sudo().create({
            #             'company_id': material_return.mo_id.company_id.id,
            #             'date': datetime.now(),
            #             'picking_type_id': picking_type_id,
            #             'location_id': location_id,
            #             'location_dest_id': location_dest_id,
            #             'product_id': line.product_id.id,
            #             'quantity': line.to_reject_qty,
            #             'product_uom_id': line.uom_id.id,
            #             'picking_id': picking_id.id,
            #             'move_id': move_id.id,
            #         })
            if material_return.material_return_line_ids.filtered(lambda l: l.to_stock_qty > 0):
                self._create_moves(to_stock_qty=True, to_prodution_qty=False, to_reject_qty=False, to_scrap_qty=False, to_vendor_ret_qty=False, picking_type_id=picking_type_id, picking_id=picking_id)
            if material_return.material_return_line_ids.filtered(lambda l: l.to_prodution_qty > 0):
                self._create_moves(to_stock_qty=False, to_prodution_qty=True, to_reject_qty=False, to_scrap_qty=False, to_vendor_ret_qty=False, picking_type_id=picking_type_id, picking_id=picking_id)
            if material_return.material_return_line_ids.filtered(lambda l: l.to_reject_qty > 0):
                self._create_moves(to_stock_qty=False, to_prodution_qty=False, to_reject_qty=True, to_scrap_qty=False, to_vendor_ret_qty=False, picking_type_id=picking_type_id, picking_id=picking_id)
            if material_return.material_return_line_ids.filtered(lambda l: l.to_scrap_qty > 0):
                self._create_moves(to_stock_qty=False, to_prodution_qty=False, to_reject_qty=False, to_scrap_qty=True, to_vendor_ret_qty=False, picking_type_id=picking_type_id, picking_id=picking_id)
            if material_return.material_return_line_ids.filtered(lambda l: l.to_vendor_ret_qty > 0):
                self._create_moves(to_stock_qty=False, to_prodution_qty=False, to_reject_qty=False, to_scrap_qty=False, to_vendor_ret_qty=True, picking_type_id=picking_type_id, picking_id=picking_id)
            picking_id.action_confirm()
            material_return.picking_ids = [(4, picking_id.id)]
            material_return.inprogress_dt = fields.Date.today()
            material_return.state = 'awaiting_store_receipts'
            material_return.draft_process = True
    
    def action_validate(self):
        ############################################################
        # This will post stock and final entries for return products
        ############################################################
        for material_return in self:
            if self.awt_process:
                raise ValidationError("'Awaiting Store Receipts' already processed. Please refresh the page. \n\n Validation: Connection lost. Please check your connection.")
            material_return.write({
                    'awt_process': True,
                    'state': 'done',
                    'received_on': datetime.now(),
                    'received_by': self.env.uid,
                })
            for line in material_return.material_return_line_ids:  # Set In MO
                line.move_line_id.quantity -= line.total_return_qty
                line.move_id.return_qty += line.total_return_qty

            picking_id = material_return.picking_ids.filtered(lambda l: l.state not in ['done', 'cancel'])
            # for line in picking_id.move_ids_without_package:
            #     qty = material_return.material_return_line_ids.filtered(lambda l: l.product_id.id == line.product_id.id)
            #     line.move_line_ids.write({'quantity' : qty.accepted_qty})
            #     line.product_uom_qty = qty.accepted_qty
            #     line.quantity = qty.accepted_qty
            picking_id.button_validate()

    def action_cancelled(self):
        ################################################################
        # This will allow to cancle the Return and restic for done state
        ################################################################
        self.write({
                'draft_process': False,
                'state': 'cancel'
            })
        picking_id = self.picking_ids.filtered(lambda l: l.state not in ['done', 'cancel'])
        picking_id.action_cancel()

    def action_draft(self):
        #####################################################
        # This will set to draft the Return from Cancel state
        #####################################################
        if self.state == 'cancel':
            self.write({
                    'draft_process': False,
                    'state': 'draft'
                })

    def unlink(self):
        ###################################################
        # This will restiction delition to draft state only
        ###################################################
        for rec in self:
            if rec.state not in ['draft']:
                raise UserError(
                    'Sorry, Record delete only in draft state')
        return super().unlink()
        
class MaterialReturnLines(models.Model):
    _name = 'material.return.lines'
    _description = 'Material Return Lines'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin', 'utm.mixin']

    material_return_id = fields.Many2one('mrp.material.return', string='Material Return')
    mo_id = fields.Many2one('mrp.production',string='Production')
    move_id = fields.Many2one('stock.move',string='Move Id')
    # location_id = fields.Many2one('stock.location',string='Rec. Location')
    move_line_id = fields.Many2one('stock.move.line',string='Move Line')
    product_id = fields.Many2one('product.product', string='Product', required=True)
    description = fields.Char(string='Description', related='product_id.display_name', readonly=True)
    uom_id = fields.Many2one('uom.uom', string='UoM')
    remarks = fields.Char(string='Remarks')
    terms_and_cond = fields.Text(string='Terms & Conditions')
    received_qty = fields.Float(string="Rec. Qty", digits='MRP Decimal')
    avl_return = fields.Float(string="Avl. For Ret. Qty.", digits='MRP Decimal')
    to_stock_qty = fields.Float(string="To Stock", digits='MRP Decimal')
    to_prodution_qty = fields.Float(string="To Production Floor", digits='MRP Decimal')
    to_reject_qty = fields.Float(string="To Rej.", digits='MRP Decimal')
    to_scrap_qty = fields.Float(string="To Scrap", digits='MRP Decimal')
    to_vendor_ret_qty = fields.Float(string="To Vendor Rej.", digits='MRP Decimal')
    total_return_qty = fields.Float(string="Total Ret. Qty", digits='MRP Decimal', store=True, compute='_compute_total_return')
    # accepted_qty = fields.Float(string="To Stock", digits='MRP Decimal')

    company_id = fields.Many2one('res.company', string="Company", related='material_return_id.company_id')
    lot_id = fields.Many2one('stock.lot', string='Lot/Serial', domain="[('product_id','=',product_id),'|',('company_id','=',company_id),('company_id','=',False)]")
    state = fields.Selection(related='material_return_id.state')
    detailed_lines = fields.One2many('material.return.detailed.lines', 'material_return_line_id', string='Detailed Return Lines')

    box_ids = fields.One2many('no.boxes', 'return_line_id', string='Boxes')

    @api.depends('received_qty', 'to_stock_qty', 'to_prodution_qty', 'to_reject_qty', 'to_vendor_ret_qty', 'to_scrap_qty')
    def _compute_total_return(self):
        for line in self:
            line.total_return_qty = line.to_stock_qty + line.to_prodution_qty + line.to_reject_qty + line.to_vendor_ret_qty + line.to_scrap_qty

    @api.constrains('received_qty', 'to_stock_qty', 'to_prodution_qty', 'to_reject_qty', 'to_vendor_ret_qty', 'to_scrap_qty')
    def _constraint_check_total_return(self):
        for line in self:
            # if line.received_qty < (line.to_stock_qty + line.to_prodution_qty + line.to_reject_qty):
            if 0 < line.avl_return and line.avl_return < (line.to_stock_qty + line.to_prodution_qty + line.to_reject_qty + line.to_vendor_ret_qty + line.to_scrap_qty):
                raise UserError('⚠️ Warning: You are entering an excess return quantity. Please verify the quantity before proceeding.')

    def action_show_boxes_detail(self):
        self.ensure_one()
        box_id = self.box_ids
        vals = {
                    'return_line_id': self.id,
                    'product_id': self.product_id.id,
                    'fg_qty': self.total_return_qty,
                }
        if not box_id:
            box_id = self.env['no.boxes'].create(vals)
            line_vals = self.env['no.boxes.line'].create({
                'product_id' : self.product_id.id,
                'box_id' : box_id.id,
                'qty' : self.total_return_qty,
            })
        else:
            box_id.write(vals)
        if box_id:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Boxes',
                'view_mode': 'form',
                'res_model': 'no.boxes',
                'res_id':box_id.id,
                'context': {'create': False},
                'target': 'new'
            }

class MaterialReturnLinesDetails(models.Model):
    _name = 'material.return.detailed.lines'
    _description = 'Material Return Detailed Lines'

    material_return_line_id = fields.Many2one('material.return.lines', string='Material Return')
    material_return_id = fields.Many2one('mrp.material.return', related='material_return_line_id.material_return_id', string='Material Return')
    product_id = fields.Many2one(related='material_return_line_id.product_id')
    lot_id = fields.Many2one('stock.lot', string='Lot/Serial', domain="[('product_id','=',product_id),'|',('company_id','=',company_id),('company_id','=',False)]")
    uom_id = fields.Many2one('uom.uom', string='UoM')
    return_quantity = fields.Float(string='Received Quantity', default=1.0, required=True, digits='MRP Decimal')
    accepted_qty = fields.Float(string="Return Qty. to Stock", digits='MRP Decimal')
    reject_qty = fields.Float(string="Reject Quantity", digits='MRP Decimal')
    vendor_reject_qty = fields.Float(string="Vendor Reject Quantity", digits='MRP Decimal')
    issued_quantity = fields.Float(string='Recived Quantity', default=1.0, required=True, digits='MRP Decimal')
    company_id = fields.Many2one('res.company', string="Company", related='material_return_line_id.company_id')
    state = fields.Selection(related='material_return_line_id.state')
    scrap_qty = fields.Float(string="Scrap Quantity", digits='MRP Decimal')

    return_max_qty_check = fields.Float(string='Max Ret. Qty.')

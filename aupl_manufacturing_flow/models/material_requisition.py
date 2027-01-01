from odoo import models, fields, api,_,Command
from odoo.exceptions import ValidationError, UserError
from datetime import datetime, date, timedelta
from collections import defaultdict
from odoo.tools.float_utils import float_compare, float_is_zero

import base64
import xlwt
from xlwt import easyxf

class Materialrequisition(models.Model): 
    _name = 'mrp.material.requisition'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin', 'utm.mixin']
    _rec_name = 'name'
    _description = 'Material Requisition'
    _order = 'id desc, name desc'

    name = fields.Char(string="Reference", required=True, index=True, readonly=True, tracking=3, copy=False, default='New')
    reference = fields.Char(string='Reference', copy=False, readonly=True, index=True)
    requested_by = fields.Many2one(comodel_name='res.users', string='Requested By',default=lambda self: self.env.user, required=True)
    processed_by = fields.Many2one(comodel_name='res.users', string='Issued By')
    manufacturing_order = fields.Many2one(comodel_name='mrp.production', string='Manufacturing Order')
    requisition_date = fields.Datetime(string='Requisition Date', readonly=True, default=datetime.now())
    terms_and_cond = fields.Text(string='Terms & Conditions')
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('awaiting_material_issue', 'Awaiting Material Issue'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        string="Status", readonly=True, copy=False, index=True, tracking=3, default='draft')
    req_type = fields.Selection([('manufacturing','Manufacturing'),('maintainence','Maintainence')],string="Type", default='manufacturing')
    material_requisition_line_ids = fields.One2many('material.requisition.lines', 'material_requisition_id', string='Gate In Lines')
    material_requisition_detailed_line_ids = fields.One2many('material.requisition.detailed.lines', 'material_requisition_id', string='Gate In Lines')
    move_ids = fields.One2many('stock.move', 'material_requisition_id', string='Move Ids')
    # company_id = fields.Many2one('res.company', string="Company", related="manufacturing_order.company_id")
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company.id)
    issue_date = fields.Datetime(string="Issue Date", readonly=True)
    requisition_type = fields.Selection([
                                    ('rm', 'RM'),
                                    ('pm', 'PM'),
                                    ('sf', 'SF'),
                                    ], store=True)
    note = fields.Html(string='', translate=True)
    picking_ids = fields.One2many('stock.picking', 'material_requisition_id', string="Transfers", copy=False)

    extra_requisition_reason = fields.Html(string='Extra Requisition Reason')
    manufacturing_status = fields.Selection(related="manufacturing_order.state")
    product_id = fields.Many2one('product.product', string="Manufacturing Product", compute="_get_mo_details", stock=True)
    lot_id = fields.Many2one('stock.lot', string="Batch No", compute="_get_mo_details", stock=True)
    search_product_id = fields.Many2one(related="manufacturing_order.product_id",string="Search Product")
    search_lot_id = fields.Many2one(related="manufacturing_order.lot_producing_id")
    cancellation_remark = fields.Char(string="Cancellation Remarks")
    cancellation_reason = fields.Char(string="Cancellation Reason")
    # ticket_count = fields.Integer(string='Ticket Count', compute='_compute_ticket_count')
    is_coded_material_requi = fields.Boolean(string='Is Coded Material Requisition', default=False, store=True)
    is_manufacturing_user = fields.Boolean(compute='_compute_manufacturing_user')
    direct_change = fields.Boolean(string='Change Direct Qty')
    enable_regrind = fields.Boolean(string="Enable Regrind")
    max_regrind_percentage = fields.Float(string="Max Regrind %")

    check_avl = fields.Boolean('Check Qty.', compute='_action_check_available_qty_status')
    pick_from = fields.Selection([('Store', 'Store'),('PD Floor', 'PD Floor')], string='Pick From', copy=False, tracking=3)
    is_extra_requisition = fields.Boolean(string='Is Extra Requisition', default=False, copy=False, tracking=3)
    is_confirm_user = fields.Boolean(string='Is Confirm User', compute='_compute_check_confirm_user')
    inprogress_dt = fields.Date(string='Inprogress Date', copy=False)
    production_flor = fields.Selection([
                            ('IM', 'IM'),
                            ('OM', 'OM'),
                            ('UV-1', 'UV-1'),
                            ('UV-2', 'UV-2'),
                            ], string='Production Floor', related='manufacturing_order.production_flor', store=True)

    draft_process = fields.Boolean(copy=False)
    awt_process = fields.Boolean(copy=False)
    store_notified = fields.Boolean(string='Store Notified', copy=False, readonly=True)

    def cron_notify_long_running_material_requisition(self):
        company_id = self.env.company
        limit_date = fields.Date.today() - timedelta(days=3)
        cmp_days = 3
        if company_id.delay_mail_sent_days > 0:
            cmp_days = company_id.delay_mail_sent_days
            limit_date = fields.Date.today() - timedelta(days=company_id.delay_mail_sent_days)

        mos = self.search([
            ('state', '=', 'awaiting_material_issue'),
            ('inprogress_dt', '<=', limit_date),
            ('inprogress_dt', '!=', False),
        ])

        if not mos:
            return

        group = self.env.ref(
            'aupl_manufacturing_flow.group_material_requisition_delay_notification',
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
                <td style="border:1px solid #000; padding-left: 4px;">{mo.manufacturing_order.name}</td>
                <td style="border:1px solid #000; padding-left: 4px;">{mo.manufacturing_order.product_id.display_name}</td>
                <td align="center" style="border:1px solid #000;">{mo.inprogress_dt.strftime('%d-%m-%Y')}</td>
                <td align="center" style="border:1px solid #000;">{days}</td>
            </tr>
            """

        body = f"""
        <p>Hello,</p>

        <p>
        Following Material Requisition Orders are in <b>Awaiting Material Issue</b> state for more than <b>{cmp_days} Days</b>.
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
        <b>Total Material Request Pending Orders:</b> {len(mos)}
        </p>

        <p>Thanks.</p>
        """

        self.env['mail.mail'].create({
            'subject': f'Material Request Pending Orders ({len(mos)})',
            'body_html': body,
            'email_to': ','.join(emails),
        }).send()

    def _compute_check_confirm_user(self):
        for rec in self:
            inventory_group = self.env.ref('stock.group_stock_user')
            mrp_group = self.env.ref('mrp.group_mrp_user')
            current_user = self.env.user
            is_confirm_user = False
            print('\n\n====XXX====',rec.state, rec.pick_from, current_user.name, inventory_group)
            if rec.state == 'awaiting_material_issue' and rec.pick_from == 'Store' and inventory_group.id in current_user.groups_id.ids:
                print('\n\n==1==XXX====')
                is_confirm_user = True
            elif rec.state == 'awaiting_material_issue' and rec.pick_from == 'PD Floor' and mrp_group.id in current_user.groups_id.ids:
                print('\n\n==2==XXX====')
                is_confirm_user = True
            rec.is_confirm_user = is_confirm_user

    def action_check_available_qty(self):
        picking_ids = self.picking_ids.filtered(lambda l:l.state not in ['done', 'cancel'])
        for picking_id in picking_ids:
            if picking_id.move_ids_without_package:
                picking_id.move_ids_without_package.write({'procure_method' : 'make_to_stock', 'move_orig_ids' : False, 'move_dest_ids' : False})
            picking_id.action_assign()

    # def action_set_reserved_qty(self):
    #     picking_id = self.picking_ids.filtered(lambda a: a.state=='assigned')
    #     picking_id.action_set_quantities_to_reservation()
    #     self.visible_set_qty = True

    # def action_set_clear_qty(self):
    #     for rec in self:
    #         picking_id = rec.picking_ids.filtered(lambda a: a.state=='assigned')
    #         picking_id.action_clear_quantities_to_zero()
    #         self.visible_set_qty = False

    def _action_check_available_qty_status(self):
        for rec in self:
            check_avl = False
            picking_ids = rec.picking_ids.filtered(lambda l:l.state not in ['done', 'cancel'])
            for picking_id in picking_ids:
                moves_status = picking_id.move_ids_without_package.filtered(lambda l:l.state not in  ['assigned','done'])
                if moves_status:
                    check_avl = True
            rec.check_avl = check_avl

    def _compute_manufacturing_user(self):
        for rec in self:
            manufacturing_group = self.env.ref('mrp.group_mrp_user')
            manufacturing_user = False
            current_user = self.env.user
            if manufacturing_group.id in current_user.groups_id.ids:
                manufacturing_user = True
            rec.is_manufacturing_user = manufacturing_user

    @api.depends('manufacturing_order')
    def _get_mo_details(self):
        for material_requisition in self:
            if material_requisition.manufacturing_order:
                material_requisition.product_id = material_requisition.manufacturing_order.product_id.id
                material_requisition.lot_id = material_requisition.manufacturing_order.lot_producing_id.id
            else:
                material_requisition.product_id = False
                material_requisition.lot_id = False

    @api.model
    def create(self, vals):
        res = super().create(vals)
        # no = str(self.env['ir.sequence'].next_by_code('mrp.material.requisition'))
        res.name = res.manufacturing_order.picking_type_id.mr_request_seq_id.next_by_id()
        # vals['name'] = no
        res._notify_new_requisition_in_discuss()
        return res

    def write(self, vals):
        newly_store = self.browse()
        if vals.get('pick_from') == 'Store':
            newly_store = self.filtered(lambda r: r.pick_from != 'Store')
        res = super().write(vals)
        newly_store._notify_new_requisition_in_discuss()
        return res

    def _notify_new_requisition_in_discuss(self):
        # Tell the "New Material Requisition Notification" group, once per
        # requisition, that material has to be picked from the Store.
        # A normal requisition is created without "Pick From", so this is
        # called on create and again when "Pick From" is set to Store.
        group = self.env.ref(
            'aupl_manufacturing_flow.group_new_material_requisition_notification',
            raise_if_not_found=False
        )
        if not group:
            return

        for rec in self.sudo().filtered(lambda r: r.pick_from == 'Store' and not r.store_notified):
            title = _('New Extra Material Requisition') if rec.is_extra_requisition else _('New Material Requisition')
            rec.store_notified = group._send_discuss_message(title, rec._get_html_link(), [
                (_('Manufacturing Order'), rec.manufacturing_order.name),
                (_('Product'), rec.manufacturing_order.product_id.display_name),
                (_('Batch No'), rec.manufacturing_order.lot_producing_id.name),
                (_('Pick From'), rec.pick_from),
                (_('Requested By'), rec.requested_by.name),
            ], rec.company_id)

    def action_submit(self):
        if self.draft_process:
            raise ValidationError('Draft already processed. Please refresh the page. \n\n Validation: Connection lost. Please check your connection.')
        self.picking_ids.action_confirm()   
        self.write({
            'draft_process': True,
            'state': 'awaiting_material_issue',
            'inprogress_dt': fields.Date.today()
        })

    def action_draft(self):
        self.write({
            'draft_process': False,
            'state': 'draft',
        })

    @api.constrains('pick_from')
    def _constraint_set_location(self):
        for rec in self:
            picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',rec.manufacturing_order.company_id.id),('name','=','Material Requisition')])
            if not picking_type_id:
                raise UserError('Please create picking type for [Material Requisition]')
            location_id = picking_type_id.default_location_src_id.id
            pd_flor = rec.manufacturing_order.production_flor
            if rec.pick_from == 'PD Floor':
                if pd_flor == 'IM':
                    location_id = self.env['stock.location'].search([('company_id', '=', rec.manufacturing_order.company_id.id),('name', '=', 'IM-PD Floor')]).id
                    if not location_id:
                        raise UserError('[IM-PD Floor] location not found.')
                elif pd_flor == 'OM':
                    location_id = self.env['stock.location'].search([('company_id', '=', rec.manufacturing_order.company_id.id),('name', '=', 'OM-PD Floor')]).id
                    if not location_id:
                        raise UserError('[OM-PD Floor] location not found.')
                elif pd_flor == 'UV-1':
                    location_id = self.env['stock.location'].search([('company_id', '=', rec.manufacturing_order.company_id.id),('name', '=', 'UV-1-PD Floor')]).id
                    if not location_id:
                        raise UserError('[UV-1-PD Floor] location not found.')
                elif pd_flor == 'UV-2':
                    location_id = self.env['stock.location'].search([('company_id', '=', rec.manufacturing_order.company_id.id),('name', '=', 'UV-2-PD Floor')]).id
                    if not location_id:
                        raise UserError('[UV-2-PD Floor] location not found.')
                else:
                    location_id = self.env['stock.location'].search([('company_id', '=', rec.manufacturing_order.company_id.id),('name', '=', 'PD Floor')])
                    if not location_id:
                        raise UserError('Please create Location for [PD Floor].')
            rec.picking_ids.write({'location_id': location_id})
            rec.picking_ids.move_ids.write({'location_id': location_id})
            rec.picking_ids.move_line_ids.write({'location_id': location_id})
            
    def action_done_new(self):
        if self.awt_process:
            raise ValidationError("'Awaiting Material Issue' already processed. Please refresh the page. \n\n Validation: Connection lost. Please check your connection.")
        picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.company_id.id),('name','=','Material Requisition')])
        # move_ids = self.move_ids.filtered(lambda l: l.product_uom_qty > (l.quantity))

        # move_ids = self.move_ids.filtered(lambda l: l.product_uom_qty > (l.quantity))
        # if move_ids:
        #     raise UserError('For this production all component qty is not consumed, Please check and process again. \n' + str(move_ids.mapped('product_id.display_name')))
        
        # self.picking_ids.action_assign()
        self.picking_ids.button_validate()
        # self.manufacturing_order.action_assign()
        self.write({
            'state': 'done',
            'awt_process': True,
            'issue_date': datetime.today(),
            'processed_by': self.env.user.id
        })

        # Update MO Component Line Qty
        if self.manufacturing_order.state == 'waiting':
            self.manufacturing_order.state = 'ready'
            self._action_done()
            self.manufacturing_order.sudo().do_unreserve()
            self.manufacturing_order.sudo().move_raw_line_ids.unlink()
            self.manufacturing_order.action_start_process()
        
        # for mv_line in self.picking_ids.move_line_ids:
        for mv_line in self.picking_ids.move_ids_without_package.filtered(lambda l: l.quantity > 0):
            virtual_pro_loc = self.env['stock.location'].search([('name', '=', 'Production'),('usage', '=', 'production'),('company_id', '=', self.company_id.id)])
            mv_id = self.manufacturing_order.move_raw_ids.filtered(lambda l: l.product_id.id == mv_line.product_id.id)
            if not mv_id:
                move_vals = {
                    'product_id': mv_line.product_id.id,
                    'product_uom': mv_line.product_uom.id,
                    'product_uom_qty': mv_line.product_uom_qty,
                    # 'quantity': mv_line.quantity,
                    'date': datetime.now(),
                    'picking_type_id': self.manufacturing_order.picking_type_id.id,
                    'location_id': picking_type_id.default_location_dest_id.id,
                    'location_dest_id': virtual_pro_loc.id,
                    'reference':self.manufacturing_order.name,
                    'raw_material_production_id':self.manufacturing_order.id,
                    'company_id':self.company_id.id,
                }
                mv_id = self.env['stock.move'].create(move_vals)
                # mv_id._action_confirm()
            mv_id.issued_qty += mv_line.quantity # Set In MO
            lot_move_ids = mv_line.move_line_ids.mapped('lot_id')
            for lot in lot_move_ids:
                quantity = sum(mv_line.move_line_ids.filtered(lambda l: l.lot_id.id == lot.id).mapped('quantity'))
                mv_line_id = self.manufacturing_order.move_raw_line_ids.filtered(lambda l: l.product_id.id == mv_line.product_id.id and l.lot_id.id == lot.id)
                # print('\n\n=MN-mv_line_id===',mv_line_id)
                # print('\n\n=MN-mv_id===',mv_id)
                # # print('\n\n=MN-lot_id===',mv_line.lot_id.id)
                # print('\n\n=MN-product_id===',mv_line.product_id.id)
                if mv_line_id:
                    # mv_line_id.product_uom_qty += mv_line.quantity
                    mv_line_id.quantity += quantity
                else:
                    # print('\n\n=mv_line_id===',mv_line_id)
                    move_line_vals = {
                        'move_id': mv_id.id,
                        'product_id': mv_line.product_id.id,
                        'product_uom_id': mv_line.product_uom.id,
                        'quantity': quantity,
                        'lot_id': lot.id,
                        'date': datetime.now(),
                        'picking_type_id': mv_id.picking_type_id.id,
                        'location_id': picking_type_id.default_location_dest_id.id,
                        'location_dest_id': virtual_pro_loc.id,
                        'reference': self.manufacturing_order.name,
                        'production_id': self.manufacturing_order.id,
                        'company_id': self.company_id.id,
                    }
                    move_line_id = self.env['stock.move.line'].create(move_line_vals)
        # print('\n\n=mv_line_id===',mv_line_idx)

    def action_done(self):
        move_ids = self.move_ids.filtered(lambda l: l.product_uom_qty > (l.quantity))
        if move_ids:
            raise UserError('For this production all component qty is not consumed, Please check and process again. \n' + str(move_ids.mapped('product_id.display_name')))
            
        if self.state == 'awaiting_material_issue' and self.manufacturing_order.state in ['progress']:
            create_move_lst = []
            move_line_list = []
            picking_type_id = self.env['stock.picking.type'].search([('name','=','Material Requisition'),('company_id','=',self.company_id.id)])
            if not picking_type_id:
                raise UserError('Sorry, No Operation Type is defined for Material Requisition')
            
            for line in self.material_requisition_line_ids:
                stock_location = self.manufacturing_order.warehouse_id.lot_stock_id.id
                # quant = self.env['stock.quant'].sudo().search([('product_id', '=', line.product.id),('location_id', '=', stock_location),('available_quantity','>',(line.issued_quantity-0.005))])
                quant = self.env['stock.quant'].sudo().search([('product_id', '=', line.product.id),('location_id', '=', stock_location)])
                
                # if line.requested_quantity > line.issued_quantity:
                #     raise UserError(_("The issued quantity should be equal to the requested quantity. %s.", [line.product.display_name]))
                
                quantity = quant.quantity
                if line.product.uom_id.id != line.uom.id and quant:
                    quantity = quant.quantity * 1000
                if line.issued_quantity > quantity:
                    raise UserError(_("Selected product do not have sufficient quantity in stock to process %s.", [line.product.display_name]))
                picking_vals = {
                    # 'raw_material_production_id': self.manufacturing_order.id,
                    'product_id': line.product.id,
                    'product_uom_qty': line.issued_quantity,
                    'location_id': picking_type_id.default_location_src_id.id,
                    'location_dest_id': picking_type_id.default_location_dest_id.id,
                    'name':self.name,
                    'reference':self.name,
                    'company_id':self.company_id.id,
                    'picked':True,
                    'product_uom': line.uom.id,
                }
                move_id = self.env['stock.move'].create(picking_vals)
                create_move_lst.append(move_id)
                
                picking_vals = {
                    'product_id': line.product.id,
                    'quantity': line.issued_quantity,
                    'location_id':stock_location,
                    'location_dest_id':move_id.location_dest_id.id,
                    'move_id': move_id.id,
                    'product_uom_id': line.uom.id,
                }

                move_line_id = self.env['stock.move.line'].create(picking_vals)
                move_line_list.append(move_line_id)
                move_id._action_done()

                # Update MO Component Line Qty
                if line.mo_line_id.move_line_ids:
                    line.mo_line_id.move_line_ids.unlink()
                    # line.mo_line_id.move_line_ids[0].quantity = line.issued_quantity
                    line.mo_line_id.product_uom_qty += line.issued_quantity
                    line.mo_line_id.quantity = line.mo_line_id.product_uom_qty
                else:
                    line.mo_line_id.quantity = line.issued_quantity

                virtual_pro_loc = self.env['stock.location'].search([('name', '=', 'Production'),('usage', '=', 'production'),('company_id', '=', self.company_id.id)])
                if not line.mo_line_id:
                    picking_vals = {
                        'product_id': line.product.id,
                        'product_uom': line.uom.id,
                        'product_uom_qty': line.issued_quantity,
                        'quantity': line.issued_quantity,
                        'date': datetime.now(),
                        'picking_type_id': self.manufacturing_order.picking_type_id.id,
                        'location_id': picking_type_id.default_location_dest_id.id,
                        'location_dest_id': virtual_pro_loc.id,
                        'name':self.manufacturing_order.name,
                        'reference':self.manufacturing_order.name,
                        'raw_material_production_id':self.manufacturing_order.id,
                        'company_id':self.company_id.id,
                    }
                    move_id = self.env['stock.move'].create(picking_vals)
                    move_id._action_confirm()

                # mv_id = self.manufacturing_order.move_raw_ids.filtered(lambda l: l.product_id.id == line.product.id and l.move_line_ids)
                # mv_id = self.manufacturing_order.move_raw_ids.filtered(lambda l: l.product_id.id == line.product.id)
                # mv_line_ids = mv_id.mapped('move_line_ids')
                # if self.direct_change == False:

                #     for mv_line in mv_line_ids:
                #         mv_line.quantity += line.issued_quantity
                #     if mv_id.move_line_ids:
                #         mv_id.product_uom_qty += line.issued_quantity

                #     if not mv_id.move_line_ids:
                #         picking_vals = {
                #             'company_id': self.company_id.id,
                #             'product_id': line.product.id,
                #             'quantity': line.issued_quantity,
                #             'location_id':mv_id.location_id.id,
                #             'location_dest_id':mv_id.location_dest_id.id,
                #             'move_id': mv_id.id,
                #         }
                #         move_line = self.env['stock.move.line'].create(picking_vals)
            
            self.write({
                    'state': 'done',
                    'issue_date': datetime.today(),
                    'processed_by': self.env.user.id
                })

        if self.state == 'awaiting_material_issue' and self.manufacturing_order.state not in ['progress', 'done', 'completed']:
            create_move_lst = []
            move_line_list = []

            picking_type_id = self.env['stock.picking.type'].search([('name','=','Material Requisition'),('company_id','=',self.company_id.id),])
            if not picking_type_id:
                raise UserError('Sorry, No Operation Type is defined for Material Requisition')
            # for line in self.material_requisition_line_ids.filtered(lambda l: l.issued_quantity > 0):
            for line in self.material_requisition_line_ids:
                # for lot in line.detailed_lines:
                location = False
                stock_location = self.manufacturing_order.warehouse_id.lot_stock_id.id
                # quant = self.env['stock.quant'].sudo().search([('location_id', '=', stock_location),('lot_id','=',lot.lot.id),('company_id','=',lot.company_id.id),('available_quantity','>',(lot.issued_quantity-1))])
                # quant = self.env['stock.quant'].sudo().search([('product_id', '=', line.product.id),('location_id', '=', stock_location),('available_quantity','>',(line.issued_quantity))])
                quant = self.env['stock.quant'].sudo().search([('product_id', '=', line.product.id),('location_id', '=', stock_location)])
                
                # if line.requested_quantity > line.issued_quantity:
                #     raise UserError(_("The issued quantity should be equal to the requested quantity. %s.", [line.product.display_name]))
                
                quantity = quant.quantity
                if line.product.uom_id.id != line.uom.id and quant:
                    quantity = quant.quantity * 1000
                if line.issued_quantity > quantity:
                    raise UserError(_("Selected product do not have sufficient quantity in stock to process %s.", [line.product.display_name]))
                # for rec in quant:
                #     if rec.quantity >= line.issued_quantity and (rec.reserved_quantity < line.issued_quantity or rec.reserved_quantity == 0):
                #         rec.write({'reserved_quantity' : line.issued_quantity + rec.reserved_quantity})
                #     if not rec:
                #         raise UserError(_("Selected lot do not have sufficient quantity in stock to process %s.", [line.product.display_name]))
                    
                picking_vals = {
                    'product_id': line.product.id,
                    'product_uom': line.uom.id,
                    'product_uom_qty': line.issued_quantity,
                    'location_id': picking_type_id.default_location_src_id.id,
                    'location_dest_id': picking_type_id.default_location_dest_id.id,
                    'name':self.name,
                    'reference':self.name,
                    'company_id':self.company_id.id,
                    'picked':True,
                }
                move_id = self.env['stock.move'].create(picking_vals)
                create_move_lst.append(move_id)

                # allowed_locations = self.get_locations(move_id.location_id.ids)
                # for lot in line.detailed_lines:
                #     stock_location = self.manufacturing_order.warehouse_id.lot_stock_id.id
                #     location = False
                #     # quant = self.env['stock.quant'].sudo().search([('location_id','in',allowed_locations),('product_id','=',lot.product.id),('lot_id','=',lot.lot.id),('company_id','=',lot.company_id.id),('available_quantity','>',(lot.issued_quantity-1))])
                #     quant = self.env['stock.quant'].sudo().search([('location_id','=', stock_location),('product_id','=',lot.product.id),('company_id','=',lot.company_id.id),('available_quantity','>',(lot.issued_quantity-1))])
                #     if quant:
                #         location = quant[0].location_id.id
                #     else:
                #         raise ValidationError('Selected '+ str(lot.lot.name)+' Lot has no stock.')
                #     if location not in allowed_locations:
                #         raise ValidationError('Selected '+ str(lot.lot.name)+' Lot has no stock.')      
                picking_vals = {
                    'product_id': line.product.id,
                    'quantity': line.issued_quantity,
                    'location_id':move_id.location_id.id,
                    'location_dest_id':move_id.location_dest_id.id,#move_id.location_dest_id.id
                    'move_id': move_id.id,
                    'product_uom_id': line.uom.id,
                }
                move_line_id = self.env['stock.move.line'].create(picking_vals)
                move_line_list.append(move_line_id)
                move_id._action_done()

                # Update MO Component Line Qty
                if line.mo_line_id.move_line_ids:
                    line.mo_line_id.move_line_ids.unlink()
                    # line.mo_line_id.move_line_ids[0].quantity = line.issued_quantity
                    line.mo_line_id.product_uom_qty = line.issued_quantity
                    line.mo_line_id.quantity = line.issued_quantity
                
                virtual_pro_loc = self.env['stock.location'].search([('name', '=', 'Production'),('usage', '=', 'production'),('company_id', '=', self.company_id.id)])
                if not line.mo_line_id:
                    picking_vals = {
                        'product_id': line.product.id,
                        'product_uom': line.uom.id,
                        'product_uom_qty': line.issued_quantity,
                        'quantity': line.issued_quantity,
                        'date': datetime.now(),
                        'picking_type_id': self.manufacturing_order.picking_type_id.id,
                        'location_id': picking_type_id.default_location_dest_id.id,
                        'location_dest_id': virtual_pro_loc.id,
                        'name':self.manufacturing_order.name,
                        'reference':self.manufacturing_order.name,
                        'raw_material_production_id':self.manufacturing_order.id,
                        'company_id':self.company_id.id,
                    }
                    move_id = self.env['stock.move'].create(picking_vals)
                    move_id._action_confirm()
                
            self._action_done()

    def _action_done(self):
        ########################################################
        # This will process Requisition and MO as per requirment
        ########################################################
        self.write({'state': 'done',
                    'issue_date': datetime.today(),
                    'processed_by': self.env.user.id
                })
        # picking_type_id = self.env['stock.picking.type'].search([('name','=','Material Requisition'),('company_id','=',self.company_id.id),('warehouse_id','=',self.manufacturing_order.warehouse_id.id)])
        picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.company_id.id),('name','=','Material Requisition')])
        
        # mo_move_line_ids = self.manufacturing_order.move_line_raw_ids.filtered(lambda l: l.actual_requsition_qty == 0).mapped('id')
        # mo_move_line_ids = self.env['stock.move.line'].browse(mo_move_line_ids)
        # for rec in mo_move_line_ids:
        #     self.env.cr.execute("""DELETE FROM stock_move_line where id in %s""",(tuple(rec.ids),))
        
        # mo_move_line_ids.sudo().unlink()
        pre_production_location_id = self.env['stock.location'].sudo().search([('name', '=', 'Pre-Production'),('usage', '=', 'internal'),('company_id', '=', self.company_id.id)]).id
        post_production_location_id = self.env['stock.location'].sudo().search([('name', '=', 'Post-Production'),('usage', '=', 'internal'),('company_id', '=', self.company_id.id)]).id #,('company_id', '=', self.company_id.id),
        
        self.manufacturing_order.sudo().move_raw_line_ids.write({
            'location_id': pre_production_location_id,
        })
        self.manufacturing_order.sudo().move_raw_ids.write({
            'location_id': pre_production_location_id,
        })
        self.manufacturing_order.sudo().write({
            'location_src_id': pre_production_location_id,
            # 'location_dest_id': post_production_location_id,
            'state': 'ready',
        })

        # self.manufacturing_order.move_finished_ids.sudo().write({
        #     'location_dest_id': post_production_location_id,
        # })
        # self.env.cr.execute("""UPDATE stock_move_line SET location_id = %s where id in %s""",(pre_production_location_id, tuple(self.manufacturing_order.move_line_raw_ids.ids),))
        # self.manufacturing_order.sudo().move_line_raw_ids.write({
        #     'location_id': pre_production_location_id.id
        # })

        # self.manufacturing_order.action_assign()
        
    def action_cancelled(self):
        # if self.state == 'done':
        for rec in self:
            if rec.state == 'done':
                raise ValidationError(_("Cancel allow only in Draft or Awaiting Material Issue stage. \n Please refresh it and check."))        
            if not rec.cancellation_reason:
                raise ValidationError(_("Please add cancellation reason"))
            rec.picking_ids.action_cancel()
            rec.write({
                'state': 'cancelled',
                'draft_process': False,
                })

    def action_draft(self):
        if self.state != 'awaiting_material_issue':
            raise ValidationError(_("Reset allow only in Awaiting Material Issue stage. \n Please refresh it and check."))
            
        self.write({
                'state': 'draft',
                'draft_process': False,
            })

    def unlink(self):
        for rec in self:
            if rec.state not in ['draft']:
                raise UserError(
                    'Sorry, Record delete only in draft state')
            if rec.picking_ids:
                rec.picking_ids.unlink()
        return super().unlink()

    def action_open_transfer(self):
        self.ensure_one()
        get_picking = len(self.picking_ids.ids) 
        if get_picking == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Transfers',
                'view_mode': 'form',
                'res_model': 'stock.picking',
                'res_id':self.picking_ids.ids[0],
                'context': {'create': False}
            }
        else:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Transfers',
                'view_mode': 'list,form',
                'res_model': 'stock.picking',
                'domain': [('id', 'in', self.picking_ids.ids)],
                'context': {'create': False}
            }

    def action_open_mo(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Manufacturing',
            'view_mode': 'form',
            'res_model': 'mrp.production',
            'res_id':self.manufacturing_order.id,
            'context': {'create': False}
        }

    def action_print_requisition_report(self):
        recordd_id = self.env['mreq.demand'].sudo().create({'mreq_ids':self.ids})
        return recordd_id.print_requisition_report()

class MaterialrequisitionLines(models.Model):
    _name = 'material.requisition.lines'
    _description = 'Material Requisition Lines'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin', 'utm.mixin']


    material_requisition_id = fields.Many2one('mrp.material.requisition', string='Material Requisition')
    product = fields.Many2one(
        comodel_name='product.product', string='Product',
        required=True)
    description = fields.Char(string='Description', related='product.name', readonly=True)
    uom = fields.Many2one(comodel_name='uom.uom', string='UoM', readonly=True)
    requested_quantity = fields.Float(string='Requested Qty', default=0.0, required=True, digits='Product Unit of Measure')
    available_quantity = fields.Float(string='Available Qty', related='product.qty_available', readonly=True, digits='Product Unit of Measure')
    issued_quantity = fields.Float(string='Issued Qty', compute='_get_line_data', compute_sudo=True, digits='Product Unit of Measure')
    remarks = fields.Html(string='Remarks')
    lots = fields.Many2many('stock.lot', string='Lots/Serials', compute='_get_line_data',check_company=True)
    detailed_lines = fields.One2many('material.requisition.detailed.lines', 'material_requisition_line_id', string='Detailed requisition Lines')
    terms_and_cond = fields.Text(string='Terms & Conditions')
    mo_line_id = fields.Many2one('stock.move',string='MO Line')
    company_id = fields.Many2one('res.company', related='material_requisition_id.company_id')
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('awaiting_material_issue', 'Awaiting Material Issue'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        string="Status", readonly=True, related="material_requisition_id.state")

     # -----------------------------
    # CREATE LOG TO CHATTER
    # -----------------------------
    def create(self, vals):
        rec = super().create(vals)

        if rec.material_requisition_id:
            rec.material_requisition_id.message_post(
                body="🆕 New Line Added",
                message_type="comment",
                subtype_xmlid="mail.mt_note",
                partner_ids=[]
            )

            rec.material_requisition_id.message_post(
                body=(
                    f"Product: {rec.product.display_name}\n"
                    f"Quantity: {rec.requested_quantity}"
                ),
                message_type="comment",
                subtype_xmlid="mail.mt_note"
            )

        return rec

    # -------------------------
    # WRITE LOG (CLEAN FORMAT)
    # -------------------------
    def write(self, vals):
        for rec in self:

            changes = []

            if 'product' in vals:
                new_product = self.env['product.product'].browse(vals['product'])
                changes.append(
                    f"Product: {rec.product.display_name} → {new_product.display_name}"
                )

            if 'requested_quantity' in vals:
                changes.append(
                    f"Quantity: {rec.requested_quantity} → {vals['requested_quantity']}"
                )

            if changes and rec.material_requisition_id:
                rec.material_requisition_id.message_post(
                    body="✏️ Line Updated\n" + "\n".join(changes),
                    message_type="comment",
                    subtype_xmlid="mail.mt_note"
                )

            res = super().write(vals)
            rec._onchange_detailed_lines_regrind_issued()
            return res

    @api.onchange('product')
    def _onchange_uom(self):
        self.uom = self.product.uom_id.id

    def action_product_forecast_report(self):
        self.ensure_one()
        action = self.product.action_product_forecast_report()
        action['context'] = {
            'active_id': self.product.id,
            'active_model': 'product.product',
            # 'move_to_match_ids': self.move_ids.filtered(lambda m: m.product == self.product).ids,
            # 'purchase_line_to_match_id': self.id,
        }
        warehouse = self.material_requisition_id.manufacturing_order.picking_type_id.warehouse_id
        if warehouse:
            action['context']['warehouse'] = warehouse.id
        return action

    @api.depends('detailed_lines.issued_quantity', 'detailed_lines.lot')
    def _get_line_data(self):
        for line in self:
            line.lots = [(6, 0, line.detailed_lines.mapped('lot.id'))]
            line.issued_quantity = sum(line.detailed_lines.mapped('issued_quantity'))

    def action_open_details(self):
        self.ensure_one()
        view = self.env.ref('aupl_manufacturing_flow.view_material_requisition_lines_form')
        return {
                'name': ('Detailed Line'),
                'type': 'ir.actions.act_window',
                'view_type': 'form',
                'view_mode': 'form',
                'res_model': 'material.requisition.lines',
                'views': [(view.id, 'form')],
                'view_id': view.id,
                'target': 'new',
                'res_id': self.id,
            }

    def action_show_details(self):
        self.ensure_one()
        view = self.env.ref('aupl_manufacturing_flow.view_material_indent_lines_form')
        return {
                'name': ('Detailed Line'),
                'type': 'ir.actions.act_window',
                'view_type': 'form',
                'view_mode': 'form',
                'res_model': self._name,
                'views': [(view.id, 'form')],
                'view_id': view.id,
                'target': 'new',
                'res_id': self.id,
            }
    def update_line_records(self):
        for line in self:
            line.lots = [(6, 0, line.detailed_lines.mapped('lot.id'))]
            issued_quantity_sum = sum(line.detailed_lines.mapped('issued_quantity'))
           # if issued_quantity_sum > line.requested_quantity:
           #    line.issued_quantity = 0
           #   raise UserError('Issued quantity can not be more than requested quantity')

    @api.onchange('requested_quantity')
    def calculate_lines(self):
        print("Pass")

class MaterialrequisitionLinesDetails(models.Model):
    _name = 'material.requisition.detailed.lines'
    _description = 'Material Requisition Detailed Lines'

    material_requisition_id = fields.Many2one('mrp.material.requisition', string='Material Requisition', related="material_requisition_line_id.material_requisition_id")
    material_requisition_line_id = fields.Many2one('material.requisition.lines', string='Material Requisition')
    product = fields.Many2one(related='material_requisition_line_id.product')
    lot = fields.Many2one('stock.lot', string='Lot/Serial', domain="[('product_id','=',product),('company_id','=',company_id)]")
    uom = fields.Many2one('uom.uom', string='UoM')
    requested_quantity = fields.Float(string='Requested Qty', default=1.0, required=True, digits='Product Unit of Measure')
    issued_quantity = fields.Float(string='Done Qty', default=1.0, required=True, digits='Product Unit of Measure')
    company_id = fields.Many2one('res.company',related="material_requisition_line_id.company_id")
    mo_detailed_line_id = fields.Many2one('stock.move.line',string='MO Line')
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('awaiting_material_issue', 'Awaiting Material Issue'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        string="Status", readonly=True,related='material_requisition_line_id.state')
    remarks = fields.Html(string='Remarks')

class MREQDemand(models.TransientModel):
    _name = "mreq.demand"

    mreq_ids = fields.Many2many('mrp.material.requisition', string="Requisition Order")
    report_attach = fields.Binary()
    report_name = fields.Char() 
   
    def print_requisition_report(self):
        report_name = "MAterial Request Report"
        style2 = xlwt.easyxf(
            "font: colour black, bold True, height 280;"
            "align: horiz center, vert center;"
            "pattern: pattern solid, fore_colour gray25;"
            "borders: left thin, right thin, top thin, bottom thin;"
        )
        style3 = xlwt.easyxf(
            "font: colour black, bold True, height 240;"
            "align: horiz center, vert center;"
            "pattern: pattern solid, fore_colour gray25;"
            "borders: left thin, right thin, top thin, bottom thin;"
        )
        # style3 = xlwt.easyxf("font: colour black, bold True, height 240; align: horiz right;")
        style4 = xlwt.easyxf(
            "font: colour black, height 200; align:horiz  center;"
            "borders: left thin, right thin, top thin, bottom thin;"
        )
        style7 = xlwt.easyxf(
            "font: colour black, height 200; align:horiz  right;"
            "borders: left thin, right thin, top thin, bottom thin;"
        )
        style8 = xlwt.easyxf(
            "font: colour black, height 200;" 
            "borders: left thin, right thin, top thin, bottom thin;"
        )
        style9 = xlwt.easyxf("align:vertical center; font: colour black, height 200;")
        style5 = xlwt.easyxf("font: colour black, bold True, height 250; align: horiz right;")
        style6 = xlwt.easyxf("font: colour black, height 250; align:horiz  right;")
        borders = xlwt.Borders()
        borders.left = 1
        borders.right = 1
        borders.top = 1
        borders.bottom = 1

        workbook = xlwt.Workbook(encoding="UTF-8")
        sheet = workbook.add_sheet('Material Requisition Report')
        sheet.write_merge(0, 0, 0, 3, 'Material Requisition Report', style2)
        sheet.write_merge(1, 1, 0, 0, 'Product', style3)
        sheet.write_merge(1, 1, 1, 1, 'Quantity', style3)
        sheet.write_merge(1, 1, 2, 2, 'UoM', style3)
        sheet.write_merge(1, 1, 3, 3, 'Demand(KG)', style3)

        line_ids = self.mreq_ids.move_ids
        product_ids = list(set(line_ids.mapped('product_id')))
        row_count = 2
        for product_id in product_ids:
            moves = line_ids.filtered(lambda l: l.product_id.id == product_id.id)
            quantity = sum(moves.mapped('product_uom_qty'))
            demand_in_kg = sum(moves.mapped('demand_in_kg'))
            sheet.write_merge(row_count, row_count, 0, 0, str(product_id.display_name), style8)
            sheet.write_merge(row_count, row_count, 1, 1, float(quantity), style7)
            sheet.write_merge(row_count, row_count, 2, 2, str(moves[0].product_uom.name), style4)
            sheet.write_merge(row_count, row_count, 3, 3, float(demand_in_kg), style7)
            row_count += 1
            
        sheet.row(0).height=350
        # sheet.row(1).height=400
        sheet.col(0).width=11000
        sheet.col(1).width=6000
        sheet.col(2).width=4000
        sheet.col(3).width=9000

        file_name = report_name + '.xlsx'
        workbook.save(file_name)

        file_open = open(file_name, "rb")
        data_read = file_open.read()
        encoded_data = base64.encodebytes(data_read)

        # import pandas as pd

        # encoded_data = pd.read_xml(encoded_data)
        # encoded_data = encoded_data.to_csv('out.csv', index=False)

        self.write({
            'report_attach': encoded_data,
            'report_name': file_name,
            })
        file_open.close()
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/?model=mreq.demand&id=%s&field=report_attach&filename_field=report_name&download=true' % self.id,
            'target': 'self',
        }
        # return {
        #     'name': ('Material Requisition Report'),
        #     'type': 'ir.actions.act_window',
        #     'res_model': 'mreq.demand',
        #     'res_id': self.id,
        #     'view_type': 'form',
        #     'view_mode': 'form',
        #     'context': self.env.context,
        #     'target': 'new',
        # }


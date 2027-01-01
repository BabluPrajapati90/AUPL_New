from odoo import models, fields, api, _
from datetime import datetime, date, timedelta
from odoo.exceptions import ValidationError, UserError
import math

class NoBoxes(models.Model):
    _name = 'no.boxes'

    release_line_id = fields.Many2one('mrp.release.production.line', string='Release Line Id')
    return_line_id = fields.Many2one('material.return.lines', string='Release Line Id')
    shift_id = fields.Many2one('delnex.shift', string='Shift')
    product_id = fields.Many2one('product.product', string='Product')
    move_id = fields.Many2one('stock.move', string='Move')
    move_line_id = fields.Many2one('stock.move.line', string='Move Line')
    fg_qty = fields.Float(string='FG Qty.')
    line_ids = fields.One2many('no.boxes.line', 'box_id', string='Box Lines')

    def action_save(self):
        pass
        # return {
        #         'type': 'ir.actions.act_window',
        #         'name': 'Boxes',
        #         'view_mode': 'form',
        #         'res_model': 'no.boxes',
        #         'res_id':self.id,
        #         'context': {'create': False},
        #         'target': 'new'
        #     }        

class NoBoxesLine(models.Model):
    _name = 'no.boxes.line'

    box_id = fields.Many2one('no.boxes', string='Box Id')
    release_line_id = fields.Many2one('mrp.release.production.line', string='Release Line Id', related='box_id.release_line_id', store=True)
    return_line_id = fields.Many2one('material.return.lines', string='Return Line Id', related='box_id.return_line_id', store=True)
    shift_id = fields.Many2one('delnex.shift', string='Shift', related='box_id.shift_id', store=True)
    product_id = fields.Many2one('product.product', string='Product', related='box_id.product_id', store=True)
    move_id = fields.Many2one('stock.move', string='Move', related='box_id.move_id', store=True)
    move_line_id = fields.Many2one('stock.move.line', string='Move Line', related='box_id.move_line_id', store=True)
    ml_move_id = fields.Many2one('stock.move', string='Move', related='move_line_id.move_id', store=True)
    
    qty_per_box = fields.Integer(string='Quantity Per Box')
    number_of_boxes = fields.Integer(string='Number of Boxes')
    qty = fields.Integer(string='Total Quantity', compute='_compute_no_of_boxes', store=True)

    @api.depends('qty_per_box', 'box_id', 'number_of_boxes')
    def _compute_no_of_boxes(self):
        for line in self:
            line.qty = line.number_of_boxes * line.qty_per_box
            # number_of_boxes = 0
            # if line.qty > 0 and line.qty_per_box > 0:
            #     # number_of_boxes = math.ceil(
            #     #     line.box_id.fg_qty / line.qty_per_box
            #     # )
            #     number_of_boxes = line.qty / line.qty_per_box
            # line.number_of_boxes = number_of_boxes

    def action_print_packaging_labels(self):
        if self.number_of_boxes != 0 and self.release_line_id:
            return self.env.ref('aupl_manufacturing_flow.action_print_packaging_labels_aupl_release_box')._get_action_dict()
        elif self.number_of_boxes != 0 and self.move_id:
            return self.env.ref('aupl_manufacturing_flow.action_print_mr_packaging_labels')._get_action_dict()
        elif self.number_of_boxes != 0 and self.move_line_id:
            return self.env.ref('aupl_manufacturing_flow.action_print_mr_line_packaging_labels')._get_action_dict()
        elif self.number_of_boxes != 0 and self.move_line_id:
            return self.env.ref('aupl_manufacturing_flow.action_print_mr_line_packaging_labels')._get_action_dict()
        elif self.number_of_boxes != 0 and self.return_line_id:
            return self.env.ref('aupl_manufacturing_flow.action_print_return_packaging_labels')._get_action_dict()
        elif self.number_of_boxes != 0 and self.shift_id:
            return self.env.ref('aupl_manufacturing_flow.action_print_packaging_labels_shift')._get_action_dict()
        else:
            raise ValidationError(_("Please enter number of boxes!"))

class QualityGradeMark(models.Model):
    _name = 'quality.grade.mark'

    release_line_id = fields.Many2one('mrp.release.production.line', string='Release Line Id')
    shift_id = fields.Many2one('delnex.shift', string='Shift')
    product_id = fields.Many2one('product.product', string='Product')
    fg_qty = fields.Float(string='Total FG Qty.')

    def action_save(self):
        pass   

class QualityGradeMarkLine(models.Model):
    _name = 'quality.grade.mark.line'

    # record_id = fields.Many2one('quality.grade.mark', string='Grade Id')
    grade_id = fields.Many2one('quality.grade', string='Name')
    release_line_id = fields.Many2one('mrp.release.production.line', string='Release Line Id', store=True)
    shift_id = fields.Many2one('delnex.shift', string='Shift', related="release_line_id.shift_id", store=True)
    move_id = fields.Many2one('stock.move', string='Move')
    invoice_id = fields.Many2one('account.move', string='Invoice')
    quantity = fields.Float(string='Quantity')

class MRPReleaseStock(models.Model):
    _name = 'mrp.release.production'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin', 'utm.mixin']
    _rec_name = 'name'
    _description = 'Production Release'
    _order = 'id desc'

    #=== FIELDS ===#
    name = fields.Char(string="Reference", required=True, index=True, readonly=True, tracking=3, copy=False, default='New')
    mo_id = fields.Many2one('mrp.production',string="Manufacturing Order")
    pending_release_qty = fields.Float(string='Pending Release Qty', digits='MRP Decimal', compute='_compute_pending_release', store=True)
    release_qty = fields.Float(string='Total Release Qty', digits='MRP Decimal', compute='_compute_total_release_qty', store=True)
    total_fg = fields.Float(string='Total FG Qty', digits='MRP Decimal', compute='_compute_total_release_qty', store=True)
    total_scrap = fields.Float(string='Total Scrap Qty', digits='MRP Decimal', compute='_compute_total_release_qty', store=True)
    line_ids = fields.One2many('mrp.release.production.line', 'record_id', string='Lines')
    state = fields.Selection([
                        ('draft', 'Draft'),
                        ('confirm', 'Confirm'),
                        ('delivered', 'Delivered'),
                        ('received', 'Received'),
                        ], string='Status', default='draft', copy=False, tracking=3, index=True)
    picking_ids = fields.Many2many('stock.picking', string='Transfers', copy=False)
    count_picking = fields.Integer(compute='_compute_picking', string='Transfer')
    checked_by_id = fields.Many2one('hr.employee', string="Checked By", tracking=3)
    approved_by_id = fields.Many2one('hr.employee', string="Approved By", tracking=3)
    released = fields.Boolean(string='Released', copy=False)
    move_byproduct_ids = fields.One2many('stock.move', 'release_id', string='By-Products')

    # Mo Fields
    date_finished = fields.Datetime(related='mo_id.date_finished', store=True)
    date_deadline = fields.Datetime(related='mo_id.date_deadline', store=True)
    warehouse_id = fields.Many2one('stock.warehouse', related='mo_id.warehouse_id', store=True)
    production_location_id = fields.Many2one('stock.location', related='mo_id.production_location_id', store=True)
    location_dest_id = fields.Many2one('stock.location', related='mo_id.location_dest_id', store=True)
    mo_chr_id = fields.Integer('mrp.production', related='mo_id.id', store=True)
    picking_type_id = fields.Many2one('stock.picking.type', related='mo_id.picking_type_id', store=True)
    company_id = fields.Many2one('res.company', related='mo_id.company_id', store=True)
    # date_finished = fields.Datetime(related='mo_id.date_finished', store=True)
    inprogress_dt = fields.Date(string='Inprogress Date', copy=False)
    service_color = fields.Many2one('color.color', related='mo_id.service_color', store=True)
    product_id = fields.Many2one('product.product', string='Product', related='mo_id.product_id', store=True)

    production_flor = fields.Selection([
                            ('IM', 'IM'),
                            ('OM', 'OM'),
                            ('UV-1', 'UV-1'),
                            ('UV-2', 'UV-2'),
                            ], string='Production Floor', related='mo_id.production_flor', store=True)

    draft_process = fields.Boolean(copy=False)
    delivered_process = fields.Boolean(copy=False)

    @api.depends('line_ids', 'line_ids.pending_released_qty')
    def _compute_pending_release(self):
        for line in self:
            line.pending_release_qty = sum(line.line_ids.mapped('pending_released_qty'))

    def _compute_picking(self):
        for rec in self:
            rec.count_picking = len(rec.picking_ids)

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

    # @api.model
    # def create(self, vals):
    #     if vals.get('name', 'New') == 'New':
    #        no = str(self.env['ir.sequence'].next_by_code('material.release'))
    #        vals['name'] = no
    #     return super().create(vals)

    def action_save(self):
        pass

    @api.depends('line_ids', 'line_ids.scrap_qty', 'line_ids.fg_qty')
    def _compute_total_release_qty(self):
        for line in self:
            line.release_qty = sum(line.line_ids.mapped('total_release'))
            line.total_fg = sum(line.line_ids.mapped('fg_qty'))
            line.total_scrap = sum(line.line_ids.mapped('scrap_qty'))

    def cron_notify_long_running_release(self):
        company_id = self.env.company
        limit_date = fields.Date.today() - timedelta(days=3)
        cmp_days = 3
        if company_id.delay_mail_sent_days > 0:
            cmp_days = company_id.delay_mail_sent_days
            limit_date = fields.Date.today() - timedelta(days=company_id.delay_mail_sent_days)

        mos = self.search([
            ('state', '=', 'delivered'),
            ('inprogress_dt', '<=', limit_date),
            ('inprogress_dt', '!=', False),
        ])

        if not mos:
            return

        group = self.env.ref(
            'aupl_manufacturing_flow.group_release_material_delay_notification',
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
        Following Release Orders are in <b>Delivered</b> state for more than <b>{cmp_days} Days</b>.
        </p>

        <table style="border-collapse: collapse; width: 100%; border: 1px solid #000;">
            <thead>
                <tr style="background-color:#D9EAD3; text-align: center;">
                    <th style="border:1px solid #000;padding:8px;">Release Number</th>
                    <th style="border:1px solid #000;padding:8px;">MO Number</th>
                    <th style="border:1px solid #000;padding:8px;">Product</th>
                    <th style="border:1px solid #000;padding:8px;">Delivery Date</th>
                    <th style="border:1px solid #000;padding:8px;">Days Pending</th>
                </tr>
            </thead>
            <tbody>
                {rows}
            </tbody>
        </table>

        <br/>

        <p>
        <b>Total Receiving Pending Release Orders:</b> {len(mos)}
        </p>

        <p>Thanks.</p>
        """

        self.env['mail.mail'].create({
            'subject': f'Receiving Pending Release Orders ({len(mos)})',
            'body_html': body,
            'email_to': ','.join(emails),
        }).send()

    def action_release(self):
        #####################################################
        # This will create Production Delivery Record
        #####################################################
        # pending_requisitions_ids = self.mo_id.material_requisition_ids.filtered(lambda l: l.state in ['awaiting_material_issue', 'draft'])
        # if self.pending_release_qty == self.release_qty and pending_requisitions_ids:
        #     raise UserError('Please close all requisitions before process this order.')
        if self.name == 'New':
           # no = str(self.env['ir.sequence'].next_by_code('material.release'))
           no = self.mo_id.picking_type_id.mr_relase_seq_id.next_by_id()
           self.name = no

        if self.release_qty == 0 and self.line_ids:
            raise ValidationError('Please enter release Quantity.')

        if self.pending_release_qty < self.release_qty:
            raise ValidationError('You are releasing more than the pending quantity.')

        
        # self.mo_id.create_production_delivery(is_partialy_delivery=True, demand_qty=self.mo_id.product_qty, qty_producing=self.release_qty)
        

        if (self.mo_id.custom_qty_released + self.release_qty) == self.mo_id.product_qty:
            print('\n\n====XXX===')
            # if self.mo_id.product_qty == self.pending_release_qty:
            #     self.mo_id.is_pd_complete = True
            # else:
            #     self.mo_id.is_release = False
            #     self.mo_id.is_pd_release_req = True

            # Last Commit Code
            # done_move_id = self.mo_id.move_finished_ids.filtered(lambda l: l.state in ['done'] and l.product_id.id == self.mo_id.product_id.id)
            # move_id = self.mo_id.move_finished_ids.filtered(lambda l: l.state not in ['done', 'cancel'] and l.product_id.id == self.mo_id.product_id.id)
            # self.mo_id.qty_producing = self.mo_id.product_qty
            # if done_move_id:
            #     move_id.product_uom_qty = self.release_qty
            #     move_id.quantity = self.release_qty
            #     move_id._action_done()
            return self.mo_id.button_mark_done()
        else:
            self.state = 'delivered'
            self.action_transfer_by_products_transfer_stock()
            if self.line_ids:
                self.mo_id.custom_qty_released += self.release_qty
                self.action_release_stock()
                self.action_transfer_stock()

        # self.action_transfer_stock()

    def action_release_stock(self):
        # --------------------------
        # This will post stock entry
        # --------------------------
        for production_delivery in self:
            # picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',production_delivery.mo_id.company_id.id),('name','=','Post-Production -> Stock'),('warehouse_id','=',production_delivery.mo_id.warehouse_id.id)])
            # default_location_src_id = self.env['stock.location'].search([('company_id','=',production_delivery.mo_id.company_id.id),('usage','=','production')])
            # location_dest_id = picking_type_id.default_location_src_id
            # if not picking_type_id:
            #     raise ValidationError("Operation type not found.\n" + 'Post-Production -> Stock')
            
            # If Delivery is Under Inprogress
            move_id = production_delivery.mo_id.move_finished_ids.filtered(lambda l: l.state not in ['done', 'cancel'] and l.product_id.id == production_delivery.mo_id.product_id.id)
            if not move_id:
                production_delivery.mo_id._create_update_move_finished()
            move_id = production_delivery.mo_id.move_finished_ids.filtered(lambda l: l.state not in ['done', 'cancel'] and l.product_id.id == production_delivery.mo_id.product_id.id)
            if move_id:
                move_id.picked = True
                if move_id.move_line_ids:
                    move_id.move_line_ids.write({
                        'lot_id': production_delivery.mo_id.lot_producing_id.id, 
                        'quantity': production_delivery.release_qty
                    })
                else:
                    move_line_id = self.env['stock.move.line'].sudo().create({
                        'company_id': production_delivery.mo_id.company_id.id,
                        'date': datetime.now(),
                        'picking_type_id': move_id.picking_type_id.id,
                        'location_id': move_id.location_id.id,
                        'location_dest_id': move_id.location_dest_id.id,
                        'product_id': move_id.product_id.id,
                        'quantity': production_delivery.release_qty,
                        'lot_id': production_delivery.mo_id.lot_producing_id.id,
                        'product_uom_id': move_id.product_uom.id,
                        # 'picking_id': picking_id.id,
                        'move_id': move_id.id,
                    })
                # move_id.quantity = production_delivery.release_qty
                # move_id.lot_ids = [(4, production_delivery.mo_id.lot_producing_id.id)]

                move_id._action_done()

                per_unit = 0
                mo_qty = production_delivery.mo_id.product_qty
                for line in production_delivery.mo_id.move_raw_ids:
                    per_qty = line.product_uom_qty / mo_qty
                    per_unit += per_qty * line.product_id.uom_id._compute_price(line.product_id.standard_price, line.product_uom)
                    # per_unit += per_qty * line.product_id.standard_price

                value = per_unit * production_delivery.release_qty

                if production_delivery.mo_id.product_id.standard_price == 0:
                    production_delivery.mo_id.product_id.standard_price = per_unit

                for layer in move_id.stock_valuation_layer_ids:
                    if not layer.account_move_id:
                        layer.write({
                            'unit_cost': per_unit,
                            'value': value,
                            'remaining_qty': production_delivery.release_qty,
                            'remaining_value': value,
                        })
                        layer._validate_accounting_entries()
                        layer._validate_analytic_accounting_entries()

                        valuation_ids = self.env['stock.valuation.layer'].search([('product_id', '=', production_delivery.mo_id.product_id.id)])
                        total_qty = sum(valuation_ids.mapped('quantity'))
                        total_value = sum(valuation_ids.mapped('value'))

                        production_delivery.mo_id.product_id.standard_price = per_unit

    # @api.constrains('state')
    # def _constraint_release_stock(self):
    #     for rec in self:
    #         if rec.state == 'delivered' and not rec.released:
    #             rec.released = True
    #             rec.action_transfer_stock()
    #         print('\n\n===State', rec.state)

    def action_transfer_stock(self, reject=False):
        if self.draft_process:
            raise ValidationError('Draft already processed. Please refresh the page. \n\n Validation: Connection lost. Please check your connection.')
        self.draft_process = True
        self.state = 'delivered'
        self.inprogress_dt = fields.Date.today()
        # recoverable_location = self.env['stock.location'].search([('company_id', '=', self.company_id.id),('name', '=', 'Recoverable Scrap'),('warehouse_id','=',self.mo_id.picking_type_id.warehouse_id.id)])
        # if not recoverable_location:
        #     raise UserError("'Recoverable Scrap' location not found.")
        # rejected_location = self.env['stock.location'].search([('company_id', '=', self.company_id.id),('name', '=', 'Rejected'),('warehouse_id','=',self.mo_id.picking_type_id.warehouse_id.id)])
        # if not rejected_location:
        #     raise UserError("'Rejected' location not found.")
        
        not_release_line = self.line_ids.filtered(lambda l:l.fg_qty > 0 or l.scrap_qty > 0)
        if not not_release_line:
            raise ValidationError('Please enter release Quantity.')

        picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.mo_id.company_id.id),('name','=','Production Material Transfer')])
        if not picking_type_id:
            raise UserError('Please create picking type for [Production Material Transfer].')
        location_id = self.mo_id.location_dest_id.id
        dest_loc_id = picking_type_id.default_location_src_id.id
        # if not reject:
        #     dest_loc_id = self.line_ids.fg_dest_location_id[0].id

        picking_id = self.env['stock.picking'].sudo().create({
            'picking_type_id': picking_type_id.id,
            'location_id': location_id,
            'location_dest_id': dest_loc_id,
            'move_type': 'direct',
            'user_id': self.env.uid,
            'company_id': self.mo_id.company_id.id,
            'origin': self.mo_id.name + ' Transfer',
        })
        # For Accepted Quantity
        # for line in self.line_ids.filtered(lambda l:l.fg_qty > 0):
        move_id = self.env['stock.move'].sudo().create({
            'name': self.mo_id.name + ' Transfer',
            'company_id': self.mo_id.company_id.id,
            'date': datetime.now(),
            'picking_type_id': picking_type_id.id,
            'location_id': location_id,
            'location_dest_id': dest_loc_id,
            'product_id': self.mo_id.product_id.id,
            'product_uom_qty': self.release_qty,
            # 'quantity': line.fg_qty,
            'product_uom': self.mo_id.product_uom_id.id,
            'picking_id': picking_id.id,
        })
        move_line_id = self.env['stock.move.line'].sudo().create({
            'company_id': self.mo_id.company_id.id,
            'date': datetime.now(),
            'picking_type_id': picking_type_id,
            'location_id': location_id,
            'location_dest_id': dest_loc_id,
            'product_id': self.mo_id.product_id.id,
            'quantity': self.release_qty,
            'lot_id': self.mo_id.lot_producing_id.id,
            'product_uom_id': self.mo_id.product_uom_id.id,
            'picking_id': picking_id.id,
            'move_id': move_id.id,
        })

        # # For Rejected Quantity
        # for line in self.line_ids.filtered(lambda l:l.scrap_qty > 0):
        #     move_id = self.env['stock.move'].sudo().create({
        #         'name': self.mo_id.name + ' Transfer',
        #         'company_id': self.mo_id.company_id.id,
        #         'date': datetime.now(),
        #         'picking_type_id': picking_type_id.id,
        #         'location_id': location_id,
        #         'location_dest_id': picking_type_id.default_location_dest_id.id,
        #         'product_id': line.product_id.id,
        #         'product_uom_qty': line.scrap_qty,
        #         # 'quantity': line.scrap_qty,
        #         'product_uom': self.mo_id.product_uom_id.id,
        #         'picking_id': picking_id.id,
        #     })
        #     move_line_id = self.env['stock.move.line'].sudo().create({
        #         'company_id': self.mo_id.company_id.id,
        #         'date': datetime.now(),
        #         'picking_type_id': picking_type_id,
        #         'location_id': location_id,
        #         'location_dest_id': picking_type_id.default_location_dest_id.id,
        #         'product_id': line.product_id.id,
        #         'quantity': line.scrap_qty,
        #         'lot_id': self.mo_id.lot_producing_id.id,
        #         'product_uom_id': self.mo_id.product_uom_id.id,
        #         'picking_id': picking_id.id,
        #         'move_id': move_id.id,
        #     })

        for line in self.line_ids:
            line.shift_id.rejection_qty += line.scrap_qty
            line.shift_id.good_production_qty += line.fg_qty
            line.shift_id.scrap_qty += line.not_recoverable_qty
            line.shift_id.total_released_qty += (line.fg_qty + line.scrap_qty + line.not_recoverable_qty)

        self.picking_ids = [(4, picking_id.id)]
        picking_id.action_confirm()
        picking_id.button_validate()

    def action_transfer_by_products_transfer_stock(self, reject=False):
        for rec in self:
            line_ids = self.move_byproduct_ids.filtered(lambda l: l.quantity > 0)
            zero_line_ids = self.move_byproduct_ids.filtered(lambda l: l.quantity == 0)
            if not line_ids:
                self.move_byproduct_ids.sudo().unlink()
                return
            if zero_line_ids:
                zero_line_ids.sudo().unlink()

            picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.mo_id.company_id.id),('name','=','Production Material Transfer')])
            # location_id = self.mo_id.location_dest_id.id
            location_id = self.env['stock.location'].search([('name', '=', 'Production'),('usage', '=', 'production'),('company_id', '=', self.mo_id.company_id.id)])
            dest_loc_id = picking_type_id.default_location_src_id.id
            picking_id = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type_id.id,
                'location_id': location_id,
                'location_dest_id': dest_loc_id,
                'move_type': 'direct',
                'user_id': self.env.uid,
                'company_id': self.mo_id.company_id.id,
                'origin': self.mo_id.name + ' Transfer By-Products',
            })
            for line in line_ids:
                line.picked = True
                line._action_done()
                move_id = self.env['stock.move'].sudo().create({
                    'name': self.mo_id.name + ' Transfer By-Products',
                    'company_id': self.mo_id.company_id.id,
                    'date': datetime.now(),
                    'picking_type_id': picking_type_id.id,
                    'location_id': location_id,
                    'location_dest_id': dest_loc_id,
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.quantity,
                    'product_uom': line.product_uom.id,
                    'picking_id': picking_id.id,
                })
                for mv_line in line.move_line_ids:
                    move_line_id = self.env['stock.move.line'].sudo().create({
                        'company_id': self.mo_id.company_id.id,
                        'date': datetime.now(),
                        'picking_type_id': picking_type_id,
                        'location_id': location_id,
                        'location_dest_id': dest_loc_id,
                        'product_id': line.product_id.id,
                        'quantity': mv_line.quantity,
                        'lot_id': mv_line.lot_id.id,
                        'product_uom_id': mv_line.product_uom_id.id,
                        'picking_id': picking_id.id,
                        'move_id': move_id.id,
                    })
                self.picking_ids = [(4, picking_id.id)]
                picking_id.action_confirm()
                picking_id.button_validate()
        
    def unlink(self):
        for rec in self:
            if rec.state not in ['draft']:
                raise UserError(
                    'Sorry, Record delete only in draft state')
        return super().unlink()

    @api.model
    def create(self, vals):
        res = super().create(vals)
        by_product_lines = res.mo_id.move_byproduct_ids.filtered(lambda l: not l.release_id)
        for line in by_product_lines:
            vals = {
                'date' : res.date_finished,
                'date_deadline' : res.date_deadline,
                'warehouse_id' : res.warehouse_id.id,
                'location_id' : res.production_location_id.id,
                'location_dest_id' : res.location_dest_id.id,
                'production_id' : res.mo_id.id,
                'picking_type_id' : res.picking_type_id.id,
                'company_id' : res.company_id.id,
                'product_id' : line.product_id.id,
                'release_id' : res.id,
                # 'date_finished' : res.date_finished,
            }
            self.env['stock.move'].sudo().create(vals)
        res._notify_new_release_in_discuss()
        return res

    def _notify_new_release_in_discuss(self):
        # Tell the "New Production Release Notification" group about the release
        group = self.env.ref(
            'aupl_manufacturing_flow.group_new_production_release_notification',
            raise_if_not_found=False
        )
        if not group:
            return

        for rec in self.sudo():
            # The release number is only assigned on Confirm
            link = rec._get_html_link(title=_('Open Release') if rec.name == 'New' else rec.name)
            group._send_discuss_message(_('New Production Release'), link, [
                (_('Manufacturing Order'), rec.mo_id.name),
                (_('Product'), rec.mo_id.product_id.display_name),
                (_('Batch No'), rec.mo_id.lot_producing_id.name),
                (_('Created By'), rec.create_uid.name),
            ], rec.company_id)

class MRPReleaseStockLine(models.Model):
    _name = 'mrp.release.production.line'

    record_id = fields.Many2one('mrp.release.production', string='Record')
    mrp_id = fields.Many2one('mrp.production', string='Production')
    shift_id = fields.Many2one('delnex.shift', string='Shift')
    product_id = fields.Many2one('product.product', string='Product')
    fg_dest_location_id = fields.Many2one('stock.location', string='FG Destination Location', domain="[('usage', '=', 'internal')]")
    total_shift_qty = fields.Float(string='Total Shift Qty.', digits='MRP Decimal')
    already_released_qty = fields.Float(string='Already Released Qty.', digits='MRP Decimal')
    pending_released_qty = fields.Float(string='Pending For Releasing', compute='_compute_pending', store=True, digits='MRP Decimal')
    pending_fg_qty = fields.Float(string='Pending FG Qty.', digits='MRP Decimal')
    pending_scrap_qty = fields.Float(string='Pending Rej Qty.', digits='MRP Decimal')
    
    fg_qty = fields.Float(string='FG Qty.', digits='MRP Decimal', compute='_compute_fg_quantity', store=True)
    scrap_qty = fields.Float(string='Rej Qty.', digits='MRP Decimal')
    not_recoverable_qty = fields.Float(string='Scrap Qty.', digits='MRP Decimal')
    total_release = fields.Float(string='Total Qty.', compute='_compute_totals', store=True, digits='MRP Decimal')
    
    rev_scrap_qty = fields.Float(string='Rec. Rej Qty.', digits='MRP Decimal')
    rev_not_recoverable_qty = fields.Float(string='Rec. Scrap Qty.', digits='MRP Decimal')
    rev_fg_qty = fields.Float(string='Rec. FG Qty.', digits='MRP Decimal')
    tota_rev_qty_diff = fields.Float(string='Rec. Qty. Diff.', digits='MRP Decimal', compute='_compute_totals', store=True)
    rec_total_release = fields.Float(string='Rec. Total Qty.', compute='_compute_totals', store=True, digits='MRP Decimal')
    
    receive = fields.Boolean(string='Received', copy=False)
    received_by = fields.Many2one('res.users', string='Received By')
    received_dt = fields.Datetime(string='Received Dt')
    qty_per_box = fields.Integer(string='Quantity Per Box')
    number_of_boxes = fields.Integer(string='Number of Boxes', compute='_compute_no_of_boxes', store=True)
    status = fields.Selection([
                            ("Accepted", "Accepted"), 
                            ("Rejected", "Rejected"), 
                            ("Under Hold", "Under Hold")], string="Status")
    box_ids = fields.One2many('no.boxes', 'release_line_id', string='Boxes')
    grade_line_ids = fields.One2many('quality.grade.mark.line', 'release_line_id', string='Lines')
    pr_state = fields.Selection([
                        ('draft', 'Draft'),
                        ('confirm', 'Confirm'),
                        ('delivered', 'Delivered'),
                        ('received', 'Received'),
                        ], string='Status', related="record_id.state", store=True)
    delivered_process = fields.Boolean(copy=False)

    def unlink(self):
        # Validate all records before deletion
        for rec in self:
            if rec.pr_state != 'draft' and rec.total_release != 0:
                raise UserError(
                    'Sorry, Record delete only in draft state'
                )

        # Collect parent records and remaining lines
        parent_remaining_lines = []

        for parent in self.mapped('record_id'):
            remaining_lines = parent.line_ids - self
            parent_remaining_lines.append((parent, remaining_lines))

        # Delete all selected records together
        res = super().unlink()

        # Check both One2many fields
        for parent, remaining_lines in parent_remaining_lines:
            lines_received = all(remaining_lines.mapped('receive'))

            byproducts_received = all(
                parent.move_byproduct_ids.filtered(lambda l: l.quantity != 0).mapped('receive')
            )
            if lines_received and byproducts_received and parent.state != 'draft':
                parent.state = 'received'

        return res

    # def unlink(self):
    #     for rec in self:
    #         if rec.pr_state not in ['draft'] and rec.total_release != 0:
    #             raise UserError(
    #                 'Sorry, Record delete only in draft state')
    #         lines = rec.record_id.line_ids.filtered(lambda l: l.id != rec.id)
    #         received_lines = lines.filtered(lambda l: l.receive)
    #         if len(lines) == len(received_lines):
    #             rec.record_id.state = 'received'
    #         res = super().unlink()
    #         return res

    @api.depends('grade_line_ids', 'grade_line_ids.quantity')
    def _compute_fg_quantity(self):
        for line in self:
            fg_qty = 0
            if line.grade_line_ids:
                fg_qty = sum(line.grade_line_ids.mapped('quantity'))
            if fg_qty > line.pending_fg_qty:
                raise UserError('You are entering excess FG quantity.')
            line.fg_qty = fg_qty

    def action_save(self):
        pass   

    def action_show_grade_detail(self):
        # view = self.env.ref('aupl_manufacturing_flow.view_quality_grade_mark')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Grade',
            'view_mode': 'form',
            'res_model': 'mrp.release.production.line',
            'res_id':self.id,
            # 'view_mode': 'form',
            # 'views': [(view.id, 'form')],
            'context': {'create': False},
            'target': 'new'
        }

    def action_show_boxes_detail(self):
        self.ensure_one()
        box_id = self.box_ids
        vals = {
                    'release_line_id': self.id,
                    'product_id': self.product_id.id,
                    'fg_qty': self.fg_qty,
                }
        if not box_id:
            box_id = self.env['no.boxes'].create(vals)
            line_vals = self.env['no.boxes.line'].create({
                'product_id' : self.product_id.id,
                'box_id' : box_id.id,
                'qty' : self.fg_qty,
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

    @api.depends('qty_per_box', 'rec_total_release', 'rev_fg_qty', 'fg_qty')
    def _compute_no_of_boxes(self):
        for line in self:
            number_of_boxes = 0
            # if line.rec_total_release > 0 and line.qty_per_box > 0:
            # if line.rev_fg_qty > 0 and line.qty_per_box > 0:
            if line.fg_qty > 0 and line.qty_per_box > 0:
                # number_of_boxes = math.ceil(
                #     line.rev_fg_qty / line.qty_per_box
                # )
                number_of_boxes = math.ceil(
                    line.fg_qty / line.qty_per_box
                )
            line.number_of_boxes = number_of_boxes

    def action_print_packaging_labels(self):
        if self.number_of_boxes != 0:
            return self.env.ref('aupl_manufacturing_flow.action_print_packaging_labels_aupl_apg_req')._get_action_dict()
        else:
            raise ValidationError(_("Please enter number of boxes!"))

    @api.depends('scrap_qty','fg_qty', 'rev_scrap_qty', 'rev_fg_qty', 'not_recoverable_qty', 'rev_not_recoverable_qty')
    def _compute_totals(self):
        for line in self:
            if (line.scrap_qty + line.fg_qty + line.not_recoverable_qty) > line.pending_released_qty:
                raise ValidationError('Excess quantity release not allowed.')
            line.total_release = line.scrap_qty + line.fg_qty + line.not_recoverable_qty
            
            if (line.rev_scrap_qty + line.rev_fg_qty + line.rev_not_recoverable_qty) > line.total_release:
                raise ValidationError('Excess quantity received not allowed.')
            line.tota_rev_qty_diff = line.total_release - (line.rev_scrap_qty + line.rev_fg_qty + line.rev_not_recoverable_qty)
            line.rec_total_release = line.rev_scrap_qty + line.rev_fg_qty + line.rev_not_recoverable_qty

    @api.depends('total_shift_qty','already_released_qty')
    def _compute_pending(self):
        for line in self:
            line.pending_released_qty = line.total_shift_qty - line.already_released_qty

    def action_transfer_stock(self, reject=False):
        if self.delivered_process:
            raise ValidationError('Delivery already processed. Please refresh the page. \n\n Validation: Connection lost. Please check your connection.')
        self.delivered_process = True
        if self.rev_scrap_qty == 0 and self.rev_fg_qty == 0  and self.rev_not_recoverable_qty == 0:
            raise UserError('Please enter FG Received/Scrap qty.')
        self.received_by = self.env.uid
        self.received_dt = fields.Datetime.now()
        self.receive = True

        move_byproduct_ids = self.record_id.move_byproduct_ids.filtered(lambda l: l.quantity != 0)
        rec_move_byproduct_ids = move_byproduct_ids.mapped('receive')

        lines = self.record_id.line_ids
        received_lines = lines.filtered(lambda l: l.receive)
        if len(lines) == len(received_lines) and len(move_byproduct_ids) == len(rec_move_byproduct_ids):
            self.record_id.state = 'received'

        if self.total_release > 0:
            picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.mrp_id.company_id.id),('name','=','Production Material Transfer')])
            if not picking_type_id:
                raise UserError('Please create picking type for [Production Material Transfer].')
            location_id = picking_type_id.default_location_src_id.id
            dest_loc_id = picking_type_id.default_location_dest_id.id
            if not reject:
                dest_loc_id = self.fg_dest_location_id.id

            picking_id = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type_id.id,
                'location_id': location_id,
                'location_dest_id': dest_loc_id,
                'move_type': 'direct',
                'user_id': self.env.uid,
                'company_id': self.mrp_id.company_id.id,
                'origin': self.mrp_id.name + ' Transfer',
            })
            # For Accepted Quantity
            if self.rev_fg_qty > 0:
                move_id = self.env['stock.move'].sudo().create({
                    'name': self.mrp_id.name + ' Transfer',
                    'company_id': self.mrp_id.company_id.id,
                    'date': datetime.now(),
                    'picking_type_id': picking_type_id.id,
                    'location_id': location_id,
                    'location_dest_id': self.fg_dest_location_id.id,
                    'product_id': self.product_id.id,
                    'product_uom_qty': self.rev_fg_qty,
                    'product_uom': self.mrp_id.product_uom_id.id,
                    'picking_id': picking_id.id,
                })
                move_line_id = self.env['stock.move.line'].sudo().create({
                    'company_id': self.mrp_id.company_id.id,
                    'date': datetime.now(),
                    'picking_type_id': picking_type_id,
                    'location_id': location_id,
                    'location_dest_id': self.fg_dest_location_id.id,
                    'product_id': self.product_id.id,
                    'quantity': self.rev_fg_qty,
                    'lot_id': self.mrp_id.lot_producing_id.id,
                    'product_uom_id': self.mrp_id.product_uom_id.id,
                    'picking_id': picking_id.id,
                    'move_id': move_id.id,
                })

            # For Rejected Quantity
            if self.rev_scrap_qty > 0:
                location_dest_id = picking_type_id.default_location_dest_id.id
                if self.mrp_id.sale_order_job_type != 'job_work':
                    pd_flor = self.mrp_id.production_flor
                    if pd_flor == 'IM':
                        # location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mrp_id.company_id.id),('name', '=', 'IM-PD Floor')]).id
                        location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mrp_id.company_id.id),('name', '=', 'IM Floor Rejection')]).id
                        if not location_dest_id:
                            raise UserError('[IM Floor Rejection] location not found.')
                    elif pd_flor == 'OM':
                        # location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mrp_id.company_id.id),('name', '=', 'OM-PD Floor')]).id
                        location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mrp_id.company_id.id),('name', '=', 'OM Floor Rejection')]).id
                        if not location_dest_id:
                            raise UserError('[OM Floor Rejection] location not found.')
                    elif pd_flor == 'UV-1':
                        # location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mrp_id.company_id.id),('name', '=', 'UV-1-PD Floor')]).id
                        location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mrp_id.company_id.id),('name', '=', 'UV-1 Floor Rejection')]).id
                        if not location_dest_id:
                            raise UserError('[UV-1 Floor Rejection] location not found.')
                    elif pd_flor == 'UV-2':
                        # location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mrp_id.company_id.id),('name', '=', 'UV-2-PD Floor')]).id
                        location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mrp_id.company_id.id),('name', '=', 'UV-2 Floor Rejection')]).id
                        if not location_dest_id:
                            raise UserError('[UV-2 Floor Rejection] location not found.')
                    else:
                        location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mrp_id.company_id.id),('name', '=', 'PD Floor')]).id
                        if not location_dest_id:
                            raise UserError('[PD Floor] location not found.')
                
                move_id = self.env['stock.move'].sudo().create({
                    'name': self.mrp_id.name + ' Transfer',
                    'company_id': self.mrp_id.company_id.id,
                    'date': datetime.now(),
                    'picking_type_id': picking_type_id.id,
                    'location_id': location_id,
                    'location_dest_id': location_dest_id,
                    'product_id': self.product_id.id,
                    'product_uom_qty': self.rev_scrap_qty,
                    'product_uom': self.mrp_id.product_uom_id.id,
                    'picking_id': picking_id.id,
                })
                move_line_id = self.env['stock.move.line'].sudo().create({
                    'company_id': self.mrp_id.company_id.id,
                    'date': datetime.now(),
                    'picking_type_id': picking_type_id,
                    'location_id': location_id,
                    'location_dest_id': location_dest_id,
                    'product_id': self.product_id.id,
                    'quantity': self.rev_scrap_qty,
                    'lot_id': self.mrp_id.lot_producing_id.id,
                    'product_uom_id': self.mrp_id.product_uom_id.id,
                    'picking_id': picking_id.id,
                    'move_id': move_id.id,
                })

            # For Scrap Quantity
            if self.rev_not_recoverable_qty > 0:
                location_dest_id = self.env['stock.location'].search([('company_id', '=', self.mrp_id.company_id.id),('name', '=', 'Scrap')]).id
                if not location_dest_id:
                    raise UserError('[Scrap] location not found.')
                move_id = self.env['stock.move'].sudo().create({
                    'name': self.mrp_id.name + ' Transfer',
                    'company_id': self.mrp_id.company_id.id,
                    'date': datetime.now(),
                    'picking_type_id': picking_type_id.id,
                    'location_id': location_id,
                    'location_dest_id': location_dest_id,
                    'product_id': self.product_id.id,
                    'product_uom_qty': self.rev_not_recoverable_qty,
                    'product_uom': self.mrp_id.product_uom_id.id,
                    'picking_id': picking_id.id,
                })
                move_line_id = self.env['stock.move.line'].sudo().create({
                    'company_id': self.mrp_id.company_id.id,
                    'date': datetime.now(),
                    'picking_type_id': picking_type_id,
                    'location_id': location_id,
                    'location_dest_id': location_dest_id,
                    'product_id': self.product_id.id,
                    'quantity': self.rev_not_recoverable_qty,
                    'lot_id': self.mrp_id.lot_producing_id.id,
                    'product_uom_id': self.mrp_id.product_uom_id.id,
                    'picking_id': picking_id.id,
                    'move_id': move_id.id,
                })

            # For Diff Quantity
            if self.tota_rev_qty_diff > 0:
                move_id = self.env['stock.move'].sudo().create({
                    'name': self.mrp_id.name + ' Transfer',
                    'company_id': self.mrp_id.company_id.id,
                    'date': datetime.now(),
                    'picking_type_id': picking_type_id.id,
                    'location_id': location_id,
                    'location_dest_id': picking_type_id.receive_stock_diff_loc_id.id,
                    'product_id': self.product_id.id,
                    'product_uom_qty': self.tota_rev_qty_diff,
                    'product_uom': self.mrp_id.product_uom_id.id,
                    'picking_id': picking_id.id,
                })
                move_line_id = self.env['stock.move.line'].sudo().create({
                    'company_id': self.mrp_id.company_id.id,
                    'date': datetime.now(),
                    'picking_type_id': picking_type_id,
                    'location_id': location_id,
                    'location_dest_id': picking_type_id.receive_stock_diff_loc_id.id,
                    'product_id': self.product_id.id,
                    'quantity': self.tota_rev_qty_diff,
                    'lot_id': self.mrp_id.lot_producing_id.id,
                    'product_uom_id': self.mrp_id.product_uom_id.id,
                    'picking_id': picking_id.id,
                    'move_id': move_id.id,
                })

            # for line in self.line_ids:
            #     line.shift_id.rejection_qty += line.scrap_qty
            #     line.shift_id.good_production_qty += line.fg_qty
            #     line.shift_id.total_released_qty += (line.fg_qty + line.scrap_qty)
            
            self.record_id.picking_ids = [(4, picking_id.id)]
            picking_id.action_confirm()
            picking_id.button_validate()

from odoo import models, fields, api, _, Command
from odoo.exceptions import ValidationError, UserError
from datetime import datetime, date, timedelta
from odoo.tools import float_is_zero, float_compare, float_round, format_date, groupby

class MrpWorkcenterProductivity(models.Model):
    _inherit = "mrp.workcenter.productivity"

    mrp_id = fields.Many2one(related="workorder_id.production_id")
    shift_id = fields.Many2one('delnex.shift', string='Shift', domain="[('production_id', '=', mrp_id)]")

    # @api.onchange('duration', 'date_start')
    # def _onchange_set_end_date(self):
    #     if self.duration and self.date_start:
    #         self.date_end = self.date_start + timedelta(hours=self.duration)

    # @api.depends('date_end', 'date_start')
    def _compute_duration(self):
        pass
    #     for blocktime in self:
    #         if blocktime.date_start and blocktime.date_end:
    #             blocktime.duration = blocktime.loss_id._convert_to_duration(blocktime.date_start.replace(microsecond=0), blocktime.date_end.replace(microsecond=0), blocktime.workcenter_id)
    #         else:
    #             blocktime.duration = 0.0

    @api.onchange('duration', 'date_start')
    def _duration_changed(self):
        self.date_end = self.date_start + timedelta(minutes=self.duration)
        self._loss_type_change()

    # @api.onchange('date_start')
    def _date_start_changed(self):
        pass
        # if not self.date_start:
        #     return
        # self.date_end = self.date_start + timedelta(minutes=self.duration)
        # self._loss_type_change()

    # @api.onchange('date_end')
    def _date_end_changed(self):
        pass
        # if not self.date_end:
        #     return
        # self.date_start = self.date_end - timedelta(minutes=self.duration)
        # self._loss_type_change()

class ConsumeComponents(models.Model):
    _name = 'shift.component.consume'
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin', 'utm.mixin']
    
    shift_id = fields.Many2one('delnex.shift', string='Shift Id')
    production_id = fields.Many2one('mrp.production', string='MO Number')
    lot_id = fields.Many2one('stock.lot', string='Lot Number')
    move_id = fields.Many2one('stock.move', string='MO Line')
    product_id = fields.Many2one('product.product', string='Product')
    bom_consume_qty = fields.Float(string='BOM Consume Qty', digits='Product Unit of Measure')
    consume_qty = fields.Float(string='Consume Qty', digits='Product Unit of Measure', tracking=3)
    uom_id = fields.Many2one('uom.uom', string='UoM')
    cost = fields.Float(string='Total Cost', digits='Product Unit of Measure', tracking=3)

class ShiftByProduct(models.Model):
    _name = 'shift.by.product'
    
    shift_id = fields.Many2one('delnex.shift', string='Shift Id')
    production_id = fields.Many2one('mrp.production', string='MO Number')
    product_id = fields.Many2one('product.product', string='Product')
    quantity = fields.Float(string='Quantity', digits='Product Unit of Measure', tracking=3)
    uom_id = fields.Many2one('uom.uom', string='UoM')

class MrProduct(models.TransientModel):
    _name = 'mr.req'
    
    production_id = fields.Many2one('mrp.production', string='MO Number')
    line_ids = fields.One2many('mr.req.product', 'record_id', string='Lines')

class MrProduct(models.TransientModel):
    _name = 'mr.req.product'
    
    record_id = fields.Many2one('mr.req', string='Record')
    production_id = fields.Many2one('mrp.production', string='MO Number')
    product_id = fields.Many2one('product.product', string='Product')
    rfq_quantity = fields.Float(string='RFQ Qty.', digits='Product Unit of Measure')
    po_quantity = fields.Float(string='Under PO Qty.', digits='Product Unit of Measure')
    required_qty = fields.Float(string='Req. Qty.', digits='Product Unit of Measure')
    current_mo_short_qty = fields.Float(string='Short Qty.', digits='Product Unit of Measure')
    total_mo_short_qty = fields.Float(string='Short/Order Qty.', digits='Product Unit of Measure')
    uom_id = fields.Many2one('uom.uom', string='UoM')
    rfq_created = fields.Boolean()
    rfq_id = fields.Many2one('purchase.order', string='RFQ Order')

    def create_rfq(self):
        partner_id = self.env['purchase.order.line'].search([('product_id', '=', self.product_id.id)], order='id desc', limit=1)
        if not partner_id:
            if self.product_id.seller_ids:
                partner_id = self.product_id.seller_ids[0].partner_id
        rfq_lines = self.env['purchase.order.line'].search([('product_id', '=', self.product_id.id),('state', 'not in', ['purchase', 'done', 'cancel'])])
        if rfq_lines:
            rfq_lines.product_qty += self.total_mo_short_qty
            self.rfq_id = rfq_lines.order_id.id
        else:
            rfq = self.env['purchase.order'].create({
                    'partner_id': partner_id.id,
                    'date_order': fields.Datetime.now(),
                    'order_line': [
                        (0, 0, {
                            'product_id': self.product_id.id,
                            'name': self.product_id.display_name,
                            'product_qty': self.total_mo_short_qty,
                            'product_uom': self.uom_id.id,
                            # 'price_unit': product.standard_price,
                            'date_planned': fields.Datetime.now(),
                        }),
                    ],
                })
            self.rfq_id = rfq.id
        self.rfq_created = True

        if not self.record_id.line_ids.filtered(lambda l: not l.rfq_created):
            pass
        else:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Shortage',
                'view_mode': 'form',
                'res_model': 'mr.req',
                'res_id': self.record_id.id,
                'target': 'new',
                'views': [
                    (self.env.ref(
                        'aupl_manufacturing_flow.view_shortage_product'
                    ).id, 'form')
                ],
                'context': {'create': False}
            }

class DelnexShift(models.Model):
    _inherit = "delnex.shift"

    production_id = fields.Many2one('mrp.production', string='Manufacturing Order')
    department_id = fields.Many2one('hr.department', string='Work Center')
    name = fields.Char(string='Reference No.', compute='_compute_reference_number', store=True)
    workorder_time_ids = fields.One2many('mrp.workcenter.productivity', 'shift_id', string='Workorder Time Records')
    component_consume_ids = fields.One2many('shift.component.consume', 'shift_id', string='Component Consume Records')
    by_product_ids = fields.One2many('shift.by.product', 'shift_id', string='By-Products')

    # MRP Transfer Fields
    supervisor_id = fields.Many2one('hr.employee',string="Supervisor 1")
    supervisor2_id = fields.Many2one('hr.employee',string="Supervisor 2")
    shift_id = fields.Many2one('shift.shift', string='Shift')
    sale_order_job_type = fields.Selection([
                        ('job_work', 'Job Work'), 
                        ('self_prod', 'Self Production'), 
                        ('mould_mf', 'Mould Manufacturing')
                        ], string="SO Job Type" ,store=True, related="production_id.sale_order_job_type")
    workcenter_id = fields.Many2one('mrp.workcenter', string='Workcenter')

    # Lot Fields
    equipment_id = fields.Many2one('mrp.workcenter', string='Machine')
    shift_hours = fields.Float(string="Shift Hours", help="in Hours", default=12.0)
    shift_type = fields.Selection([('day', 'Day'), ('night', 'Night')], 'Shift Type', tracking=True)
    power_consumption = fields.Float('Power Consumption', help="in Units", digits=(16, 2),tracking=True)
    diesel_consumption = fields.Float('Diesel Consumption', help="in Liter", digits=(16, 2), tracking=True)
    produced_per_lot = fields.Float('Produced Per Lot', digits=(16, 2))
    casual_labour = fields.Integer('Casual Labour Count')
    sale_order_id = fields.Many2one('sale.order', string='Sale Order', store=True)
    customer_id = fields.Many2one('res.partner', string='Customer')

    company_currency_id = fields.Many2one(
        string='Company Currency',
        related='company_id.currency_id', readonly=True,
    )

    operator_ids = fields.Many2many('hr.employee', 
        'stock_sh_lot_operator_rel', 
        'lot_sh_id', 'employee_id', 
        string="Operators", tracking=True)

    quality_checker_ids = fields.Many2many(
        'hr.employee',
        'stock_sh_lot_quality_checker_rel',
        'lot_sh_id',
        'employee_id',
        string="Quality Checkers",
        tracking=True
    )

    supervisor_ids = fields.Many2many(
        'hr.employee',
        'stock_sh_lot_supervisor_rel',
        'lot_sh_id',
        'employee_id',
        string="Supervisors",
        tracking=True
    )

    efficiency = fields.Float('Efficiency %',related='production_id.efficiency',depends=['production_id.efficiency'], store=True)
    quality_rate = fields.Float('Quality Rate %', related='production_id.quality_rate',depends=['production_id.quality_rate'], store=True)
    rejected_qty_rate = fields.Float(string="Rejection Rate", related="production_id.rejected_qty_rate", depends=['production_id.rejected_qty_rate'], store=True)
    utilization_index = fields.Float('Utilization Index %', related='production_id.utilization_index',depends=['production_id.utilization_index'], store=True)
    oee_rate = fields.Float(string="OEE %", related='production_id.oee_rate', store=True,depends=['production_id.oee_rate'],
                            help="Efficiency X Utilization X Quality Rate / 1000000 X 100")

    box_ids = fields.One2many('no.boxes', 'shift_id', string='Boxes')
    grade_line_ids = fields.One2many('quality.grade.mark.line', 'shift_id', string='Lines')
    
    # ok_produced_qty = fields.Integer(string="OK Produced Qty", related='production_id.ok_produced_fg',depends=['production_id.ok_produced_fg'], store=1)
    # power_consumption_amount = fields.Monetary('Power Con. Amount', compute='_compute_power_consumption', currency_field='company_currency_id',store=True)
    # rejected_qty = fields.Integer(string="Rejected Quantity", related="production_id.total_fg_scrap")
    # total_mo_qty = fields.Float(string="Total Produced Quantity", related="production_id.qty_producing", depends=['production_id.qty_producing'])
    # aupl_product_type = fields.Selection(related="product_id.aupl_product_type")
    # diesel_consumption_amount = fields.Monetary('Diesel Con. Amount', compute='_compute_diesel_consumption',
    #                                            currency_field='company_currency_id', store=True)
    # total_produced_lots = fields.Integer('Total Lots', tracking=True)
    # lots_on_hold = fields.Integer('Lots On Hold', tracking=True)
    # untraced_qty = fields.Integer('Untraced Qty', related="production_id.untraced_qty_fg",depends=['production_id.untraced_qty_fg'])
    inprogress_dt = fields.Date(string='Inprogress Date', copy=False)

    def cron_notify_long_time_pending_shifts(self):
        company_id = self.env.company
        limit_date = fields.Date.today() - timedelta(days=3)
        cmp_days = 3
        if company_id.delay_mail_sent_days > 0:
            cmp_days = company_id.delay_mail_sent_days
            limit_date = fields.Date.today() - timedelta(days=company_id.delay_mail_sent_days)

        mos = self.search([
            ('state', 'not in', ['hold', 'fully', 'draft']),
            ('inprogress_dt', '<=', limit_date),
            ('inprogress_dt', '!=', False),
        ])

        if not mos:
            return

        group = self.env.ref(
            'aupl_manufacturing_flow.group_shift_release_delay_notification',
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
                <td style="border:1px solid #000; padding-left: 4px;">{mo.production_id.name}</td>
                <td style="border:1px solid #000; padding-left: 4px;">{mo.production_id.product_id.display_name}</td>
                <td align="center" style="border:1px solid #000;">{mo.inprogress_dt.strftime('%d-%m-%Y')}</td>
                <td align="center" style="border:1px solid #000;">{days}</td>
            </tr>
            """

        body = f"""
        <p>Hello,</p>

        <p>
        Following Shifts are <b>Pending</b> for more than <b>{cmp_days} Days</b>.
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
        <b>Total Shifts Pending Orders:</b> {len(mos)}
        </p>

        <p>Thanks.</p>
        """

        self.env['mail.mail'].create({
            'subject': f'Shifts Pending Orders ({len(mos)})',
            'body_html': body,
            'email_to': ','.join(emails),
        }).send()

    def action_show_boxes_detail(self):
        self.ensure_one()
        box_id = self.box_ids
        vals = {
                    'shift_id': self.id,
                    'product_id': self.product_item_id.id,
                    'fg_qty': self.total_fg_qty,
                }
        if not box_id:
            box_id = self.env['no.boxes'].create(vals)
            line_vals = self.env['no.boxes.line'].create({
                'product_id' : self.product_item_id.id,
                'box_id' : box_id.id,
                'qty' : self.total_fg_qty,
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

    def action_confirm(self):
        for rec in self:
            # zero_consume_line = rec.component_consume_ids.filtered(lambda l: l.consume_qty == 0)
            # if zero_consume_line:
            #     raise UserError('Please add consume quantity in all lines.')
            rec.inprogress_dt = fields.Date.today()
            if (rec.total_fg_qty + rec.total_rej_qty) != rec.total_production_qty:
                raise UserError('Please enter FG quantity and rejected quantity.')
            rec.state = 'confirmed'


    @api.depends('production_id')
    def _compute_reference_number(self):
        for rec in self:
            if rec.production_id:
                name = rec.production_id.name + '-'
                # seq = rec.production_id.shift_count
                seq = rec.production_id.mo_seq
                if len(str(seq)) < 2:
                    number = '0' + str(seq)
                else:
                    number = str(seq)
                rec.name = name + number
            else:
                rec.name = False

    @api.onchange('production_id')
    def _onchange_check_uom(self):
        print('\n--initial_mo_name',self.production_id.initial_mo_name)
        vals = {
                'mrp_order': self.production_id.initial_mo_name,
                'department_id': self.production_id.department_id.id,
                'shift_id': self.production_id.shift_id.id,
                'machine_id': self.production_id.lot_producing_id.equipment_id.id,
                'product_item_id': self.production_id.product_id.id,
                'lot_id': self.production_id.lot_producing_id.id,
                'production_date': fields.Datetime.now(),
                'planned_quantity': self.production_id.planned_quantity,
                'total_production_qty': self.production_id.qty_producing,
            }
        self.write(vals)

    def action_generate_mtn(self):
        record_id = self.env['bulk.material.transfer.note'].create(
            {
            'line_ids': [
                    (0, 0, {'shift_id': shift_id.id})
                    for shift_id in self.filtered(lambda l: l.total_released_qty < l.total_production_qty and l.state in ['confirmed', 'partially'])
                ],
            })
        return {
            'type': 'ir.actions.act_window',
            'name': 'Manufacturing Order',
            'res_model': 'bulk.material.transfer.note',
            'view_mode': 'form',
            'res_id': record_id.id,
            'target': 'current',
        }

class PurchaseRequisition(models.Model):
    """Class for adding fields and functions for purchase requisition model."""
    _inherit = 'employee.purchase.requisition'

    pr_sale_order_ids = fields.Many2many('sale.order', 'pr_so_1', string='Sale Order', store=True, compute='_compute_so_partner')
    pr_partner_ids = fields.Many2many('res.partner', 'pr_partner_1', string="Customer's", store=True, compute='_compute_so_partner')

    @api.depends('mo_id')
    def _compute_so_partner(self):
        for rec in self:
            rec.pr_sale_order_ids = [(6, 0, rec.mo_id.sale_order_ids.ids)]
            rec.pr_partner_ids = [(6, 0, rec.mo_id.partner_ids.ids)]

class QualityGrade(models.Model):
    _name = 'quality.grade'
    
    active = fields.Boolean(string='Active', default=True)
    name = fields.Char(string='Name')

class Workcenter(models.Model):
    _inherit = "mrp.workcenter"

    production_flor = fields.Selection([
                            ('IM', 'IM'),
                            ('OM', 'OM'),
                            ('UV-1', 'UV-1'),
                            ('UV-2', 'UV-2'),
                            ], string='Production Floor', tracking=3)

class Production(models.Model):
    _inherit = "mrp.production"

    department_id = fields.Many2one('hr.department', string='Department')
    shift_id = fields.Many2one('shift.shift', string='Shift', domain="[('department_id', '=', department_id)]")
    delnex_shift_ids = fields.One2many('delnex.shift', 'production_id', string='Shift')
    shift_count = fields.Integer(string='Shifts',compute='_compute_shift_count')
    planned_quantity = fields.Float(string='Initial Planned Quantity')
    initial_mo_name = fields.Char(string='Initial MO Name')
    mo_seq = fields.Integer(string='MO Seq', default=0, copy=False)
    sale_order_ids = fields.Many2many('sale.order', 'mo_sl', string="Sale Order's")
    partner_ids = fields.Many2many('res.partner', 'mo_cus', string="Customer")
    custom_qty_produced = fields.Float(string='Total Quantity Produced #', copy=False, tracking=3)
    custom_qty_released = fields.Float(string='Total Quantity Released #', copy=False, tracking=3)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('waiting', 'Awaiting Material Issue'),
        ('ready', 'Ready to Produce'),
        ('to_close', 'To Close'),
        ('progress', 'In Progress'),
        ('done', 'Completed'),
        # ('completed', 'Completed'),
        ('cancel', 'Cancelled')], string='State',
        copy=False, index=True, readonly=True,
        store=True, tracking=True, default='draft',
        help=" * Draft: The MO is not confirmed yet.\n"
             " * Confirmed: The MO is confirmed, the stock rules and the reordering of the components are trigerred.\n"
             " * Awaiting Material Isuue: Under process for Material Pickup.\n"
             " * Ready to Prodduce: The production ready to get started.\n"
             " * In Progress: The production has started.\n"
             " * Production Done: The MO is closed, the stock moves are posted. \n"
             " * Completed: The Manufacturing is completed and all moved posted. \n"
             " * Cancelled: The MO has been cancelled, can't be confirmed anymore."
             )

    material_requisition_ids = fields.Many2many('mrp.material.requisition', string='requisitions Requests', copy=False)
    material_requisition = fields.Integer(string='No of requisitions Request', compute="_get_count")
    release_ids = fields.One2many('mrp.release.production', 'mo_id', string='Release Records')
    count_releas = fields.Integer(compute='_compute_release', string='PD Transfers')
    material_return_ids = fields.One2many('mrp.material.return', 'mo_id', string='Material Return')
    material_return = fields.Integer(string='No of return Request', compute="_get_count")
    partialy_release_mo = fields.Boolean(string='Is Partially Released', copy=False)
    production_flor = fields.Selection([
                            ('IM', 'IM'),
                            ('OM', 'OM'),
                            ('UV-1', 'UV-1'),
                            ('UV-2', 'UV-2'),
                            ], string='Production Floor', tracking=3)

    overdue_email_sent = fields.Boolean(string='Overdue Email Sent', default=False, copy=False)
    inprogress_dt = fields.Date(string='Inprogress Date', copy=False)

    def _check_sn_uniqueness(self):
        """ Alert the user if the serial number as already been consumed/produced """
        if self.product_tracking == 'serial' and self.lot_producing_id:
            if self._is_finished_sn_already_produced(self.lot_producing_id):
                raise UserError(_('This serial number for product %s has already been produced', self.product_id.name))

        for move in self.move_finished_ids:
            if move.has_tracking != 'serial' or move.product_id == self.product_id:
                continue
            for move_line in move.move_line_ids:
                if float_is_zero(move_line.quantity, precision_rounding=move_line.product_uom_id.rounding):
                    continue
                if move.state != 'done' and self._is_finished_sn_already_produced(move_line.lot_id, excluded_sml=move_line):
                    raise UserError(_('The serial number %(number)s used for byproduct %(product_name)s has already been produced',
                                      number=move_line.lot_id.name, product_name=move_line.product_id.name))

    def action_set_request_serial_no(self):
        picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.company_id.id),('name','=','Material Requisition')])
        self.sudo().do_unreserve()
        self.sudo().move_raw_line_ids.unlink()

        requisition_ids = self.material_requisition_ids.filtered(lambda l: l.state == 'done')
        product_ids = requisition_ids.mapped('picking_ids').mapped('move_ids_without_package').mapped('product_id.id')
        zero_quants_ids = self.env['stock.quant'].search([('location_id', '=', picking_type_id.default_location_dest_id.id)]).filtered(lambda l: l.inventory_quantity_auto_apply == 0)
        zero_quants_ids.sudo().unlink()

        virtual_pro_loc = self.env['stock.location'].search([('name', '=', 'Production'),('usage', '=', 'production'),('company_id', '=', self.company_id.id)])
        for requisition_id in requisition_ids:
            for mv_line in requisition_id.picking_ids.move_ids_without_package.filtered(lambda l: l.quantity > 0):
                mv_id = self.move_raw_ids.filtered(lambda l: l.product_id.id == mv_line.product_id.id)
                if not mv_id:
                    move_vals = {
                        'product_id': mv_line.product_id.id,
                        'product_uom': mv_line.product_uom.id,
                        'product_uom_qty': mv_line.product_uom_qty,
                        'date': datetime.now(),
                        'picking_type_id': self.picking_type_id.id,
                        'location_id': picking_type_id.default_location_dest_id.id,
                        'location_dest_id': virtual_pro_loc.id,
                        'reference':self.name,
                        'raw_material_production_id':self.id,
                        'company_id':self.company_id.id,
                    }
                    mv_id = self.env['stock.move'].create(move_vals)
                lot_move_ids = mv_line.move_line_ids.mapped('lot_id')
                for lot in lot_move_ids:
                    return_qty =  round(sum(self.material_return_ids.mapped('material_return_line_ids').filtered(lambda l: l.lot_id.id == lot.id).mapped('total_return_qty')), 3)
                    quantity = (sum(mv_line.move_line_ids.filtered(lambda l: l.lot_id.id == lot.id).mapped('quantity')) - return_qty)
                    mv_line_id = mv_id.move_line_ids.filtered(lambda l: l.lot_id.id == lot.id)
                    if mv_line_id:
                        mv_line_id.quantity += quantity
                    elif quantity > 0:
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
                            'reference': self.name,
                            'production_id': self.id,
                            'company_id': self.company_id.id,
                        }
                        move_line_id = self.env['stock.move.line'].create(move_line_vals)

    @api.onchange('x_studio_work_center')
    def _onchange_production_flor(self):
        self.production_flor = self.x_studio_work_center.production_flor

    # MO Split Component quantity issue
    def _split_productions(self, amounts=False, cancel_remaining_qty=False, set_consumed_qty=False):
        res = super()._split_productions(amounts)
        print('\n\n==res==',res)
        for mo in res:
            res._compute_move_raw_ids()
        return res
    
    def action_assign(self):
        for production in self:
            production.move_raw_ids._action_assign()

            short_lines = production.move_raw_ids.filtered(lambda l: l.quantity < l.product_uom_qty)
            if short_lines:
                return production._check_shortage(short_lines)
        return True

    def _check_shortage(self,short_lines):        
        record_id = self.env['mr.req'].create({'production_id': self.id})
        for line in short_lines:
            rfq_lines = self.env['purchase.order.line'].search([('product_id', '=', line.product_id.id),('state', 'not in', ['purchase', 'done', 'cancel'])])
            po_lines = self.env['purchase.order.line'].search([('product_id', '=', line.product_id.id),('state', 'in', ['purchase', 'done'])])
            rfq_qty = 0
            if rfq_lines:
                rfq_qty = sum(rfq_lines.mapped('product_qty'))
            po_qty = 0
            if po_lines:
                po_qty = sum(po_lines.mapped('product_qty')) - sum(po_lines.mapped('qty_received'))
            vals = {
                'record_id': record_id.id,
                'product_id': line.product_id.id,
                'rfq_quantity': rfq_qty,
                'po_quantity': po_qty,
                'required_qty': line.product_uom_qty,
                'current_mo_short_qty': line.product_uom_qty - line.quantity,
                'total_mo_short_qty': (line.product_uom_qty - line.quantity) - (rfq_qty + po_qty),
                'uom_id': line.product_uom.id,
                # 'product_id': line.product_id.id,
            }
            line = self.env['mr.req.product'].create(vals)
        return {
            'type': 'ir.actions.act_window',
            'name': 'Shortage',
            'view_mode': 'form',
            'res_model': 'mr.req',
            'res_id': record_id.id,
            'target': 'new',
            'views': [
                (self.env.ref(
                    'aupl_manufacturing_flow.view_shortage_product'
                ).id, 'form')
            ],
            'context': {'create': False}
        }

    def _material_received(self):
        for req in self.material_requisition_ids:
            req.message_post(
                body="The material has been received.",
                # subject="Material Received",
                message_type="comment",  # could be 'notification' or 'comment'
                subtype_xmlid="mail.mt_note"  # options: 'mail.mt_note', 'mail.mt_comment', etc.
            )

    def action_start_process(self):
        self.inprogress_dt = fields.Date.today()
        self._material_received()
        self.write({'state': 'progress', 'user_id': self.env.uid})

    def cron_notify_long_running_mo(self):
        company_id = self.env.company
        limit_date = fields.Date.today() - timedelta(days=3)
        cmp_days = 3
        if company_id.delay_mail_sent_days > 0:
            cmp_days = company_id.delay_mail_sent_days
            limit_date = fields.Date.today() - timedelta(days=company_id.delay_mail_sent_days)

        mos = self.search([
            ('state', '=', 'progress'),
            ('inprogress_dt', '<=', limit_date),
            ('inprogress_dt', '!=', False),
        ])

        if not mos:
            return

        group = self.env.ref(
            'aupl_manufacturing_flow.group_mo_delay_notification',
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
                <td style="border:1px solid #000; padding-left: 4px;">{mo.product_id.display_name}</td>
                <td align="center" style="border:1px solid #000;">{mo.product_qty}{mo.product_uom_id.display_name}</td>
                <td align="center" style="border:1px solid #000;">{mo.inprogress_dt.strftime('%d-%m-%Y')}</td>
                <td style="border:1px solid #000; padding-left: 4px;">{mo.user_id.name or ''}</td>
                <td align="center" style="border:1px solid #000;">{days}</td>
            </tr>
            """

        body = f"""
        <p>Hello,</p>

        <p>
        Following Manufacturing Orders are in <b>In Progress</b> state for more than <b>{cmp_days} days</b>.
        </p>

        <table style="border-collapse: collapse; width: 100%; border: 1px solid #000;">
            <thead>
                <tr style="background-color:#D9EAD3; text-align: center;">
                    <th style="border:1px solid #000;padding:8px;">MO Number</th>
                    <th style="border:1px solid #000;padding:8px;">Product</th>
                    <th style="border:1px solid #000;padding:8px;">Qty</th>
                    <th style="border:1px solid #000;padding:8px;">Start Date</th>
                    <th style="border:1px solid #000;padding:8px;">Responsible</th>
                    <th style="border:1px solid #000;padding:8px;">Days Running</th>
                </tr>
            </thead>
            <tbody>
                {rows}
            </tbody>
        </table>

        <br/>

        <p>
        <b>Total Delayed Manufacturing Orders:</b> {len(mos)}
        </p>

        <p>Thanks.</p>
        """

        self.env['mail.mail'].create({
            'subject': f'Delayed Manufacturing Orders ({len(mos)})',
            'body_html': body,
            'email_to': ','.join(emails),
        }).send()

    @api.depends('move_raw_ids.state', 'move_raw_ids.quantity', 'move_finished_ids.state', 'workorder_ids.state', 'product_qty', 'qty_producing')
    def _compute_state(self):
        ###########################################
        # Overwrite the method and make state store
        ###########################################
        for production in self:
            production.state = production.state

    def _compute_release(self):
        for rec in self:
            rec.count_releas = len(rec.release_ids)

    def action_open_pd_transfer(self):
        self.ensure_one()
        get_picking = len(self.release_ids.ids) 
        if get_picking == 1:
            return {
                'type': 'ir.actions.act_window',
                'name': 'PD Transfers',
                'view_mode': 'form',
                'res_model': 'mrp.release.production',
                'res_id':self.release_ids.ids[0],
                'context': {'create': False}
            }
        else:
            return {
                'type': 'ir.actions.act_window',
                'name': 'PD Transfers',
                'view_mode': 'list,form',
                'res_model': 'mrp.release.production',
                'domain': [('id', 'in', self.release_ids.ids)],
                'context': {'create': False}
            }

    def action_open_returns(self):
        ##################################
        # Open all material Return Request
        ##################################
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("aupl_manufacturing_flow.action_material_return")
        action['domain'] = [('id', 'in', self.material_return_ids.ids)]
        if len(self.material_return_ids.ids) == 1:
            form_view = [(self.env.ref('aupl_manufacturing_flow.view_material_return_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state, view) for state, view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = self.material_return_ids.ids[0]
        return action

    def unlink(self):
        for record in self:
            if record.state != 'draft':
                raise ValidationError(_("You can delete a manufacturing Order only in draft state"))
        return super().unlink()
        
    def action_open_material_requisition(self):
        #######################################
        # Open all Material Requisition Request
        #######################################
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("aupl_manufacturing_flow.action_material_requisition")
        action['domain'] = [('id', 'in', self.material_requisition_ids.ids)]
        if len(self.material_requisition_ids.ids) == 1:
            form_view = [(self.env.ref('aupl_manufacturing_flow.view_material_requisition_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state, view) for state, view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = self.material_requisition_ids.ids[0]
        return action

    def action_extra_request_material(self):
        #####################################################
        # This will create extra Material requisition Request
        #####################################################
        self.ensure_one()
        material_requisition_ids = self.material_requisition_ids.filtered(lambda l: l.state in ['awaiting_material_issue', 'draft'])
        if material_requisition_ids:
            raise UserError('First you need to complete all Generated MR.')
        
        wiz_id = self.env['mrp.extra.requisition'].sudo().create({
            'mo_id': self.id
        })
        for line in self.move_raw_ids:
            requisition_line = self.env['mrp.extra.requisition.line'].create({
                'product_id': line.product_id.id,
                'request_id': wiz_id.id,
                'uom_id': line.product_uom.id,
                'mo_qty': line.product_uom_qty,
                'issued_qty': line.issued_qty,
                'request_qty': line.product_uom_qty - line.issued_qty,
                'mo_line_id': line.id,
            })
        return {
            'type': 'ir.actions.act_window',
            'name': 'Extra Material Requisition Request',
            'view_mode': 'form',
            'res_model': 'mrp.extra.requisition',
            'res_id': wiz_id.id,
            'target': 'new',
        }

    def _get_count(self):
        ############
        # Get counts
        ############
        for production in self:
            production.material_requisition = len(production.material_requisition_ids.ids)
            production.material_return = len(production.material_return_ids.ids)

    def action_create_return(self):
        #####################################
        # This will create new return request
        #####################################
        for production in self:
            production.action_set_request_serial_no()
            if self.material_return_ids.filtered(lambda l: l.state in ['draft','awaiting_store_receipts']):
                raise UserError('The return is already in the process state.')
            return_request = self.env['mrp.material.return'].create({
                'mo_id': production.id,
            })
            pro_lst = []
            line_mr_ids = production.move_raw_ids.filtered(lambda l: l.quantity > 0)
            # line_ids = production.move_raw_line_ids.filtered(lambda l: l.quantity > 0)
            line_ids = line_mr_ids.move_line_ids
            print('\n\n====line_ids',line_ids)
            print('\n\n====line_mr_ids',line_mr_ids)
            # print('\n\n====line_ids',line_idsc)
            for return_move in line_ids:
                total_issued = sum(production.material_requisition_ids.mapped('picking_ids').filtered(lambda l: l.state == 'done').mapped('move_line_ids').filtered(lambda l: l.lot_id.id == return_move.lot_id.id and l.product_id.id == return_move.product_id.id).mapped('quantity'))
                total_returned = sum(production.material_return_ids.filtered(lambda l: l.state == 'done').mapped('material_return_line_ids').filtered(lambda l: l.lot_id.id == return_move.lot_id.id and l.product_id.id == return_move.product_id.id).mapped('total_return_qty'))
                total_consumed = sum(production.delnex_shift_ids.filtered(lambda l: l.state != 'draft').mapped('component_consume_ids').filtered(lambda l: l.lot_id.id == return_move.lot_id.id and l.product_id.id == return_move.product_id.id).mapped('consume_qty'))
                return_request_line = self.env['material.return.lines'].create({
                    'product_id': return_move.product_id.id,
                    'material_return_id': return_request.id,
                    'mo_id': self.id,
                    # 'location_id': return_move..id,
                    'move_id': return_move.move_id.id,
                    'move_line_id': return_move.id,
                    'lot_id': return_move.lot_id.id,
                    'uom_id': return_move.product_uom_id.id,
                    'received_qty': total_issued,
                    # 'avl_return': (total_issued - (total_consumed + total_returned)),
                    'avl_return': (total_issued - total_returned),
                    'company_id': self.company_id.id,
                })
            production.write({
                'user_id': self.env.uid,
                # 'return_created' : True,
                'material_return_ids' : [(4, return_request.id)]
            })

            return {
                'name': 'Material Return',
                'type': 'ir.actions.act_window',
                'res_model': 'mrp.material.return',
                'res_id': return_request.id,
                'view_mode': 'form',
                'views': [
                    (self.env.ref(
                        'aupl_manufacturing_flow.view_material_return_form'
                    ).id, 'form')
                ],
                # 'target': 'new',
                'context': self.env.context,
            }

    def action_request_material(self, pick_from=None, is_extra=None):
        ####################################################
        # This will create new Material requisition Request
        ####################################################
        for production in self:
            material_requisition_ids = production.material_requisition_ids.filtered(lambda l: l.state in ['awaiting_material_issue', 'draft'])
            if material_requisition_ids:
                raise UserError('First you need to complete all Generated MR.')

            production.do_unreserve()
            production.qty_producing = self.product_qty
            # production.action_assign()
            # move_ids = production.move_raw_ids.filtered(lambda l: l.product_uom_qty > (l.quantity))
            # if move_ids:
            #     raise UserError('For this production all component qty is not consumed, Please check and process again. \n' + str(move_ids.mapped('product_id.display_name')))
            if production.product_id.tracking == 'lot' and not production.lot_producing_id:
                raise UserError('Before processing MR, first create a Lot/Serial Number.')
            
            requisition_request = self.env['mrp.material.requisition'].create({
                'manufacturing_order': production.id,
                'company_id': production.company_id.id,
                'req_type': 'manufacturing',
           
            })
            picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.company_id.id),('name','=','Material Requisition')])
            if not picking_type_id:
                raise UserError('Please create picking type for [Material Requisition]')
            
            picking_id = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type_id.id,
                # 'location_id': self.picking_type_id.source_comp_loc_id.id,
                # 'location_dest_id': production.move_raw_ids[0].location_id.id,
                'location_id': picking_type_id.default_location_src_id.id,
                'location_dest_id': picking_type_id.default_location_dest_id.id,
                'move_type': 'direct',
                'user_id': self.env.uid,
                'company_id': production.company_id.id,
                'origin': self.name,
                'material_requisition_id': requisition_request.id,
            })
            for line in production.move_raw_ids:
                released_qty = production.material_requisition_ids.mapped('picking_ids').filtered(lambda l: l.state == 'done').mapped('move_ids').filtered(lambda l: l.product_id.id == line.product_id.id)
                picking_vals = {
                    'picking_id': picking_id.id,
                    'material_requisition_id': requisition_request.id,
                    'product_id': line.product_id.id,
                    'mo_required': line.product_uom_qty,
                    'issued_qty': sum(released_qty.mapped('quantity')),
                    'product_uom_qty': line.product_uom_qty,
                    'req_avl_on_pd_flor': line.avl_on_pd_flor,
                    'location_id': picking_type_id.default_location_src_id.id,
                    'location_dest_id': picking_type_id.default_location_dest_id.id,
                    'name':self.name,
                    'reference':self.name,
                    'company_id':self.company_id.id,
                    # 'picked':True,
                    'product_uom': line.product_uom.id,
                }
                move_id = self.env['stock.move'].create(picking_vals)

            # requisition_request.action_submit()
            production.write({
                'material_requisition_ids': [(4, requisition_request.id)],
                'user_id': self.env.uid,
                'qty_producing': self.product_qty,
                'state': 'waiting',                
            })
            # Email Alerts For Inventory Users
            # inventory_user_group = self.env.ref('stock.group_stock_user')
            # users = self.env['res.users'].search([('groups_id', 'in', [inventory_user_group.id])])
            # mail_template = self.env.ref('sark_manufacturing_workflow.material_requistion_email_template')
            # all_admin = ''
            # for user in users:
            #     if all_admin:
            #         all_admin += ',' + str(user.login)
            #     else:
            #         all_admin = str(user.login)
            # mail_template.write({
            #         'email_to': all_admin,
            # })
            # mail_template.send_mail(requisition_request.id, force_send=True)
            
            return {
                'name': 'Material Requisition',
                'type': 'ir.actions.act_window',
                'res_model': 'mrp.material.requisition',
                'res_id': requisition_request.id,
                'view_mode': 'form',
                'views': [
                    (self.env.ref(
                        'aupl_manufacturing_flow.view_material_requisition_form'
                    ).id, 'form')
                ],
                # 'target': 'new',
                'context': self.env.context,
            }
        # return requisition_request

    def action_create_production_delivery(self):
        ############################
        # This will Release Material
        ############################
        inprogress_delivery = self.release_ids.filtered(lambda l: l.state in ['delivered', 'confirm'])
        # if inprogress_delivery:
        #     raise UserError('Please, Complete pre-made production deliveries first.')

        stock_location_id = self.warehouse_id.lot_stock_id
        print('\n\n====stock_location_id',stock_location_id)
        obj = self.env['mrp.release.production'].sudo()
        record_id = obj.search([('mo_id', '=', self.id),('state', '=', 'draft')])
        if not record_id:
            record_id = obj.create({
                'mo_id': self.id,
                # 'pending_release_qty': self.product_qty - self.custom_qty_released,
                'pending_release_qty': self.custom_qty_produced - self.custom_qty_released,
                # 'fg_dest_location_id': stock_location_id.id,
            })
        pending_shift_ids = self.delnex_shift_ids.filtered(lambda l: l.total_production_qty > l.total_released_qty and l.state in ['confirmed', 'partially'])
        for shift in pending_shift_ids:
            shift.total_rej_qty =  shift.scrap_qty + shift.rejection_qty
            shift._compute_fg_qty()
            if shift.id not in record_id.line_ids.mapped('shift_id.id'):
                line = self.env['mrp.release.production.line'].sudo().create({
                    'record_id': record_id.id,
                    'shift_id': shift.id,
                    'mrp_id': self.id,
                    'fg_dest_location_id': stock_location_id.id,
                    'product_id': self.product_id.id,
                    'total_shift_qty': shift.total_production_qty,
                    'already_released_qty': shift.total_released_qty,
                    'pending_fg_qty': shift.total_fg_qty - shift.good_production_qty,
                    'pending_scrap_qty': shift.total_rej_qty - shift.rejection_qty,
                    # 'fg_qty': shift.total_fg_qty - shift.good_production_qty,
                    'scrap_qty': shift.total_rej_qty - shift.rejection_qty,
                })
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Production Delivery',
            'view_mode': 'form',
            'res_model': 'mrp.release.production',
            'res_id': record_id.id,
            # 'target': 'new',
            'view_id': self.env.ref('aupl_manufacturing_flow.view_release_stock').id,
        }

    def action_cancel(self):
        ############################################################
        # Overwrite the method and change the status to cancel of MO
        ############################################################
        for mo in self:
            mo._action_cancel()
            mo.write({'state': 'cancel'})
        # return True

    def action_merge(self):
        # Call the original merge logic
        res = super().action_merge()

        # After merge, res usually contains an action dict with the merged MO id
        if isinstance(res, dict) and res.get('res_id'):
            merged_mo = self.browse(res['res_id'])

            # Collect service_color values from all merged MOs
            colors = self.mapped('service_color')
            so_ids = self.mapped('sale_order_id')
            sec_so_ids = self.mapped('sale_order_ids')

            # Example strategy: copy the first non-empty value
            if colors:
                merged_mo.service_color = colors[0].id
            if so_ids:
                merged_mo.sale_order_ids = [(6, 0, so_ids.ids)]
            if sec_so_ids:
                for so in sec_so_ids:
                    merged_mo.sale_order_ids = [(4, so.id)]
            if merged_mo.sale_order_ids:
                merged_mo.partner_ids = [(6, 0, merged_mo.sale_order_ids.mapped('partner_id').ids)]

            # Or if you want to concatenate values:
            # merged_mo.service_color = ", ".join(filter(None, colors))

        self.action_cancel()
        return res

    # def button_mark_done(self):
    #     if len(self.backorder_ids) == 1:
    #         self.planned_quantity = self.product_qty
    #         self.initial_mo_name = self.name
    #     res = super().button_mark_done()
        
    #     self.action_create_shift()
    #     mo_ids = self.backorder_ids.filtered(lambda l: l.state not in ['cancel', 'done'])
    #     mo_ids.write({'lot_producing_id': self.lot_producing_id.id})
    #     return res

    def create_valuation_entry(self):
        for production in self:
            production.planned_quantity = production.product_qty
            production.initial_mo_name = production.name
            per_unit = 0
            comp_layer_ids = self.move_raw_ids.stock_valuation_layer_ids
            if comp_layer_ids:
                total_cost = sum(comp_layer_ids.mapped('value'))
                per_unit = -(total_cost/production.custom_qty_produced)
                
            stock_valuation_layer_ids = self.move_finished_ids.stock_valuation_layer_ids
            print('\n\n====groups_id====',stock_valuation_layer_ids.mapped('unit_cost'))
            print('====value====',sum(stock_valuation_layer_ids.mapped('value')))
            for valuation_layer in stock_valuation_layer_ids:
                if valuation_layer.account_move_id:
                    self.env.cr.execute('''Delete from account_move WHERE id IN %s''', (tuple(valuation_layer.account_move_id.ids),))
            for layer in stock_valuation_layer_ids:
                value = per_unit * layer.quantity
                layer.write({
                                'unit_cost': per_unit,
                                'value': value,
                                'remaining_qty': layer.quantity,
                                'remaining_value': value,
                            })
                layer._validate_accounting_entries()
                layer._validate_analytic_accounting_entries()
            print('====value====',stock_valuation_layer_ids)
            print('====per_unit====',per_unit)
            print('====comp_layer_ids====',comp_layer_ids)
            print('====self.move_raw_ids====',self.move_raw_ids)
            # print('====value====',xx)
            production.product_id.standard_price = per_unit

    @api.constrains('product_qty')
    def _constraint_check_total_produce(self):
        for line in self:
            if line.product_qty < line.custom_qty_produced:
                raise UserError('Qty ' + str(line.custom_qty_produced) + ' already produced.')

    # def _update_raw_moves(self, factor):
    #     self.ensure_one()
    #     update_info = []
    #     if self.state in ['confirmed']:
    #         for move in self.move_raw_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
    #             old_qty = move.product_uom_qty
    #             new_qty = float_round(old_qty * factor, precision_rounding=move.product_uom.rounding, rounding_method='UP')
    #             if new_qty > 0:
    #                 # procurement and assigning is now run in write
    #                 move.write({'product_uom_qty': new_qty})
    #                 update_info.append((move, old_qty, new_qty))
    #     return update_info

    def button_mark_done(self):
        # Custom Changes
        last_relese_qty = 0
        last_release_id = self.env['mrp.release.production'].search([('id', 'in', self.release_ids.ids)], limit=1, order='id desc')
        if len(self.release_ids) > 1:
            last_relese_qty = last_release_id.release_qty

        for production in self:
            extra_move_id = production.move_finished_ids.filtered(lambda l: l.state == 'draft' and l.product_id.id == production.product_id.id)
            extra_move_id.sudo().unlink()
            # production.action_set_request_serial_no()
            if production.material_requisition_ids:
                for line in production.move_raw_ids:
                    # if round(line.quantity, 3) != round((line.issued_qty - line.return_qty), 3):
                    if float_compare(line.quantity, line.issued_qty - line.return_qty, precision_digits=3) != 0:
                        raise UserError('Please check consume quantity for product for ' + str(line.product_id.display_name) + 
                            '\n Should Consume Qty. ' + str(line.issued_qty - line.return_qty) + 
                            '\n Currently consumed ' +  str(line.quantity)

                            )

            # if production.material_requisition_ids:
            #     for line in production.move_raw_ids:
            #         if line.issued_qty != (line.consume_qty + line.return_qty):
            #             raise UserError('Please check consume quantity for product for ' + str(line.product_id.display_name) + 
            #                 '\n Issued Qty. ' + str(line.issued_qty) + 
            #                 '\n Shift Consume Qty. ' + str(line.consume_qty) + 
            #                 '\n Returned Qty ' +  str(line.return_qty) + 
            #                 '\n Issued Quantiry should be equal to the shift consume + return quantity.'
            #                 )

            material_requisition_ids = production.material_requisition_ids.filtered(lambda l: l.state in ['awaiting_material_issue', 'draft'])
            material_return_ids = production.material_return_ids.filtered(lambda l: l.state in ['awaiting_store_receipts', 'draft'])
            if material_requisition_ids:
                raise UserError('To close this order, first you need to complete all Generated MR.')
            if material_return_ids:
                raise UserError('To close this order, first you need to complete all Generated Returns.')
            
            production.move_raw_ids.write({'picked':True})
            
            move_id = production.move_finished_ids.filtered(lambda l: l.state not in ['done', 'cancel'] and l.product_id.id == production.product_id.id)
            # if not move_id:
            #     raise UserError('Finished Good stock move entry not found.')

            # New Change
            if production.custom_qty_produced != production.product_qty:
                if production.custom_qty_produced != production.custom_qty_released + last_relese_qty:
                    remaining_qty = production.custom_qty_produced - production.custom_qty_released + last_relese_qty
                    raise UserError(_(
                        "FG Material Release is mandatory before closing this "
                        "Manufacturing Order.\n\n"
                        "Shift Released Quantity: %(mo_qty)s\n"
                        "Released Quantity: %(released)s\n"
                        "Pending Release Quantity: %(remaining)s"
                    ) % {
                        "mo_qty": production.custom_qty_produced,
                        "released": production.custom_qty_released + last_relese_qty,
                        "remaining": remaining_qty,
                    })

                production.qty_producing = production.custom_qty_produced
                # move_id._action_cancel()

            # if production.production_delivery_ids and len(production.production_delivery_ids) > 1:
            #     move_id.picked = True
            #     move_id._action_done()

            # else:
            #     move_id.picked = True
            #     move_id._action_done()

            if move_id.state not in ['done', 'cancel']:
                move_id.product_uom_qty = 0
               
            # for move in production.move_raw_ids:
            #     if len(move.move_line_ids) > 1:
            #         move.move_line_ids[0].write({'quantity' : move.should_consume_qty})
            #         # move.move_line_ids[1:-1].unlink()
            #         move.move_line_ids[1:].write({'quantity' : 0})
            #     else:
            #         move.move_line_ids.write({'quantity' : move.should_consume_qty})

            # location = self.env['stock.location'].search([('company_id', '=', production.company_id.id),('name', '=', 'Pre-Production'),('warehouse_id','=',production.warehouse_id.id)])
            # for move in production.move_raw_ids.filtered(lambda l: l.location_id.id == location.id):
            #     quant = self.env['stock.quant'].sudo().search([('product_id', '=', move.product_id.id),('company_id', '=', move.company_id.id),('location_id', '=', location.id)])
            #     quant.reserved_quantity = move.quantity
            #     # for move_line in move.move_line_ids:
                
        # post_production_location_id = self.env['stock.location'].sudo().search([('name', '=', 'Post-Production'),('company_id', '=', self.company_id.id),('usage', '=', 'internal'),('warehouse_id','=',self.warehouse_id.id)]).id
        
        # New Change
        # post_production_location_id = self.env['stock.location'].sudo().search([('name', '=', 'Post-Production'),('company_id', '=', self.company_id.id)]).id
        
        # self.move_finished_ids.sudo().write({
        #     'location_dest_id': post_production_location_id,
        # })
        # self.move_line_raw_ids.sudo().write({
        #     'location_id': self.location_src_id.id,
        # })
        
        # res = self.pre_button_mark_done()
        # if res is not True:
        #     return res

        done_move_id = self.move_finished_ids.filtered(lambda l: l.state in ['done'] and l.product_id.id == self.product_id.id)
        move_id = self.move_finished_ids.filtered(lambda l: l.state not in ['done', 'cancel'] and l.product_id.id == self.product_id.id)
        self.qty_producing = self.product_qty
        if done_move_id:
            move_id.product_uom_qty = last_relese_qty
            move_id.quantity = last_relese_qty
            move_id._action_done()

        res = super().button_mark_done()
        if res == True:
            # if last_release_id.draft_process:
            #     raise ValidationError('Draft already processed. Please refresh the page. \n\n Validation: Connection lost. Please check your connection.')
            # last_release_id.draft_process = True
            
            last_release_id.action_transfer_by_products_transfer_stock()
            last_release_id.action_transfer_stock()
            # last_release_id.state = 'confirm'
            self.custom_qty_released += last_relese_qty

        # '''
        # New Change
        # Custom For Valuation

        # move_id = production.move_finished_ids.filtered(lambda l: l.state in ['done'] and l.product_id.id == production.product_id.id)
        move_id = production.move_finished_ids.filtered(lambda l: l.product_id.id == production.product_id.id)
        if len(move_id) > 1:
            production.sudo().create_valuation_entry()

        print('\n\n=====MV',move_id,len(move_id))
        # print(cc)
        # '''
        if production.custom_qty_produced != production.product_qty:
            production.partialy_release_mo = True
            # move_id._action_cancel()
        return res

    def _compute_shift_count(self):
        for production in self:
            production.shift_count = len(list(set(production.delnex_shift_ids.ids + production.backorder_ids.mapped('delnex_shift_ids').ids))) 

    def action_open_shifts(self):
        order_ids = self.backorder_ids.ids + self.ids
        # shift_ids = self.env['delnex.shift'].search([('production_id', 'in', order_ids)])
        if order_ids:
            return {
                'type': 'ir.actions.act_window',
                'name': 'MO Shifts',
                'res_model': 'delnex.shift',
                'view_mode': 'tree,form',
                'domain': [
                    ('production_id', 'in', order_ids)
                ],
                # 'context': {
                #     'default_production_id': self.id,
                # },
            }

    def action_create_shift_wiz(self):
        self.ensure_one()
        wiz_id = self.env['delnex.shift.wiz'].sudo().create({
            'production_id': self.id,
            'planned_quantity': self.product_qty - sum(self.delnex_shift_ids.mapped('total_production_qty')),
        })
        return {
            'type': 'ir.actions.act_window',
            'name': 'Shift',
            'view_mode': 'form',
            'res_model': 'delnex.shift.wiz',
            'res_id': wiz_id.id,
            'target': 'new',
        }

    def action_create_shift(self, qty, total_fg_qty, total_rej_qty, rejection_reason):
        self.ensure_one()
        shift_id = self.env['delnex.shift'].search([('production_id', '=', self.id)])
        print('\n\n===shift_id=',shift_id)
        self.mo_seq += 1
        self.custom_qty_produced += qty
        # if not shift_id:
        wiz_id = self.env['delnex.shift'].sudo().create({
            'mrp_order': self.name,
            'production_id': self.id,
            'department_id': self.department_id.id,
            'supervisor_id': self.supervisor_id.id,
            'supervisor2_id': self.supervisor2_id.id,
            'workcenter_id': self.x_studio_work_center.id,
            'shift_id': self.shift_id.id,
            # 'machine_id': self.lot_producing_id.equipment_id.id,
            'machine_id': self.x_studio_work_center.id,
            'product_item_id': self.product_id.id,
            'lot_id': self.lot_producing_id.id,
            'production_date': fields.Datetime.now(),
            'planned_quantity': self.planned_quantity,
            'total_production_qty': qty,
            'sale_order_id': self.sale_order_id.id,
            'customer_id': self.sale_order_id.partner_id.id,
            'total_fg_qty': total_fg_qty,
            'total_rej_qty': total_rej_qty,
            'rejection_reason': rejection_reason,

            # 'production_id': self.id,
            # 'production_id': self.id,
            # 'pending_release_qty': self.product_qty - self.custom_qty_producing
        })
        # for line in self.move_raw_ids:
        # for line in self.move_raw_line_ids.filtered(lambda l: l.quantity > 0):
        for line in self.move_raw_ids.filtered(lambda l: l.product_uom_qty > 0):
            # perunit_required = line.quantity / self.product_qty
            perunit_required = line.product_uom_qty / self.product_qty
            qty_req = perunit_required * qty
            total_cost = qty_req * line.product_id.uom_id._compute_price(line.product_id.standard_price, line.product_uom)
            vals = {
                'move_id': line.id,
                # 'lot_id': line.lot_id.id,
                'production_id': self.id,
                'shift_id': wiz_id.id,
                'product_id': line.product_id.id,
                'bom_consume_qty': qty_req,
                'cost': total_cost,
                'uom_id': line.product_uom.id,
            }
            self.env['shift.component.consume'].create(vals)

        for line in self.move_byproduct_ids:
            vals = {
                'shift_id': wiz_id.id,
                'product_id': line.product_id.id,
                'quantity': line.product_uom_qty,
                'uom_id': line.product_uom.id,
            }
            self.env['shift.by.product'].create(vals)

        return {
            'type': 'ir.actions.act_window',
            'name': 'Shift',
            'view_mode': 'form',
            'res_model': 'delnex.shift',
            'res_id': wiz_id.id,
            # 'target': 'new',
            'view_id': self.env.ref('aupl_delnex_int.view_dalnex_shift_form').id,
        }
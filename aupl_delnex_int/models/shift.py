from odoo import models, fields, api
from odoo.exceptions import UserError

class DalnexShift(models.TransientModel):
    _name = "delnex.shift.wiz"

    production_id = fields.Many2one('mrp.production', string='Production')
    planned_quantity = fields.Float(string='Pending Quantity')
    total_fg_qty = fields.Float(string="FG Qty", tracking=3, copy=False)
    total_rej_qty = fields.Float(string="Rejection Qty", tracking=3, copy=False)
    release_quantity = fields.Float(string='Release Quantity')
    rejection_reason = fields.Char(string='Rejection Reason')

    def action_create_shift(self):
        pass
        # self.production_id.qty_producing = self.release_quantity
        if self.release_quantity == 0:
            raise UserError('Please enter release Quantity.')
        return self.production_id.action_create_shift(qty=(self.total_fg_qty + self.total_rej_qty),total_fg_qty=self.total_fg_qty,total_rej_qty=self.total_rej_qty, rejection_reason=self.rejection_reason)

    @api.onchange('total_rej_qty', 'total_fg_qty')
    def _onchange_check_qty(self):
        if (self.total_fg_qty + self.total_rej_qty) > self.planned_quantity:
            raise UserError('You are entering excess qty.')
        self.release_quantity = self.total_fg_qty + self.total_rej_qty

class DalnexShift(models.Model):
    _name = "delnex.shift"
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin']
    _order = "id DESC"
    _rec_name = 'name'

    name = fields.Char(string='Ref. No.', tracking=3, copy=False)
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company.id)
    mrp_order = fields.Char(string='MRP Order')
    production_date = fields.Datetime(string="Production Date")
    shift = fields.Char(string="Shift")
    machine_id = fields.Many2one('mrp.workcenter', string="Machine")
    lot_id = fields.Many2one('stock.lot', string="Lot/Batch No")
    mould_tool = fields.Char(string="Mould / Tool")
    product_item_id = fields.Many2one('product.product', string="Product")
    planned_quantity = fields.Float(string="Planned Quantity")
    shot_count = fields.Float(string="Shot Count")
    total_fg_qty = fields.Float(string="FG Qty", tracking=3, copy=False, store=True)
    total_rej_qty = fields.Float(string="Rej. Qty", tracking=3, copy=False, store=True)
    total_production_qty = fields.Float(string="Total Prod. Qty", tracking=3, copy=False)
    good_production_qty = fields.Float(string="Rlsd. FG Qty", tracking=3, copy=False)
    rejection_qty = fields.Float(string="Rlsd. Rej Qty", tracking=3, copy=False)
    scrap_qty = fields.Float(string="Rlsd. Scrap Qty", tracking=3, copy=False)
    total_released_qty = fields.Float(string="Total Rlsd. Qty", tracking=3, copy=False)
    production_weight = fields.Float(string="Prod. Weight")
    rejection_good_weight = fields.Float(string="Rej. / Good Weight")
    cycle_time = fields.Float(string="Cycle Time")
    uptime = fields.Float(string="Uptime")
    downtime = fields.Float(string="Downtime")
    machine_utilization = fields.Float(string="Machine Utilization")
    energy_consumption = fields.Float(string="Energy Consumption")
    # batch_no = fields.Char(string="Batch No.")
    operator_name = fields.Char(string="Operator Name")
    supervisor_name = fields.Char(string="Supervisor Name")
    quality_checker = fields.Char(string="Quality Checker")
    raw_material_consumption = fields.Float(string="Raw Material Consumption")
    hold_reason = fields.Char(string="Hold Reason", tracking=3, copy=False)
    hold_status = fields.Char(string="Hold Status", tracking=3, copy=False)
    rejection_reason = fields.Char(string='Rejection Reason', tracking=3)
    no_lot_hold = fields.Float(string='No. of lot hold', tracking=3)

    state = fields.Selection([
                            ('draft', 'Draft'),
                            ('confirmed', 'Confirmed'),
                            ('partially', 'Partially Released'),
                            ('fully', 'Fully Released'),
                            ('hold', 'On-Hold'),
                            ], string='Status', default='draft', tracking=3, index=True, copy=False)

    # @api.onchange('total_fg_qty')
    # def _compute_rej_qty(self):
    #     for rec in self:
    #         if rec.total_fg_qty > rec.good_production_qty:
    #             raise UserError('FG Quantity should be equal to or greater than the Rlsd FG Qty.')
    #         rec.total_rej_qty = rec.total_production_qty - rec.total_fg_qty

    @api.onchange('total_rej_qty')
    def _compute_fg_qty(self):
        for rec in self:
            if rec.total_rej_qty < rec.rejection_qty:
                raise UserError('Rejected Quantity should be equal to or greater than the Rlsd Scrap Qty.')
            rec.total_fg_qty = rec.total_production_qty - rec.total_rej_qty

    @api.constrains('total_released_qty')
    def _check_state_status(self):
        for rec in self:
            state = rec.state
            if rec.total_production_qty > rec.total_released_qty and rec.total_released_qty > 0:
                state = 'partially'
            elif rec.total_production_qty == rec.total_released_qty:
                state = 'fully'
            rec.state = state

    def action_confirm(self):
        for rec in self:
            rec.state = 'confirmed'

    def action_hold(self):
        for rec in self:
            if not rec.hold_reason:
                raise UserError('Please enter Hold Reason.')
            rec.hold_status = rec.state
            rec.state = 'hold'

    def action_unhold(self):
        for rec in self:
            rec.state = rec.hold_status

    def unlink(self):
        for rec in self:
            if rec.state not in ['draft']:
                raise UserError(
                    'Sorry, This record delete only in draft state')
        return super().unlink()
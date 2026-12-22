# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, models, fields


class StockLot(models.Model):
    _inherit = 'stock.lot'

    equipment_id = fields.Many2one('mrp.workcenter','Machine')
    mo_id = fields.Many2one('mrp.production', 'Manufacturing Order')
    mo_state = fields.Selection(related="mo_id.state")
    sale_order_id = fields.Many2one('sale.order', string='Sale Order', related='mo_id.sale_order_id', store=True)
    customer_id = fields.Many2one('res.partner','Customer',related='mo_id.sale_order_id.partner_id')
    company_currency_id = fields.Many2one(
        string='Company Currency',
        related='company_id.currency_id', readonly=True,
    )

    operator_ids = fields.Many2many(
        'hr.employee',
        'stock_lot_operator_rel',
        'lot_id',
        'employee_id',
        string="Operators",
        tracking=True
    )

    quality_checker_ids = fields.Many2many(
        'hr.employee',
        'stock_lot_quality_checker_rel',
        'lot_id',
        'employee_id',
        string="Quality Checkers",
        tracking=True
    )

    supervisor_ids = fields.Many2many(
        'hr.employee',
        'stock_lot_supervisor_rel',
        'lot_id',
        'employee_id',
        string="Supervisors",
        tracking=True
    )



    efficiency = fields.Float('Efficiency %',related='mo_id.efficiency',depends=['mo_id.efficiency'], store=True)
    quality_rate = fields.Float('Quality Rate %', related='mo_id.quality_rate',depends=['mo_id.quality_rate'], store=True)
    utilization_index = fields.Float('Utilization Index %', related='mo_id.utilization_index',depends=['mo_id.utilization_index'], store=True)
    oee_rate = fields.Float(string="OEE %", related='mo_id.oee_rate', store=True,depends=['mo_id.oee_rate'],
                            help="Efficiency X Utilization X Quality Rate / 1000000 X 100")

    shift_hours = fields.Float(string="Shift Hours", help="in Hours", default=12.0)
    ok_produced_qty = fields.Integer(string="OK Produced Qty", related='mo_id.ok_produced_fg',depends=['mo_id.ok_produced_fg'], store=1)
    power_consumption = fields.Float('Power Consumption', help="in Units", digits=(16, 2),tracking=True)
    power_consumption_amount = fields.Monetary('Power Con. Amount', compute='_compute_power_consumption', currency_field='company_currency_id',store=True)
    rejected_qty = fields.Integer(string="Rejected Quantity", related="mo_id.total_fg_scrap")
    rejected_qty_rate = fields.Float(string="Rejection Rate", related="mo_id.rejected_qty_rate", depends=['mo_id.rejected_qty_rate'], store=True)
    total_mo_qty = fields.Float(string="Total Produced Quantity", related="mo_id.qty_producing", depends=['mo_id.qty_producing'])
    aupl_product_type = fields.Selection(related="product_id.aupl_product_type")
    shift_type = fields.Selection([('day', 'Day'), ('night', 'Night')], 'Shift Type', tracking=True)
    diesel_consumption = fields.Float('Diesel Consumption', help="in Liter", digits=(16, 2), tracking=True)
    diesel_consumption_amount = fields.Monetary('Diesel Con. Amount', compute='_compute_diesel_consumption',
                                               currency_field='company_currency_id', store=True)
    total_produced_lots = fields.Integer('Total Lots', tracking=True)
    produced_per_lot = fields.Float('Produced Per Lot', digits=(16, 2), compute='compute_produced_per_lot')
    lots_on_hold = fields.Integer('Lots On Hold', tracking=True)
    untraced_qty = fields.Integer('Untraced Qty', related="mo_id.untraced_qty_fg",depends=['mo_id.untraced_qty_fg'])
    casual_labour = fields.Integer('Casual Labour Count')

    @api.depends('total_produced_lots','total_mo_qty')
    def compute_produced_per_lot(self):
        for rec in self:
            if rec.total_produced_lots and rec.total_mo_qty:
                rec.produced_per_lot =  rec.total_mo_qty / rec.total_produced_lots
            else:
                rec.produced_per_lot = 0
    
    @api.depends('diesel_consumption')
    def _compute_diesel_consumption(self):
        diesel_unit_rate = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.diesel_unit_rate')
        for rec in self:
            if rec.diesel_consumption and diesel_unit_rate:
                rec.diesel_consumption_amount = rec.diesel_consumption * float(diesel_unit_rate)
            else:
                rec.diesel_consumption_amount = 0.0
    
    @api.depends('power_consumption')
    def _compute_power_consumption(self):
        power_unit_rate = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.power_unit_rate')
        for rec in self:
            if rec.power_consumption and power_unit_rate:
                rec.power_consumption_amount = rec.power_consumption * float(power_unit_rate)
            else:
                rec.power_consumption_amount = 0.0

    # @api.depends('ok_produced_qty', 'rejected_qty')
    # def _compute_rejection_rate(self):
    #     for rec in self:
    #         if rec.rejected_qty:
    #             rec.rejected_qty_rate = rec.rejected_qty / rec.mo_id.product_qty
    #         else:
    #             rec.rejected_qty = 0

    def _get_lot_display_name(self):
        self.ensure_one()
        name = self.name
        if self.sale_order_id:
            name = f"{name} [{self.sale_order_id.name}]"
        return name

    def name_get(self):
        return [(lot.id, lot._get_lot_display_name()) for lot in self]

    @api.depends('name', 'sale_order_id.name')
    def _compute_display_name(self):
        for lot in self:
            lot.display_name = lot._get_lot_display_name()

    @api.onchange('operator_ids')
    def update_operator_ids_on_workorders(self):
        for lot in self:
            if lot.mo_id and lot.operator_ids:
                for workorder_id in lot.mo_id.workorder_ids:
                    workorder_id.employee_assigned_ids = [(6,0, lot.operator_ids.ids)]

    def load_operators_present(self):
        for rec in self:
            if rec.mo_id and rec.mo_id.product_id.aupl_product_type == 'maintenance':
                attendances = self.env['hr.attendance'].search([
                    ('check_in', '<=', rec.mo_id.date_finished),
                    '|',
                    ('check_out', '>=', rec.mo_id.date_start),
                    ('check_out', '=', False)
                ])
                employee_ids = attendances.mapped('employee_id')
                if employee_ids:
                    rec.operator_ids = [(6,0,employee_ids.ids)]
                    if rec.mo_id.workorder_ids:
                        rec.mo_id.workorder_ids.employee_assigned_ids = [(6,0, employee_ids.ids)]

    # @api.depends('mo_id.workorder_ids')
    # def _compute_utilization_index(self):
    #     for rec in self:
    #         rec.utilization_index = 0
    #         if not rec.mo_id:
    #             continue
    #         avg_util = []
    #         for line in rec.mo_id.workorder_ids:
    #             if line.duration == 0.0 or not line.workcenter_id.resource_calendar_id:
    #                 continue
    #             util = round((line.duration / (line.workcenter_id.resource_calendar_id.hours_per_day * 60.0)) * 100, 2)
    #             avg_util.append(util)
    #         if avg_util:
    #             rec.utilization_index = round(sum(avg_util) / len(avg_util) , 2)

    # @api.depends('mo_id.qty_producing','mo_id.scrap_ids')
    # def _compute_ok_produced_qty(self):
    #     for rec in self:
    #         if rec.mo_id:
    #             mo_id = rec.mo_id
    #             rec.ok_produced_qty = mo_id.qty_producing - sum(
    #                 sc.scrap_qty for sc in mo_id.scrap_ids if sc.product_id == mo_id.product_id and sc.state == 'done')
    #         else:
    #             rec.ok_produced_qty = 0

    # @api.depends('mo_id.qty_producing', 'mo_id.scrap_ids')
    # def compute_untraced_qty(self):
    #    for rec in self:
    #        if rec.mo_id:
    #            mo_id = rec.mo_id
    #            rec.untraced_qty = sum(
    #                sc.scrap_qty for sc in mo_id.scrap_ids if
    #                sc.product_id == mo_id.product_id and sc.scrap_location_id.id == self.env.ref(
    #                    'ks_aupl_custom.stock_location_untraced').id)
    #        else:
    #            rec.untraced_qty = 0

    # @api.depends('mo_id','mo_id.state')
    # def _compute_quality_rate(self):
    #     for rec in self:
    #         if rec.mo_id and rec.mo_id.state == 'done':
    #             avg_util = []
    #             for line in rec.mo_id.workorder_ids:
    #                 if line.duration == 0.0 or line.workcenter_id.available_hours == 0.0:
    #                     continue
    #                 util = round((line.duration / (line.workcenter_id.available_hours * 60.0)) * 100,
    #                              2)
    #                 avg_util.append(util)
    #             if avg_util:
    #                 rec.utilization_index = round(sum(avg_util) / len(avg_util), 2)
    #             else:
    #                 rec.utilization_index = 0.0
    #             target_qty = rec.mo_id.target_qty
    #             if target_qty != 0 and rec.mo_id.qty_producing != 0:
    #                 rec.efficiency = (rec.mo_id.qty_producing / target_qty) * 100
    #             else:
    #                 rec.efficiency = 0
    #
    #             if target_qty != 0 and rec.product_qty != 0:
    #                 rec.quality_rate = (rec.product_qty / target_qty) * 100
    #             else:
    #                 rec.quality_rate = 0
    #         else:
    #             rec.efficiency = 0
    #             rec.quality_rate = 0
    #             rec.utilization_index = 0



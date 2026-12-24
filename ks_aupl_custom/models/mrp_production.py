# -*- coding: utf-8 -*-

from odoo import api, fields, models, _

from odoo.exceptions import ValidationError


class MrpProduction(models.Model):
    """ Manufacturing Orders """
    _inherit = 'mrp.production'

    sale_order_id = fields.Many2one('sale.order', string='Sale Order', compute='_compute_sale_order', store=True)
    sale_order_price_total = fields.Monetary( string='SO Price Total', compute='_compute_sale_order', store=True,groups='ks_aupl_custom.group_mis')
    customer_id = fields.Many2one('res.partner', string='Customer', compute='_compute_sale_order', store=True)
    sale_order_job_type = fields.Selection([('job_work', 'Job Work'), ('self_prod', 'Self Production'), ('mould_mf', 'Mould Manufacturing')],string="SO Job Type",compute='_compute_sale_order',store=True, tracking=3)

    total_sfg_scrap = fields.Integer('Total Scrap SFG', compute='_compute_scrap_sfg',store=True)
    total_fg_scrap = fields.Integer('Total Not Ok Qty', compute='_compute_scrap_sfg',store=True)
    ok_produced_fg = fields.Integer('OK produced FG', compute='_compute_scrap_sfg',store=True)
    untraced_qty_fg = fields.Integer('Untraced Qty', compute='_compute_scrap_sfg',store=True)
    sale_line_id = fields.Many2one('sale.order.line', 'Sale Line', compute='_compute_sale_order',store=True)
    sale_line_unit_price = fields.Float('Sale Unit Price',compute='_compute_sale_order',store=True,groups='ks_aupl_custom.group_mis')
    sale_line_packing_unit_price = fields.Float('Packing Unit Price',compute='_compute_sale_order',store=True,groups='ks_aupl_custom.group_mis')
    sale_line_price_total = fields.Monetary( string='SOL Price Total',currency_field='currency_id', compute='_compute_production_costs', store=True,groups='ks_aupl_custom.group_mis')

    service_color = fields.Many2one('color.color', 'Color')
    active_operation = fields.Many2many('mrp.workorder', string='Active Operation',copy=False, compute="compute_active_workorder_operations")
    grn_qty = fields.Integer('GRN SFG Qty',compute="_compute_grn_qty")
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    raw_material_cost = fields.Monetary(string="Raw Material Cost", currency_field='currency_id',
                                               compute="compute_raw_material_cost",store=True,groups='ks_aupl_custom.group_mis')
    present_employee_ids = fields.Many2many('hr.employee', string="Present Employees",
                                            compute='compute_present_employee', store=True)
    indirect_employee_ids = fields.Many2many(
        'hr.employee',
        'mo_indirect_employee_rel',
        'mo_id',
        'employee_id',
        string="Indirect Employees",
        help="Employees from indirect departments (day shift) whose cost is shared across MOs."
    )
    direct_emp_count = fields.Integer(string='Direct Dept. Emp. count', compute="compute_direct_emp_count")
    indirect_emp_count = fields.Integer(string='Indirect Dept. Emp. count', compute="compute_indirect_emp_count")
    direct_dept_cost = fields.Monetary(string='Direct Dept Cost', compute="compute_present_employee",currency_field='currency_id',store=True,groups='ks_aupl_custom.group_mis')
    indirect_dept_cost = fields.Monetary(string='Indirect Dept Cost', compute="compute_present_employee",currency_field='currency_id',store=True,groups='ks_aupl_custom.group_mis')
    casual_labour = fields.Integer(related='lot_producing_id.casual_labour', depends=['lot_producing_id.casual_labour'], store=True)
    casual_labour_cost = fields.Monetary(string='Casual Labour Cost', compute="compute_present_employee",currency_field='currency_id',store=True,groups='ks_aupl_custom.group_mis')

    labor_cost = fields.Monetary(string="Manpower Cost", compute="_compute_production_costs", currency_field='currency_id',store=True,groups='ks_aupl_custom.group_mis')
    power_unit_rate = fields.Float(string='Power Unit Rate', digits=(16, 2), compute="compute_power_unit_rate", store=True)
    diesel_unit_rate = fields.Float(string='Diesel Unit Rate', digits=(16, 2), compute="compute_diesel_unit_rate", store=True)

    power_consumption = fields.Monetary(string="Power Cost",related='lot_producing_id.power_consumption_amount',
                                        currency_field='currency_id',store=True,groups='ks_aupl_custom.group_mis')
    diesel_consumption = fields.Monetary(string="Diesel Cost",related='lot_producing_id.diesel_consumption_amount',
                                        currency_field='currency_id',store=True,groups='ks_aupl_custom.group_mis')
    scrapped_product_cost = fields.Monetary(string="Scrapped Product Cost", compute="_compute_scrap_sfg",
                                            currency_field='currency_id',store=True,groups='ks_aupl_custom.group_mis')

    shift_type = fields.Selection(string='Shift Type',
                                  related="lot_producing_id.shift_type", store=True)



    # Interest Amount
    interest_amount = fields.Monetary(
        'Interest', currency_field='currency_id', store=True,
        compute="_compute_interest_amount",
        help="Direct from Settings", groups='ks_aupl_custom.group_mis'
    )

    # Misc Expense
    misc_expense_amount = fields.Monetary(
        'Poly/Misc', currency_field='currency_id', store=True,
        compute="_compute_misc_expense_amount",
        help="Produced Qty X SO unit price X Misc% (Settings)", groups='ks_aupl_custom.group_mis'
    )

    # Diwali Bonus
    diwali_bonus_amount = fields.Monetary(
        'Diwali Bonus', currency_field='currency_id', store=True,
        compute="_compute_diwali_bonus_amount",
        help="labour cost X Diwali% (Settings)", groups='ks_aupl_custom.group_mis'
    )

    # Overhead Cost
    overhead_cost = fields.Monetary(
        string="Overhead Cost", currency_field='currency_id', store=True,
        compute="_compute_overhead_cost",
        groups='ks_aupl_custom.group_mis'
    )

    cost_per_unit = fields.Float('Cost Per Unit',compute="_compute_production_costs",help="Total Cost / Produced Qty",
                                 groups='ks_aupl_custom.group_mis',store="True")
    manpower_per_unit = fields.Float('Man Power Per Unit',compute="_compute_production_costs",
                                     store="True",help="Labour cost / Produced Qty",groups='ks_aupl_custom.group_mis')
    total_cost = fields.Monetary(string="Total MO Cost",compute='_compute_production_costs',
                                 store=True, currency_field='currency_id',groups='ks_aupl_custom.group_mis')

    profit_loss = fields.Monetary('Profit/Loss',currency_field='currency_id',compute="_compute_production_costs",
                                  store="True",groups='ks_aupl_custom.group_mis')


    total_produced_lots = fields.Integer(related="lot_producing_id.total_produced_lots")
    produced_per_lot = fields.Float(related="lot_producing_id.produced_per_lot")
    lots_on_hold = fields.Integer(related="lot_producing_id.lots_on_hold")
    im_mo_count = fields.Integer('IM MO count', compute="compute_im_mo")
    sol_id = fields.Many2one('sale.order.line','Sale Line')
    fixture_product_id = fields.Many2one(related="bom_id.fixture_product_id")
    target_qty = fields.Integer(
        string='Target Quantity',
        compute='_compute_target_qty',
        store=True,
        readonly=False,
    )

    # Flag to track if target_qty was manually modified
    is_target_qty_manually_modified = fields.Boolean(
        string='Target Quantity Manually Modified',
        default=False,
        copy=False
    )

    is_unreserved_called = fields.Boolean(copy=False)

    productive_hours = fields.Float(string='Productive Hours', compute='compute_productive_hours', store=True)
    downtime_hours = fields.Float(string='Downtime Hours', compute='compute_downtime_hours', store=True)
    duration_hours = fields.Float(string='Total Duration Hours', compute='compute_duration_hours', store=True)
    expected_target_qty = fields.Float(string='Expected Target Qty',digits=(16, 2),
                                       compute='compute_expected_target_qty',
                                       help="productive hours X production per hours",store=True)
    efficiency = fields.Float(string='Efficiency %', compute='compute_efficiency', store=True,help="Produced Qty / Expected Target")
    quality_rate = fields.Float(string='Quality Rate %', compute='compute_quality_rate', store=True,help="OK qty / Produced Qty")
    rejected_qty_rate = fields.Float(string="Rejection Rate", compute="compute_rejected_qty_rate", store=True,
                                     help="Not OK qty / Produced Qty")
    utilization_index = fields.Float(string="Utilization Index %", compute="compute_utilization_index", store=True,
                                     help="Productive hrs / Total Duration")
    oee_rate = fields.Float(string="OEE %", compute="compute_oee_rate", store=True,
                                     help="Efficiency X Utilization X Quality Rate / 1000000 X 100")

    completed_within_time = fields.Boolean(
        string="Completed Within Time",
        compute="_compute_completed_within_time",
        store=True
    )
    supervisor_id = fields.Many2one('hr.employee',string="Supervisor 1")
    supervisor2_id = fields.Many2one('hr.employee',string="Supervisor 2")

    multiplier = fields.Float(
        string='Multiplier',
        default=1.0,
        digits=(16, 2)
    )

    multiplied_ok_qty = fields.Float(
        string='Multiplied OK Qty',
        compute='_compute_multiplied_ok_qty',
        store=True,
        digits=(16, 0)
    )

    @api.depends('ok_produced_fg', 'multiplier')
    def _compute_multiplied_ok_qty(self):
        for rec in self:
            rec.multiplied_ok_qty = (rec.ok_produced_fg or 0) * (rec.multiplier or 1.0)

    @api.depends('date_start', 'date_finished', 'duration_expected')
    def _compute_completed_within_time(self):
        for rec in self:
            if rec.date_start and rec.date_finished and rec.duration_expected:
                rec.completed_within_time = rec.duration <= rec.duration_expected
            else:
                rec.completed_within_time = False

    def compute_power_unit_rate(self):
        power_unit_rate = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.power_unit_rate')
        for rec in self:
            rec.power_unit_rate = float(power_unit_rate)
    
    def compute_diesel_unit_rate(self):
        diesel_unit_rate = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.diesel_unit_rate')
        for rec in self:
            rec.diesel_unit_rate = float(diesel_unit_rate)
    
    @api.depends('duration')
    def compute_duration_hours(self):
        for record in self:
            duration = 0
            for line in record.workorder_ids.filtered(lambda wo: wo.is_included):
                duration += line.duration
            if duration:
                record.duration_hours = duration / 60
            else:
                record.duration_hours = 0

    @api.depends('workorder_ids.duration')
    def compute_productive_hours(self):
        """Compute the value of the field computed_field."""
        for record in self:
            workorder_lines = record.workorder_ids.filtered(lambda wo: wo.is_included)
            if not workorder_lines:
                record.productive_hours = 0

            productive_hrs = 0.0
            for line in workorder_lines:
                productive_mins = sum(tt.duration for tt in line.time_ids if tt.loss_id.loss_type == 'productive')
                productive_hrs += productive_mins / 60.0 if productive_mins else 0
            record.productive_hours = productive_hrs


    @api.depends('duration_hours', 'productive_hours')
    def compute_downtime_hours(self):
        for record in self:
            if record.duration_hours and record.productive_hours:
                record.downtime_hours = record.duration_hours - record.productive_hours
            else:
                record.downtime_hours = 0

    @api.depends('utilization_index','quality_rate','efficiency')
    def compute_oee_rate(self):
        for record in self:
            if record.utilization_index and record.quality_rate and record.efficiency:
                record.oee_rate = record.utilization_index * record.quality_rate * record.efficiency / 1000000 * 100
            else:
                record.oee_rate = 0.0

    @api.depends('productive_hours', 'duration_hours')
    def compute_utilization_index(self):
        for record in self:
            if record.productive_hours and record.duration_hours:
                record.utilization_index = record.productive_hours / record.duration_hours * 100
            else:
                record.utilization_index = 0.0

    @api.depends('total_fg_scrap', 'qty_producing')
    def compute_rejected_qty_rate(self):
        for record in self:
            if record.total_fg_scrap and record.qty_producing:
                record.rejected_qty_rate = record.total_fg_scrap / record.qty_producing * 100
            else:
                record.rejected_qty_rate = 0.0

    @api.depends('ok_produced_fg','qty_producing')
    def compute_quality_rate(self):
        for record in self:
            if record.ok_produced_fg and record.qty_producing:
                record.quality_rate = record.ok_produced_fg / record.qty_producing * 100
            else:
                record.quality_rate = 0.0

    @api.depends('ok_produced_fg','total_fg_scrap','expected_target_qty')
    def compute_efficiency(self):
        for record in self:
            if (record.ok_produced_fg or record.total_fg_scrap) and record.expected_target_qty:
                record.efficiency = (record.ok_produced_fg + record.total_fg_scrap) / record.expected_target_qty * 100  # Your computation here
            else:
                record.efficiency = 0.0

    @api.depends('productive_hours','bom_id.production_per_hour')
    def compute_expected_target_qty(self):
        for record in self:
            if record.bom_id and record.bom_id.production_per_hour:
                record.expected_target_qty = record.bom_id.production_per_hour * record.productive_hours
            else:
                record.expected_target_qty = 0



    @api.depends('present_employee_ids')
    def compute_direct_emp_count(self):
        for rec in self:
            rec.direct_emp_count = len(rec.present_employee_ids)

    @api.depends('indirect_employee_ids')
    def compute_indirect_emp_count(self):
        for rec in self:
            rec.indirect_emp_count = len(rec.indirect_employee_ids)

    def _get_admin_config_values(self):
        config = self.env['ir.config_parameter'].sudo()
        return {
            'interest': float(config.get_param('ks_aupl_custom.interest_amount_per_shift', 0)),
            'misc_pct': float(config.get_param('ks_aupl_custom.misc_expense_percent', 0)),
            'diwali_pct': float(config.get_param('ks_aupl_custom.diwali_bonus_percent', 0)),
            'overhead_pct': float(config.get_param('ks_aupl_custom.overhead_percent', 0)),
            'daily_wage': float(config.get_param('ks_aupl_custom.daily_wage', 0)),
        }

    @api.depends('state')
    def _compute_interest_amount(self):
        values = self._get_admin_config_values()
        for rec in self:
            rec.interest_amount = values['interest'] if rec.state == 'done' else 0

    @api.depends('state', 'qty_producing','sale_line_unit_price')
    def _compute_misc_expense_amount(self):
        values = self._get_admin_config_values()
        for rec in self:
            rec.misc_expense_amount = (values['misc_pct'] / 100) * (rec.sale_line_unit_price + rec.sale_line_packing_unit_price) * rec.qty_producing if rec.state == 'done' else 0

    @api.depends('state', 'labor_cost')
    def _compute_diwali_bonus_amount(self):
        values = self._get_admin_config_values()
        for rec in self:
            rec.diwali_bonus_amount = (values['diwali_pct'] / 100) * rec.labor_cost if rec.state == 'done' else 0

    @api.depends(
        'state', 'raw_material_cost', 'labor_cost', 'power_consumption',
        'scrapped_product_cost', 'diwali_bonus_amount',
        'misc_expense_amount', 'interest_amount', 'diesel_consumption'
    )
    def _compute_overhead_cost(self):
        values = self._get_admin_config_values()
        for rec in self:
            if rec.state != 'done':
                rec.overhead_cost = 0
            else:
                subtotal = (
                        rec.raw_material_cost + rec.labor_cost + rec.power_consumption +
                        rec.scrapped_product_cost + rec.diwali_bonus_amount +
                        rec.misc_expense_amount + rec.interest_amount + rec.diesel_consumption
                )
                rec.overhead_cost = (values['overhead_pct'] / 100) * subtotal

    @api.depends('move_raw_ids.quantity')
    def compute_raw_material_cost(self):
        for rec in self:
            rec.raw_material_cost = sum(
                move.product_id.uom_id._compute_price(move.product_id.standard_price, move.product_uom) * move.quantity
                for move in rec.move_raw_ids)

    @api.depends('state', 'move_raw_ids', 'present_employee_ids',
                 'qty_producing', 'ok_produced_fg',
                 'sale_line_unit_price', 'sale_line_packing_unit_price',
                 'interest_amount', 'misc_expense_amount', 'diwali_bonus_amount', 'overhead_cost')
    def _compute_production_costs(self):
        for rec in self.sudo():
            if rec.state != 'done':
                rec.total_cost = 0
                rec.cost_per_unit = 0
                rec.manpower_per_unit = 0
                rec.sale_line_price_total = 0
                rec.profit_loss = 0
                return

            rec.total_cost = (rec.raw_material_cost + rec.labor_cost + rec.power_consumption +
                              rec.scrapped_product_cost + rec.diwali_bonus_amount +
                              rec.misc_expense_amount + rec.interest_amount + rec.diesel_consumption +
                              rec.overhead_cost)

            # Cost Per Unit
            rec.cost_per_unit = rec.total_cost / rec.qty_producing if rec.qty_producing else 0

            # Manpower Per Unit
            rec.manpower_per_unit = rec.labor_cost / rec.qty_producing if rec.qty_producing else 0

            # Sale Line Total & Profit/Loss
            rec.sale_line_price_total = (rec.sale_line_unit_price + rec.sale_line_packing_unit_price) * rec.ok_produced_fg
            rec.profit_loss = rec.sale_line_price_total - rec.total_cost

    @api.depends('bom_id', 'product_qty', 'state', 'is_target_qty_manually_modified')
    def _compute_target_qty(self):
        for rec in self:
            # Compute target_qty only if not manually modified or in draft state
            if rec.state in ['draft', 'confirmed']:
                if not rec.is_target_qty_manually_modified:
                    # Automatic computation logic
                    if rec.bom_id and rec.bom_id.production_per_hour != 0 and rec.product_qty:
                        if 12 * rec.bom_id.production_per_hour >= rec.product_qty:
                            rec.target_qty = rec.product_qty
                        else:
                            rec.target_qty = 12 * rec.bom_id.production_per_hour
                    else:
                        rec.target_qty = 0
                # If manually modified in draft, keep the manual value when confirming
                elif rec.state == 'draft':
                    continue
            else:
                # For other states, keep the existing value
                rec.target_qty = rec.target_qty or 0


    @api.depends('workorder_ids.state')
    def compute_active_workorder_operations(self):
        for mo in self:
            if mo.state == 'progress' and mo.workorder_ids:
                active_workorder_ids = mo.workorder_ids.filtered(lambda wo: wo.state == 'progress')
                mo.active_operation = [(6, 0, active_workorder_ids.ids)] if active_workorder_ids else [(5,)]
            else:
                mo.active_operation = [(5,)]

    @api.depends('sol_id')
    def compute_im_mo(self):
        for mo in self:
            im_mrp_ids = self.search([('sol_id', '=', self.sale_line_id.id),('sol_id','!=',False)])
            if im_mrp_ids:
                mo.im_mo_count = len(im_mrp_ids - mo)
            else:
                mo.im_mo_count = 0


    @api.depends('bom_id')
    def _compute_product_qty(self):
        for production in self:
            # added condition that if production has quantity already then continue
            if production.state != 'draft' or production.product_qty:
                continue
            if production.bom_id and production._origin.bom_id != production.bom_id:
                production.product_qty = production.bom_id.product_qty
            elif not production.bom_id:
                production.product_qty = 1.0

    @api.depends('state', 'date_start', 'lot_producing_id.shift_type')
    def compute_present_employee(self):
        for mo_id in self.sudo():
            start = mo_id.date_start
            date_start = start.replace(hour=0, minute=0, second=0)
            date_end = date_start.replace(hour=23, minute=59, second=59)

            shift_type = mo_id.lot_producing_id.shift_type
            hours = mo_id.lot_producing_id.shift_hours or 0
            mo_id.labor_cost = 0

            # Get config
            config = self.env['operation.department.weight'].search([
                ('operation_type_id', '=', mo_id.picking_type_id.id)
            ], limit=1)

            if not config:
                mo_id.present_employee_ids = False
                continue

            # INDIRECT employees — day shift only
            indirect_attendance = self.env['hr.attendance'].sudo().search([
                ('check_in', '>=', date_start),
                ('check_in', '<=', date_end),
                ('shift', '=', 'day')
            ])
            indirect_employees = indirect_attendance.filtered(
                lambda att: att.employee_id.department_id.id in config.indirect_dept_ids.ids
            ).mapped('employee_id')

            # DIRECT employees — current shift
            direct_attendance = self.env['hr.attendance'].sudo().search([
                ('check_in', '>=', date_start),
                ('check_in', '<=', date_end),
                ('shift', '=', shift_type)
            ])
            direct_employees = direct_attendance.filtered(
                lambda att: att.employee_id.department_id.id in config.direct_dept_ids.ids
            ).mapped('employee_id')

            # Combine present employees
            mo_id.present_employee_ids = direct_employees.ids

            # ========== Cost Calculation ==========

            # Find all MOs on same date + operation + shift
            mo_count_shift = self.search_count([
                ('date_start', '>=', date_start),
                ('date_start', '<=', date_end),
                ('picking_type_id', '=', mo_id.picking_type_id.id),
                ('lot_producing_id.shift_type', '=', mo_id.shift_type),
                ('state', 'in', ['done'])
            ]) or 1
            all_mo_count_for_indirect = self.search_count([
                ('date_start', '>=', date_start),
                ('date_start', '<=', date_end),
                ('state', 'in', ['done'])
            ]) or 1

            labour_cost = 0

            # Direct Cost (split)
            if direct_employees:
                direct_cost = sum(emp.contract_id.hourly_rate * hours for emp in direct_employees)
                labour_cost += direct_cost / mo_count_shift
                mo_id.direct_dept_cost = labour_cost

            # Indirect Cost (split)
            if indirect_employees:
                mo_id.indirect_employee_ids = indirect_employees.ids
                indirect_cost = sum(
                    emp.contract_id.hourly_rate * hours * (config.indirect_weight_percent / 100)
                    for emp in indirect_employees
                )
                indirect_cost = indirect_cost / all_mo_count_for_indirect
                labour_cost += indirect_cost
                mo_id.indirect_dept_cost = indirect_cost

            if mo_id.lot_producing_id and mo_id.lot_producing_id.casual_labour:
                values = self._get_admin_config_values()
                mo_id.casual_labour_cost = mo_id.lot_producing_id.casual_labour * values['daily_wage']
                labour_cost += mo_id.casual_labour_cost

            mo_id.labor_cost = labour_cost

    @api.onchange('lot_producing_id')
    def update_mo_on_lot(self):
        for mo in self:
            if mo.lot_producing_id:
                mo.lot_producing_id.mo_id = mo.id

    def write(self, vals):
        # Track manual modifications to target_qty
        if 'target_qty' in vals:
            vals['is_target_qty_manually_modified'] = True
        res = super().write(vals)
        for rec in self:
            if vals.get('lot_producing_id'):
                rec.lot_producing_id.mo_id = rec.id
        return res

    @api.depends('scrap_count', 'scrap_ids', 'qty_producing')
    def _compute_scrap_sfg(self):
        for mo in self.sudo():
            move_raw_ids = mo.move_raw_ids
            total_scrap_sfg = 0
            total_fg_scrap = 0
            untraced_qty_fg = 0

            # Safe handling of external ID reference
            stock_location_untraced = self.env.ref('ks_aupl_custom.stock_location_untraced', False)
            # Create a mapping of products to raw move lines for better performance
            raw_lines_by_product = {line.product_id: line for line in move_raw_ids}
            for scrap_line in mo.scrap_ids.filtered(lambda sc: sc.state == 'done'):
                if scrap_line.product_id == mo.product_id and scrap_line.scrap_location_id != stock_location_untraced:
                    total_fg_scrap += scrap_line.scrap_qty
                if scrap_line.product_id == mo.product_id and scrap_line.scrap_location_id == stock_location_untraced:
                    untraced_qty_fg += scrap_line.scrap_qty
                if scrap_line.product_id != mo.product_id and scrap_line.product_id.is_sfg:
                    total_scrap_sfg += scrap_line.scrap_qty

                # Get the matching raw move line
                component_line = raw_lines_by_product.get(scrap_line.product_id)
                if component_line:
                    component_line.scrap_quantity = scrap_line.scrap_qty

            mo.total_sfg_scrap = total_scrap_sfg
            mo.total_fg_scrap = total_fg_scrap
            mo.untraced_qty_fg = untraced_qty_fg
            
            # Calculate the produced FG
            ok_fg = mo.qty_producing - (total_fg_scrap + untraced_qty_fg)
            mo.ok_produced_fg = ok_fg

            # If there was FG scrap, calculate the cost
            if total_fg_scrap:
                if mo.product_id.standard_price:
                    mo.scrapped_product_cost = total_fg_scrap * mo.product_id.standard_price
                else:
                    mo.scrapped_product_cost = 0


    @api.depends('origin','state')
    def _compute_sale_order(self):
        for production in self.sudo():
            sale_order = self.env['sale.order'].search([('name', '=', production.origin)], limit=1)
            if not sale_order:
                mrp_production_ids = production._get_sources()
                sale_order = mrp_production_ids.mapped('sale_order_id')
            if sale_order:
                production.sale_order_id = sale_order.id
                production.sale_order_price_total = sale_order.amount_total
                production.customer_id = sale_order.partner_id.id
                production.sale_order_job_type = sale_order.job_type
                sale_line = sale_order.order_line.filtered(lambda line: line.product_id == production.product_id)
                if sale_line and len(sale_line) == 1:
                    production.sale_line_id = sale_line.id
                    production.sale_line_unit_price = sale_line.price_unit
                    packing_charge = self.env['packing.charges'].search(
                        [('customer_id', '=', sale_order.partner_id.id), ('product_id', '=', sale_line.product_template_id.id)],
                        limit=1)
                    production.sale_line_packing_unit_price = packing_charge.packing_unit_price if packing_charge else 0
                else:
                    production.sale_line_unit_price = production.product_id.lst_price or production.product_id.product_tmpl_id.list_price
            else:
                production.sale_order_id = False
                production.sale_order_price_total = 0
                production.customer_id = False
                production.sale_order_job_type = False
                production.sale_line_id = False
                production.sale_line_unit_price = production.product_id.lst_price or production.product_id.product_tmpl_id.list_price
                production.sale_line_packing_unit_price = 0

    def _compute_grn_qty(self):
        for rec in self:
            rec.grn_qty = 0
            if rec.sale_order_id and rec.sale_order_id.job_type == 'job_work':
                picking_ids  = self.sale_order_id.picking_ids
                for picking in picking_ids:
                    if picking.state == 'done' and picking.picking_type_code == 'internal' and not any([picking.location_dest_id.is_hold_location,
                                                                                                        picking.location_dest_id.is_rejection_location,
                                                                                                        picking.location_dest_id.is_quality_location]):
                        for line in picking.move_ids_without_package:
                            rec.grn_qty += line.quantity if rec.product_tmpl_id.linked_sfg_id and rec.product_tmpl_id.linked_sfg_id.product_variant_id.id == line.product_id.id else 0
                    else:
                        rec.grn_qty += 0
            else:
                rec.grn_qty += 0

    def create(self, vals_list):
        """
        This code skips the creation of MO for SFG product by checking if the parent MO is job work type
        """
        # Define function to skip MO based on the origin
        # def skip_mo(origin):
        #     res_mo = self.env['mrp.production'].search([('name', '=', origin)], limit=1)
        #     return res_mo and res_mo.sale_order_job_type == 'job_work'

        # def load_bom(origin):
        #     so = self.env['sale.order'].search([('name','=',origin)])
        #     return so and so.job_type == 'mould_mf'

        # Define function to set BOM and related fields
        def set_bom(create_val,mo_product):
            if create_val.get('product_id') and not create_val.get('bom_id'):
                # mo_product = self.env['product.product'].browse(int(create_val['product_id']))
                boms_by_product = self.env['mrp.bom'].with_context(active_test=True)._bom_find(mo_product)
                product_bom_id = boms_by_product.get(mo_product)
                if product_bom_id:
                    create_val['bom_id'] = product_bom_id.id
                    if product_bom_id.picking_type_id:
                        create_val.update({
                            'picking_type_id': product_bom_id.picking_type_id.id,
                            'location_src_id': product_bom_id.picking_type_id.default_location_src_id.id,
                            'location_dest_id': product_bom_id.picking_type_id.default_location_dest_id.id
                        })

        # This is to skip second MO
        if isinstance(vals_list, dict):
            mo_product = self.env['product.product'].browse(int(vals_list['product_id']))
            if mo_product.is_mould or mo_product.is_sfg or mo_product.aupl_product_type in ['fixture']:
                set_bom(vals_list,mo_product)
            # if vals_list.get('origin') and skip_mo(vals_list.get('origin')):
            #     return self
        else:
            for vals in vals_list:
                mo_product = self.env['product.product'].browse(int(vals['product_id']))
                if mo_product.is_mould or mo_product.is_sfg or mo_product.aupl_product_type in ['fixture']:
                    set_bom(vals,mo_product)
                # if vals.get('origin') and skip_mo(vals.get('origin')):
                #     return self

        # Proceed with record creation
        res = super().create(vals_list)

        # Post creation processing
        # for record in res:
        #     if record.product_tracking not in ('none', 'False'):
        #         record.action_generate_serial()
        #
        #     if record.lot_producing_id:
        #         if record.sale_order_id:
        #             record.lot_producing_id.customer_id = record.sale_order_id.partner_id.id
        #         record.lot_producing_id.mo_id = record.id

        return res

    def button_scrap(self):
        self.ensure_one()
        res = super(MrpProduction,self).button_scrap()
        reject_id = None
        if self.picking_type_id.default_reject_location_id:
            reject_id = self.picking_type_id.default_reject_location_id.id
        if self.state == 'done' and self.lot_producing_id:
            res['context'].update({
                'make_readonly': self.state == 'done',
                'default_fields_visible': self.state == 'done',
                'default_scrap_location_id': reject_id if reject_id else None
            })
        return res

    def button_mark_done(self):
        for mo in self:
            if any(wo.state not in ['done','cancel'] for wo in mo.workorder_ids):
                raise ValidationError(_("Before closing MO please complete all workorders"))
            # Commented this because we will be using stock_no_negative module
            if mo.state in ['draft','confirmed'] and mo.reservation_state != 'assigned' and mo.components_availability_state in ('late', 'unavailable'):
                raise ValidationError(_("Can not produce as components are not available"))

            # if mo.product_id.tracking in ['serial','lot']:
            #     mo.action_generate_serial()
            #     if mo.lot_producing_id:
            #         mo.lot_producing_id.mo_id = mo.id
            #         if mo.sale_order_id:
            #             mo.lot_producing_id.customer_id = mo.sale_order_id.partner_id.id

            # elif mo.reservation_state != 'assigned':
            #     raise ValidationError(_("Can not produce as components are not Reserved for this MO"))
            # if mo.lot_producing_id and (not mo.lot_producing_id.shift_type or not mo.lot_producing_id.operator_ids or not mo.lot_producing_id.supervisor_ids or not mo.lot_producing_id.quality_checker_ids):
            #     raise ValidationError(_("Please select Shift type, Operators, Supervisor and Quality Checker"))

            # if mo.lot_producing_id and not any([mo.lot_producing_id.power_consumption, mo.lot_producing_id.total_produced_lots]):
            #     raise ValidationError(_("Please Add Power Consumption and Total Lots"))
            # if mo.lot_producing_id and mo.sale_order_job_type == 'job_work':
            #     mo.finished_move_line_ids.owner_id = mo.sale_order_id.partner_id.id if mo.sale_order_id else None
        res = super(MrpProduction, self).button_mark_done()
        return res
        

    def action_view_mrp_production_im(self):
        im_mrp_ids = self.search([('sol_id','=',self.sale_line_id.id),('sol_id','!=',False)])
        if im_mrp_ids:
            all_mo_ids = (im_mrp_ids - self).ids
            ctx = {
                'create': False ,
            }
            return {
                'type': 'ir.actions.act_window',
                'name': 'IM Production',
                'view_mode': 'tree,form',
                'res_model': 'mrp.production',
                'context': ctx,
                'domain': [('id', 'in', all_mo_ids)],
            }
        return None

    def action_cancel(self):
        admin_group = self.env.user.has_group('base.group_system')
        account_group = self.env.user.has_group('account.group_account_manager')

        if not (admin_group or account_group):  # User has NEITHER group
            raise ValidationError('To cancel Manufacturing Order please contact admin.')

        res = super().action_cancel()
        return res
    
    def action_generate_serial(self):
        res = super().action_generate_serial()
        for rec in self:
            if rec.lot_producing_id:
                rec.lot_producing_id.mo_id = rec.id
                rec.lot_producing_id.name = rec.name
        return res

class ChangeProductionQty(models.TransientModel):
    _inherit = "change.production.qty"

    def change_prod_qty(self):
        mo_checks = self.env['mrp.production'].search([
            ('id','=',self._context.get('default_mo_id'))
        ])
        mo_checks.do_unreserve()
        super(ChangeProductionQty, self).change_prod_qty()
        done_checks = self.env['mrp.production'].search([
            ('id','=',self._context.get('default_mo_id'))
        ])
        if done_checks:
            if (self.product_qty / done_checks.bom_id.production_per_hour) < 12.0:
                done_checks.lot_producing_id.shift_hours = (self.product_qty / done_checks.bom_id.production_per_hour)
                done_checks.qty_producing = done_checks.lot_producing_id.shift_hours * done_checks.bom_id.production_per_hour
            elif (self.product_qty / done_checks.bom_id.production_per_hour) >= 12.0:
                done_checks.lot_producing_id.shift_hours = 12.0
                done_checks.qty_producing = done_checks.lot_producing_id.shift_hours * done_checks.bom_id.production_per_hour
        done_checks.action_set_request_serial_no()  
          
class MrpProductionBackorder(models.TransientModel):
    _inherit = 'mrp.production.backorder'

    def action_backorder(self):
        res = super(MrpProductionBackorder, self).action_backorder()
        mo_id = self.env['mrp.production'].sudo().browse(res.get('res_id')).exists()
        if mo_id.product_id.tracking in ['serial', 'lot']:
            mo_id.action_generate_serial()
            if mo_id.lot_producing_id:
                mo_id.lot_producing_id.mo_id = mo_id.id
                if mo_id.sale_order_id:
                    mo_id.lot_producing_id.customer_id = mo_id.sale_order_id.partner_id.id
        return res

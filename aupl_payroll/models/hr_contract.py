from odoo import api, models, fields
from datetime import datetime, date, time
from markupsafe import Markup
from odoo.exceptions import ValidationError


class EmployeeWeekOff(models.Model):
    _name = 'employee.week.off'
    _description = 'Employee Week Off'
    _order = 'date_from desc, id desc'

    contract_id = fields.Many2one('hr.contract', string='Contract', required=True, ondelete='cascade')
    date_from = fields.Date(string='Date From', required=True)
    weekly_off = fields.Selection([
        ('0', 'Monday'),
        ('1', 'Tuesday'),
        ('2', 'Wednesday'),
        ('3', 'Thursday'),
        ('4', 'Friday'),
        ('5', 'Saturday'),
        ('6', 'Sunday')
    ], string='Week Off', required=True)
    sec_weekly_off = fields.Selection([
        ('0', 'Monday'),
        ('1', 'Tuesday'),
        ('2', 'Wednesday'),
        ('3', 'Thursday'),
        ('4', 'Friday'),
        ('5', 'Saturday'),
        ('6', 'Sunday')
    ], string='2nd Week Off')

    @api.constrains('date_from', 'contract_id')
    def _check_date_validations(self):
        for record in self:
            # Check if date_from is not in the future
            # if record.date_from > date.today():
            #     raise ValidationError("Week off date cannot be in the future.")
            
            # Check if date_from is not before contract start date
            if record.date_from < record.contract_id.date_start:
                raise ValidationError("Week off date cannot be before contract start date.")
            
            # Check for overlapping dates
            existing_records = self.search([
                ('contract_id', '=', record.contract_id.id),
                ('id', '!=', record.id),
                ('date_from', '>', record.date_from),
            ], order='date_from desc', limit=1)
            
            if existing_records:
                raise ValidationError(f"Another week off record already exists from {existing_records.date_from} of {existing_records.contract_id.employee_id.display_name}.")

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            message = f"Week off changed to {dict(record._fields['weekly_off'].selection).get(record.weekly_off)}"
            if record.sec_weekly_off:
                message += f" and 2nd week off to {dict(record._fields['sec_weekly_off'].selection).get(record.sec_weekly_off)}"
            message += f" starting from {record.date_from}"
            record.contract_id.message_post(body=message)
        return records

    def write(self, vals):
        for record in self:
            old_weekly_off = record.weekly_off
            old_sec_weekly_off = record.sec_weekly_off
            old_date_from = record.date_from
            
            super(EmployeeWeekOff, record).write(vals)
            
            if 'weekly_off' in vals or 'sec_weekly_off' in vals or 'date_from' in vals:
                new_weekly_off = record.weekly_off
                new_sec_weekly_off = record.sec_weekly_off
                new_date_from = record.date_from
                if old_weekly_off != new_weekly_off or old_sec_weekly_off != new_sec_weekly_off or old_date_from != new_date_from:
                    message = f"Week off updated from {dict(record._fields['weekly_off'].selection).get(old_weekly_off)}"
                    if old_sec_weekly_off:
                        message += f" and 2nd week off from {dict(record._fields['sec_weekly_off'].selection).get(old_sec_weekly_off)}"
                    message += f" to {dict(record._fields['weekly_off'].selection).get(new_weekly_off)}"
                    if new_sec_weekly_off:
                        message += f" and 2nd week off to {dict(record._fields['sec_weekly_off'].selection).get(new_sec_weekly_off)}"
                    message += f" starting from {new_date_from}"
                    record.contract_id.message_post(body=message)
        return True

    def unlink(self):
        for record in self:
            message = f"Week off record deleted: {dict(record._fields['weekly_off'].selection).get(record.weekly_off)}"
            if record.sec_weekly_off:
                message += f" and 2nd week off: {dict(record._fields['sec_weekly_off'].selection).get(record.sec_weekly_off)}"
            message += f" starting from {record.date_from}"
            record.contract_id.message_post(body=message)
        return super().unlink()


class HrContract(models.Model):

    _inherit = 'hr.contract'

    is_pf_applicable = fields.Boolean(string='PF Applicable?',tracking=True)
    is_overtime_applicable = fields.Boolean(string='OT Applicable?', help="Overtime Applicable?",tracking=True)
    is_prof_tax_applicable = fields.Boolean(string='PT Applicable?', help="Profession Tax Applicable?",tracking=True)
    on_record_salary = fields.Float(string='On Record Salary',tracking=True)
    duty_hours = fields.Float(string='Duty Hours',tracking=True)
    ot_after_hours = fields.Float(string='OT After Hours',tracking=True)
    weekly_off = fields.Selection([
        ('0', 'Monday'),
        ('1', 'Tuesday'),
        ('2', 'Wednesday'),
        ('3', 'Thursday'),
        ('4', 'Friday'),
        ('5', 'Saturday'),
        ('6', 'Sunday')
        ], string='Week Off', default='0', required=True, tracking=True)
    sec_weekly_off = fields.Selection([
        ('0', 'Monday'),
        ('1', 'Tuesday'),
        ('2', 'Wednesday'),
        ('3', 'Thursday'),
        ('4', 'Friday'),
        ('5', 'Saturday'),
        ('6', 'Sunday')
    ], string='2nd Week Off', tracking=True)

    temp_weekly_off = fields.Char('Temporary Weekly off', tracking=True)
    temp_sec_weekly_off = fields.Char('Temporary 2nd Weekly off', tracking=True)

    security = fields.Float('Security', tracking=True)
    conveyance_allowance = fields.Float('Conveyance Allowance', tracking=True)
    other_allowance = fields.Float('Other Allowance', tracking=True)
    house_rent_allowance = fields.Float('House Rent Allowance', tracking=True)
    bonus_deduction = fields.Float('Bonus Deduction', tracking=True)
    insurance_deduction = fields.Float('Insurance %', tracking=True)

    salary_type = fields.Selection([('regular_pay', 'Regular Pay'), ('ctc', 'CTC'),('contractor', 'Contractor')],
                                   string='Salary Type',tracking=True)
    bonus_repayment_type = fields.Selection([('yearly', 'Yearly'), ('quarterly', 'Quarterly')],string="Bonus Repayment Type", tracking=True)

    shift_one = fields.Many2one('planning.slot.template', string='Shift One', tracking=True)
    shift_two = fields.Many2one('planning.slot.template', string='Shift Two', tracking=True)

    last_assigned_shift = fields.Many2one('planning.slot.template', string='Last Assigned shift', tracking=True)
    last_week_count = fields.Integer('Last week count', tracking=True)
    old_month_salary = fields.Monetary('Old Monthly Salary',tracking=True)
    new_month_salary = fields.Monetary('New Monthly Salary',tracking=True)
    annual_compensation = fields.Monetary('Annual Compensation',compute='_compute_annual_compensation')

    category_ids = fields.Many2many(related='employee_id.category_ids')
    old_weekly_off = fields.Selection([
        ('0', 'Monday'),
        ('1', 'Tuesday'),
        ('2', 'Wednesday'),
        ('3', 'Thursday'),
        ('4', 'Friday'),
        ('5', 'Saturday'),
        ('6', 'Sunday')
    ], string='Old Week Off', tracking=True)

    total_rate = fields.Float('Total Rate',digits="(16,2)",compute="compute_total_rate")
    salary_mode = fields.Selection([('bank', 'Bank'),('cash', 'Cash')],'Salary Mode',tracking=True)
    aupl_employee_type = fields.Selection(related='employee_id.aupl_employee_type', string="Employee Type")

    week_off_ids = fields.One2many('employee.week.off', 'contract_id', string='Week Off History')
    is_lwf_applicable = fields.Boolean('LWF Applicable', tracking=True)

    increment_letter = fields.Html('Increment Letter', compute='_compute_increment_letter', store=True,
                                   groups='aupl_payroll.show_employee_document')
    hourly_rate = fields.Float('Hourly Rate', digits=(4, 2), compute="compute_hourly_rate")
    esic_reg_date = fields.Date('ESIC Reg. Date',groups='hr.group_hr_user', tracking=True)


    @api.depends('wage','house_rent_allowance','conveyance_allowance','other_allowance','l10n_in_leave_allowance', 'l10n_in_medical_insurance')
    def compute_total_rate(self):
        for rec in self:
            rec.total_rate = rec.wage + rec.house_rent_allowance + rec.conveyance_allowance + rec.other_allowance + rec.l10n_in_leave_allowance +  rec.l10n_in_medical_insurance

    actual_salary_rate = fields.Float('Actual Salary Rate', digits=(16,2), tracking=True)
    difference_in_salary = fields.Float('Difference',digits=(16,2),compute="compute_difference")

    @api.depends('actual_salary_rate', 'duty_hours')
    def compute_hourly_rate(self):
        for rec in self:
            rec.hourly_rate = rec.actual_salary_rate / 30 / rec.duty_hours if rec.actual_salary_rate and rec.duty_hours else 0

    @api.depends('actual_salary_rate','total_rate')
    def compute_difference(self):
        for rec in self:
            rec.difference_in_salary = rec.actual_salary_rate - rec.total_rate

    @api.constrains('salary_mode', 'employee_id')
    def _check_bank_account_for_bank_salary(self):
        for contract in self:
            if contract.salary_mode == 'bank' and not contract.employee_id.bank_account_id:
                raise ValidationError(
                    "Employee %s must have a bank account linked when salary mode is set to 'Bank'."
                    % contract.employee_id.name
                )


    @api.depends('new_month_salary','old_month_salary','employee_id','date_start')
    def _compute_increment_letter(self):
        increment_template = self.env.ref('aupl_payroll.employee_increment_letter')
        rendered_html = increment_template._render_field('body_html', [self.id])[self.id]
        self.increment_letter = rendered_html

    def refresh_compute(self):
        self._compute_increment_letter()

    def print_letter(self):
        self.message_post(body="Increment letter downloaded.")
        return self.env.ref('aupl_payroll.action_report_aupl_increment_letter_print').report_action(self)

    @api.onchange('date_start')
    def _onchange_dates(self):
        if self.date_start:
            date_generated_from_to = datetime(self.date_start.year, self.date_start.month, self.date_start.day, hour=0,
                                              second=0, minute=0, microsecond=0)
            self.date_generated_from = date_generated_from_to
            self.date_generated_to = date_generated_from_to

    def reset_week_off(self, reset_from=None):
        reset_from = reset_from or date.today()
        for contract in self:
            # Get the second most recent week off record
            week_off_records = self.env['employee.week.off'].search([
                ('contract_id', '=', contract.id)
            ], limit=2)
            
            if len(week_off_records) > 1:
                # Use values from the second most recent record
                previous_record = week_off_records[1]
                self.env['employee.week.off'].create({
                    'contract_id': contract.id,
                    'date_from': reset_from,
                    'weekly_off': previous_record.weekly_off,
                    'sec_weekly_off': previous_record.sec_weekly_off
                })
            else:
                # If no previous records exist, use contract's default values
                self.env['employee.week.off'].create({
                    'contract_id': contract.id,
                    'date_from': reset_from,
                    'weekly_off': contract.weekly_off,
                    'sec_weekly_off': contract.sec_weekly_off
                })

    @api.depends(
        'house_rent_allowance',
        'l10n_in_medical_insurance',
        'conveyance_allowance',
        'other_allowance',
        'l10n_in_leave_allowance',
        'wage'
    )
    def _compute_annual_compensation(self):
        """
        Computes and updates the annual compensation for each record by summing 
        monthly components: HRA, medical insurance, conveyance, other allowances, 
        leave allowance, and wage, then multiplying by 12 to get annual compensation.
        """
        for rec in self:
            hra = rec.house_rent_allowance
            medical_insurance = rec.l10n_in_medical_insurance
            conveyance_allowance = rec.conveyance_allowance
            other_allowance = rec.other_allowance
            leave_allowance = rec.l10n_in_leave_allowance
            wage = rec.wage
            monthly_compensation = hra+medical_insurance+conveyance_allowance+other_allowance+leave_allowance+wage
            annual_compensation = monthly_compensation * 12
            rec.annual_compensation = annual_compensation

    def get_week_off_for_date(self, check_date=None):
        """
        Returns the week offs for the given date
        :param check_date: date to check for week off (defaults to current date if not provided)
        :return: tuple of (weekly_off, sec_weekly_off) or (weekly_off, False) if no week off found
        """
        self.ensure_one()
        if not check_date:
            check_date = date.today()
            
        week_off = self.env['employee.week.off'].search([
            ('contract_id', '=', self.id),
            ('date_from', '<=', check_date)
        ], order='date_from desc', limit=1)
        
        if week_off:
            return {'weekly_off':week_off.weekly_off, 'sec_weekly_off':week_off.sec_weekly_off}
        return {'weekly_off':self.weekly_off, 'sec_weekly_off':self.sec_weekly_off}   # Return default weekly offs if no specific record found

    @api.model
    def create(self, vals):
        contract = super().create(vals)
        contract._create_default_week_off()
        return contract

    def write(self, vals):
        res = super().write(vals)
        self._create_default_week_off()
        return res

    def _create_default_week_off(self):
        for contract in self:
            if contract.weekly_off and not contract.week_off_ids:
                self.env['employee.week.off'].create({
                    'contract_id': contract.id,
                    'weekly_off': contract.weekly_off,
                    'sec_weekly_off': contract.sec_weekly_off,
                    'date_from': contract.date_start
                })

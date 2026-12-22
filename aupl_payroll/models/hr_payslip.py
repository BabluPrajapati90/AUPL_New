import logging
from calendar import monthrange
from math import floor, ceil

import pytz

from odoo import api, models, fields, _
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
_logger = logging.getLogger(__name__)
from num2words import num2words

class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    public_holiday_count = fields.Integer(string='Public Holiday Count', compute='_compute_leaves_count')
    employee_leave_count = fields.Float(string='Total Leaves', compute='_compute_leaves_count')
    paid_leave_count = fields.Float(string='Paid Leaves', compute='_compute_leaves_count',
                                    help="Leave days marked as paid. These are treated as working days and excluded from weekly-off penalty logic.")
    unpaid_leave_count = fields.Float(string='Unpaid Leaves', compute='_compute_leaves_count',
                                      help="Leave days that are not paid (Total Leaves - Paid Leaves).")
    weekly_off_count = fields.Integer(string='Weekly Off Count', compute='_compute_leaves_count')
    working_days = fields.Float(string="Working Days", compute='_compute_leaves_count')
    overtime_hrs = fields.Float(string="Overtime Hours", compute='_compute_leaves_count')
    adjusted_days = fields.Integer('Adjusted Days')
    employee_domain = fields.Char(string="Domain", compute='_compute_employee_domain')
    penalty_week_offs = fields.Char(string="Penalty Week Off")
    salary_mode = fields.Selection(related="contract_id.salary_mode",depends=['contract_id.salary_mode'],store=True)
    aupl_employee_type = fields.Selection(related='employee_id.aupl_employee_type', store=True, string='AUPL Employee Type')
    total_days = fields.Float(string='Total Days',compute='_compute_leaves_count')
    days_in_month = fields.Integer(string='Days in Month', compute="compute_days_in_month", store=True)
    ot_line_count = fields.Integer(compute="compute_ot_line")
    leave_count = fields.Integer(string='Leave Records', compute='_compute_leave_count')
    company_id = fields.Many2one('res.company', 'Company', required=True,
        default=lambda self: self.env.company)
    cash_pay = fields.Monetary(string="Cash Wage", compute='_compute_cash_pay', store=True)
    incentive = fields.Monetary(compute='_compute_cash_pay', store=True)
    deduction = fields.Monetary(compute='_compute_cash_pay', store=True)
    other_deduction = fields.Monetary(compute='_compute_cash_pay', store=True)
    employer_lwf = fields.Monetary(compute='_compute_cash_pay', store=True)
    lwf = fields.Monetary(compute='_compute_cash_pay', store=True)
    employer_pf = fields.Monetary(compute='_compute_cash_pay', store=True)
    pf = fields.Monetary(compute='_compute_cash_pay', store=True)
    esic = fields.Monetary(compute='_compute_cash_pay', store=True)
    employer_esic = fields.Monetary(compute='_compute_cash_pay', store=True)
    security_ded = fields.Monetary(compute='_compute_cash_pay', store=True)
    advance_bank = fields.Monetary(compute='_compute_cash_pay', store=True)
    advance_cash = fields.Monetary(compute='_compute_cash_pay', store=True)
    bonus_ded = fields.Monetary(compute='_compute_cash_pay', store=True)
    gratuity_ded = fields.Monetary(compute='_compute_cash_pay', store=True)
    insurance_ded = fields.Monetary(compute='_compute_cash_pay', store=True)
    reimbursement = fields.Monetary(compute='_compute_cash_pay', store=True)
    total_gross = fields.Monetary(compute='_compute_cash_pay', store=True)
    deduction_ids = fields.One2many('hr.deduction', 'payslip_id', string="Deductions")

    def _calculate_total_days_for_period(self, date_from, date_to):
        """ Helper to calculate working + weekoff + holiday days for a specific date range. """
        self.ensure_one()
        employee = self.employee_id
        contract = self.contract_id
        tz = self.env.user.tz or 'Asia/Kolkata'
        timezone = pytz.timezone(tz)

        # Respect DOJ and Relieving Date
        eff_from = date_from
        if employee.doj and eff_from < employee.doj:
            eff_from = employee.doj
        eff_to = date_to
        if employee.relieving_date and eff_to > employee.relieving_date:
            eff_to = employee.relieving_date

        if eff_from > eff_to:
            return 0

        # Convert to local dates if needed (matches _compute_leaves_count logic)
        eff_from_dt = fields.Datetime.from_string(eff_from).astimezone(timezone).date() if isinstance(eff_from, (str, date)) else eff_from
        eff_to_dt = fields.Datetime.from_string(eff_to).astimezone(timezone).date() if isinstance(eff_to, (str, date)) else eff_to

        working_days = employee.get_working_days(eff_from, eff_to)
        if not working_days:
            return 0

        # Holidays (exclude any leave day from public-holiday double-counting;
        # paid leaves are already counted as working days below)
        leave_count_dates = employee.get_employee_leave_dates(eff_from_dt, eff_to_dt)
        public_holidays = self.env['resource.calendar.leaves'].get_public_holidays(eff_from_dt, eff_to_dt)
        holiday_count = len([dt for dt in public_holidays if dt not in leave_count_dates])

        # Weekly Off
        weekly_off_days = employee.get_weekly_off_dates(eff_from_dt, eff_to_dt)
        weekly_off_count = len(weekly_off_days)

        # Penalty Deduction (based on FULL month unpaid leaves cached on payslip)
        unpaid_leave_count = max(0.0, self.employee_leave_count - self.paid_leave_count)
        weekly_off_policy = self.env['weekly.off.policy'].search([
            ('leave_count_from', '<=', unpaid_leave_count),
            ('leave_count_to', '>=', unpaid_leave_count)
        ], limit=1)

        penalty_dates = []
        if weekly_off_policy.weekly_off_deducted:
            # Check how many of the monthly penalty days fall in this sub-period
            full_period_wo = employee.get_weekly_off_dates(
                fields.Datetime.from_string(self.date_from).astimezone(timezone).date(),
                fields.Datetime.from_string(self.date_to).astimezone(timezone).date()
            )
            penalty_dates = full_period_wo[-weekly_off_policy.weekly_off_deducted:]
            penalty_in_period = len([d for d in penalty_dates if eff_from_dt <= d <= eff_to_dt])
            weekly_off_count = max(0, weekly_off_count - penalty_in_period)

        # A paid half-day leave on a weekly off pays only the 0.5 leave
        # (already in working_days) instead of a full weekly-off day.
        half_leave_week_offs = employee.get_paid_half_leave_weekly_off_fractions(eff_from_dt, eff_to_dt)
        half_leave_payable_offs = [d for d in half_leave_week_offs
                                   if d not in penalty_dates and eff_from_dt <= d <= eff_to_dt]
        if half_leave_payable_offs:
            weekly_off_count = max(0, weekly_off_count - len(half_leave_payable_offs))

        # OT-based weekoff deduction
        week_off_to_deduct = employee.get_week_off_deduction(eff_from, eff_to)
        if week_off_to_deduct and contract.is_overtime_applicable:
            weekly_off_count -= week_off_to_deduct

        return int(working_days + max(0, weekly_off_count) + holiday_count)

    def _compute_adjusted_days(self):
        regular_structure = self.env.ref('aupl_payroll.aupl_payroll_new_worker_salary_structure')
        for payslip in self:
            if payslip.struct_id.id != regular_structure.id:
                payslip.adjusted_days = int(payslip.total_days)
                continue

            contract = payslip.employee_id.contract_id
            if not contract:
                payslip.adjusted_days = 0
                continue

            days_in_month = payslip.days_in_month or 1
            # Initial worked_day based on total_days for full month
            worked_day = int(payslip.total_days)

            # --- ESIC REG DATE LOGIC ---
            # Determine ESIC-eligible days based on registration date
            if contract.esic_reg_date and payslip.date_from and payslip.date_to:
                if contract.esic_reg_date > payslip.date_to:
                    # Not yet registered for ESIC in this period
                    worked_day = 0
                elif contract.esic_reg_date > payslip.date_from:
                    # Registered mid-month, calculate days from registration date onwards
                    worked_day = payslip._calculate_total_days_for_period(contract.esic_reg_date, payslip.date_to)
            # ---------------------------
            
            def compute_total_salary(days):
                return (
                    round(contract.wage / days_in_month * days) +
                    round(contract.house_rent_allowance / days_in_month * days) +
                    round(contract.conveyance_allowance / days_in_month * days) +
                    round(contract.other_allowance / days_in_month * days) +
                    round(contract.l10n_in_medical_insurance / days_in_month * days) +
                    round(contract.l10n_in_leave_allowance / days_in_month * days)
                )

            def compute_ovrtm(days):
                ot_part = round(
                    contract.actual_salary_rate / 30 / (contract.duty_hours or 1)
                    * round(payslip.overtime_hrs, 2)
                ) if payslip.overtime_hrs > 0.0 else 0
                diff_part = round(contract.difference_in_salary / days_in_month * days, 0)
                return ot_part + diff_part

            ovrtm = compute_ovrtm(payslip.total_days)

            # Only adjust if OVRTM is negative (same condition as salary rule)
            if ovrtm < 0:
                total_salary = compute_total_salary(worked_day)
                # Gross is actual earnings for full month
                gross = compute_total_salary(payslip.total_days) + ovrtm

                while worked_day > 0 and (gross - total_salary) < 0:
                    worked_day -= 1
                    total_salary = compute_total_salary(worked_day)

            payslip.adjusted_days = worked_day

    @api.depends('line_ids.total')
    def _compute_cash_pay(self):
        line_values = (self._origin)._get_line_values(
            ['OVRTM', 'OTHR_DED', 'DEDUCTION', 'LWFE', 'LWF', 'EPMF', 'PFE', 'ESICF', 'ESICFS', 'SECURITY',
             'SALARY_ADV_BNK', 'SALARY_ADV_CSH', 'NETCASH','BONUS','INS','GRATUITY','ADDAMT','REIMBURSEMENT','TOTAL_GROSS'])
        for payslip in self:
            payslip.incentive = line_values['OVRTM'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.other_deduction = line_values['OTHR_DED'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.deduction = line_values['DEDUCTION'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.employer_lwf = line_values['LWFE'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.lwf = line_values['LWF'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.employer_pf = line_values['PFE'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.pf = line_values['EPMF'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.esic = line_values['ESICF'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.employer_esic = line_values['ESICFS'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.security_ded = line_values['SECURITY'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.advance_bank = line_values['SALARY_ADV_BNK'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.advance_cash = line_values['SALARY_ADV_CSH'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.cash_pay = line_values['NETCASH'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.bonus_ded = line_values['BONUS'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.gratuity_ded = line_values['GRATUITY'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.insurance_ded = line_values['INS'].get(payslip._origin.id, {}).get('total', 0.0)
            reimbursement_amt = line_values['REIMBURSEMENT'].get(payslip._origin.id, {}).get('total', 0.0)
            add_cash = line_values['ADDAMT'].get(payslip._origin.id, {}).get('total', 0.0)
            payslip.reimbursement = reimbursement_amt + add_cash
            payslip.total_gross = line_values['TOTAL_GROSS'].get(payslip._origin.id, {}).get('total', 0.0)

    def number_to_words(self, number):
        if not number:
            return ''
        words = num2words(number, lang='en')
        return f"Rupees {words.capitalize()} only"

    exist_warning_message = fields.Char(string="Warning", compute='_compute_warning_message_custom')

    @api.depends('employee_id', 'date_from', 'date_to')
    def _compute_warning_message_custom(self):
        for slip in self:
            slip.exist_warning_message = ''
            if slip.employee_id and slip.date_from and slip.date_to:
                existing = self.env['hr.payslip'].search([
                    ('employee_id', '=', slip.employee_id.id),
                    ('date_from', '>=', slip.date_from),
                    ('date_to', '<=', slip.date_to),
                    ('id', '!=', slip._origin.id),
                    ('state', '!=', 'cancel')
                ], limit=1)
                if existing:
                    slip.exist_warning_message = f"⚠️ Payslip '{existing.name}' already exists for this employee in the selected date range."

    @api.depends('employee_id','date_from','date_to')
    def compute_ot_line(self):
        for rec in self:
            if rec.employee_id and rec.date_from and rec.date_to:
                rec.ot_line_count = self.env['salary.ot.calculation'].search_count([('employee_id', '=', rec.employee_id.id),
                                                                     ('date', '>=', rec.date_from),
                                                                     ('date', '<=', rec.date_to)])
            else:
                rec.ot_line_count = 0

    @api.depends('date_from')
    def compute_days_in_month(self):
        for rec in self:
            if rec.date_from:
                year = rec.date_from.year
                month = rec.date_from.month
                rec.days_in_month = monthrange(year, month)[1]
            else:
                rec.days_in_month = 0

    # For applying domain on Employee ID field in Payslip
    @api.onchange('employee_id')
    def _compute_employee_domain(self):
        if self.env.user.user_has_groups('aupl_payroll.show_payroll_details'):
            self.employee_domain = "[]"
        else:
            self.employee_domain = "[('aupl_employee_type', '=', 'labour')]"

    def _compute_leaves_count(self):
        for rec in self:
            tz = self.env.user.tz or 'Asia/Kolkata'
            timezone = pytz.timezone(tz)
            employee_id = rec.employee_id
            date_from = rec.date_from
            if rec.date_from < employee_id.doj:
                date_from = employee_id.doj

            date_to = rec.date_to
            if employee_id.relieving_date and employee_id.relieving_date < date_to:
                date_to = employee_id.relieving_date

            date_from = fields.Datetime.from_string(date_from).astimezone(timezone).date()
            date_to = fields.Datetime.from_string(date_to).astimezone(timezone).date()

            leave_count_dates = rec.employee_id.get_employee_leave_dates(date_from, date_to)

            # Step 2: Use the datetime objects in your search query
            public_holidays = self.env['resource.calendar.leaves'].get_public_holidays(date_from,date_to)
            rec.public_holiday_count = len([dt for dt in public_holidays if rec.employee_id.doj <= dt and dt not in leave_count_dates])

            rec.employee_leave_count = rec.employee_id.get_leave_count_between(
                date_from, date_to, timezone.zone
            )
            rec.paid_leave_count = rec.employee_id.get_paid_leave_count_between(
                date_from, date_to, timezone.zone
            )
            rec.unpaid_leave_count = max(0.0, rec.employee_leave_count - rec.paid_leave_count)
            unpaid_leave_count = rec.unpaid_leave_count
            weekly_off_policy = self.env['weekly.off.policy'].search(
                [('leave_count_from', '<=', unpaid_leave_count),
                 ('leave_count_to', '>=', unpaid_leave_count)])

            rec.working_days = rec.employee_id.get_working_days(rec.date_from, rec.date_to)
            rec.overtime_hrs = rec.employee_id.get_overtime_hours(rec.date_from, rec.date_to)

            # Weekly_off Calculation
            weekly_off_days = rec.employee_id.get_weekly_off_dates(
                date_from,
                date_to
            )
            rec.weekly_off_count = len(weekly_off_days)

            rec.penalty_week_offs = None
            penalty_dates = []
            if weekly_off_policy.weekly_off_deducted:
                penalty_week_offs_arr = weekly_off_days[-weekly_off_policy.weekly_off_deducted:]
                penalty_dates = penalty_week_offs_arr
                rec.penalty_week_offs = ", ".join([dtt.strftime('%d/%m/%Y') for dtt in penalty_week_offs_arr])
                rec.weekly_off_count = rec.working_days and len(weekly_off_days) - len(penalty_week_offs_arr) or 0

            # A paid half-day leave on a weekly off pays only the 0.5 leave
            # (already in working_days) instead of a full weekly-off day.
            half_leave_week_offs = rec.employee_id.get_paid_half_leave_weekly_off_fractions(date_from, date_to)
            half_leave_payable_offs = [d for d in half_leave_week_offs if d not in penalty_dates]
            if half_leave_payable_offs:
                rec.weekly_off_count = max(0, rec.weekly_off_count - len(half_leave_payable_offs))


            week_off_to_deduct = rec.employee_id.get_week_off_deduction(rec.date_from, rec.date_to)
            if week_off_to_deduct and rec.contract_id.is_overtime_applicable:
                rec.weekly_off_count -= week_off_to_deduct

            rec.total_days = rec.working_days
            if rec.working_days:
                rec.total_days = rec.working_days + rec.weekly_off_count + rec.public_holiday_count
            else:
                # No working days = no weekoffs or holidays count
                rec.weekly_off_count = 0
                rec.public_holiday_count = 0
                rec.total_days = 0


    def action_ot_calculation(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("OT Calculation"),
            "res_model": "salary.ot.calculation",
            "views": [[False, "tree"],[False, "form"]],
            "context": {
                "create": False,
                'edit': False
            },
            "domain": [('date', '>=', self.date_from), ('date', '<=', self.date_to),
                       ('employee_id', '=', self.employee_id.id)]
        }

    def action_attendance_report(self):
        self.ensure_one()
        wiz = self.env['employee.attendance.report.wizard'].create({
            'employee_id': self.employee_id.id,
            'report_type': 'employee',
            'display_type': 'count',
            'from_date': self.date_from,
            'to_date': self.date_to,
        })
        create_data = wiz.generate_report_html(self.date_from, self.date_to)

        # Set the HTML content in the report_html field
        res_id = wiz.create(create_data)

        return {
            'type': 'ir.actions.act_window',
            'name': 'Employee Attendance Report',
            'res_id': res_id.id,
            'res_model': 'employee.attendance.report.wizard',
            'view_mode': 'form',
            'context': {'create': False},
            'view_id': self.env.ref('aupl_payroll.view_employee_attendance_report_wizard').id,
            # 'target': 'new',
        }

    @api.model
    def create(self, vals):
        res = super(HrPayslip, self).create(vals)

        employee_id = vals.get('employee_id') or res.employee_id.id
        date_from = vals.get('date_from') or res.date_from
        date_to = vals.get('date_to') or res.date_to

        if isinstance(date_from, str):
            date_from = fields.Date.from_string(date_from)
        if isinstance(date_to, str):
            date_to = fields.Date.from_string(date_to)

        loans = self.env['hr.loan'].search([('employee_id', '=', employee_id), ('state', '=', 'approve')])

        loan_mapping = {}
        for loan in loans:
            code = {'sal_adv_cash': 'SALARY_ADV_CSH', 'sal_adv_bank': 'SALARY_ADV_BNK'}.get(loan.disbursal_type, '')
            loan_line_id = loan.loan_lines.filtered(lambda l: l.date >= date_from and l.date <= date_to)
            if loan_line_id and len(loan_line_id) == 1:
                input_id = self.env['hr.payslip.input.type'].search([('code', '=', code)], limit=1)
                if loan.disbursal_type not in loan_mapping:
                    loan_mapping[loan.disbursal_type] = {
                        'payslip_id': res.id,
                        'input_type_id': input_id.id,
                        'name': input_id.name,
                        'amount': loan_line_id.amount,
                        'loan_line_ids': str(loan_line_id.id)
                    }
                else:
                    loan_mapping[loan.disbursal_type]['amount'] += loan_line_id.amount
                    loan_mapping[loan.disbursal_type]['loan_line_ids'] += ',' + str(loan_line_id.id)

        if loan_mapping:
            for type, values in loan_mapping.items():
                self.env['hr.payslip.input'].sudo().create(values)

        deductions = self.env['hr.deduction'].search([
            ('employee_id', '=', employee_id),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('payslip_id', '=', False)
        ])
        input_lines = []
        for ded in deductions:
            input_lines.append({
                'payslip_id': res.id,
                'input_type_id': ded.input_type_id.id,
                'name': ded.reason,
                'amount': ded.amount,
            })
        if input_lines:
            created = self.env['hr.payslip.input'].sudo().create(input_lines)
            if created:
                deductions.write({'payslip_id': res.id})

        # # Adding Security Amount in other input
        # cum_sec_lines = self.env['cumulative.security.line'].search(
        #     [('employee_id', '=', employee_id), ('state', '=', 'confirmed'), ('is_paid', '=', False)])
        # if cum_sec_lines:
        #     filtered_line = cum_sec_lines.filtered(lambda line: date_from <= line.repayment_date <= date_to)
        #     for c_line in filtered_line:
        #         input_id = self.env['hr.payslip.input.type'].search([('code', '=', 'SERPT')], limit=1)
        #         if input_id:
        #             vals = {
        #                 'payslip_id': res.id,
        #                 'input_type_id': input_id.id,
        #                 'name': input_id.name,
        #                 'amount': c_line.security_amt,
        #                 'cumulative_security_id': c_line.id
        #             }
        #             self.env['hr.payslip.input'].sudo().create(vals)

        return res

    # def action_payslip_done(self):
    #     """ Compute the loan amount and remaining amount while confirming
    #         the payslip"""
    #     for line in self.input_line_ids:
    #         if line.cumulative_security_id:
    #             line.cumulative_security_id.is_paid = True
    #             line.cumulative_security_id.repayment_id._compute_total_amount()
    #     return super(HrPayslip, self).action_payslip_done()

    def compute_sheet(self):
        # for rec in self:
        #     rec.adjusted_days = (
        #             floor(rec.working_days) +
        #             rec.weekly_off_count +
        #             rec.public_holiday_count
        #     )
        self._compute_adjusted_days()
        res = super().compute_sheet()
        contractor_pay = self.env.ref('aupl_payroll.aupl_payroll_employee_salary_structure')
        _logger.info(
            "aupl_payroll contractor compute_sheet v2 invoked for %s payslip(s).",
            len(self),
        )

        # Identify contractor payslips that need their adjusted_days lowered to avoid
        # a negative NETCASH. Recompute all of them in a single batch to avoid the
        # heavy per-payslip cost of _get_payslip_lines().
        to_adjust = self.env['hr.payslip']
        for rec in self:
            if contractor_pay.id != rec.struct_id.id:
                continue
            net_cash_line = rec.line_ids.filtered(lambda x: x.code == 'NETCASH')
            if not net_cash_line or net_cash_line.amount >= 0:
                continue

            # For contractor payslips the salary rules give:
            #   NETCASH = BASIC + ALW + CASH_ADV + OTHR_DED - ORBASIC
            # ORBASIC is proportional to adjusted_days:
            #   ORBASIC = round(contract.on_record_salary / days_in_month * adjusted_days)
            # So NETCASH grows monotonically as adjusted_days decreases.
            # The original linear search (up to 30 iterations per payslip, each of
            # which evaluates every salary rule) caused HTTP timeouts on large batches.
            # We now compute the break-even days directly from the salary-rule
            # arithmetic and recompute payslip lines for the whole batch once.
            contract = rec.contract_id
            if not contract.on_record_salary:
                _logger.warning(
                    "Contractor payslip %s has negative NETCASH and no on-record salary; cannot adjust.",
                    rec.name,
                )
                continue

            basic_line = rec.line_ids.filtered(lambda x: x.code == 'BASIC')
            alw_amount = sum(rec.line_ids.filtered(lambda x: x.category_id.code == 'ALW').mapped('amount'))
            sal_adv_bnk = sum(rec.line_ids.filtered(lambda x: x.code == 'SALARY_ADV_BNK').mapped('amount'))
            sal_adv_csh = sum(rec.line_ids.filtered(lambda x: x.code == 'SALARY_ADV_CSH').mapped('amount'))
            other_ded = sum(rec.line_ids.filtered(lambda x: x.code == 'OTHR_DED').mapped('amount'))
            net_cash_without_orbasic = (
                (basic_line.amount if basic_line else 0.0)
                + alw_amount
                + sal_adv_csh
                + other_ded
            )

            # Estimate the upper bound for adjusted_days using the simplified identity.
            max_days = int(
                (net_cash_without_orbasic * rec.days_in_month / contract.on_record_salary) + 1
            )
            max_days = max(0, min(max_days, int(rec.adjusted_days)))

            days_in_month = rec.days_in_month or 1
            on_record_salary = contract.on_record_salary
            pf_rate = rec._rule_parameter('l10n_in_pf_percent') if contract.is_pf_applicable else 0.0
            esic_rate = (contract.l10n_in_esic_amount or 0.0) / 100.0

            def _netcash_for_days(days):
                orbasic = round(on_record_salary / days_in_month * days)
                # Employee PF uses a 15000/- capped basis, not the on-record salary.
                pf_basis = round(15000 / days_in_month * days)
                epmf = 0.0
                if pf_rate:
                    epmf = -round(pf_basis * pf_rate)
                    if abs(epmf) > 1800:
                        epmf = -1800
                esicf = -ceil(orbasic * esic_rate) if esic_rate else 0.0
                net = round(orbasic + epmf + esicf + sal_adv_bnk)
                return round(net_cash_without_orbasic + epmf + esicf + sal_adv_bnk - net)

            # NETCASH is monotonic non-decreasing as adjusted_days decreases.
            # Evaluate the candidate range directly and pick the highest days that
            # keeps NETCASH non-negative.
            best_days = 0
            for days in range(max_days, -1, -1):
                if _netcash_for_days(days) >= 0:
                    best_days = days
                    break

            rec.adjusted_days = best_days
            to_adjust += rec

        if not to_adjust:
            return res

        _logger.info(
            "aupl_payroll contractor compute_sheet v2: adjusting %s of %s payslip(s) to avoid negative NETCASH.",
            len(to_adjust),
            len(self),
        )

        # Recompute payslip lines for all adjusted payslips in one batch.
        to_adjust.line_ids.unlink()
        self.env.flush_all()
        to_adjust.invalidate_recordset(['line_ids', 'adjusted_days'])
        new_lines_data = to_adjust._get_payslip_lines()
        self.env['hr.payslip.line'].create(new_lines_data)
        return res


    def generate_advice_excel(self):
        ids = str(self.ids)
        return {
            'type': 'ir.actions.act_url',
            'url': f'/advice_excel_genric/download?ids={ids}',
            'target': 'new',
        }

    def generate_yes_bank_excel(self):
        ids = str(self.ids)
        return {
            'type': 'ir.actions.act_url',
            'url': f'/yes_bank_excel_generic/download?ids={ids}',
            'target': 'new',
        }

    @api.depends('employee_id', 'date_from', 'date_to')
    def _compute_leave_count(self):
        for slip in self:
            if slip.employee_id and slip.date_from and slip.date_to:
                slip.leave_count = self.env['hr.leave'].search_count([
                    ('employee_id', '=', slip.employee_id.id),
                    ('date_from', '<=', slip.date_to),
                    ('date_to', '>=', slip.date_from),
                ])
            else:
                slip.leave_count = 0

    def action_open_leaves(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Leaves'),
            'res_model': 'hr.leave',
            'view_mode': 'tree,form',
            'domain': [
                ('employee_id', '=', self.employee_id.id),
                ('date_from', '<=', self.date_to),
                ('date_to', '>=', self.date_from),
            ],
            'context': {
                'default_employee_id': self.employee_id.id,
            },
        }

    @api.model
    def _get_dashboard_warnings(self):
        """
        Override payroll dashboard warnings:
        - Hide 'Work Entries' conflicts warning.
        - Hide 'Employees Without Identification Number' warning.
        - Show the 'Employees (With Running Contracts) missing from open batches'
          count for the *previous* month, because batches are created in the next
          month for the previous month's payment.
        """
        warnings = super()._get_dashboard_warnings()

        # Remove the two warnings marked in red on the dashboard.
        hidden_strings = {_('Conflicts'), _('Employees Without Identification Number')}
        warnings = [warning for warning in warnings if warning.get('string') not in hidden_strings]

        # Recompute the missing-payslips warning for the previous month only.
        today = fields.Date.today()
        start_of_current_month = today.replace(day=1)
        start_of_previous_month = start_of_current_month - relativedelta(months=1)
        end_of_previous_month = start_of_current_month - relativedelta(days=1)

        last_batches = self.env['hr.payslip.run'].search([
            ('date_start', '>=', start_of_previous_month),
            ('date_start', '<=', end_of_previous_month),
        ])

        missing_payslips_str = _('Employees (With Running Contracts) missing from open batches')
        if last_batches:
            employees_missing_payslip = self.env['hr.employee'].search([
                ('company_id', 'in', last_batches.company_id.ids),
                ('id', 'not in', last_batches.slip_ids.employee_id.ids),
                ('contract_warning', '=', False),
            ])
        else:
            employees_missing_payslip = self.env['hr.employee']

        # Update the existing warning entry (if any) in-place to keep its position.
        for warning in warnings:
            if warning.get('string') == missing_payslips_str:
                warning['count'] = len(employees_missing_payslip)
                warning['action'] = self._dashboard_default_action(
                    missing_payslips_str,
                    'hr.contract',
                    employees_missing_payslip.contract_id.ids,
                )
                break
        else:
            # Base method did not add it (count was zero); only append if there is data now.
            if employees_missing_payslip:
                warnings.append({
                    'string': missing_payslips_str,
                    'count': len(employees_missing_payslip),
                    'action': self._dashboard_default_action(
                        missing_payslips_str,
                        'hr.contract',
                        employees_missing_payslip.contract_id.ids,
                    ),
                })

        return warnings

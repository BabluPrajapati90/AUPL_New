import logging
from datetime import timedelta, date
import calendar
import pytz

from odoo import api, models, fields, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


def _get_next_employee_code(env, prefix):
    """Return next available employee code for given prefix (e.g. STF -> STF00001)."""
    prefix = (prefix or 'EMP').strip().upper()
    existing = env['hr.employee'].search([('employee_code', '=like', prefix + '%')])
    numbers = []
    for emp in existing:
        if emp.employee_code and emp.employee_code.upper().startswith(prefix):
            try:
                numbers.append(int(emp.employee_code[len(prefix):].lstrip('0') or 0))
            except ValueError:
                pass
    next_num = (max(numbers, default=0) + 1)
    return prefix + str(next_num).zfill(5)


class HrEmployee(models.Model):

    _inherit = 'hr.employee'

    employee_type = fields.Selection(selection_add=[('user', 'User')], ondelete={'user': 'set default'})

    contractor_id = fields.Many2one('res.users', string='Contractor')
    employee_code = fields.Char(string='Employee Code', copy=False)
    employee_father_name = fields.Char(string="Father's Name")
    allow_advance = fields.Boolean(string='Allow Advance')
    disbursal_type = fields.Selection([('sal_adv_cash', 'Salary Advance Cash'), ('sal_adv_bank', 'Salary Advance Bank')], string="Preferred Advance Type")
    biometric_user_id = fields.Char('Biometric User ID')
    aupl_employee_type = fields.Selection([('staff', 'Staff'), ('labour', 'Labour')], string="Aupl Employee Type")
    aadhar_no = fields.Char('Aadhar No')
    doj = fields.Date('Date of Joining')
    relieving_date = fields.Date('Date of Relieving')
    confirmation_date = fields.Date('Confirmation Date')
    hourly_cost = fields.Monetary(tracking=True)
    letter_type = fields.Selection([('appointment_letter','Appointment Letter'),
                                    ('confirmation_letter','Confirmation Letter'),
                                    ('relieving_letter','Relieving & Experience Letter')],string="Letter Type",
                                   groups='aupl_payroll.show_payroll_details')
    appointment_letter = fields.Html('Appointment Letter', compute="_compute_appointment_letter",store=True,
                                     groups='aupl_payroll.show_payroll_details')
    confirmation_letter = fields.Html('Confirmation Letter',compute="_compute_confirmation_letter",store=True,
                                      groups='aupl_payroll.show_payroll_details')
    relieving_letter = fields.Html('Relieving $ Experience Letter', compute="_compute_relieving_letter",store=True,
                                   groups='aupl_payroll.show_payroll_details')
    epf_no = fields.Char('EPF No.',groups='hr.group_hr_user')
    test_score = fields.Float('Test Score',digits=(10, 2),groups='hr.group_hr_user')
    # esic_reg_date = fields.Date('ESIC Reg. Date',groups='hr.group_hr_user')
    hourly_rate = fields.Float(related='contract_id.hourly_rate',groups='aupl_payroll.show_payroll_details')


    show_hr_documents = fields.Boolean(compute='_compute_show_hr_documents')

    @api.depends('aupl_employee_type')
    @api.depends_context('uid')
    def _compute_show_hr_documents(self):
        is_privileged = self.env.user.has_group('aupl_payroll.show_payroll_details')
        for rec in self:
            rec.show_hr_documents = is_privileged or rec.aupl_employee_type == 'labour'

    # @api.depends('name','private_street','private_street2','private_city','private_state_id','private_zip','private_country_id','private_phone',
    #             'private_email','job_id','company_id','work_location_id','doj','department_id')
    def _compute_appointment_letter(self):
        appointment_template = self.env.ref('aupl_payroll.employee_appointment_letter')
        rendered_html = appointment_template._render_field('body_html', [self.id])[self.id]
        self.appointment_letter = rendered_html

    # @api.depends('name','employee_father_name','doj','confirmation_date','job_id','company_id')
    def _compute_confirmation_letter(self):
        confirmation_template = self.env.ref('aupl_payroll.employee_confirmation_letter')
        rendered_html = confirmation_template._render_field('body_html', [self.id])[self.id]
        self.confirmation_letter = rendered_html

    # @api.depends('name','relieving_date','job_id','doj','company_id')
    def _compute_relieving_letter(self):
        relieving_template = self.env.ref('aupl_payroll.employee_relieving_letter')
        rendered_html = relieving_template._render_field('body_html', [self.id])[self.id]
        self.relieving_letter = rendered_html

    def refresh_compute(self):
        if self.letter_type == 'appointment_letter':
            self._compute_appointment_letter()
        if self.letter_type == 'confirmation_letter':
            self._compute_confirmation_letter()
        if self.letter_type == 'relieving_letter':
            self._compute_relieving_letter()

    def print_letter(self):
        self.ensure_one()

        if self.letter_type == 'appointment_letter':
            self.message_post(body="Appointment letter downloaded.")
            return self.env.ref('aupl_payroll.action_report_aupl_appointment_letter_print').report_action(self)

        elif self.letter_type == 'confirmation_letter':
            self.message_post(body="Confirmation letter downloaded.")
            return self.env.ref('aupl_payroll.action_report_aupl_confirmation_letter_print').report_action(self)

        elif self.letter_type == 'relieving_letter':
            self.message_post(body="Relieving letter downloaded.")
            return self.env.ref('aupl_payroll.action_report_aupl_relieving_letter_print').report_action(self)

    def send_birthday_wishes_mail(self):
        _logger.info("-------->>>>Cron to send birthday wishes.")
        current_date = date.today()
        selected_emp = self.search(
            [('contract_id.state', '=', 'open')])
        for rec in selected_emp:
            if rec.birthday and (current_date.month == rec.birthday.month and current_date.day == rec.birthday.day):
                template_id = self.env.ref('aupl_payroll.employee_birthday_template')
                template_id.send_mail(rec.id, force_send=True)

    @api.depends( 'biometric_no', 'name')
    def _compute_display_name(self):
        for rec in self:
            if rec.biometric_no :
                rec.display_name = '[%s] - %s' % (rec.biometric_no, rec.name)
            else:
                rec.display_name = rec.name

    # Search with biometric no in m2o
    @property
    def _rec_names_search(self):
        return ['name','biometric_no']

    def action_generate_employee_code(self):
        """Generate employee code using the first employee tag (category) code as prefix."""
        for rec in self:
            if rec.employee_code:
                raise ValidationError(_('Employee code is already set for %s.') % rec.name)
            prefix = None
            if rec.category_ids:
                first_with_code = next((c for c in rec.category_ids if c.code), None)
                if first_with_code:
                    prefix = first_with_code.code
            rec.employee_code = _get_next_employee_code(self.env, prefix)

    def get_employee_contract(self):
        self.ensure_one()  # Ensure this is called on a single record

        # Check if the employee has a contract
        if self.contract_id:
            return self.contract_id

        # If no primary contract, check the sorted list of contracts
        # elif self.contract_ids:
        #     return self.contract_ids.sorted(lambda contract: contract.date_start, reverse=True)[0]

        # Return None if no contract is found
        return None

    def contract_details(self):
        """
            Returns a dictionary of contract details for the earliest contract, including:
            basic salary, allowances (HRA, medical, conveyance, leave, other), annual compensation, 
            work hours, and ESIC amount.
        """
        sorted_contracts = sorted(self.contract_ids, key=lambda contract: contract.date_start)
        if sorted_contracts:
            contract = sorted_contracts[0]
            data = {'basic_salary':contract.wage,
                    'hra':contract.house_rent_allowance,
                    'medical_allowance':contract.l10n_in_medical_insurance,
                    'conveyance_allowance':contract.conveyance_allowance,
                    'leave_allowance':contract.l10n_in_leave_allowance,
                    'other_allowance':contract.other_allowance,
                    'annual_compensation':contract.annual_compensation,
                    'work_hours':contract.duty_hours+0.5,
                    'esic':contract.l10n_in_esic_amount}
        else:
            data = {'basic_salary':'',
                    'hra':'',
                    'medical_allowance':'',
                    'conveyance_allowance':'',
                    'leave_allowance':'',
                    'other_allowance':'',
                    'annual_compensation':'',
                    'work_hours':'',
                    'esic':''}
        return data

    def get_weekly_off_dates(self, date_from, date_to=None):
        if not self.doj:
            raise ValidationError(f"Please add DOJ in employee {self.display_name}")
        contract = self.get_employee_contract()
        if not contract:
            return []

        week_off = contract.get_week_off_for_date(date_from)
        first_weekly_off = week_off.get('weekly_off')
        sec_weekly_off = week_off.get('sec_weekly_off')
        weekly_off_days = []
        public_holidays = self.env['resource.calendar.leaves'].get_public_holidays(date_from,date_to)


        current_date = date_from
        if not date_to:
            year = date_from.year
            month = date_from.month
            last_day = calendar.monthrange(year, month)[1]
            date_to =  date(year, month, last_day)

        while current_date <= date_to:
            is_after_doj = current_date >= self.doj
            weekday = current_date.weekday()
            if str(weekday) == str(first_weekly_off) or (sec_weekly_off and str(weekday) == str(sec_weekly_off)):
                if current_date not in public_holidays and is_after_doj:
                    weekly_off_days.append(current_date)
            current_date += timedelta(days=1)

        return weekly_off_days

    def get_leave_day_fractions(self, date_from, date_to, exclude_paid=False, paid_only=False):
        """Returns {date: fraction} for validated leaves overlapping the range.

        Single-date partial leaves (half day / custom hours) contribute their
        number_of_days (e.g. 0.5); full-day and multi-day leaves keep the
        historical whole-day behavior of 1.0 per request date.
        """
        leave_domain = [
            ('employee_id', '=', self.id),
            ('date_to', '>=', date_from),
            ('date_from', '<=', date_to),
            ('state', '=', 'validate')
        ]
        if exclude_paid:
            leave_domain.append(('holiday_status_id.is_paid', '!=', True))
        if paid_only:
            leave_domain.append(('holiday_status_id.is_paid', '=', True))
        leaves = self.env['hr.leave'].search(leave_domain, order='date_from')

        fractions = {}
        for leave in leaves:
            leave_start = fields.Datetime.from_string(leave.request_date_from).date()
            leave_end = fields.Datetime.from_string(leave.request_date_to).date()
            if leave_end < leave_start:
                continue
            per_day = leave._get_partial_day_fraction()
            current_day = max(leave_start, date_from)
            last_day = min(leave_end, date_to)
            while current_day <= last_day:
                fractions[current_day] = fractions.get(current_day, 0.0) + per_day
                current_day += timedelta(days=1)
        return fractions

    def get_working_days(self, date_from, date_to):
        """Returns the total working days (sum of attendance_count + paid leaves) between two dates."""
        ot_lines = self.env['salary.ot.calculation'].search([
            ('employee_id', '=', self.id),
            ('date', '>=', date_from),
            ('date', '<=', date_to)
        ])
        attendance_by_date = {}
        for line in ot_lines:
            attendance_by_date[line.date] = attendance_by_date.get(line.date, 0.0) + line.attendance_count
        working_days = sum(attendance_by_date.values())

        # Paid leaves are treated as working days.
        # - Partial paid leaves (half day / custom hours) always add their
        #   fraction, even on fully worked days: 1.0 worked + 0.5 paid leave
        #   pays 1.5.
        # - Full-day paid leaves keep the historical top-up cap: they only
        #   top the day up to 1.0 against attendance (unchanged behavior for
        #   pre-half-day data).
        # Weekly offs: a full-day paid leave is already paid as a weekly off,
        # so it is skipped to avoid double-counting. A paid half-day leave
        # instead REPLACES the weekly-off pay: only the fraction (0.5) counts
        # here and the caller excludes that date from the weekly-off count via
        # get_paid_half_leave_weekly_off_fractions.
        paid_leave_fractions = self.get_leave_day_fractions(date_from, date_to, paid_only=True)
        weekly_off_dates = set(self.get_weekly_off_dates(date_from, date_to))
        for leave_date, fraction in paid_leave_fractions.items():
            if leave_date in weekly_off_dates:
                if fraction >= 1.0:
                    continue
                working_days += fraction
            elif fraction < 1.0:
                working_days += fraction
            else:
                attendance = attendance_by_date.get(leave_date, 0.0)
                working_days += min(fraction, max(0.0, 1.0 - attendance))

        return round(working_days, 2)

    def get_paid_half_leave_weekly_off_fractions(self, date_from, date_to):
        """Returns {weekly-off date: fraction} for paid partial leaves
        (half day / custom hours, fraction < 1) falling on the employee's
        weekly offs.

        Such days are paid as the leave fraction only (e.g. 0.5) instead of a
        full weekly-off day: get_working_days counts the fraction and callers
        must exclude these dates from the payable weekly-off count. Full-day
        paid leaves on a weekly off keep the historical behavior (paid once,
        as a weekly off).
        """
        weekly_off_dates = set(self.get_weekly_off_dates(date_from, date_to))
        paid_fractions = self.get_leave_day_fractions(date_from, date_to, paid_only=True)
        return {
            leave_date: fraction
            for leave_date, fraction in paid_fractions.items()
            if leave_date in weekly_off_dates and fraction < 1.0
        }

    def get_paid_leave_dates(self, date_from, date_to):
        """Returns the set of dates between date_from and date_to covered by a
        validated paid leave."""
        all_leave_dates = self.get_employee_leave_dates(date_from, date_to)
        unpaid_leave_dates = self.get_employee_leave_dates(date_from, date_to, exclude_paid=True)
        return all_leave_dates - unpaid_leave_dates

    def get_paid_leave_count_between(self, date_from, date_to, timezone_str='Asia/Kolkata'):
        """Returns total paid leave days overlapping between date_from and date_to."""
        fractions = self.get_leave_day_fractions(date_from, date_to, paid_only=True)
        return sum(fractions.values())

    def get_overtime_hours(self, date_from, date_to):
        """Returns total overtime hours between two dates."""
        overtime = 0.0
        ot_lines = self.env['salary.ot.calculation'].search([
            ('employee_id', '=', self.id),
            ('date', '>=', date_from),
            ('date', '<=', date_to)
        ])
        for line in ot_lines:
            overtime += line.ot_hours
        return round(overtime, 2)

    def get_week_off_deduction(self, date_from, date_to):
        """Returns count of week-offs to deduct based on attendance during week-offs."""
        ot_lines = self.env['salary.ot.calculation'].search([
            ('employee_id', '=', self.id),
            ('date', '>=', date_from),
            ('date', '<=', date_to)
        ])
        return sum(1 for line in ot_lines if line.is_week_off and line.attendance_count > 0)

    def get_leave_days_between(self, date_from, date_to, timezone_str='Asia/Kolkata'):
        """Returns total leave days overlapping between date_from and date_to."""
        fractions = self.get_leave_day_fractions(date_from, date_to)
        return sum(fractions.values())

    def get_employee_leave_dates(self, date_from, date_to, exclude_paid=False):
        """
        Get the days when the employee is on leave between start_date and end_date.
        If exclude_paid is True, paid leave days are omitted (used for weekly-off penalty logic).
        """
        leave_domain = [
            ('employee_id', '=', self.id),
            ('date_to', '>=', date_from),
            ('date_from', '<=', date_to),
            ('state', '=', 'validate')
        ]
        if exclude_paid:
            leave_domain.append(('holiday_status_id.is_paid', '!=', True))
        leaves = self.env['hr.leave'].search(leave_domain, order='date_from')
        leave_days = set()  # to store the leave dates

        for leave in leaves:
            # If the leave is a multi-day leave, we'll consider all days between request_date_from and request_date_to
            leave_start = fields.Datetime.from_string(leave.request_date_from).date()
            leave_end = fields.Datetime.from_string(leave.request_date_to).date()

            # Loop through each day of the leave to add to leave_days set
            current_day = max(leave_start, date_from)
            while current_day <= min(leave_end, date_to):
                leave_days.add(current_day)
                current_day += timedelta(days=1)

        return leave_days

    def get_leave_count_between(self, date_from, date_to, timezone_str='Asia/Kolkata', exclude_paid=False):
        """Returns total leave days overlapping between date_from and date_to.
        If exclude_paid is True, paid leave days are omitted (used for weekly-off penalty logic).
        """
        fractions = self.get_leave_day_fractions(date_from, date_to, exclude_paid=exclude_paid)
        return sum(fractions.values())

    def get_total_days(self, date_from, date_to):
        self.ensure_one()
        tz = self.env.user.tz or 'Asia/Kolkata'
        timezone = pytz.timezone(tz)

        datetime_from = fields.Datetime.from_string(date_from).astimezone(timezone).date()
        datetime_to = fields.Datetime.from_string(date_to).astimezone(timezone).date()

        # Get public holidays
        public_holidays = self.env['resource.calendar.leaves'].get_public_holidays(datetime_from, datetime_to)
        public_holiday_count = len(public_holidays)

        # Get leave count (exclude paid leaves for weekly-off penalty policy)
        unpaid_leave_count = self.get_leave_count_between(date_from, date_to, timezone.zone, exclude_paid=True)

        # Get working days
        working_days = self.get_working_days(date_from, date_to)

        # Get weekly offs
        weekly_off_days = self.get_weekly_off_dates(date_from, date_to)
        weekly_off_count = len(weekly_off_days)

        # Apply weekly off policy based on unpaid leaves only
        weekly_off_policy = self.env['weekly.off.policy'].search([
            ('leave_count_from', '<=', unpaid_leave_count),
            ('leave_count_to', '>=', unpaid_leave_count)
        ], limit=1)

        if weekly_off_policy and weekly_off_policy.weekly_off_deducted:
            weekly_off_count -= weekly_off_policy.weekly_off_deducted

        # Get week off deduction based on attendance
        weekly_off_count -= self.get_week_off_deduction(date_from, date_to)

        if working_days:
            total_days = working_days + weekly_off_count + public_holiday_count
        else:
            # No working days = no weekoffs or holidays count
            total_days = 0
        return round(total_days, 2)

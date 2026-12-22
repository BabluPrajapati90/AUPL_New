import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class HalfDayLeaveWizard(models.TransientModel):
    _name = 'half.day.leave.wizard'
    _description = 'Half Day Leave Wizard'

    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    department_id = fields.Many2one('hr.department', string='Department')
    job_id = fields.Many2one('hr.job', string='Job Position')
    employee_ids = fields.Many2many(
        'hr.employee', string='Employees',
        compute='_compute_employee_ids', readonly=False, store=True,
        help="Auto-computed from the department/job position filters - the same "
             "pattern as the payslip batch wizard. You can also add employees "
             "directly or remove them from the list before creating the leaves.")
    employee_count = fields.Integer('Employee Count', compute='_compute_employee_count')
    leave_type_id = fields.Many2one(
        'hr.leave.type', string='Time Off Type', required=True,
        help="The Is Paid flag on the time off type decides whether the half day is paid or unpaid.")
    request_period = fields.Selection(
        [('am', 'Morning'), ('pm', 'Afternoon')], string='Period',
        required=True, default='am')
    description = fields.Char(
        string='Description',
        help="Reason for the half-day leaves - stored on each created time off "
             "so you can see later why it was given.")
    skip_week_off = fields.Boolean(
        'Skip Weekly Offs', default=True,
        help="Do not create half-day leaves on employee weekly-off days.")
    skip_holiday = fields.Boolean(
        'Skip Public Holidays', default=True,
        help="Do not create half-day leaves on public holidays.")
    skip_existing_leave = fields.Boolean(
        'Skip Existing Time Off', default=True,
        help="Do not create a half-day leave on days already covered by another time off.")
    skip_with_attendance = fields.Boolean(
        'Skip Days With Attendance/OT', default=True,
        help="Do not create half-day leaves on days where the employee already "
             "has a worked OT line, to avoid conflicts in the payroll "
             "and attendance calculations.")

    @api.depends('department_id', 'job_id')
    def _compute_employee_ids(self):
        for wizard in self:
            domain = []
            if wizard.department_id:
                domain.append(('department_id', '=', wizard.department_id.id))
            if wizard.job_id:
                domain.append(('job_id', '=', wizard.job_id.id))
            # Stored compute: only runs when the filters change, so employees
            # added/removed by hand are kept when editing other fields.
            wizard.employee_ids = self.env['hr.employee'].search(domain) if domain else False

    @api.depends('employee_ids')
    def _compute_employee_count(self):
        for wizard in self:
            wizard.employee_count = len(wizard.employee_ids)

    def _get_target_employees(self):
        # employee_ids is auto-computed from the filters and may have been
        # manually trimmed by the user - use it as-is.
        return self.employee_ids

    def action_create_half_day_leaves(self):
        if self.date_from > self.date_to:
            raise ValidationError("Start date cannot be after end date.")

        date_from = self.date_from
        date_to = self.date_to
        employees = self._get_target_employees()
        if not employees:
            raise ValidationError("No employees match the selected department/job position filters.")

        public_holiday_dates = set()
        if self.skip_holiday:
            public_holiday_dates = self.env['resource.calendar.leaves'].get_public_holidays(date_from, date_to)

        all_leaves = self.env['hr.leave'].search([
            ('employee_id', 'in', employees.ids),
            ('date_from', '<=', date_to),
            ('date_to', '>=', date_from),
            ('state', 'not in', ['refuse', 'cancel']),
        ])

        emp_leave_days_map = {}
        for emp in employees:
            emp_leave_days_map[emp.id] = set()
        for leave in all_leaves:
            leave_start = fields.Datetime.from_string(leave.request_date_from).date()
            leave_end = fields.Datetime.from_string(leave.request_date_to).date()
            current_day = leave_start
            while current_day <= leave_end:
                emp_leave_days_map[leave.employee_id.id].add(current_day)
                current_day += timedelta(days=1)

        emp_weekly_offs_map = {}
        if self.skip_week_off:
            for emp in employees:
                try:
                    emp_weekly_offs_map[emp.id] = set(emp.get_weekly_off_dates(date_from, date_to))
                except ValidationError:
                    # Employee without DOJ/contract - treat as no weekly offs
                    emp_weekly_offs_map[emp.id] = set()

        emp_worked_days_map = {}
        if self.skip_with_attendance:
            # Days with a computed OT line that actually counts work.
            # OT lines are created synchronously with attendance punches, so
            # they are a reliable indicator of worked days - and they use the
            # shift start date, so overnight-shift tails don't block the next day.
            ot_lines = self.env['salary.ot.calculation'].search([
                ('employee_id', 'in', employees.ids),
                ('date', '>=', date_from),
                ('date', '<=', date_to),
            ])
            for line in ot_lines:
                if line.attendance_count > 0 or line.ot_hours > 0:
                    emp_worked_days_map.setdefault(line.employee_id.id, set()).add(line.date)

        leave_vals_list = []
        skipped_details = []  # (employee, date, reason) per skipped day
        for emp in employees:
            leave_days = emp_leave_days_map[emp.id]
            weekly_offs = emp_weekly_offs_map.get(emp.id, set())
            worked_days = emp_worked_days_map.get(emp.id, set())

            date_iter = date_from
            while date_iter <= date_to:
                reason = None
                if self.skip_holiday and date_iter in public_holiday_dates:
                    reason = "Public Holiday"
                elif self.skip_week_off and date_iter in weekly_offs:
                    reason = "Weekly Off"
                elif self.skip_existing_leave and date_iter in leave_days:
                    reason = "Existing Time Off"
                elif self.skip_with_attendance and date_iter in worked_days:
                    reason = "Already Worked (Attendance/OT)"

                if reason:
                    skipped_details.append((emp, date_iter, reason))
                    date_iter += timedelta(days=1)
                    continue

                leave_vals_list.append({
                    'holiday_type': 'employee',
                    'holiday_status_id': self.leave_type_id.id,
                    'request_date_from': date_iter,
                    'request_date_to': date_iter,
                    'request_unit_half': True,
                    'request_date_from_period': self.request_period,
                    'employee_id': emp.id,
                    'name': self.description or 'Half Day Leave',
                })
                leave_days.add(date_iter)
                date_iter += timedelta(days=1)

        if leave_vals_list:
            try:
                leave_records = self.env['hr.leave'].with_context(
                    mail_create_nosubscribe=True,
                    mail_auto_subscribe_no_notify=True,
                    mail_activity_automation_skip=True,
                    leave_fast_create=True,
                    salary_simulation=True,
                    tracking_disable=True,
                    leave_skip_state_check=True
                ).create(leave_vals_list)

                if self.leave_type_id.leave_validation_type in ['hr', 'manager']:
                    leave_records.action_approve()
                elif self.leave_type_id.leave_validation_type == 'both':
                    leave_records.action_approve()
                    leave_records.action_validate()
            except Exception as e:
                _logger.warning(f"Bulk half-day leave creation failed: {str(e)}")
                raise ValidationError(f"Half-day leave creation failed: {str(e)}")

        result = self.env['half.day.leave.result.wizard'].create({
            'created_count': len(leave_vals_list),
            'skipped_line_ids': [
                (0, 0, {
                    'employee_id': emp.id,
                    'date': skip_date,
                    'reason': reason,
                }) for emp, skip_date, reason in skipped_details
            ],
        })
        return {
            'type': 'ir.actions.act_window',
            'name': 'Half Day Leave Result',
            'res_model': 'half.day.leave.result.wizard',
            'res_id': result.id,
            'view_mode': 'form',
            'target': 'new',
        }


class HalfDayLeaveResultWizard(models.TransientModel):
    _name = 'half.day.leave.result.wizard'
    _description = 'Half Day Leave Result'

    created_count = fields.Integer('Leaves Created', readonly=True)
    skipped_line_ids = fields.One2many(
        'half.day.leave.result.line', 'wizard_id', string='Skipped Days', readonly=True)


class HalfDayLeaveResultLine(models.TransientModel):
    _name = 'half.day.leave.result.line'
    _description = 'Half Day Leave Skipped Line'
    _order = 'date, employee_id'

    wizard_id = fields.Many2one('half.day.leave.result.wizard', ondelete='cascade')
    employee_id = fields.Many2one('hr.employee', string='Employee', readonly=True)
    biometric_no = fields.Char(related='employee_id.biometric_no', string='Biometric Code', readonly=True)
    date = fields.Date(readonly=True)
    reason = fields.Char(readonly=True)

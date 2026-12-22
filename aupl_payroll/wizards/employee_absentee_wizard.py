import logging
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, models, fields
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

def get_employee_leave_days(all_leaves, employee_id, paid_only=False):
    """
    Get the days when the employee is on leave between start_date and end_date.
    If paid_only is True, only days covered by a paid leave type are returned.
    """
    leaves = all_leaves.filtered(
        lambda emp_leave: emp_leave.employee_id == employee_id
        and (not paid_only or emp_leave.holiday_status_id.is_paid)
    )

    leave_days = set()  # to store the leave dates

    for leave in leaves:
        # If the leave is a multi-day leave, we'll consider all days between request_date_from and request_date_to
        leave_start = fields.Datetime.from_string(leave.request_date_from).date()
        leave_end = fields.Datetime.from_string(leave.request_date_to).date()

        # Loop through each day of the leave to add to leave_days set
        current_day = leave_start
        while current_day <= leave_end:
            leave_days.add(current_day)
            current_day += timedelta(days=1)

    return leave_days


class EmployeeAbsenteeWizard(models.TransientModel):
    _name = 'employee.absentee.wizard'
    _description = 'Employee Absentee Wizard'

    date_from = fields.Date(required=True)
    date_to = fields.Date(required=True)
    employee_ids = fields.Many2many('hr.employee', string='Employees')

    @api.onchange('date_from')
    def _onchange_date_from(self):
        """Auto-fill the end date with the last day of the start date's month."""
        if self.date_from:
            next_month = self.date_from + relativedelta(months=1)
            self.date_to = next_month.replace(day=1) - relativedelta(days=1)

    def action_create_absentee_leaves(self):
        if self.date_from > self.date_to:
            raise ValidationError("Start date cannot be after end date.")

        date_from = self.date_from
        date_to = min(self.date_to, fields.Date.today())

        leave_type = self.env['hr.leave.type'].search([('auto_entry', '=', True)], limit=1)
        if not leave_type:
            raise ValidationError('Configure at least one time off type with auto_entry = True.')

        # Batch fetch all data upfront
        public_holiday_dates = self.env['resource.calendar.leaves'].get_public_holidays(date_from,date_to)

        all_leaves = self.env['hr.leave'].search([
            ('date_from', '<=', date_to),
            ('date_to', '>=', date_from),
        ])

        attendances = self.env['salary.ot.calculation'].search([
            ('date', '>=', date_from),
            ('date', '<=', date_to),
        ])

        all_employees = self.employee_ids or attendances.mapped('employee_id')

        # Pre-compute all employee data in bulk
        emp_attendance_map = {}
        emp_weekly_offs_map = {}
        emp_leave_days_map = {}
        emp_paid_leave_days_map = {}
        emp_without_contract = []

        # Bulk compute attendance dates
        for att in attendances:
            if att.employee_id.id not in emp_attendance_map:
                emp_attendance_map[att.employee_id.id] = set()
            emp_attendance_map[att.employee_id.id].add(att.date)

        # Bulk compute weekly offs and leave days
        for emp in all_employees:
            weekly_offs = emp.get_weekly_off_dates(date_from, date_to)
            if not weekly_offs:
                emp_without_contract.append(emp)
                continue

            emp_weekly_offs_map[emp.id] = weekly_offs
            emp_leave_days_map[emp.id] = get_employee_leave_days(all_leaves, emp)
            emp_paid_leave_days_map[emp.id] = get_employee_leave_days(all_leaves, emp, paid_only=True)

        # Prepare bulk leave creation
        leave_vals_list = []

        for emp in all_employees:
            if emp.id not in emp_weekly_offs_map:
                continue

            emp_attendance_dates = emp_attendance_map.get(emp.id, set())
            weekly_offs = emp_weekly_offs_map[emp.id]
            leave_days = emp_leave_days_map[emp.id]
            paid_leave_days = emp_paid_leave_days_map.get(emp.id, set())

            date_iter = date_from
            while date_iter <= date_to:
                if (date_iter not in emp_attendance_dates and
                        date_iter not in public_holiday_dates and
                        date_iter not in weekly_offs and
                        date_iter not in leave_days and
                        date_iter not in paid_leave_days):
                    leave_vals_list.append({
                        'holiday_type': 'employee',
                        'holiday_status_id': leave_type.id,
                        'request_date_from': date_iter,
                        'request_date_to': date_iter,
                        'employee_id': emp.id,
                        'name': 'Auto Created Unplanned Leave',
                        'is_unplanned_leave': True,
                    })
                    leave_days.add(date_iter)  # Update for next iteration

                date_iter += timedelta(days=1)

        # Bulk create leaves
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

                # Bulk approve if needed
                if leave_type.leave_validation_type in ['hr', 'manager']:
                    leave_records.action_approve()
                elif leave_type.leave_validation_type == 'both':
                    leave_records.action_approve()
                    leave_records.action_validate()

            except Exception as e:
                _logger.warning(f"Bulk leave creation failed: {str(e)}")

        # Handle employees without contract
        if emp_without_contract:
            employee_names = ', \n'.join(emp.display_name for emp in emp_without_contract)
            msg = "Time off not created for employees without contract :\n" + employee_names

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'type': 'warning',
                    'sticky': True,
                    'message': msg,
                    'next': {'type': 'ir.actions.act_window_close'},
                }
            }

        return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'type': 'success',
                    'sticky': False,
                    'message': f"Absent Leaves {len(leave_vals_list)} Created",
                    'next': {'type': 'ir.actions.act_window_close'},
                }
            }

    def action_convert_public_holiday_to_unplanned(self):
        """Convert Public Holidays into Unplanned Leave if employee is absent
           3 days before and after"""
        if self.date_from > self.date_to:
            raise ValidationError("Start date cannot be after end date.")

        date_from = self.date_from - timedelta(days=3)
        date_to = min(self.date_to, fields.Date.today()) + timedelta(days=3)

        leave_type = self.env['hr.leave.type'].search([('auto_entry', '=', True)], limit=1)
        if not leave_type:
            raise ValidationError('Configure at least one time off type with auto_entry = True.')

        # 1. Get public holidays
        public_holiday_dates = self.env['resource.calendar.leaves'].get_public_holidays(date_from,date_to)

        if not public_holiday_dates:
            return None  # nothing to process

        # 2. Get all employees
        attendances = self.env['salary.ot.calculation'].search([
            ('date', '>=', date_from),
            ('date', '<=', date_to),
        ])
        all_employees = self.employee_ids or attendances.mapped('employee_id')

        # 3. Get all leaves in range
        all_leaves = self.env['hr.leave'].search([
            ('date_from', '<=', date_to),
            ('date_to', '>=', date_from),
        ])

        emp_weekly_offs_map = {}
        # Attendance map
        emp_attendance_map = {}
        emp_week_off_ot_line_id_map = {}
        for att in attendances:
            emp_attendance_map.setdefault(att.employee_id.id, set()).add(att.date)
            if att.is_week_off:
                emp_week_off_ot_line_id_map.setdefault(att.employee_id.id, set()).add(att.date)

        # Leave days map
        emp_leave_days_map = {}
        for emp in all_employees:
            emp_leave_days_map[emp.id] = get_employee_leave_days(all_leaves, emp)

        # 4. Iterate employees and check holidays
        holiday_leave_vals = []
        for emp in all_employees:

            weekly_offs = emp.get_weekly_off_dates(date_from, date_to)
            emp_weekly_offs_map[emp.id] = weekly_offs

            emp_weekoff_working_dates = emp_week_off_ot_line_id_map.get(emp.id, set())
            emp_attendance_dates = emp_attendance_map.get(emp.id, set())
            leave_days = emp_leave_days_map[emp.id]

            # include already existing leaves
            leave_days |= {l.request_date_from for l in all_leaves.filtered(lambda l: l.employee_id == emp)}
            leave_days |= set(emp_weekly_offs_map[emp.id])

            def is_leave_or_holiday(date):
                return date in (set(leave_days) | set(public_holiday_dates))

            def is_not_weekoff_working(date):
                return date not in emp_weekoff_working_dates

            for ph_date in public_holiday_dates:
                if ph_date in emp_attendance_dates or ph_date in leave_days:
                    continue

                before_absent = all(
                    is_leave_or_holiday(ph_date - timedelta(days=i)) and is_not_weekoff_working(
                        ph_date - timedelta(days=i))
                    for i in range(1, 4)
                )
                after_absent = all(
                    is_leave_or_holiday(ph_date - timedelta(days=i)) and is_not_weekoff_working(
                        ph_date - timedelta(days=i))
                    for i in range(1, 4)
                )

                if before_absent and after_absent:
                    holiday_leave_vals.append({
                        'holiday_type': 'employee',
                        'holiday_status_id': leave_type.id,
                        'request_date_from': ph_date,
                        'request_date_to': ph_date,
                        'employee_id': emp.id,
                        'name': 'Auto Converted Public Holiday to Unplanned Leave',
                        'is_unplanned_leave': True,
                        'state': 'validate'
                    })
                    leave_days.add(ph_date)

        # Bulk create holiday leaves
        if holiday_leave_vals:
            try:
                self.env['hr.leave'].with_context(
                    mail_create_nosubscribe=True,
                    mail_auto_subscribe_no_notify=True,
                    mail_activity_automation_skip=True,
                    leave_fast_create=True,
                    salary_simulation=True,
                    tracking_disable=True,
                    leave_skip_state_check=True
                ).create(holiday_leave_vals)
            except Exception as e:
                _logger.warning(f"Public holiday leave creation failed: {str(e)}")

        return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'type': 'warning',
                    'sticky': True,
                    'message': f"Public holiday timeoff {len(holiday_leave_vals)} records created.",
                    'next': {'type': 'ir.actions.act_window_close'},
                }
            }
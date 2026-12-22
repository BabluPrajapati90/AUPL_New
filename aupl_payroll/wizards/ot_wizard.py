import calendar
from datetime import date, timedelta, datetime, time

import pytz
from dateutil.relativedelta import relativedelta

from odoo import models, fields, api
from odoo.exceptions import ValidationError
from odoo.osv import expression

class EmployeeAttendanceReportWizard(models.TransientModel):
    _name = 'employee.attendance.report.wizard'
    _description = 'Employee Attendance Report Wizard'

    name = fields.Char(string="Report Name", compute="_compute_name", store=True)
    employee_id = fields.Many2one('hr.employee', string="Employee")
    department_ids = fields.Many2many('hr.department', string="Departments")
    report_html = fields.Html(string="Attendance Report HTML", readonly=True)
    report_type = fields.Selection([
        ('employee', 'Employee'),
        ('department', 'Department')
    ], string="Report Type", default='employee', required=True)

    display_type = fields.Selection([
        ('count', 'Count'),
        ('shift', 'Shift')
    ], string="Display Type", default='count', required=True)

    from_date = fields.Date(string="From Date", required=True, default=fields.Date.today)
    to_date = fields.Date(string="To Date")
    aupl_employee_type = fields.Selection([('staff', 'Staff'), ('labour', 'Labour')], string="Aupl Employee Type")
    job_ids = fields.Many2many('hr.job', string="Job Positions")

    @api.onchange('from_date')
    def _onchange_date_from(self):
        if self.from_date:
            next_month = self.from_date + relativedelta(months=1)
            last_day_of_month = next_month.replace(day=1) - relativedelta(days=1)
            self.to_date = last_day_of_month

    @api.depends('report_type', 'employee_id', 'department_ids', 'from_date', 'to_date')
    def _compute_name(self):
        for record in self:
            # Determine the report subject (employee or department)
            if record.report_type == 'employee' and record.employee_id:
                subject = record.employee_id.name
            elif record.report_type == 'department' and record.department_ids:
                subject = ", ".join(record.department_ids.mapped('name'))
            else:
                subject = dict(record._fields['report_type'].selection).get(record.report_type, 'All')

            # Format date range
            date_range = record.from_date.strftime('%Y-%m-%d')
            if record.to_date:
                date_range += f" to {record.to_date.strftime('%Y-%m-%d')}"

            # Set the name field
            record.name = f"Attendance Report - {subject} ({date_range})"


    @api.onchange('report_type')
    def _onchange_report_type(self):
        """Reset fields based on report type selection"""
        if self.report_type == 'employee':
            self.department_ids = [(5,)]
            self.aupl_employee_type = None
        else:
            self.employee_id = False

    @api.constrains('report_type', 'employee_id', 'department_ids')
    def _check_report_selection(self):
        """Ensure proper selection based on report type"""
        for record in self:
            if record.report_type == 'employee' and not record.employee_id:
                raise ValidationError('Please select an employee for Employee report type.')
            # if record.report_type == 'department' and not record.department_ids:
            #     raise ValidationError('Please select at least one department for Department report type.')

    def action_ot_calculation(self):
        return {
            "type": "ir.actions.act_window",
            "name":"OT Calculation",
            "res_model": "salary.ot.calculation",
            "views": [[False, "tree"], [False, "form"]],
            "context": {
                "create": False,

            },
            "domain": [('date', '>=', self.from_date), ('date', '<=', self.to_date),
                       ('employee_id', '=', self.employee_id.id)]
        }

    def action_open_payslips(self):
        return {
            "type": "ir.actions.act_window",
            "name":"Payslips",
            "res_model": "hr.payslip",
            "views": [[False, "tree"], [False, "form"]],
            "context": {
                "create": False,
                'edit': False
            },
            "domain": [('date_from', '>=', self.from_date), ('date_to', '<=', self.to_date),
                       ('employee_id', '=', self.employee_id.id)]
        }
    
    def action_open_time_off(self):
        return {
            "type": "ir.actions.act_window",
            "name":"Time Off",
            "res_model": "hr.leave",
            "views": [[False, "tree"], [False, "form"]],
            "context": {
                "create": False,
                'edit': False
            },
            "domain": [('date_from', '>=', self.from_date), ('date_from', '<=', self.to_date),
                       ('employee_id', '=', self.employee_id.id)]
        }

    def action_open_attendances(self):
        from_datetime = datetime.combine(self.from_date, time.min)
        to_datetime = datetime.combine(self.to_date, time.max)

        return {
            "type": "ir.actions.act_window",
            "name": "Attendances",
            "res_model": "hr.attendance",
            "views": [[False, "tree"], [False, "form"]],
            "context": {
                "create": 0
            },
            "domain": [
                ('check_in', '>=', from_datetime),
                ('check_in', '<=', to_datetime),
                ('employee_id', '=', self.employee_id.id)
            ]
        }

    def generate_table_headers(self):
        """Generates the table headers based on the date range."""
        html_content = """
        <div style="width: 100%;">
            <table border="1" cellpadding="10" cellspacing="5" style="width: 100%; margin-bottom:5px;border-collapse: collapse; border: 1px solid black; text-align:center;">
                <tbody>
                    <tr>
                        <td style="border: 2px solid black;font-weight:bold;width:5em">Legends:</td>
        """

        if self.display_type == 'count':
            html_content += """
                        <td style="border: 1px solid black;">Paid Leave</td>
                        <td style="color: #155724;background: #d4edda;width:2em;">P</td>
                        <td style="border: 1px solid black;">Planned Leave</td>
                        <td style="color: #9c0006;background: #e6f3ff;width:2em;">PL</td>
                        <td style="border: 1px solid black;">Unplanned Leave</td>
                        <td style="color: #9c0006;background: #ffc7ce;width:2em;">A</td>
                        <td style="border: 1px solid black;">Weekly Off</td>
                        <td style="background: #ed7d31;width:2em;">W</td>
                        <td style="border: 1px solid black;">Penalty WeekOff</td>
                        <td style="color: red;background: #ffeb9c;width:2em;">W</td>
                        <td style="border: 1px solid black;">Public Holiday</td>
                        <td style="color: white;background: green; width:2em;">H</td> 
                        <td style="border: 1px solid black;">Late In</td>
                        <td style="background: #cce5ff; width:2em;">1</td>    
                        <td style="border: 1px solid black;">Early Out</td>
                        <td style="background: #ffe0cc; width:2em;">1</td>
                        <td style="border: 1px solid black;">Late & Early</td>
                        <td style="background: linear-gradient(135deg, #d4c4eb 0%, #9380bc 100%); width:2em;">1</td>
                        <td style="border: 1px solid black;">Half Day Leave</td>
                        <td style="color: #856404;background: #fff3cd;width:2em;">0.5</td>
            """
        else:  # shift display type
            html_content += """
                        <td style="border: 1px solid black;">Day Shift</td>
                        <td style="color: black;background: #b6d7a8;width:2em;">D</td>
                        <td style="border: 1px solid black;">Night Shift</td>
                        <td style="color: white;background: #4a86e8;width:2em;">N</td>
                        <td style="border: 1px solid black;">No Shift</td>
                        <td style="color: black;background: #f4cccc;width:2em;">-</td>
                        <td style="border: 1px solid black;">Weekly Off</td>
                        <td style="background: #ed7d31;width:2em;">W</td>
                        <td style="border: 1px solid black;">Holiday</td>
                        <td style="color: white;background: green; width:2em;">H</td>
                        <td style="border: 1px solid black;">Paid Leave</td>
                        <td style="color: #155724;background: #d4edda;width:2em;">P</td>
                        <td style="border: 1px solid black;">Planned Leave</td>
                        <td style="color: #9c0006;background: #e6f3ff;width:2em;">PL</td>
                        <td style="border: 1px solid black;">Unplanned Leave</td>
                        <td style="color: #9c0006;background: #ffc7ce;width:2em;">A</td>
                        <td style="border: 1px solid black;">Half Day Leave</td>
                        <td style="color: #856404;background: #fff3cd;width:2em;">0.5</td>
            """

        html_content += """
                    </tr>
                </tbody>
            </table>
        </div>
        <table border="1" cellpadding="5" cellspacing="0" style="width: 100%; border-collapse: collapse; border: 1px solid black; text-align:center;">
            <thead>
                <tr style="position:sticky;top:0;background-color:background:#1E4E79;">
                    <th style="border: 1px solid black; background:#1E4E79 ;color:white">MONTH</th>
                    <th style="border: 1px solid black; background:#1E4E79;color:white">Day</th>
        """
        # Generate columns for each day in the date range
        for day in range(1, 32):
            html_content += f"<th style='border: 1px solid black;text-align:center; background:#1E4E79;color:white;'>{day}</th>"
        html_content += """
                    <th style="border: 1px solid black; background:#1E4E79 ;color:white">Present</th>
                    <th style="border: 1px solid black; background:#1E4E79 ;color:white">Late</th>
                    <th style="border: 1px solid black; background:#1E4E79 ;color:white">Planned</th>
                    <th style="border: 1px solid black; background:#1E4E79 ;color:white">Unplanned</th>
                    <th style="border: 1px solid black; background:#1E4E79 ;color:white">OT</th>
                </tr>
            </thead>
            <tbody>
        """
        return html_content

    def get_leave_info_for_date(self, employee_id, target_date, timezone_str="Asia/Kolkata"):
        """Check if employee is on leave on target_date, timezone aware."""
        tz = pytz.timezone(timezone_str)

        # Make target_date a full datetime range in local tz
        start_dt = tz.localize(datetime.combine(target_date, time.min))
        end_dt = tz.localize(datetime.combine(target_date, time.max))

        # Convert to UTC for DB comparison
        start_dt_utc = start_dt.astimezone(pytz.UTC)
        end_dt_utc = end_dt.astimezone(pytz.UTC)

        leave = self.env['hr.leave'].search([
            ('employee_id', '=', employee_id),
            ('date_from', '<=', end_dt_utc),
            ('date_to', '>=', start_dt_utc),
            ('state', '=', 'validate')
        ], limit=1)

        if leave:
            leave_fraction = leave._get_partial_day_fraction()
            return {
                'is_on_leave': True,
                'is_unplanned': getattr(leave, "is_unplanned_leave", False),
                'is_paid': leave.holiday_status_id.is_paid,
                'leave_type': leave.holiday_status_id.name,
                'is_half_day': leave_fraction < 1,
                'leave_fraction': leave_fraction,
            }
        return {
            'is_on_leave': False,
            'is_unplanned': False,
            'is_paid': False,
            'leave_type': None,
            'is_half_day': False,
            'leave_fraction': 0.0,
        }

    def generate_report_html_month(self, employee_id, month, year):
        """Generates the HTML content for the report with fixed logic."""
        start_date = date(year, month, 1)
        end_date = date(year, month, calendar.monthrange(year, month)[1])
        today = fields.Date.today()  # Get today's date

        # Search for OT calculation records for the given employee and month
        ot_lines = self.env['salary.ot.calculation'].search([
            ('employee_id', '=', employee_id.id),
            ('date', '>=', start_date),
            ('date', '<=', end_date),
        ])

        # Get employee's payslip for this period to check actual working date range
        payslip = self.env['hr.payslip'].search([
            ('employee_id', '=', employee_id.id),
            ('date_from', '<=', start_date),
            ('date_to', '>=', end_date),
        ], limit=1)

        # If no payslip found, use month boundaries
        actual_start_date = payslip.date_from if payslip else start_date
        actual_end_date = payslip.date_to if payslip else end_date

        public_holiday_dates = self.env['resource.calendar.leaves'].get_public_holidays()
        emp_contract = employee_id.sudo().get_employee_contract()
        if not emp_contract:
            raise ValidationError('Employee does not have any contract.')

        week_off = emp_contract.get_week_off_for_date(start_date)
        weekly_off_day = int(week_off.get('weekly_off'))
        sec_weekly_off_day = int(week_off.get('sec_weekly_off') or -1)

        data = self.get_penalty_leaves(employee_id, emp_contract, public_holiday_dates, month, year)
        weekly_off_count = data.get('weekly_off_count', 0)
        paid_leave_count = data.get('paid_leave_count', 0)
        penalty_week_offs = data.get('penalty_week_offs')
        leave_count = data.get('leave_count')
        public_holiday_count = data.get('public_holiday_count', 0)

        total_att = total_ot = late_days = 0

        report_lines = {day: {'attendance_count': 0, 'ot_hours': 0, 'early_out': 0, 'late_in': 0, 'shift': 'none',
                              'is_week_off': False} for
                        day in range(1, calendar.monthrange(year, month)[1] + 1)}
        present_days = 0

        # Group by day and calculate attendance count and OT hours
        for line in ot_lines:
            day = line.date.day
            report_lines[day]['attendance_count'] += line.attendance_count
            report_lines[day]['is_week_off'] = line.is_week_off
            report_lines[day]['ot_hours'] += line.ot_hours
            report_lines[day]['shift'] = line.shift
            present_days += line.attendance_count
            # Count all attendance (including worked weekly-offs / holidays),
            # same as the payslip working-days computation. For non-OT contracts
            # a worked weekly-off counts twice (e.g. W1 = 2 present days): once
            # here and once via the weekly-off count below.
            total_att += line.attendance_count
            total_ot += line.ot_hours
            late_days += 1 if line.late_in and line.late_in > 0.1 else 0
            report_lines[day]['late_in'] += line.late_in and line.late_in > 0.1 or 0
            report_lines[day]['early_out'] += line.early_out
            report_lines[day]['is_holiday'] = line.is_holiday

        # Paid leaves, non-penalized weekly offs and holidays count as present.
        # Penalty weekly offs are excluded - they are a penalty, not paid days.
        # OT contracts: weekly offs worked are compensated via OT hours, so
        # deduct them to avoid counting them twice (payslip parity).
        weekly_off_payable = weekly_off_count
        if emp_contract.is_overtime_applicable:
            weekly_off_payable -= employee_id.get_week_off_deduction(start_date, end_date)
        total_att += paid_leave_count + max(0, weekly_off_payable) + public_holiday_count

        # Mirror the payslip: no attendance and no paid leave means no payable
        # days at all (weekly offs / holidays are not paid either).
        if present_days <= 0 and paid_leave_count <= 0:
            total_att = 0

        # Generate HTML content
        html_content = f"""
            <tr style="border-top:3px solid black">
                <th rowspan="2" style="border: 2px solid black; background:#aeb6bf ;">{str(calendar.month_abbr[month].upper()) + "-" + str(year)}</th>
                <td style="border: 1px solid black;background:#1E4E79;color:white"><strong>{'Att.' if self.display_type == 'count' else 'Shift'}</strong></td>
        """

        penalty_and_a_count = 0
        planned_leave_count = 0
        unplanned_leave_count = 0
        day_in_month = calendar.monthrange(year, month)[1]

        for day in range(1, day_in_month + 1):
            attendance_count = report_lines.get(day, {}).get('attendance_count', 0)
            ot_hours = report_lines.get(day, {}).get('ot_hours', 0)
            late_in = report_lines.get(day, {}).get('late_in', 0)
            early_out = report_lines.get(day, {}).get('early_out', 0)
            shift = report_lines.get(day, {}).get('shift', 'none')
            is_week_off = report_lines.get(day, {}).get('is_week_off', False)
            is_holiday = report_lines.get(day, {}).get('is_holiday', False)
            style = ""

            date_in_month = date(year, month, day)

            # FIXED LOGIC: Check if date is within actual working range and not in future
            is_future_date = date_in_month > today
            is_within_working_range = actual_start_date <= date_in_month <= actual_end_date
            is_before_doj = date_in_month < employee_id.doj
            is_after_relieving_date = employee_id.relieving_date and date_in_month > employee_id.relieving_date

            # Get leave information for this date
            leave_info = self.get_leave_info_for_date(employee_id.id, date_in_month)

            if self.display_type == 'count':
                # Handle attendance based on various conditions
                if attendance_count > 0:
                    #OT is not applicable here
                    # Employee was present
                    if attendance_count == 1.0:
                        attendance_count = 1
                    if leave_info['is_on_leave'] and leave_info['is_half_day']:
                        # Worked part of the day and has a half-day leave:
                        # paid leave tops the day up (0.5 + 0.5 shows as 1),
                        # unpaid leave just flags the day
                        if leave_info['is_paid']:
                            attendance_count = round(attendance_count + leave_info['leave_fraction'], 2)
                        style = "color: #856404;background: #fff3cd;"
                    if is_holiday:
                        attendance_count = 'H' + str(attendance_count)
                        style = "color: white;background: green;"
                    elif is_week_off:
                        attendance_count = 'W' + str(attendance_count)
                        style = "background:#ed7d31"
                elif attendance_count == 0 and ot_hours > 0:
                    # Zero attendance but has OT (working on weekly off)
                    # OT is applicable here
                    if is_holiday:
                        attendance_count = 'H'
                        style = "color: white;background: green;"
                    elif is_week_off:
                        attendance_count = 'W'
                        style = "background:#ed7d31"
                        
                else:
                    # Zero attendance and no OT
                    if is_future_date or is_before_doj or is_after_relieving_date:
                        # Future date - leave blank or show as not applicable
                        attendance_count = ''
                        style = "background: #f8f9fa; color: #6c757d;"
                    elif not is_within_working_range:
                        # Outside working range - leave blank
                        attendance_count = ''
                        style = "background: #f8f9fa;"

                    elif date_in_month in public_holiday_dates:
                        attendance_count = 'H'
                        style = "color: white;background: green;"

                    elif date_in_month.weekday() in [weekly_off_day, sec_weekly_off_day]:
                        # A half-day leave on a weekly off shows its fraction as
                        # the attendance count but keeps the weekly-off color; the
                        # day is still paid once as a weekly off (display only).
                        half_day_value = round(leave_info['leave_fraction'], 2) \
                            if leave_info['is_on_leave'] and leave_info['is_half_day'] else 'W'
                        if penalty_week_offs and date_in_month.strftime('%d/%m/%Y') in penalty_week_offs.split(', '):
                            attendance_count = half_day_value
                            style = "color: red;background: #ffeb9c;"
                            penalty_and_a_count += 1
                        else:
                            attendance_count = half_day_value
                            style = "background: #ed7d31;"

                    elif leave_info['is_on_leave'] and leave_info['is_paid']:
                        # Paid leave is treated as a present/working day
                        if leave_info['is_half_day']:
                            attendance_count = round(leave_info['leave_fraction'], 2)
                            style = "color: #856404;background: #fff3cd;"
                        else:
                            attendance_count = 'P'
                            style = "color: #155724;background: #d4edda;"

                    elif leave_info['is_on_leave']:
                        # Employee is on leave - differentiate between planned and unplanned
                        if leave_info['is_unplanned']:
                            attendance_count = round(leave_info['leave_fraction'], 2) if leave_info['is_half_day'] else 'A'
                            style = "color: #9c0006;background: #ffc7ce;"
                            unplanned_leave_count += leave_info['leave_fraction']
                        else:
                            attendance_count = round(leave_info['leave_fraction'], 2) if leave_info['is_half_day'] else 'PL'
                            style = "color: #9c0006;background: #e6f3ff;"
                            planned_leave_count += leave_info['leave_fraction']
                        penalty_and_a_count += leave_info['leave_fraction']

                    else:
                        # Check if there's any OT data for this employee on this day
                        has_ot_record = any(line.date.day == day for line in ot_lines)
                        if has_ot_record:
                            # Employee has OT record but zero attendance and no OT - NA
                            attendance_count = 'NA'
                            style = "background: #9c0006; color: #ffc7ce;"
                        else:
                            # No OT record at all - Absent (unplanned)
                            penalty_and_a_count += 1
                            unplanned_leave_count += 1
                            attendance_count = 'A'
                            style = "color: #9c0006;background: #ffc7ce;"

                # Handle late/early indicators (only for present days)
                if attendance_count not in ['', 'A', 'PL', 'NA', 'H'] and not str(attendance_count).startswith('W'):
                    if late_in and early_out:
                        if not style:
                            style = "background: linear-gradient(135deg, #d4c4eb 0%, #9380bc 100%);"
                        else:
                            style += "outline: 3px solid #9380bc;"
                    elif late_in:
                        if not style:
                            style = "background: #cce5ff;"
                        else:
                            style += "outline: 3px solid #cce5ff;"
                    elif early_out:
                        if not style:
                            style = "background: #ffe0cc;"
                        else:
                            style += "outline: 3px solid #ffe0cc;"

            else:
                # Shift display logic with same future date handling
                if attendance_count > 0:
                    if shift == 'day':
                        display_value = 'D'
                        style = "color: black;background: #b6d7a8;"
                    elif shift == 'night':
                        display_value = 'N'
                        style = "color: white;background: #4a86e8;"
                    else:
                        display_value = '-'
                        style = "color: black;background: #f4cccc;"
                else:
                    if is_future_date or is_before_doj:
                        display_value = ''
                        style = "background: #f8f9fa; color: #6c757d;"
                    elif not is_within_working_range:
                        display_value = ''
                        style = "background: #f8f9fa;"
                    elif date_in_month in public_holiday_dates:
                        display_value = 'H'
                        style = "color: white;background: green;"
                    elif date_in_month.weekday() in [weekly_off_day, sec_weekly_off_day]:
                        # Same rule as the count display: a half-day leave on a
                        # weekly off shows its fraction, keeping the W color.
                        display_value = round(leave_info['leave_fraction'], 2) \
                            if leave_info['is_on_leave'] and leave_info['is_half_day'] else 'W'
                        style = "background: #ed7d31;"
                    elif leave_info['is_on_leave'] and leave_info['is_paid']:
                        # Paid leave is treated as a present/working day
                        if leave_info['is_half_day']:
                            display_value = round(leave_info['leave_fraction'], 2)
                            style = "color: #856404;background: #fff3cd;"
                        else:
                            display_value = 'P'
                            style = "color: #155724;background: #d4edda;"
                    elif leave_info['is_on_leave']:
                        # Employee is on leave - differentiate between planned and unplanned
                        if leave_info['is_unplanned']:
                            display_value = round(leave_info['leave_fraction'], 2) if leave_info['is_half_day'] else 'A'
                            style = "color: #9c0006;background: #ffc7ce;"
                            unplanned_leave_count += leave_info['leave_fraction']
                        else:
                            display_value = round(leave_info['leave_fraction'], 2) if leave_info['is_half_day'] else 'PL'
                            style = "color: #9c0006;background: #e6f3ff;"
                            planned_leave_count += leave_info['leave_fraction']
                        penalty_and_a_count += leave_info['leave_fraction']
                    else:
                        penalty_and_a_count += 1
                        unplanned_leave_count += 1
                        display_value = 'A'
                        style = "color: #9c0006;background: #ffc7ce;"

                attendance_count = display_value

            html_content += f"<td style='border: 1px solid black;min-width:2em;text-align:center;{style}'>{attendance_count or ''}</td>"

        # Handle month-end padding
        if day_in_month == 28:
            html_content += "<td colspan='3' rowspan='2' style='border: 1px solid black;'/>"
        elif day_in_month == 29:
            html_content += "<td colspan='2' rowspan='2' style='border: 1px solid black;'/>"
        elif day_in_month == 30:
            html_content += "<td rowspan='2' style='border: 1px solid black;'/>"

        html_content += f"""
            <th rowspan="2" style='border: 1px solid black;background:#aeb6bf ;'>{round(total_att, 2)}</td>
            <th rowspan="2" style='border: 1px solid black;background:#aeb6bf ;'>{round(late_days, 2)}</td>
            <th rowspan="2" style='border: 1px solid black;background:#aeb6bf ;'>{round(planned_leave_count, 2)}</td>
            <th rowspan="2" style='border: 1px solid black;background:#aeb6bf ;'>{round(unplanned_leave_count, 2)}</td>
            <th rowspan="2" style='border: 1px solid black;background:#aeb6bf ;'>{round(total_ot, 2)}</td>
            </tr>
            <tr>
                <td style="border: 1px solid black; background:#1E4E79;color:white"><strong>OT</strong></td>
        """

        # OT hours row
        for day in range(1, calendar.monthrange(year, month)[1] + 1):
            date_in_month = date(year, month, day)
            is_future_date = date_in_month > today
            ot_hours = report_lines.get(day, {}).get('ot_hours', '')

            # Don't show OT for future dates
            if is_future_date:
                ot_hours = ''

            html_content += f"<td style='border: 1px solid black;text-align:center;'>{ot_hours or ''}</td>"

        html_content += "</tr>"
        return html_content

    def generate_report_html(self, from_date, to_date):
        """Generates the complete HTML report for the selected date range."""

        def get_distinct_month_year(from_date, to_date):
            """Returns a list of distinct (month, year) tuples between from_date and to_date."""
            distinct_month_years = set()
            # Start from from_date
            current_date = from_date
            if not to_date:
                to_date = current_date
            # Loop until we reach the to_date
            while current_date <= to_date:
                # Add (month, year) tuple to the set
                distinct_month_years.add((current_date.year, current_date.month))
                # Move to the next day
                current_date += timedelta(days=1)
            # Convert the set to a sorted list of tuples
            sorted_month_years = sorted(distinct_month_years)
            return sorted_month_years

        # Generate headers for the date range
        html_content = self.generate_table_headers()
        domain = []
        employees = []

        # Filter by custom employee type if given
        if self.aupl_employee_type:
            domain = expression.AND([domain, [('aupl_employee_type', '=', self.aupl_employee_type)]])

        if self.report_type == 'employee' and self.employee_id:
            if self.job_ids and self.employee_id.job_id not in self.job_ids:
                raise ValidationError(
                    f"Selected employee ({self.employee_id.name}) does not have any of the selected job positions."
                )
            employees = [self.employee_id]
        elif self.report_type == 'department' and self.department_ids:
            domain = expression.AND([domain, [('department_id', 'in', self.department_ids.ids)]])
            if self.job_ids:
                domain = expression.AND([domain, [('job_id', 'in', self.job_ids.ids)]])
            employees = self.env['hr.employee'].search(domain)
            if not employees:
                dept_names = ", ".join(self.department_ids.mapped('name'))
                raise ValidationError(f"No employees found in the selected departments: {dept_names}.")
        else:
            if self.job_ids:
                domain = expression.AND([domain, [('job_id', 'in', self.job_ids.ids)]])
            employees = self.env['hr.employee'].search(domain)
        # For department report, create combined report for all employees
        employee_reports = {}
        for employee in employees:
            employee_html = ""
            for year, month in get_distinct_month_year(from_date, to_date):
                try:
                    employee_html += self.generate_report_html_month(employee, month, year)
                except ValidationError as e:
                    # Skip employees without contracts and continue with others
                    if "Employee does not have any contract" in str(e):
                        continue
                    else:
                        raise e

            if employee_html:  # Only add if we successfully generated content
                employee_reports[employee] = employee_html

        if not employee_reports:
            raise ValidationError("No valid data found for the selected criteria.")

        # Combine all employee reports
        for employee, report in employee_reports.items():
            html_content += f"""
            <tr>
                <td colspan="38" style="text-align: left; padding: 10px; background-color: #f2f2f2; font-weight: bold;">
                    Employee: {employee.display_name} ({employee.department_id.name})
                </td>
            </tr>
            {report}
            """

        # Close the table
        html_content += """
                </tbody>
                </table>
                """

        return {
            'employee_id': self.employee_id.id if self.employee_id else False,
            'department_ids': [(6, 0, self.department_ids.ids)],
            'aupl_employee_type': self.aupl_employee_type or False,
            'job_ids': [(6, 0, self.job_ids.ids)],
            'report_type': self.report_type,
            'display_type': self.display_type,
            'from_date': self.from_date,
            'to_date': self.to_date,
            'report_html': html_content,
        }

    def refresh_data(self):
        create_data = self.generate_report_html(self.from_date, self.to_date)
        self.report_html = create_data.get('report_html')

    def action_generate_report(self):
        # Generate HTML for the selected criteria
        create_data = self.generate_report_html(self.from_date, self.to_date)

        # Set the HTML content in the report_html field
        res_id = self.create(create_data)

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

    def get_penalty_leaves(self, employee_id, contract, public_holiday_dates, month, year):
        """Calculates penalty leaves based on employee's weekly offs."""
        date_from = date(year, month, 1)
        if date_from < employee_id.doj:
            date_from = employee_id.doj

        date_to = date(year, month, calendar.monthrange(year, month)[1])
        date_to = min(date_to, fields.Date.today())
        if employee_id.relieving_date and employee_id.relieving_date < date_to:
            date_to = employee_id.relieving_date

        # Employee leave count (now includes both planned and unplanned), excluding paid leaves.
        # Fractional: a half-day leave counts 0.5, same as the payslip.
        leave_count = employee_id.get_leave_count_between(date_from, date_to, exclude_paid=True)

        weekly_off_policy = self.env['weekly.off.policy'].search([
            ('leave_count_from', '<=', leave_count),
            ('leave_count_to', '>=', leave_count)
        ])

        # Calculate weekly off days
        weekly_off_days = employee_id.get_weekly_off_dates(date_from, date_to)

        # Paid leaves count as paid days - mirroring hr.employee.get_working_days:
        # partial (half-day) paid leaves always add their fraction, even on
        # fully worked days; full-day paid leaves keep the historical top-up
        # cap of 1.0/day against attendance.
        # Weekly offs: a full-day paid leave is counted as a weekly off, not
        # as a paid day. A paid half-day leave REPLACES the weekly-off pay -
        # its fraction counts as paid leave and the date is removed from the
        # payable weekly offs below.
        weekly_off_dates = set(weekly_off_days)
        paid_leave_fractions = employee_id.get_leave_day_fractions(date_from, date_to, paid_only=True)
        ot_lines_att = self.env['salary.ot.calculation'].search([
            ('employee_id', '=', employee_id.id),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
        ])
        attendance_by_date = {}
        for ot_line in ot_lines_att:
            attendance_by_date[ot_line.date] = attendance_by_date.get(ot_line.date, 0.0) + ot_line.attendance_count
        paid_leave_count = 0.0
        half_leave_week_offs = {}
        for leave_date, fraction in paid_leave_fractions.items():
            if leave_date in weekly_off_dates:
                if fraction >= 1.0:
                    continue
                paid_leave_count += fraction
                half_leave_week_offs[leave_date] = fraction
            elif fraction < 1.0:
                paid_leave_count += fraction
            else:
                paid_leave_count += min(fraction, max(0.0, 1.0 - attendance_by_date.get(leave_date, 0.0)))

        penalty_week_offs = ''
        if weekly_off_policy.weekly_off_deducted:
            penalty_week_offs_arr = weekly_off_days[-weekly_off_policy.weekly_off_deducted:]
            penalty_week_offs = ", ".join([dtt.strftime('%d/%m/%Y') for dtt in penalty_week_offs_arr])
            weekly_off_days = weekly_off_days[:-weekly_off_policy.weekly_off_deducted]

        # Weekly offs covered by a paid half-day leave pay only the 0.5 leave
        # (added to paid_leave_count above), not a full weekly-off day.
        if half_leave_week_offs:
            weekly_off_days = [d for d in weekly_off_days if d not in half_leave_week_offs]

        # Holidays covered by any leave (paid or unpaid) are counted on the
        # leave side, not as holidays - same rule as the payslip.
        all_leave_dates = employee_id.get_employee_leave_dates(date_from, date_to)
        public_holiday_count = 0
        for dt in public_holiday_dates:
            if date_from <= dt <= date_to and dt not in all_leave_dates:
                public_holiday_count += 1

        return {
            'weekly_off_count': len(weekly_off_days),
            'paid_leave_count': paid_leave_count,
            'penalty_week_offs': penalty_week_offs,
            'leave_count': leave_count,
            'penalty_week_off': weekly_off_policy.weekly_off_deducted,
            'public_holiday_count': public_holiday_count,
        }

    def action_print_pdf(self):
        """Print the report HTML as PDF"""
        # Ensure we have report data
        if not self.report_html:
            raise ValidationError('Please generate the report first.')

        # Return the report action
        return self.env.ref('aupl_payroll.action_report_employee_attendance').report_action(self)

    def generate_xlsx_content(self):
        """Generate Excel file content from HTML table"""
        import io
        import xlsxwriter
        from bs4 import BeautifulSoup

        # Ensure we have report data
        if not self.report_html:
            raise ValidationError('Please generate the report first.')

        # Create a workbook and add a worksheet
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('Attendance Report')

        # Add formats
        header_format = workbook.add_format({
            'bold': True,
            'bg_color': '#1E4E79',
            'color': 'white',
            'align': 'center',
            'valign': 'vcenter',
            'border': 1
        })

        title_format = workbook.add_format({
            'bold': True,
            'font_size': 14,
            'align': 'center',
            'valign': 'vcenter'
        })

        cell_format = workbook.add_format({
            'align': 'center',
            'valign': 'vcenter',
            'border': 1
        })

        # Add title rows
        report_title = "Attendance Report"
        if self.employee_id:
            report_title += f" - {self.employee_id.name}"
        elif self.department_ids:
            report_title += f" - {', '.join(self.department_ids.mapped('name'))}"

        date_range = f"Period: {self.from_date.strftime('%Y-%m-%d')}"
        if self.to_date:
            date_range += f" to {self.to_date.strftime('%Y-%m-%d')}"

        # Write title and date range
        worksheet.merge_range(0, 0, 0, 36, report_title, title_format)
        worksheet.merge_range(1, 0, 1, 36, date_range, title_format)

        # Start table content from row 3
        row_offset = 3

        # Parse the HTML to extract table data
        soup = BeautifulSoup(self.report_html, 'html.parser')

        # Find all tables in the HTML
        tables = soup.find_all('table')

        # Skip the legend table and process the main table
        main_table = tables[1] if len(tables) > 1 else tables[0]

        # Process header rows
        header_rows = main_table.find('thead').find_all('tr')
        row_idx = row_offset

        for tr in header_rows:
            col_idx = 0
            for th in tr.find_all(['th']):
                content = th.text.strip()
                worksheet.write(row_idx, col_idx, content, header_format)

                # Handle colspan
                colspan = int(th.get('colspan', 1))
                if colspan > 1:
                    worksheet.merge_range(row_idx, col_idx, row_idx, col_idx + colspan - 1, content, header_format)
                    col_idx += colspan
                else:
                    col_idx += 1
            row_idx += 1

        # Process data rows
        data_rows = main_table.find('tbody').find_all('tr')

        for tr in data_rows:
            col_idx = 0
            for td in tr.find_all(['td', 'th']):
                content = td.text.strip()

                # Try to convert content to number if possible
                try:
                    # Check if it's a pure number
                    if content.replace('.', '', 1).isdigit():
                        content = float(content) if '.' in content else int(content)
                except (ValueError, AttributeError):
                    # Keep as string if conversion fails
                    pass

                # Extract background color for formatting
                style = td.get('style', '')
                cell_style = cell_format

                # Create a custom format based on cell style
                bg_color = None
                if 'background:' in style or 'background-color:' in style:
                    # Extract the color
                    import re
                    bg_match = re.search(
                        r'background(?:-color)?:\s*(#[a-fA-F0-9]{6}|#[a-fA-F0-9]{3}|rgb\(\d+,\s*\d+,\s*\d+\))', style)
                    if bg_match:
                        bg_color = bg_match.group(1)

                if bg_color:
                    custom_format = workbook.add_format({
                        'align': 'center',
                        'valign': 'vcenter',
                        'border': 1,
                        'bg_color': bg_color if bg_color.startswith('#') else '#FFFFFF'
                        # Default to white if not a hex color
                    })
                    cell_style = custom_format

                # Handle colspan and rowspan
                colspan = int(td.get('colspan', 1))
                rowspan = int(td.get('rowspan', 1))

                if colspan > 1 or rowspan > 1:
                    worksheet.merge_range(row_idx, col_idx, row_idx + rowspan - 1, col_idx + colspan - 1, content,
                                          cell_style)
                    col_idx += colspan
                else:
                    if content == 'OT':
                        col_idx += 1
                    worksheet.write(row_idx, col_idx, content, cell_style)
                    col_idx += 1
            row_idx += 1

        # Adjust column widths
        worksheet.set_column(0, 0, 15)  # Month column
        worksheet.set_column(1, 1, 8)  # Day column
        worksheet.set_column(2, 32, 5)  # Day number columns
        worksheet.set_column(33, 36, 10)  # Summary columns

        workbook.close()

        # Return the Excel file content
        output.seek(0)
        return output.read()

    def action_export_excel(self):
        """Create an action to download the Excel report"""
        # Set file name based on report parameters
        filename = "Attendance_Report"
        if self.employee_id:
            filename += f"_{self.employee_id.name}"
        elif self.department_ids:
            filename += f"_{'_'.join(self.department_ids.mapped('name'))}"
        filename += f"_{self.from_date.strftime('%Y-%m-%d')}"
        if self.to_date:
            filename += f"_to_{self.to_date.strftime('%Y-%m-%d')}"
        filename += ".xlsx"

        # Return the action
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/employee.attendance.report.wizard/%s/xlsx_report/%s?download=true' % (
            self.id, filename),
            'target': 'self',
        }
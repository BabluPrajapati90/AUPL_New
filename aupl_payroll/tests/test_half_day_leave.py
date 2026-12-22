# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, datetime, timedelta

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install', 'aupl_half_day_leave')
class TestHalfDayLeave(TransactionCase):
    """Tests for half-day leave support in aupl_payroll.

    Half-day leaves (request_unit_half, number_of_days = 0.5) must count
    fractionally in working days, paid/unpaid leave counts and the weekly-off
    penalty, while full-day leaves keep the historical whole-day behavior.
    """

    @classmethod
    def setUpClass(cls):
        super(TestHalfDayLeave, cls).setUpClass()
        cls.env.user.tz = 'Asia/Kolkata'

        # June 2026: Sundays on 7, 14, 21, 28 (4 weekly offs, no public holiday)
        cls.date_from = date(2026, 6, 1)
        cls.date_to = date(2026, 6, 30)

        cls.paid_leave_type = cls.env['hr.leave.type'].create({
            'name': 'Test Half Day Paid Leave',
            'is_paid': True,
            'requires_allocation': 'no',
            'leave_validation_type': 'no_validation',
        })
        cls.unpaid_leave_type = cls.env['hr.leave.type'].create({
            'name': 'Test Half Day Unpaid Leave',
            'is_paid': False,
            'requires_allocation': 'no',
            'leave_validation_type': 'hr',
        })

        cls.department = cls.env['hr.department'].create({'name': 'Test Dept HD'})
        cls.job = cls.env['hr.job'].create({'name': 'Test Job HD'})

        # 8h/day 7-day calendar so half-day leaves validate on any day
        # (including weekly offs) and number_of_days is exactly 0.5 (Odoo
        # computes leave times from the employee calendar). Weekly-off status
        # still comes from the contract's weekly_off field, not the calendar.
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Test Calendar HD',
            'hours_per_day': 8.0,
            'attendance_ids': [
                (0, 0, {'name': f'{d} Morning', 'dayofweek': str(d),
                        'hour_from': 9.0, 'hour_to': 13.0, 'day_period': 'morning'})
                for d in range(7)
            ] + [
                (0, 0, {'name': f'{d} Afternoon', 'dayofweek': str(d),
                        'hour_from': 14.0, 'hour_to': 18.0, 'day_period': 'afternoon'})
                for d in range(7)
            ],
        })

        cls.employee = cls.env['hr.employee'].create({
            'name': 'Test Employee HD',
            'doj': cls.date_from,
            'tz': 'Asia/Kolkata',
            'department_id': cls.department.id,
            'job_id': cls.job.id,
            'resource_calendar_id': cls.calendar.id,
        })

        cls.structure_contractor = cls.env.ref('aupl_payroll.aupl_payroll_employee_salary_structure')

        cls.contract = cls.env['hr.contract'].create({
            'name': 'Test Contract HD',
            'employee_id': cls.employee.id,
            'date_start': cls.date_from,
            'wage': 30000.0,
            'actual_salary_rate': 30000.0,
            'structure_type_id': cls.structure_contractor.type_id.id,
            'weekly_off': '6',  # Sunday
            'duty_hours': 8.0,
            'resource_calendar_id': cls.calendar.id,
            'state': 'open',
        })
        cls.employee.contract_id = cls.contract.id

    def _create_half_day_leave(self, leave_type, day, period='am'):
        """Create and validate a half-day leave on ``date(2026, 6, day)``."""
        leave = self.env['hr.leave'].with_context(
            leave_skip_state_check=True,
            salary_simulation=True,
        ).create({
            'holiday_type': 'employee',
            'holiday_status_id': leave_type.id,
            'request_date_from': date(2026, 6, day),
            'request_date_to': date(2026, 6, day),
            'request_unit_half': True,
            'request_date_from_period': period,
            'employee_id': self.employee.id,
            'name': 'Test Half Day Leave',
        })
        if leave.state != 'validate':
            if leave_type.leave_validation_type in ('hr', 'manager'):
                leave.action_approve()
            elif leave_type.leave_validation_type == 'both':
                leave.action_approve()
                leave.action_validate()
            elif leave_type.leave_validation_type == 'no_validation':
                leave.action_validate()
        return leave

    def _create_ot_line(self, day, work_hours=8.0):
        """Create an OT calculation line for a day in June 2026 with a single
        attendance of ``work_hours`` (check-in 06:30 IST)."""
        check_in = datetime(2026, 6, day, 1, 0, 0)  # 06:30 IST
        check_out = check_in + timedelta(hours=work_hours)
        return self.env['salary.ot.calculation'].create({
            'date': date(2026, 6, day),
            'employee_id': self.employee.id,
            'attendance_ids': [(0, 0, {
                'employee_id': self.employee.id,
                'check_in': check_in,
                'check_out': check_out,
            })],
        })

    def _create_payslip(self):
        return self.env['hr.payslip'].create({
            'name': 'Test Payslip HD',
            'employee_id': self.employee.id,
            'contract_id': self.contract.id,
            'struct_id': self.structure_contractor.id,
            'date_from': self.date_from,
            'date_to': self.date_to,
        })

    def test_half_day_leave_created_as_half(self):
        """A wizard-style half-day leave has a 0.5 day fraction."""
        leave = self._create_half_day_leave(self.paid_leave_type, 8)
        self.assertEqual(leave.state, 'validate')
        self.assertTrue(leave.request_unit_half)
        # 'day'-unit leave types ceil number_of_days to 1; the fraction
        # helper is what payroll/attendance counting relies on
        self.assertAlmostEqual(leave._get_partial_day_fraction(), 0.5)

    def test_half_day_paid_leave_adds_half_working_day(self):
        """A paid half-day leave with no attendance contributes 0.5 working day."""
        self._create_half_day_leave(self.paid_leave_type, 8)

        self.assertAlmostEqual(
            self.employee.get_paid_leave_count_between(self.date_from, self.date_to), 0.5)
        self.assertAlmostEqual(
            self.employee.get_working_days(self.date_from, self.date_to), 0.5)

    def test_worked_partial_day_plus_paid_half_leave_adds(self):
        """Worked part day + paid half-day leave = attendance_count + 0.5."""
        ot_line = self._create_ot_line(8, work_hours=4.0)
        self._create_half_day_leave(self.paid_leave_type, 8, period='pm')

        self.assertAlmostEqual(
            self.employee.get_working_days(self.date_from, self.date_to),
            ot_line.attendance_count + 0.5)

    def test_full_worked_day_plus_paid_half_leave_pays_one_and_half(self):
        """A paid half-day leave on a fully worked day adds on top:
        1.0 attendance + 0.5 leave = 1.5 working days, in the payslip too."""
        self.env['weekly.off.policy'].search([]).unlink()
        self._create_ot_line(8, work_hours=8.0)
        self._create_half_day_leave(self.paid_leave_type, 8, period='pm')

        self.assertAlmostEqual(
            self.employee.get_working_days(self.date_from, self.date_to), 1.5)

        payslip = self._create_payslip()
        payslip._compute_leaves_count()
        self.assertAlmostEqual(payslip.working_days, 1.5)
        # 1.5 working days + 4 Sundays + 0 holidays
        self.assertAlmostEqual(payslip.total_days, 5.5)

    def test_full_day_leave_still_counts_whole(self):
        """Regression: a full-day paid leave still counts as 1.0 per day."""
        leave = self.env['hr.leave'].with_context(
            leave_skip_state_check=True,
            salary_simulation=True,
        ).create({
            'holiday_type': 'employee',
            'holiday_status_id': self.paid_leave_type.id,
            'request_date_from': date(2026, 6, 8),
            'request_date_to': date(2026, 6, 9),
            'employee_id': self.employee.id,
            'name': 'Test Full Leave',
        })
        leave.action_validate()

        self.assertAlmostEqual(
            self.employee.get_paid_leave_count_between(self.date_from, self.date_to), 2.0)
        self.assertAlmostEqual(
            self.employee.get_working_days(self.date_from, self.date_to), 2.0)

    def test_half_day_unpaid_leave_fractional_penalty(self):
        """Two unpaid half-day leaves = 1.0 unpaid day for the weekly-off
        penalty policy and the payslip."""
        # Clear production policy rows (copied DB) so only this bracket matches;
        # TransactionCase rolls this back after the test.
        self.env['weekly.off.policy'].search([]).unlink()
        self.env['weekly.off.policy'].create({
            'leave_count_from': 1,
            'leave_count_to': 2,
            'weekly_off_deducted': 1,
        })
        self._create_ot_line(1, work_hours=8.0)  # at least one working day
        self._create_half_day_leave(self.unpaid_leave_type, 2)
        self._create_half_day_leave(self.unpaid_leave_type, 3)

        self.assertAlmostEqual(
            self.employee.get_leave_count_between(
                self.date_from, self.date_to, exclude_paid=True), 1.0)

        payslip = self._create_payslip()
        payslip._compute_leaves_count()
        self.assertAlmostEqual(payslip.unpaid_leave_count, 1.0)
        # 4 Sundays in June 2026, 1 deducted by the policy
        self.assertEqual(payslip.weekly_off_count, 3)
        self.assertTrue(payslip.penalty_week_offs)

    def test_wizard_creates_half_day_leaves_for_date_range(self):
        """The bulk wizard creates validated 0.5-day leaves per employee per
        date in the range, skipping weekly offs."""
        wizard = self.env['half.day.leave.wizard'].create({
            'date_from': date(2026, 6, 5),   # Friday
            'date_to': date(2026, 6, 8),     # Monday; Sunday 7th is weekly off
            'department_id': self.department.id,
            'job_id': self.job.id,
            'leave_type_id': self.unpaid_leave_type.id,
            'request_period': 'pm',
        })
        wizard.action_create_half_day_leaves()

        leaves = self.env['hr.leave'].search([
            ('employee_id', '=', self.employee.id),
            ('holiday_status_id', '=', self.unpaid_leave_type.id),
        ])
        self.assertEqual(len(leaves), 3)  # 5th, 6th, 8th - Sunday skipped
        self.assertTrue(all(l.request_unit_half for l in leaves))
        self.assertTrue(all(l.request_date_from_period == 'pm' for l in leaves))
        for leave in leaves:
            self.assertAlmostEqual(leave._get_partial_day_fraction(), 0.5)
            self.assertEqual(leave.state, 'validate')

    def _create_bulk_wizard(self, date_from, date_to):
        return self.env['half.day.leave.wizard'].create({
            'date_from': date_from,
            'date_to': date_to,
            'department_id': self.department.id,
            'job_id': self.job.id,
            'leave_type_id': self.unpaid_leave_type.id,
            'request_period': 'pm',
        })

    def test_wizard_skips_days_with_attendance_or_ot(self):
        """The wizard never creates a half-day leave on a day that already has
        attendance or an OT line (avoids conflicts in payroll/attendance)."""
        self._create_ot_line(5, work_hours=8.0)  # Friday: OT line with attendance
        self.env['hr.attendance'].create({       # Saturday: raw punch only
            'employee_id': self.employee.id,
            'check_in': datetime(2026, 6, 6, 3, 30),   # 09:00 IST
            'check_out': datetime(2026, 6, 6, 7, 30),  # 13:00 IST
        })

        wizard = self.env['half.day.leave.wizard'].create({
            'date_from': date(2026, 6, 5),   # Friday
            'date_to': date(2026, 6, 8),     # Monday; Sunday 7th is weekly off
            'department_id': self.department.id,
            'job_id': self.job.id,
            'leave_type_id': self.unpaid_leave_type.id,
            'request_period': 'pm',
        })
        wizard.action_create_half_day_leaves()

        leaves = self.env['hr.leave'].search([
            ('employee_id', '=', self.employee.id),
            ('holiday_status_id', '=', self.unpaid_leave_type.id),
        ])
        # Only Monday the 8th: 5th has an OT line, 6th has an attendance
        # punch, 7th is the weekly off.
        self.assertEqual(leaves.mapped('request_date_from'), [date(2026, 6, 8)])

    def test_result_dialog_lists_skips_with_reasons_and_biometric(self):
        """The wizard returns a result dialog with one skipped line per
        employee-day, carrying the biometric code and the exact skip reason."""
        self.employee.biometric_no = 'TST2383'
        self._create_ot_line(5, work_hours=8.0)               # Friday: worked
        self._create_half_day_leave(self.unpaid_leave_type, 8)  # Monday: on leave
        # Sunday 7th is the weekly off; Saturday 6th is clean

        action = self._create_bulk_wizard(
            date(2026, 6, 5), date(2026, 6, 8)).action_create_half_day_leaves()

        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], 'half.day.leave.result.wizard')
        self.assertEqual(action['view_mode'], 'form')
        self.assertEqual(action['target'], 'new')
        self.assertTrue(action['res_id'])

        result = self.env['half.day.leave.result.wizard'].browse(action['res_id'])
        self.assertEqual(result.created_count, 1)  # only Saturday the 6th
        self.assertEqual(len(result.skipped_line_ids), 3)

        skips = {(line.date, line.reason) for line in result.skipped_line_ids}
        self.assertEqual(skips, {
            (date(2026, 6, 5), 'Already Worked (Attendance/OT)'),
            (date(2026, 6, 7), 'Weekly Off'),
            (date(2026, 6, 8), 'Existing Time Off'),
        })
        for line in result.skipped_line_ids:
            self.assertEqual(line.employee_id, self.employee)
            self.assertEqual(line.biometric_no, 'TST2383')

    def test_result_dialog_reports_public_holiday_skip(self):
        """A public holiday in the range shows up as a skipped line with the
        Public Holiday reason."""
        self.env['resource.calendar.leaves'].create({
            'name': 'Test Holiday HD',
            'date_from': datetime(2026, 6, 5, 18, 30),  # 6/6 00:00 IST
            'date_to': datetime(2026, 6, 6, 18, 29),    # 6/6 23:59 IST
        })

        action = self._create_bulk_wizard(
            date(2026, 6, 6), date(2026, 6, 6)).action_create_half_day_leaves()

        result = self.env['half.day.leave.result.wizard'].browse(action['res_id'])
        self.assertEqual(result.created_count, 0)
        self.assertEqual(len(result.skipped_line_ids), 1)
        self.assertEqual(result.skipped_line_ids.date, date(2026, 6, 6))
        self.assertEqual(result.skipped_line_ids.reason, 'Public Holiday')

    def test_result_dialog_lists_every_skipped_employee(self):
        """Skipped lines are created per employee - multiple employees are all
        listed, not truncated or grouped away."""
        self.employee.biometric_no = 'TST2383'
        extra_employees = self.env['hr.employee']
        for i in range(3):
            extra_employees |= self.env['hr.employee'].create({
                'name': f'Test Employee HD {i}',
                'biometric_no': f'TST900{i}',
                'tz': 'Asia/Kolkata',
                'department_id': self.department.id,
                'job_id': self.job.id,
                'resource_calendar_id': self.calendar.id,
            })
        # Friday the 5th: everyone already has a full-day leave
        for emp in self.employee | extra_employees:
            self.env['hr.leave'].with_context(
                leave_skip_state_check=True,
                salary_simulation=True,
            ).create({
                'holiday_type': 'employee',
                'holiday_status_id': self.paid_leave_type.id,
                'request_date_from': date(2026, 6, 5),
                'request_date_to': date(2026, 6, 5),
                'employee_id': emp.id,
                'name': 'Existing Leave',
            })

        action = self._create_bulk_wizard(
            date(2026, 6, 5), date(2026, 6, 5)).action_create_half_day_leaves()

        result = self.env['half.day.leave.result.wizard'].browse(action['res_id'])
        self.assertEqual(result.created_count, 0)
        self.assertEqual(len(result.skipped_line_ids), 4)
        self.assertEqual(
            set(result.skipped_line_ids.mapped('reason')), {'Existing Time Off'})
        self.assertEqual(
            set(result.skipped_line_ids.mapped('employee_id')),
            set(self.employee | extra_employees))
        self.assertEqual(
            sorted(result.skipped_line_ids.mapped('biometric_no')),
            sorted((self.employee | extra_employees).mapped('biometric_no')))

    def test_paid_half_leave_on_weekly_off_pays_half_only(self):
        """A paid half-day leave on a weekly off REPLACES the weekly-off pay:
        the day pays 0.5 (the leave) instead of 1.0 (the weekly off)."""
        # Clear production policy rows (copied DB) to avoid singleton errors
        self.env['weekly.off.policy'].search([]).unlink()
        self._create_half_day_leave(self.paid_leave_type, 7)  # Sunday, weekly off

        self.assertIn(date(2026, 6, 7),
                      self.employee.get_weekly_off_dates(self.date_from, self.date_to))
        # The 0.5 leave counts as working days even on a weekly off
        self.assertAlmostEqual(
            self.employee.get_working_days(self.date_from, self.date_to), 0.5)
        self.assertEqual(
            self.employee.get_paid_half_leave_weekly_off_fractions(
                self.date_from, self.date_to),
            {date(2026, 6, 7): 0.5})

        # Payslip: 4 Sundays - 1 replaced by the half-day leave = 3 weekly offs
        payslip = self._create_payslip()
        payslip._compute_leaves_count()
        self.assertAlmostEqual(payslip.working_days, 0.5)
        self.assertEqual(payslip.weekly_off_count, 3)
        self.assertAlmostEqual(payslip.total_days, 3.5)

    def test_report_shows_half_day_on_weekly_off_with_w_color(self):
        """The attendance report shows the 0.5 fraction on a weekly-off day
        with a half-day leave, keeps the weekly-off color, and the Present
        total pays the day as 0.5 (not 1.0 weekly off + 0.5 leave)."""
        import re
        # Clear production policy rows (copied DB) to avoid singleton errors
        self.env['weekly.off.policy'].search([]).unlink()
        self._create_ot_line(1, work_hours=8.0)  # one worked day
        self._create_half_day_leave(self.paid_leave_type, 7)  # Sunday, weekly off

        report = self.env['employee.attendance.report.wizard'].create({
            'report_type': 'employee',
            'employee_id': self.employee.id,
            'display_type': 'count',
            'from_date': self.date_from,
            'to_date': self.date_to,
        })
        html = report.generate_report_html_month(self.employee, 6, 2026)

        # Day 7 cell: 0.5 with the weekly-off orange background
        self.assertTrue(
            re.search(r"<td style='[^']*#ed7d31;'>0\.5</td>", html),
            "Expected a 0.5 cell with the weekly-off color for Sunday the 7th")
        # Present total: 1 worked day + 3 weekly offs + 0.5 paid leave = 4.5;
        # the half-day leave replaces the weekly off instead of adding to it
        self.assertIn('>4.5</td>', html)

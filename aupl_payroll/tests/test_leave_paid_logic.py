# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, datetime, timedelta

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install', 'aupl_leave_paid')
class TestLeavePaidLogic(TransactionCase):
    """Tests for the paid/unpaid leave counting and weekly-off penalty logic
    in aupl_payroll.

    Covers the regression where leave types whose ``is_paid`` column was NULL
    in the database (never backfilled) were no longer counted as unpaid after
    the ``is_paid_leave`` stored field was replaced by direct
    ``holiday_status_id.is_paid`` domains, which silently dropped the
    weekly-off penalty on payslip recompute.
    """

    @classmethod
    def setUpClass(cls):
        super(TestLeavePaidLogic, cls).setUpClass()
        cls.env.user.tz = 'Asia/Kolkata'

        # June 2026: Sundays on 7, 14, 21, 28 (4 weekly offs, no public holiday)
        cls.date_from = date(2026, 6, 1)
        cls.date_to = date(2026, 6, 30)

        cls.paid_leave_type = cls.env['hr.leave.type'].create({
            'name': 'Test Paid Leave',
            'is_paid': True,
            'requires_allocation': 'no',
            'leave_validation_type': 'no_validation',
        })
        cls.unpaid_leave_type = cls.env['hr.leave.type'].create({
            'name': 'Test Unpaid Leave',
            'is_paid': False,
            'requires_allocation': 'no',
            'leave_validation_type': 'hr',
        })

        cls.employee = cls.env['hr.employee'].create({
            'name': 'Test Employee',
            'doj': cls.date_from,
            'tz': 'Asia/Kolkata',
        })

        cls.structure_contractor = cls.env.ref('aupl_payroll.aupl_payroll_employee_salary_structure')
        cls.structure_regular = cls.env.ref('aupl_payroll.aupl_payroll_new_worker_salary_structure')
        cls.structure_ctc = cls.env.ref('aupl_payroll.aupl_payroll_staff_ctc_salary_structure')

        cls.contract = cls.env['hr.contract'].create({
            'name': 'Test Contract',
            'employee_id': cls.employee.id,
            'date_start': cls.date_from,
            'wage': 30000.0,
            'actual_salary_rate': 30000.0,
            'structure_type_id': cls.structure_contractor.type_id.id,
            'weekly_off': '6',  # Sunday
            'duty_hours': 8.0,
            'state': 'open',
        })
        cls.employee.contract_id = cls.contract.id

    def _create_leave(self, leave_type, date_from, date_to):
        """Create and validate a leave for the test employee."""
        leave = self.env['hr.leave'].with_context(
            leave_skip_state_check=True,
            salary_simulation=True,
        ).create({
            'holiday_type': 'employee',
            'holiday_status_id': leave_type.id,
            'request_date_from': date_from,
            'request_date_to': date_to,
            'employee_id': self.employee.id,
            'name': 'Test Leave',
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

    def _create_unplanned_leaves(self, days):
        """Create one single-day unplanned unpaid leave per day in ``days``."""
        for day in days:
            self._create_leave(
                self.unpaid_leave_type, date(2026, 6, day), date(2026, 6, day))

    def _create_payslip(self, struct):
        return self.env['hr.payslip'].create({
            'name': 'Test Payslip',
            'employee_id': self.employee.id,
            'contract_id': self.contract.id,
            'struct_id': struct.id,
            'date_from': self.date_from,
            'date_to': self.date_to,
        })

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

    def _report_present_total(self, month, year):
        """Extract the 'Present' total from the generated attendance report."""
        import re
        wizard = self.env['employee.attendance.report.wizard'].new({'display_type': 'count'})
        html = wizard.generate_report_html_month(self.employee, month, year)
        match = re.search(
            r"<th rowspan=\"2\" style='border: 1px solid black;background:#aeb6bf ;'>"
            r"([\d.]+)</td>", html)
        self.assertTrue(match, 'Could not parse Present total from report HTML')
        return float(match.group(1))

    def test_paid_leave_count(self):
        """Paid leaves are counted as paid, not as unpaid."""
        self._create_leave(self.paid_leave_type, date(2026, 6, 8), date(2026, 6, 12))

        self.assertEqual(
            self.employee.get_paid_leave_count_between(self.date_from, self.date_to), 5)
        self.assertEqual(
            self.employee.get_leave_count_between(self.date_from, self.date_to, exclude_paid=True), 0)
        self.assertEqual(
            self.employee.get_employee_leave_dates(self.date_from, self.date_to, exclude_paid=True), set())
        # Paid leaves are treated as working days
        self.assertEqual(
            self.employee.get_working_days(self.date_from, self.date_to), 5)

    def test_unpaid_leave_count(self):
        """Unpaid leaves are excluded from paid counting and counted as unpaid."""
        self._create_unplanned_leaves((1, 2, 3))

        self.assertEqual(
            self.employee.get_paid_leave_count_between(self.date_from, self.date_to), 0)
        self.assertEqual(
            self.employee.get_leave_count_between(self.date_from, self.date_to, exclude_paid=True), 3)
        self.assertEqual(
            self.employee.get_employee_leave_dates(self.date_from, self.date_to, exclude_paid=True),
            {date(2026, 6, 1), date(2026, 6, 2), date(2026, 6, 3)})

    def test_leave_type_null_is_paid_counts_as_unpaid(self):
        """Regression: a leave type whose ``is_paid`` column is NULL in the
        database must still be counted as unpaid.

        Reproduces the production bug where unplanned "Unpaid" leaves were
        lost by the ``('holiday_status_id.is_paid', '=', False)`` domain
        (SQL NULL never matches ``= False``), zeroing the weekly-off penalty
        when a payslip was recomputed.
        """
        self._create_unplanned_leaves((1, 2, 3))

        self.env.cr.execute(
            "UPDATE hr_leave_type SET is_paid = NULL WHERE id = %s",
            [self.unpaid_leave_type.id],
        )
        self.env['hr.leave.type'].invalidate_model(['is_paid'])

        self.assertEqual(
            self.employee.get_leave_count_between(self.date_from, self.date_to, exclude_paid=True), 3)
        self.assertEqual(
            self.employee.get_paid_leave_count_between(self.date_from, self.date_to), 0)
        self.assertEqual(
            self.employee.get_employee_leave_dates(self.date_from, self.date_to, exclude_paid=True),
            {date(2026, 6, 1), date(2026, 6, 2), date(2026, 6, 3)})

    def test_payslip_leave_counts_all_structures(self):
        """The leave/weekly-off computation is identical for all 3 salary
        structures (contractor, regular worker, CTC staff).

        Setup: 5 paid leave days + 10 unpaid leave days in June 2026
        -> policy deducts 2 weekly offs (last 2 Sundays: 21/06, 28/06).
        """
        self._create_leave(self.paid_leave_type, date(2026, 6, 8), date(2026, 6, 12))
        self._create_unplanned_leaves((1, 2, 3, 4, 5, 15, 16, 17, 18, 19))

        for struct in (self.structure_contractor, self.structure_regular, self.structure_ctc):
            payslip = self._create_payslip(struct)
            self.assertEqual(payslip.employee_leave_count, 15, struct.name)
            self.assertEqual(payslip.paid_leave_count, 5, struct.name)
            self.assertEqual(payslip.working_days, 5, struct.name)
            self.assertEqual(payslip.weekly_off_count, 2, struct.name)
            self.assertEqual(payslip.public_holiday_count, 0, struct.name)
            self.assertEqual(payslip.total_days, 7, struct.name)
            self.assertEqual(payslip.penalty_week_offs, '21/06/2026, 28/06/2026', struct.name)
            payslip._compute_adjusted_days()
            self.assertEqual(payslip.adjusted_days, 7, struct.name)

    def test_archived_employee_recompute_stable(self):
        """Regression: archiving an employee must not change the recomputed
        penalty week-off values of an existing payslip."""
        self._create_leave(self.paid_leave_type, date(2026, 6, 8), date(2026, 6, 12))
        self._create_unplanned_leaves((1, 2, 3, 4, 5, 15, 16, 17, 18, 19))

        payslip = self._create_payslip(self.structure_contractor)
        self.assertEqual(payslip.weekly_off_count, 2)
        self.assertEqual(payslip.penalty_week_offs, '21/06/2026, 28/06/2026')
        self.assertEqual(payslip.total_days, 7)

        # Employee leaves the company and is archived; the computed values of
        # the existing payslip must stay the same on re-read/recompute.
        self.employee.active = False
        payslip.invalidate_model()

        self.assertEqual(payslip.weekly_off_count, 2)
        self.assertEqual(payslip.total_days, 7)
        self.assertEqual(payslip.employee_leave_count, 15)
        self.assertEqual(payslip.paid_leave_count, 5)

    def test_absentee_wizard_skips_paid_leave(self):
        """The mark-absent wizard must not create an unplanned leave on a day
        already covered by a paid leave."""
        paid_day = date(2026, 6, 10)  # Wednesday
        self._create_leave(self.paid_leave_type, paid_day, paid_day)

        wizard = self.env['employee.absentee.wizard'].create({
            'date_from': date(2026, 6, 8),   # Monday
            'date_to': date(2026, 6, 14),    # Sunday (weekly off)
            'employee_ids': [(6, 0, self.employee.ids)],
        })
        wizard.action_create_absentee_leaves()

        unplanned = self.env['hr.leave'].search([
            ('employee_id', '=', self.employee.id),
            ('is_unplanned_leave', '=', True),
        ])
        created_dates = set(unplanned.mapped('request_date_from'))
        self.assertEqual(created_dates, {
            date(2026, 6, 8), date(2026, 6, 9),
            date(2026, 6, 11), date(2026, 6, 12), date(2026, 6, 13),
        })
        self.assertNotIn(paid_day, created_dates)
        self.assertNotIn(date(2026, 6, 14), created_dates)  # Sunday weekly off

    def test_paid_leave_spanning_weekly_off_not_double_counted(self):
        """A paid leave day falling on a weekly off must count once (as a
        weekly off), not twice - keeps payslip and attendance report in sync."""
        # June 6-8, 2026 = Sat, Sun (weekly off), Mon
        self._create_leave(self.paid_leave_type, date(2026, 6, 6), date(2026, 6, 8))

        # Raw paid leave count still counts all 3 calendar days (penalty logic)
        self.assertEqual(
            self.employee.get_paid_leave_count_between(self.date_from, self.date_to), 3)
        # Working days exclude the Sunday - it is already counted as a weekly off
        self.assertEqual(
            self.employee.get_working_days(self.date_from, self.date_to), 2)

        payslip = self._create_payslip(self.structure_contractor)
        self.assertEqual(payslip.working_days, 2)
        self.assertEqual(payslip.weekly_off_count, 4)
        self.assertEqual(payslip.total_days, 6)  # 2 working + 4 weekly offs

        # Attendance report data must give the same total
        public_holiday_dates = self.env['resource.calendar.leaves'].get_public_holidays()
        data = self.env['employee.attendance.report.wizard'].get_penalty_leaves(
            self.employee, self.contract, public_holiday_dates, 6, 2026)
        self.assertEqual(data['paid_leave_count'], 2)  # Sunday excluded
        self.assertEqual(data['weekly_off_count'], 4)
        # paid (2) + weekly offs (4) + holidays (0) + attendance (0) = 6 = payslip total_days

    def test_paid_leave_on_public_holiday_counts_once(self):
        """A paid leave on a public holiday must count as exactly one present
        day in both the payslip and the attendance report data."""
        # Leave is validated first; the public holiday is imported afterwards
        # (Odoo blocks validating a leave on an existing public holiday).
        self._create_leave(self.paid_leave_type, date(2026, 6, 10), date(2026, 6, 10))
        self.env['resource.calendar.leaves'].create({
            'name': 'Test Holiday',
            # Stored as UTC; this range is exactly 2026-06-10 in Asia/Kolkata
            'date_from': datetime(2026, 6, 9, 18, 30, 0),
            'date_to': datetime(2026, 6, 10, 18, 29, 59),
            'resource_id': False,
        })

        payslip = self._create_payslip(self.structure_contractor)
        self.assertEqual(payslip.working_days, 1)
        # Holiday covered by the leave is not double-counted as a holiday
        self.assertEqual(payslip.public_holiday_count, 0)
        self.assertEqual(payslip.total_days, 5)  # 1 working + 4 weekly offs

        # Attendance report data must give the same total
        public_holiday_dates = self.env['resource.calendar.leaves'].get_public_holidays()
        data = self.env['employee.attendance.report.wizard'].get_penalty_leaves(
            self.employee, self.contract, public_holiday_dates, 6, 2026)
        self.assertEqual(data['public_holiday_count'], 0)
        self.assertEqual(data['paid_leave_count'], 1)
        self.assertEqual(data['weekly_off_count'], 4)
        # paid (1) + weekly offs (4) + holidays (0) + attendance (0) = 5 = payslip total_days

    def test_worked_weekly_off_counts_double_for_non_ot(self):
        """W1 rule: a non-OT contract working on a weekly off counts the day
        twice (1 attendance + 1 weekly off) in both payslip and report."""
        self._create_ot_line(7)   # Sunday June 7 - weekly off, worked
        self._create_ot_line(8)   # Monday June 8 - regular day, worked

        payslip = self._create_payslip(self.structure_contractor)
        self.assertEqual(payslip.working_days, 2)
        self.assertEqual(payslip.weekly_off_count, 4)
        self.assertEqual(payslip.total_days, 6)  # W1 day = 2 present days

        # Attendance report must show the same Present total
        self.assertEqual(self._report_present_total(6, 2026), 6)

    def test_worked_weekly_off_counts_once_for_ot_contract(self):
        """An OT-applicable contract working on a weekly off counts the day
        once - the worked weekly off is compensated via OT hours instead."""
        self.contract.is_overtime_applicable = True
        sunday_line = self._create_ot_line(7)  # Sunday June 7 - weekly off, worked
        self._create_ot_line(8)                # Monday June 8 - regular day, worked

        # On a weekly off with OT applicable, hours become OT, not attendance
        self.assertEqual(sunday_line.attendance_count, 0.0)
        self.assertGreater(sunday_line.ot_hours, 0.0)

        payslip = self._create_payslip(self.structure_contractor)
        self.assertEqual(payslip.working_days, 1)
        self.assertEqual(payslip.total_days, 5)  # 1 working + 4 weekly offs

        # Attendance report must show the same Present total
        self.assertEqual(self._report_present_total(6, 2026), 5)

    def test_penalty_weekly_off_not_counted_as_present(self):
        """Penalty weekly offs are a penalty, not paid days: excluded from
        both the payslip total and the attendance report Present total."""
        # 10 unpaid leave days -> policy penalizes the last 2 weekly offs
        self._create_unplanned_leaves((1, 2, 3, 4, 5, 15, 16, 17, 18, 19))
        self._create_ot_line(8)  # Monday June 8 - regular day, worked

        payslip = self._create_payslip(self.structure_contractor)
        self.assertEqual(payslip.working_days, 1)
        self.assertEqual(payslip.weekly_off_count, 2)  # 4 - 2 penalized
        self.assertEqual(payslip.penalty_week_offs, '21/06/2026, 28/06/2026')
        self.assertEqual(payslip.total_days, 3)  # 1 working + 2 non-penalized weekly offs

        # Attendance report must show the same Present total
        self.assertEqual(self._report_present_total(6, 2026), 3)

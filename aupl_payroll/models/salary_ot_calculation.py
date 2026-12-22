# -*- coding: utf-8 -*-
from datetime import datetime, time

from odoo import fields, models, api


class SalaryOtCalculation(models.Model):
    _name = "salary.ot.calculation"
    _description = "OT Calculation"
    _order = 'date desc'
    _inherit = "mail.thread", "mail.activity.mixin"

    date = fields.Date(string="Date", required=True)
    employee_id = fields.Many2one(comodel_name="hr.employee", string="Employee", required=True)
    department_id = fields.Many2one(related='employee_id.department_id', depends=['employee_id.department_id'], store=True)
    biometric_no = fields.Char(related='employee_id.biometric_no',depends=['employee_id.biometric_no'], store=True)

    contract_id = fields.Many2one('hr.contract', string='Contract', compute='_compute_contract', store=True)
    ot_after_hours = fields.Float(related='contract_id.ot_after_hours', depends=['contract_id.ot_after_hours'])
    is_overtime_applicable = fields.Boolean(related="contract_id.is_overtime_applicable")
    worked_hours = fields.Float(string='Total Worked Hours', digits=(16, 2), compute='_compute_worked_hours', store=True)
    duty_hours = fields.Float(string='Duty Hours', digits=(16, 2), compute='_compute_duty_hours', store=True)
    ot_hours = fields.Float(string='OT Hours', digits=(16, 2), compute='_compute_ot_hours', store=True)

    # Planning slot integration
    template_id = fields.Many2one('planning.slot.template', string='Shift Templates')
    planned_shift = fields.Selection([('day', 'Day'), ('night', 'Night'), ('none', 'None')], 'Plan Shift')
    planning_slot_id = fields.Many2one('planning.slot', string="Shift Assignment", compute="compute_planning_slot",
                                       store=True)
    shift_start = fields.Datetime('Scheduled Start', related='planning_slot_id.start_datetime')
    shift_end = fields.Datetime('Scheduled End', related='planning_slot_id.end_datetime')

    # Replacing attendance_id with attendance_ids
    attendance_ids = fields.One2many('hr.attendance', 'ot_calculation_id', string='Attendances')
    attendance_rec_count = fields.Integer('Linked Att Count', compute='_compute_attendance_rec_count', store=True)
    extra_lunch_time = fields.Float(compute="compute_extra_lunch_time", store=True, tracking=True)
    attendance_count = fields.Float('Attendance Ratio', digits=(16, 2), compute='_compute_attendance_count', store=True)
    worked_hours_without_lunch = fields.Float(string='Worked Hours', digits=(16, 2), compute='_compute_worked_hours_without_lunch', store=True)

    # These will be computed based on the first check-in and last check-out
    first_check_in = fields.Datetime('First Check In', compute='_compute_check_times', store=True)
    last_check_out = fields.Datetime('Last Check Out', compute='_compute_check_times', store=True)

    early_in = fields.Float(string='Early In', digits=(16, 2), compute='_compute_time_deviations', store=True)
    early_out = fields.Float(string='Early Out', digits=(16, 2), compute='_compute_time_deviations', store=True)
    late_in = fields.Float(string='Late In', digits=(16, 2), compute='_compute_time_deviations', store=True)
    late_out = fields.Float(string='Late Out', digits=(16, 2), compute='_compute_time_deviations', store=True)
    color = fields.Integer(string='Color')
    check_in_device_id = fields.Many2one('bio.device.info', 'Check In Device')

    shift = fields.Selection([('day', 'Day'), ('night', 'Night'), ('none', 'None')], 'Att. Shift',
                             compute='compute_shift', store=True)

    is_week_off = fields.Boolean('Week-off', compute='compute_week_off', store=True)
    lunch_time = fields.Float()
    out_time = fields.Float(string='Out Time', digits=(16, 2), compute='_compute_out_time', store=True)
    out_time_display = fields.Char(string='Out Time (HH:MM)', compute='_compute_out_time_display', store=True)
    is_holiday = fields.Boolean(string="Is Holiday", compute="_compute_is_holiday", store=True)
    extra_ot_hr = fields.Float(digits=(16, 2), string="Extra OT Hours",tracking=True)
    extra_ot_hr_reason = fields.Char(string="Extra OT Hours Reason",tracking=True)

    @api.depends("worked_hours","extra_lunch_time")
    def _compute_worked_hours_without_lunch(self):
        for rec in self:
            rec.worked_hours_without_lunch = rec.worked_hours - rec.extra_lunch_time
    
    @api.depends("attendance_ids","out_time")
    def compute_extra_lunch_time(self):
        for rec in self:
            if len(rec.attendance_ids) >= 2 and rec.out_time > 0.25:
                rec.extra_lunch_time = 0.5
            else:
                rec.extra_lunch_time = 0.0

    @api.depends("date")
    def _compute_is_holiday(self):
        for rec in self:
            public_holiday_dates = self.env['resource.calendar.leaves'].get_public_holidays()
            is_holiday = False
            if rec.date:
                is_holiday = rec.date in public_holiday_dates
            rec.is_holiday = is_holiday

    @api.depends('attendance_ids')
    def _compute_out_time(self):
        for rec in self:
            total_out_time = 0.0
            # Ensure attendances are sorted by check_in
            attendances = rec.attendance_ids.sorted(key=lambda a: a.check_in or a.create_date)

            for i in range(len(attendances) - 1):
                current = attendances[i]
                next_att = attendances[i + 1]

                if current.check_out and next_att.check_in:
                    delta = next_att.check_in - current.check_out
                    # Convert timedelta to float hours
                    out_hours = delta.total_seconds() / 3600.0
                    if out_hours > 0:
                        total_out_time += out_hours

            rec.out_time = round(total_out_time, 2) if total_out_time else None

    @api.depends('out_time')
    def _compute_out_time_display(self):
        for rec in self:
            if rec.out_time:
                total_minutes = round(rec.out_time * 60)
                hours, minutes = divmod(total_minutes, 60)
                rec.out_time_display = f"{hours}h {minutes:02d}m"
            else:
                rec.out_time_display = False

    @api.model
    def round_down_to_half(self, value):
        return (value // 0.5) * 0.5

    @api.depends('employee_id', 'date')
    def _compute_contract(self):
        for rec in self.sudo():
            rec.contract_id = False
            if rec.employee_id:
                rec.contract_id = rec.employee_id.get_employee_contract()

    @api.depends('employee_id', 'date')
    def compute_planning_slot(self):
        PlanningSlot = self.env['planning.slot']
        for rec in self:
            rec.planning_slot_id = False
            rec.template_id = False
            rec.planned_shift = 'none'

            if not rec.employee_id or not rec.date:
                continue

            start_dt = datetime.combine(rec.date, time.min)
            end_dt = datetime.combine(rec.date, time.max)

            slot = PlanningSlot.search([
                ('employee_id', '=', rec.employee_id.id),
                ('start_datetime', '>=', start_dt),
                ('start_datetime', '<=', end_dt)
            ], limit=1)

            if slot:
                rec.planning_slot_id = slot
                rec.template_id = slot.template_id or False

                if slot.template_id:
                    rec.planned_shift = 'night' if slot.template_id.is_night_slot else 'day'

    @api.depends('first_check_in', 'last_check_out', 'shift_start', 'shift_end')
    def _compute_time_deviations(self):
        for rec in self:
            rec.early_in = 0.0
            rec.late_in = 0.0
            rec.early_out = 0.0
            rec.late_out = 0.0

            if not rec.planning_slot_id or not rec.first_check_in:
                continue

            # Calculate minutes early/late for check-in
            if rec.first_check_in and rec.shift_start:
                time_diff = (rec.first_check_in - rec.shift_start).total_seconds() / 60
                if time_diff < 0:
                    # Employee checked in early
                    rec.early_in = abs(time_diff) / 60  # Convert to hours
                elif time_diff > 0:
                    # Employee checked in late
                    rec.late_in = time_diff / 60  # Convert to hours

            # Calculate minutes early/late for check-out
            if rec.last_check_out and rec.shift_end:
                time_diff = (rec.last_check_out - rec.shift_end).total_seconds() / 60
                if time_diff < 0:
                    # Employee checked out early
                    rec.early_out = abs(time_diff) / 60  # Convert to hours
                elif time_diff > 0:
                    # Employee checked out late
                    rec.late_out = time_diff / 60  # Convert to hours

    @api.depends('date', 'shift')
    def _compute_duty_hours(self):
        for rec in self.sudo():
            duty_hours = 0.0  # Default value
            if rec.contract_id and rec.contract_id.duty_hours:
                duty_hours = rec.contract_id.duty_hours
            if rec.shift == 'day' and rec.contract_id.duty_hours:
                duty_hours += 0.5

            rec.duty_hours = duty_hours

    @api.depends('attendance_ids')
    def _compute_attendance_rec_count(self):
        for rec in self:
           rec.attendance_rec_count = len(rec.attendance_ids) if rec.attendance_ids else rec.unlink()

    @api.depends('worked_hours', 'duty_hours', 'is_week_off','is_holiday', 'attendance_ids', 'attendance_ids.shift','extra_lunch_time')
    def _compute_attendance_count(self):
        for rec in self.sudo():
            rec.attendance_count = 0.0  # default
            worked_hours = rec.worked_hours

            # skip if no data
            if not (worked_hours and rec.duty_hours):
                continue

            # Get contract and check OT applicability
            contract = rec.employee_id.contract_id
            is_ot_applicable = contract and contract.is_overtime_applicable

            # week off case
            if rec.is_week_off or rec.is_holiday:
                if is_ot_applicable:
                    # if OT is applicable, skip attendance count
                    continue
                # else: OT not applicable → allow calculation using grace logic

            # Check if employee has both day and night shifts
            shift_types = rec.attendance_ids.mapped('shift')
            has_day_and_night_shifts = 'day' in shift_types and 'night' in shift_types

            # For employees with day+night shifts and no OT applicable, allow attendance count > 1
            if has_day_and_night_shifts and not is_ot_applicable:
                # Calculate ratio without capping at 1.0
                ratio = worked_hours / rec.duty_hours

                if ratio < 1.0:
                    threshold_min = rec.employee_id.company_id.overtime_employee_threshold
                    if threshold_min:
                        ratio = (worked_hours + threshold_min / 60) / rec.duty_hours

                rec.attendance_count = ratio  # Allow > 1.0 for day+night shifts
            else:
                # Standard logic for single shift, same shift type, or OT applicable employees
                ratio = worked_hours / rec.duty_hours

                if ratio < 1.0:
                    threshold_min = rec.employee_id.company_id.overtime_employee_threshold
                    if threshold_min:
                        ratio = (worked_hours + threshold_min / 60) / rec.duty_hours

                rec.attendance_count = min(ratio, 1.0)  # Cap at 1.0

    @api.depends('attendance_ids.check_in_device_id')
    def _compute_check_times(self):
        for rec in self:
            attendances = rec.attendance_ids.sorted(key=lambda r: r.check_in)
            if attendances:
                rec.first_check_in = attendances[0].check_in
                rec.check_in_device_id = attendances[0].check_in_device_id.id

                # Find the last valid check-out
                last_checkout = False
                for att in reversed(attendances):
                    if att.check_out:
                        last_checkout = att.check_out
                        break
                rec.last_check_out = last_checkout
            else:
                rec.first_check_in = False
                rec.last_check_out = False

    @api.depends('attendance_ids','extra_lunch_time')
    def _compute_worked_hours(self):
        for rec in self:
            total_worked_hours = 0.0
            for attendance in rec.attendance_ids:
                if attendance.check_in and attendance.check_out:
                    delta = attendance.check_out - attendance.check_in
                    total_worked_hours += delta.total_seconds() / 3600.0
            rec.worked_hours = round(total_worked_hours, 2) + rec.extra_lunch_time

    @api.depends('worked_hours', 'duty_hours', 'contract_id', 'extra_ot_hr', 'extra_lunch_time',
                 'is_week_off', 'is_holiday')
    def _compute_ot_hours(self):
        for rec in self.sudo():
            worked_hours = rec.worked_hours
            duty_hours = rec.duty_hours + rec.ot_after_hours
            if (worked_hours > duty_hours or rec.is_week_off or rec.is_holiday) and rec.contract_id.is_overtime_applicable:
                company_threshold_hr = round(rec.employee_id.company_id.overtime_company_threshold / 60, 2)
                ot_hours = worked_hours - duty_hours
                mod_ot = ot_hours % 0.5
                grace_time = company_threshold_hr if 0.5 > mod_ot >= company_threshold_hr else 0.0
                rec.ot_hours = self.round_down_to_half(ot_hours + grace_time)
                if rec.is_week_off or rec.is_holiday:
                    # On week-offs working hours become overtime
                    dif = 0.5 - company_threshold_hr if company_threshold_hr < 0.5 else 0
                    rec.ot_hours = self.round_down_to_half(worked_hours + dif)
                    # if overtime working on night shit then add 0.5 hours
                    if rec.shift == 'night' and rec.ot_hours > (duty_hours / 2):
                        rec.ot_hours += 0.5
                # commenting it because I am adding 0.5 in duty hours for day shift
                if worked_hours > 18:
                    rec.ot_hours += 0.5
                # As employee is doing day and night shift both
            else:
                rec.ot_hours = 0.0
            rec.ot_hours += rec.extra_ot_hr

    @api.depends('employee_id', 'date','contract_id')
    def compute_week_off(self):
        for rec in self.sudo():
            rec.is_week_off = False
            if rec.employee_id and rec.date:
                # Get the employee's contract
                contract_id = rec.employee_id.get_employee_contract()
                if contract_id:
                    # Ensure contract fields are valid and compare weekdays
                    week_off = contract_id.get_week_off_for_date(rec.date)
                    weekly_off = int(week_off.get('weekly_off'))
                    sec_weekly_off = int(week_off.get('sec_weekly_off')) if week_off.get('sec_weekly_off') else -1
                    weekday = rec.date.weekday()

                    # Set is_week_off based on the weekly off days
                    if weekday in [weekly_off, sec_weekly_off]:
                        rec.is_week_off = True

    @api.depends('check_in_device_id')
    def compute_shift(self):
        for rec in self:
            if rec.check_in_device_id and rec.check_in_device_id.is_night:
                rec.shift = 'night'
            elif rec.check_in_device_id and not rec.check_in_device_id.is_night:
                rec.shift = 'day'
            else:
                rec.shift = 'none'

    def action_create_planning_slot(self):
        """Open the Planning Slot form with defaults for the first selected row."""
        self.ensure_one() # only one row at a time
        template_id = None
        if self.contract_id and self.shift:
            if self.shift == 'day' and self.contract_id.shift_one:
                template_id = self.contract_id.shift_one.id
            elif self.shift == 'night' and self.contract_id.shift_two:
                template_id = self.contract_id.shift_two.id
        ctx = {
            # pre‑fill employee and date range
            "default_resource_id": self.employee_id.resource_id.id,
            "default_resource_type": "user",
            "default_start_datetime": self.first_check_in.date()
                                      or fields.Datetime.now(),
            # handy extras
            "default_template_id": template_id,
            "ot_line_id": self.id,
        }
        return {
            "type": "ir.actions.act_window",
            "name": "Create Planning Slot",
            "res_model": "planning.slot",
            "view_mode": "form",
            "target": "new",  # modal dialog
            "context": ctx,
        }

    def action_update_planning_slot(self):
        self.ensure_one() # only one row at a time
        return {
            "type": "ir.actions.act_window",
            "name": "Create Planning Slot",
            "res_model": "planning.slot",
            "res_id": self.planning_slot_id.id,
            "view_mode": "form",
            "target": "new",  # modal dialog
            "context": {"ot_line_id": self.id}
        }

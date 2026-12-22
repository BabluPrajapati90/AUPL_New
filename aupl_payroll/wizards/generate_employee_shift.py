import pytz
from odoo import models, fields, api, _
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta


class GenerateEmployeeShiftWizard(models.TransientModel):
    _name = 'generate.employee.shift'
    _description = 'Generate Employee Shift Wizard'

    from_date = fields.Date(string='From Date', required=True)
    to_date = fields.Date(string='To Date', required=True)
    strict = fields.Boolean('Strict for Date range')
    shift_one = fields.Many2one('planning.slot.template', string='Shift One')
    shift_two = fields.Many2one('planning.slot.template', string='Shift Two')

    @api.onchange('from_date')
    def _onchange_date_from(self):
        if self.from_date:
            next_month = self.from_date + relativedelta(months=1)
            last_day_of_month = next_month.replace(day=1) - relativedelta(days=1)
            self.to_date = last_day_of_month

    @api.model
    def _float_to_time(self, float_time):
        """Convert float time (e.g., 8.5) to HH:MM format."""
        hours = int(float_time)
        minutes = int((float_time - hours) * 60)
        return (hours, minutes)

    def create_shifts(self):
        active_ids = self.env.context.get('active_ids', [])
        employees = self.env['hr.employee'].browse(active_ids)
        local = pytz.timezone(self.env.user.partner_id.tz)
        planning_slot_pool = self.env['planning.slot']
        emp_already_have_slot = []
        emp_without_contract = []
        public_holiday_dates = self.env['resource.calendar.leaves'].get_public_holidays()
        employee_without_shift = []

        for employee in employees:
            if not employee.contract_id :
                emp_without_contract.append(employee)
                continue
            contract = employee.contract_id

            current_date = self.from_date
            # next_month = self.from_date.replace(day=1) + timedelta(days=32)
            # end_date = next_month.replace(day=1) - timedelta(days=1)
            end_date = self.to_date
            # Days to hold the same shift
            # shift_duration = 14
            week_off_count = contract.last_week_count if contract.last_week_count and not self.strict else 1
            # initialize shift
            shift = contract.last_assigned_shift if contract.last_assigned_shift and not self.strict else (self.shift_one or contract.shift_one)
            if not shift:
                employee_without_shift.append(employee)
                continue
            slots = planning_slot_pool.search(
                [('resource_id', '=', employee.resource_id.id), ('start_datetime', '>=', current_date),
                 ('start_datetime', '<=', end_date)])
            if slots:
                emp_already_have_slot.append(employee)
                # skip for that employee
                continue
            week_off = contract.get_week_off_for_date(current_date)
            first_weekly_off = week_off.get('weekly_off')
            sec_weekly_off = week_off.get('sec_weekly_off') if week_off.get('sec_weekly_off') else False
            while current_date <= end_date:
                # Skip if it's the employee's weekly off day
                if current_date.weekday() == int(first_weekly_off):
                    current_date += timedelta(days=1)
                    if week_off_count % 4 in [0, 1]:
                        shift = self.shift_one if self.shift_one else contract.shift_one
                    else:
                        shift = self.shift_two if self.shift_two else contract.shift_two
                    week_off_count += 1
                    continue

                if sec_weekly_off and current_date.weekday() == int(sec_weekly_off):
                    # if sec_week_off applicable then increase one day
                    current_date += timedelta(days=1)
                    continue
                # Create planning.slot record for the day
                hour, minute = self._float_to_time(shift.start_time)
                shift_start = datetime(year=current_date.year, month=current_date.month,
                                       day=current_date.day, hour=hour, minute=minute, second=0)

                local_dt = local.localize(shift_start, is_dst=None)
                shift_start = local_dt.astimezone(pytz.utc)

                hours, minutes = self._float_to_time(shift.duration)
                shift_end = shift_start + timedelta(hours=hours, minutes=minutes)

                if shift_start.date() in public_holiday_dates:
                    # if public holiday then increase one day
                    current_date += timedelta(days=1)
                    continue

                self.env['planning.slot'].create({
                    'resource_id': employee.resource_id.id,
                    'template_id': shift.id,
                    'start_datetime': shift_start.strftime("%Y-%m-%d %H:%M:%S"),
                    'end_datetime': shift_end.strftime("%Y-%m-%d %H:%M:%S"),
                })
                # print(contract.name + ' ->' + shift.short_code + ' on ' + shift_start.strftime('%d-%m-%Y %H:%M:%S') +'-'+ shift_end.strftime('%d-%m-%Y %H:%M:%S'), shift_end>shift_start)
                # Move to the next day
                current_date += timedelta(days=1)
            # Assigning last shift
            contract.last_assigned_shift = shift.id
            contract.last_week_count = week_off_count

        if emp_already_have_slot or emp_without_contract or employee_without_shift:
            employee_already = ', \n'.join(employee.display_name  for employee in emp_already_have_slot)
            without_contract_emp = ', \n'.join(employee.display_name for employee in emp_without_contract)
            if employee_already and without_contract_emp:
                msg = ("Planning found in selected duration for :\n" + employee_already +
                       "& Employees does not have contract:\n" + without_contract_emp)
            elif without_contract_emp:
                msg = "Employees does not have contract:\n" + without_contract_emp
            elif employee_already:
                msg = "Planning found in selected duration for :\n" + employee_already

            if employee_without_shift:
                employee_without_shift_name = ', \n'.join(employee.display_name for employee in employee_without_shift)
                msg = "Employees without shift :\n" + employee_without_shift_name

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
        return {'type': 'ir.actions.act_window_close'}

# -*- coding: utf-8 -*-
import logging

from odoo import models, fields, api
from datetime import timedelta
from datetime import date
from datetime import datetime, timedelta

from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

class PlanningSlot(models.Model):
    _inherit = "planning.slot"

    def run_send_planning_slot_notification(self):
        self.send_planning_slot_notification()

    def send_planning_slot_notification(self):
        employees = self.env['hr.employee'].search([])
        all_shifts = []

        for employee in employees:
            # Get all shifts for the current employee
            employee_shifts = self.search([
                ('employee_id', '=', employee.id)
            ])

            # Create an object (dictionary) for the employee
            employee_data = {
                'employee_id': employee.id,
                'employee_name': employee.name,
                'shifts': [],
                'latest_shift': None
            }

            latest_shift = None
            latest_end_datetime = None

            # Process each shift
            for shift in employee_shifts:
                shift_data = {
                    'shift_id': shift.id,
                    'start_datetime': shift.start_datetime,
                    'end_datetime': shift.end_datetime,
                    # Add any other relevant shift information here
                }
                employee_data['shifts'].append(shift_data)

                # Check if this is the latest shift
                if latest_end_datetime is None or shift.end_datetime > latest_end_datetime:
                    latest_end_datetime = shift.end_datetime
                    latest_shift = shift_data

            # Add the latest shift to the employee's data
            if latest_shift:
                employee_data['latest_shift'] = latest_shift

            # Add the employee's data object to all_shifts
            all_shifts.append(employee_data)

        # Send notification for all employees
        if all_shifts:
            self._send_notification(all_shifts)

    def _send_notification(self, all_shifts):
        template = self.env.ref('ks_shift_planning_notification.email_template_shift_allocation_notification')
        start_date = fields.Date.today()

        employee_data = []
        for index, employees in enumerate(all_shifts):
            latest_shift = employees.get('latest_shift')
            employee_id = employees.get('employee_id')
            employee = self.env['hr.employee'].browse(employee_id)

            if latest_shift and isinstance(latest_shift.get('end_datetime'), datetime):
                shift_end_time = latest_shift['end_datetime']
                today = datetime.now()
                end_date = today + timedelta(days=7)
                if end_date > shift_end_time:
                    show_date = end_date.strftime('%d-%m-%Y')
                else:
                    show_date = "Allocated"

                employee_data.append({
                    'index': index,
                    'barcode': employee.biometric_no or '',
                    'name': employee.name,
                    'unallocated_dates': show_date,
                    'current_shift': self._get_current_shift(employee)
                })

        if employee_data:
            hr_user = self.env['ir.config_parameter'].sudo().get_param('aupl_hr_user_id')
            if not hr_user:
                _logger.warning('Hr user is not set please select it in settings')
                raise ValidationError('Hr user is not set please select it in settings')
            hr_user_id = self.env['res.users'].browse(int(hr_user))
            email_to = hr_user_id.email_formatted
            template.with_context(unallocated_data=employee_data, start_date=start_date,email_to=email_to).send_mail(self.id,
                                                                                                   force_send=True)

    def _get_current_shift(self, employee):
        slots_data = self._compute_slots_data(employee)

        planning = slots_data.get('slot_ids')
        # get start date and end date for particular employees using planning shifts
        if planning:
            start_datetime = planning.template_id.start_time
            end_datetime = f"{planning.template_id.end_time:.2f}"
            return f"{start_datetime} to {end_datetime}"
        else:
            return 'No shift today'

    def _compute_slots_data(self, employee):
        slot_domain = self._get_slot_domain(employee)
        slot_ids = self.env['planning.slot'].with_user(self.env.user).search(slot_domain, order='employee_id')
        employee_ids = slot_ids.filtered(lambda s: s.resource_type == 'user').mapped('employee_id')
        return {
            'slot_ids': slot_ids,
            'employee_ids': employee_ids
        }

    def _get_slot_domain(self, employee):
        start_datetime = datetime.combine(date.today(), datetime.min.time())
        end_datetime = start_datetime + timedelta(days=1)
        return [
            ('start_datetime', '>=', start_datetime),
            ('end_datetime', '<=', end_datetime),
            ('employee_id', '=', employee.id)
        ]

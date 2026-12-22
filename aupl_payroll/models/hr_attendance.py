# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
import calendar
import logging

import re
from markupsafe import Markup

import pytz
from datetime import date
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
from odoo import models, fields, api
from odoo.exceptions import ValidationError
_logger = logging.getLogger(__name__)


def convert_audit_log_times(audit_msg, user_timezone='Asia/Kolkata'):
    """
    Convert UTC datetime strings in audit message to user's timezone and remove <div>Updated</div>.

    :param audit_msg: str or Markup, message HTML
    :param user_timezone: str, timezone like 'Asia/Kolkata'
    :return: str, updated message with localized datetime
    """
    if not audit_msg:
        return audit_msg

    if isinstance(audit_msg, Markup):
        audit_msg = str(audit_msg)

    try:
        # Remove <div>Updated</div>
        audit_msg = re.sub(r'<div>Updated<\/div>', '', audit_msg, flags=re.IGNORECASE)

        # Timezone conversion
        user_tz = pytz.timezone(user_timezone)
        times = re.findall(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}Z', audit_msg)

        for t in times:
            utc_dt = pytz.utc.localize(datetime.strptime(t.replace('Z', ''), "%Y-%m-%d %H:%M:%S"))
            user_dt = utc_dt.astimezone(user_tz)
            formatted = user_dt.strftime('%Y-%m-%d %H:%M:%S')
            audit_msg = audit_msg.replace(t, formatted)

        return audit_msg
    except Exception as e:
        return f"Error converting time: {str(e)}"



def calculate_night_shift_start_date(check_in_datetime):
    # Convert string to datetime if needed
    if isinstance(check_in_datetime, str):
        check_in_datetime = fields.Datetime.from_string(check_in_datetime)

    # If check-in time is before (e.g.) 6 AM, consider previous day as shift start
    if check_in_datetime.hour < 6:
        shift_start_date = (check_in_datetime - timedelta(days=1)).date()
    else:
        shift_start_date = check_in_datetime.date()

    return shift_start_date

class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    # Stored so the field can be used in search-view group_by (SQL)
    department_id = fields.Many2one(store=True, index=True)

    remarks = fields.Text('Remarks')
    # emp_registration_no = fields.Char(related="employee_id.registration_number", string='Registration Number')
    # emp_father_name = fields.Char(related="employee_id.employee_father_name",string='Employee Father Name')
    attendance_remark = fields.Many2one('attendance.remark', 'Attendance Remark')
    ot_calculation_id = fields.Many2one('salary.ot.calculation', string='OT Calculation')

    @api.model
    def create(self, vals):
        attendance = super(HrAttendance, self).create(vals)
        # Create or update OT calculation record
        attendance.update_ot_calculation()
        return attendance

    def write(self, vals):
        result = super(HrAttendance, self).write(vals)
        # If check-in or check-out is modified, update OT calculation
        if 'check_in' in vals or 'check_out' in vals or 'check_in_device_id' in vals or 'employee_id' in vals:
            for attendance in self:
                attendance.update_ot_calculation()
        return result

    def action_duplicate_attendance(self):
        """Open a new attendance form pre-filled with the current record's values."""
        self.ensure_one()
        return {
            'name': 'Duplicate Attendance',
            'type': 'ir.actions.act_window',
            'res_model': 'hr.attendance',
            'view_mode': 'form',
            'views': [[False, 'form']],
            'target': 'current',
            'context': {
                'default_employee_id': self.employee_id.id,
                'default_check_in': self.check_in,
                'default_check_out': self.check_out,
                'default_in_mode': self.in_mode,
                'default_out_mode': self.out_mode,
                'default_comment': self.comment,
                'default_has_error': self.has_error,
                'default_check_in_device_id': self.check_in_device_id.id,
                'default_check_in_device_log_id': self.check_in_device_log_id,
                'default_check_out_device_id': self.check_out_device_id.id,
                'default_check_out_device_log_id': self.check_out_device_log_id,
                'default_attendance_remark': self.attendance_remark.id,
                'default_remarks': self.remarks,
            }
        }

    def update_ot_calculation(self):
        for attendance in self:
            if not attendance.employee_id or not attendance.check_in:
                continue

            # Get the date in the employee's timezone
            check_in_date = fields.Datetime.context_timestamp(
                attendance, fields.Datetime.from_string(attendance.check_in)
            )
            # shift_start_date = calculate_night_shift_start_date(check_in_date)
            if attendance.check_in_is_night_device:
                # Determine the shift start date for night shift
                # For example, if check-in is 2:30 am on 23 May, shift start is 22 May
                shift_start_date = calculate_night_shift_start_date(check_in_date)
            else:
                # For day shift, just use check-in date
                shift_start_date = check_in_date.date()

            # Find or create OT calculation record for this employee and date
            OtCalc = self.env['salary.ot.calculation']
            ot_record = OtCalc.search([
                ('employee_id', '=', attendance.employee_id.id),
                ('date', '=', shift_start_date)
            ], limit=1)

            if not ot_record:
                # Create new OT calculation record
                ot_record = OtCalc.create({
                    'employee_id': attendance.employee_id.id,
                    'date': shift_start_date,
                })

            # Link this attendance to the OT calculation record
            attendance.ot_calculation_id = ot_record.id


    def send_employee_summary_mail(self):
        today = fields.Date.context_today(self)  # Get today as date in user's context
        start_datetime = datetime.combine(today, datetime.min.time())
        end_datetime = datetime.combine(today, datetime.max.time())
        start_str = fields.Datetime.to_string(start_datetime)
        end_str = fields.Datetime.to_string(end_datetime)

        records = self.env['hr.attendance'].search([
            '|',
            '&', ('create_date', '>=', start_str), ('create_date', '<=', end_str),
            '&', ('write_date', '>=', start_str), ('write_date', '<=', end_str),
            '|',('in_mode', '=', 'manual'),('out_mode', '=', 'manual'),
            ('attendance_remark', '!=', False)
        ])
        lines = []
        for rec in records:
            # Convert UTC datetime to user timezone
            check_in_user_tz = fields.Datetime.context_timestamp(self.env.user, rec.check_in) if rec.check_in else None
            check_out_user_tz = fields.Datetime.context_timestamp(self.env.user,
                                                                  rec.check_out) if rec.check_out else None

            check_in = check_in_user_tz.strftime('%d-%m-%Y %H:%M') if check_in_user_tz else 'No check in found'
            check_out = check_out_user_tz.strftime('%d-%m-%Y %H:%M') if check_out_user_tz else 'No check out found'

            remarks = (rec.attendance_remark.name + ' - ') if rec.attendance_remark else ' '
            if rec.remarks:
                remarks += rec.remarks
            audit_msgs = rec.message_ids.filtered(
                lambda m: m.l10n_in_audit_log_preview
                          and ('Check In' in m.l10n_in_audit_log_preview or 'Check Out' in m.l10n_in_audit_log_preview))

            changes = [convert_audit_log_times(msg.l10n_in_audit_log_preview) for msg in audit_msgs]

            lines.append({
                'employee_name': rec.employee_id.display_name,
                'date': rec.create_date.date(),
                'write_date': rec.write_date.date(),
                'check_in': check_in,
                'check_out': check_out,
                'remarks': remarks,
                'changes': changes,
            })
        if lines:
            hr_user = self.env['ir.config_parameter'].sudo().get_param('aupl_hr_user_id')
            if not hr_user:
                raise ValidationError('Hr user is not set please select it in settings')
            hr_user_id = self.env['res.users'].browse(int(hr_user))
            email_to = hr_user_id.email_formatted
            context_data = {'lines': lines, 'today': today.strftime('%d-%m-%Y'), 'email_to': email_to}
            template_id = self.env.ref('aupl_payroll.employee_summary_report_attendance')
            template_id.with_context(context_data).send_mail(None,force_send=True)


    @api.model
    def close_long_open_attendances(self):
        current_time = fields.Datetime.now()
        threshold_time = current_time - timedelta(hours=18)
        open_attendances = self.search([
            ('check_out', '=', False),
            ('check_in', '<=', threshold_time)
        ])
        for attendance in open_attendances:
            attendance.write({
                'check_out': attendance.check_in,
                'has_error': True,
                'comment': 'Check-in more than 18hr'
            })
            attendance.message_post(
                body=f"This attendance was closed at {current_time.strftime('%Y-%m-%d %H:%M')} due to being open for more than 18 hours."
            )



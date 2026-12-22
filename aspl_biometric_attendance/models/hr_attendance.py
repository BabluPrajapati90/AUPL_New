# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from datetime import timedelta, timezone

import pytz


from odoo import models, fields, api


class IrRule(models.Model):
    _inherit = 'ir.rule'

    @api.model
    def archive_attendance_rule(self):
        if self.env.ref('hr_attendance.hr_attendance_rule_attendance_manager', raise_if_not_found=False):
            self.env.ref('hr_attendance.hr_attendance_rule_attendance_manager').update({'active': False})


class AttendanceRemark(models.Model):
    _name = 'attendance.remark'
    _description = 'Attendance Remark'

    name = fields.Char(string='Name', size=32, required=True, translate=True)


class HrAttendance(models.Model):
    _inherit = ['hr.attendance']
    comment = fields.Text('Details')
    atten_status = fields.Boolean("Status")
    has_error = fields.Boolean("Mistake", tracking=True)

    check_in_device_id = fields.Many2one('bio.device.info', 'Check In Device')
    check_in_is_night_device = fields.Boolean('In Night Device', related='check_in_device_id.is_night')
    check_in_device_idd = fields.Integer(string="Check In Device No", related='check_in_device_id.device_id')
    check_in_device_log_id = fields.Integer(string="Check In Device Log Id")

    check_out_device_id = fields.Many2one('bio.device.info', 'Check Out Device')
    check_out_is_night_device = fields.Boolean('Out Night Device', related='check_out_device_id.is_night')
    check_out_device_idd = fields.Integer(string="Check Out Device No", related='check_out_device_id.device_id')
    check_out_device_log_id = fields.Integer(string="Check Out Device Log Id")

    attendance_remark = fields.Many2one('attendance.remark', 'Attendance Remark')
    shift = fields.Selection([('day', 'Day'), ('night', 'Night'),('none','None')], 'Shift', compute='compute_shift',store=True)
    check_in_device = fields.Selection([('day', 'D'), ('night', 'N'),('none','X')], 'IN', compute='compute_check_in_device',store=True)
    check_out_device = fields.Selection([('day', 'D'), ('night', 'N'),('none','X')], 'OUT', compute='compute_check_out_device',store=True)
    # check_in_log_id = fields.Many2one('attendance.log',ondelete='set null')
    # check_out_log_id = fields.Many2one('attendance.log',ondelete='set null')
    # aupl_ot = fields.Float('OT',compute="compute_ot")
    #
    # @api.depends('check_in','check_out','employee_id.contract_id')
    # def compute_ot(self):
    #     admin_user_id = self.env['res.users'].browse(2)
    #     user_tz = admin_user_id.partner_id.tz if admin_user_id else 'Asia/Kolkata'
    #     for attendance in self:
    #         if attendance.check_out and attendance.check_in and attendance.employee_id and attendance.employee_id.contract_id and attendance.employee_id.contract_id.duty_hours:
    #             local = pytz.timezone(user_tz or 'Asia/Kolkata')
    #             check_in_dt = local.localize(attendance.check_in, is_dst=None)
    #             check_in_tz = check_in_dt.astimezone(pytz.utc)
    #
    #             check_out_dt = local.localize(attendance.check_out, is_dst=None)
    #             check_out_tz = check_out_dt.astimezone(pytz.utc)
    #
    #             worked_hours = (check_out_tz - check_in_tz).total_seconds()  / 3600.0
    #             ot_hours = worked_hours - attendance.employee_id.contract_id.duty_hours
    #             attendance.aupl_ot = ot_hours if ot_hours > 0 else False
    #         else:
    #             attendance.aupl_ot = False

    @api.depends('check_in_device_id')
    def compute_check_in_device(self):
        for rec in self:
            if rec.check_in_device_id and rec.check_in_device_id.is_night:
                rec.check_in_device = 'night'
            elif rec.check_in_device_id and not rec.check_in_device_id.is_night:
                rec.check_in_device = 'day'
            else:
                rec.check_in_device = 'none'

    @api.depends('check_out_device_id')
    def compute_check_out_device(self):
        for rec in self:
            if rec.check_out_device_id and rec.check_out_device_id.is_night:
                rec.check_out_device = 'night'
            elif rec.check_out_device_id and not rec.check_out_device_id.is_night:
                rec.check_out_device = 'day'
            else:
                rec.check_out_device = 'none'


    @api.depends('check_in_device_id')
    def compute_shift(self):
        for record in self:
            if record.check_in_device_id and record.check_in_device_id.is_night:
                record.shift = 'night'
            elif record.check_in_device_id and not record.check_in_device_id.is_night:
                record.shift = 'day'
            else:
                record.shift = 'none'
                # Get the user's time zone, default to 'Asia/Kolkata' if not set
                # user_tz = pytz.timezone(record.env.user.partner_id.tz or 'Asia/Kolkata')
                #
                # # Convert check_in to user's local time zone
                # local_check_in = record.check_in.astimezone(user_tz)
                #
                # # Define day and night shifts based on the user's local time
                # day_start = local_check_in.replace(hour=6, minute=0, second=0, microsecond=0)
                # day_end = local_check_in.replace(hour=18, minute=0, second=0, microsecond=0)

                # Check if the check_in falls within the day shift time range
                # if day_start <= local_check_in <= day_end:

                #     record.shift = 'day'
                # else:
                #     record.shift = 'night'



    # def recreate_ot_line(self):
    #     ot_pool = self.env['salary.ot.calculation']
    #     ot_wizard = self.env['ot.calculation.wizard']
    #     for rec in self:
    #         # delete check_in date ot line then recreate
    #         emp_ot_line = ot_pool.search([('employee_id','=',rec.employee_id.id),('date','=',rec.check_in.date())])
    #         if emp_ot_line:
    #             emp_ot_line.unlink()
    #         temp_ot_wiz = ot_wizard.create({
    #             'date_from': rec.check_in.date() - timedelta(days=1),
    #             'date_to': rec.check_in.date() + timedelta(days=1)
    #         })
    #         temp_ot_wiz.action_ot_calculation_wizard()


    def write(self, vals):
        for rec in self:
            if vals.get('has_error') == False and self.env.uid != 1:
                rec.comment = 'Check-In & Check-Out'
            if rec._context.get('is_form_view') or (rec._context.get('params') and rec._context.get('params')['view_type'] == 'form' and rec._context.get('params')['model'] == 'hr.attendance'):
                if vals.get('check_in'):
                    check_in = vals.get('check_in')
                    vals['check_in'] = fields.Datetime.to_datetime(check_in).replace(second=0, microsecond=0)
                    vals['in_mode'] = 'manual'
                if vals.get('check_out'):
                    check_out = vals.get('check_out')
                    vals['check_out'] = fields.Datetime.to_datetime(check_out).replace(second=0, microsecond=0)
                    vals['out_mode'] = 'manual'
        res = super().write(vals)
        return res

from odoo import fields, models


class AttendanceLogError(models.Model):
    _name = 'attendance.log.error'
    _description = 'Attendance Error Log'

    employee_id = fields.Many2one('hr.employee', string="Employee")
    log_datetime = fields.Datetime(string="Date/Time")
    error_message = fields.Text(string="Error Message")


from odoo import models, fields


class AdvanceCriteria(models.Model):
    _name = 'advance.criteria'
    _description = 'Advance Criteria'

    attendance_from = fields.Integer('Attendance From')
    attendance_to = fields.Integer('Attendance To')
    advance_limit = fields.Float('Advance Limit')


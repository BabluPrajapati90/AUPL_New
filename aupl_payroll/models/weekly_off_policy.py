from odoo import api, models, fields,_

class WeeklyOffPolicy(models.Model):
    _name = "weekly.off.policy"
    _description = "Weekly Off Policy"

    leave_count_from = fields.Integer(string='From')
    leave_count_to = fields.Integer(string='To')
    weekly_off_deducted = fields.Integer(string='Weekly Off Deducted')
from odoo import api, fields, models


class HrDeduction(models.Model):
    _name = 'hr.deduction'
    _description = 'Employee Deduction'

    employee_id = fields.Many2one('hr.employee', required=True, string="Employee")
    date = fields.Date(required=True, string="Deduction Date", default=fields.Date.today)
    amount = fields.Float(required=True, string="Deduction Amount", digits=(10,2))
    input_type_id = fields.Many2one('hr.payslip.input.type', string='Type',required=True)
    reason = fields.Char(string="Reason")
    payslip_id = fields.Many2one('hr.payslip', string="Linked Payslip", readonly=True)

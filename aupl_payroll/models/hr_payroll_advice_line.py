from odoo import api, models, fields


class HrPayrollAdvice(models.Model):

    _inherit = 'hr.payroll.advice.line'

    ifsc = fields.Boolean(string='IFSC', readonly=False, default=True)

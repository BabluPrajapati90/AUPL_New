# -*- coding: utf-8 -*-

from odoo import fields, models


class HrPayslipInput(models.Model):
    """  Extends the 'hr.payslip.input' model to include additional
    fields related to loan information and date details"""
    _inherit = 'hr.payslip.input'

    cumulative_security_id = fields.Many2one('cumulative.security.line',
                                   string="Security Refund")

# -*- coding: utf-8 -*-
from odoo import models, fields


class HrEmployeeCategory(models.Model):
    _inherit = 'hr.employee.category'

    code = fields.Char(string='Code', help='Code used to generate employee code (e.g. prefix for employee code).')

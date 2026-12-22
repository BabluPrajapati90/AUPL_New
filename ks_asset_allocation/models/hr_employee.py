# -*- coding: utf-8 -*-
from odoo import api, models, fields, _


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    asset_line = fields.One2many('emp.asset.line','employee_id','Asset Line')

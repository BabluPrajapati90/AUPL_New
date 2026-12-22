# -*- coding: utf-8 -*-
from odoo import api, models, fields, _


class AccountAsset(models.Model):
    _inherit = 'account.asset'

    asset_allocation_line = fields.One2many('emp.asset.line','asset_id','Asset Allocation Line')
    assigned_to = fields.Many2one('hr.employee','Assigned to')
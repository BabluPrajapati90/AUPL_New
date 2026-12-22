# -*- coding: utf-8 -*-
from odoo import api, fields, models


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    sale_id = fields.Many2one('sale.order','Sale Order ID')

    @api.onchange('sale_id')
    def change_partner_id(self):
        for rec in self:
            rec.partner_id = rec.sale_id.partner_id.id
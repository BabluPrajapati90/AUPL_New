# -*- coding: utf-8 -*-

from odoo import models, fields, api


class SaleAdvancePaymentInv(models.TransientModel):
    _inherit = 'sale.advance.payment.inv'

    delivery_id = fields.Many2one('stock.picking', string='Delivery', store=True,
                                  domain="[('sale_id', '=', sale_order_ids),('picking_type_code', '=', 'outgoing'),('state','=','done')]")


    def _create_invoices(self, sale_orders):
        res = super()._create_invoices(sale_orders)
        if self.delivery_id:
            res.delivery_order_id = self.delivery_id.id
        return res
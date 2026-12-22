# -*- coding: utf-8 -*-
# Part of Browseinfo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models,_


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    image_128 = fields.Image(string="Image")

    @api.depends('order_id.name', 'product_id.display_name', 'name')
    def _compute_display_name(self):
        for line in self:
            order_name = line.order_id.name or ''
            product_name = line.product_id.display_name or line.name or ''
            line.display_name = f"{order_name} - {product_name}".strip(' -')

    @api.onchange('product_id')
    def onchange_purchase_product_image(self):
        for product in self:
            product.image_128 = product.product_id.image_128
        
# -*- coding: utf-8 -*-

from odoo import models, fields, api

class StockQuant(models.Model):
    _inherit = 'stock.quant'

    product_categ_id = fields.Many2one(related='product_tmpl_id.categ_id',store="True")

    @api.depends('location_id', 'lot_id', 'inventory_quantity_auto_apply', 'product_uom_id')
    def _compute_display_name(self):
        for rec in self:
            parts = []
            if rec.location_id:
                parts.append(rec.location_id.display_name)
            if rec.lot_id:
                parts.append(f"Lot: {rec.lot_id.name}")
            qty = rec.available_quantity or 0.0
            qty_str = str(int(qty)) if float(qty).is_integer() else str(qty)
            parts.append(f"{qty_str} {rec.product_uom_id.name or ''}")
            rec.display_name = ' : '.join(parts)
# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"
    lower_price_vendors = fields.Html('Lower price vendors', compute='_compute_warning_message')

    @api.depends('order_line')
    def _compute_warning_message(self):
        for po in self:
            min_price_list = []
            po.lower_price_vendors = ''
            for line in po.order_line:
                if line.product_id and line.price_unit:
                    line_price = line.price_unit
                    product_id = line.product_id
                    min_price = float('inf')
                    vendor_id = None
                    for vendor_line in product_id.seller_ids:
                        if vendor_line.partner_id != po.partner_id and vendor_line.price < line_price and vendor_line.price < min_price:
                            vendor_id = vendor_line.partner_id.name
                            min_price = vendor_line.price

                    if vendor_id:
                        min_price_list.append({
                            'vendor_name':vendor_id,
                            'lower_price':min_price,
                            'product_name':product_id.name
                        })
            if min_price_list:
                html_content = "<p><strong>Warning:</strong> The following vendors are offering this product at a lower price:</p>"
                html_content += "<ul>"
                for item in min_price_list:
                    html_content += f"<li><strong>{item['product_name']}</strong> from <em>{item['vendor_name']}</em> at <strong>{item['lower_price']}</strong></li>"
                html_content += "</ul>"
                po.lower_price_vendors = html_content

    @api.depends('picking_ids')
    def _compute_incoming_picking_count(self):
        for po in self:
            if not po.group_id:
                po.incoming_picking_count = 0
            else:
                search_picking_id = self.env['stock.picking'].search([('group_id', '=', po.group_id.id)])
                po.incoming_picking_count = len(search_picking_id)

    def action_view_picking(self):
        search_picking_id = self.env['stock.picking'].search([('group_id', '=', self.group_id.id)])
        return self._get_action_view_picking(search_picking_id)

    # removing because it sets last picking source and destination same
    # def button_confirm(self):
    #     res = super().button_confirm()
    #     for rec in self:
    #         search_picking_id = self.env['stock.picking'].search([('group_id', '=', rec.group_id.id)])
    #         for picking in search_picking_id:
    #             if not picking.partner_id:
    #                 picking.partner_id = rec.partner_id.id
    #     return res

class UoMCategory(models.Model):
    _inherit = 'uom.category'

    hide_precision = fields.Boolean('Hide Precision')
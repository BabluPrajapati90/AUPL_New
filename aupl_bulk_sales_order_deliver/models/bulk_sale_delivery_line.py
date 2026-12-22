from odoo import api, fields, models


class BulkSaleDeliveryLine(models.Model):
    _name = 'bulk.sale.delivery.line'
    _description = 'Bulk Sales Order Delivery Product'
    _order = 'delivery_id, id'
    _rec_name = 'product_id'

    delivery_id = fields.Many2one(
        'bulk.sale.delivery', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='delivery_id.company_id', store=True)
    delivery_state = fields.Selection(related='delivery_id.delivery_state')
    product_id = fields.Many2one('product.product', required=True, readonly=True)
    product_uom_id = fields.Many2one(related='product_id.uom_id', string='Unit of Measure')
    detail_ids = fields.One2many('bulk.sale.delivery.detail', 'line_id', string='Sales Order Breakup')
    order_qty = fields.Float(
        compute='_compute_quantities', store=True, digits='Product Unit of Measure')
    pending_qty = fields.Float(
        compute='_compute_quantities', store=True, digits='Product Unit of Measure',
        help="Quantity that was still to be delivered before this document.")
    delivered_qty = fields.Float(
        compute='_compute_quantities', store=True, digits='Product Unit of Measure',
        help="Quantity delivered with this document. Open the row to change it per sales order.")

    _sql_constraints = [
        ('product_unique', 'unique(delivery_id, product_id)', "A product can only appear once per document."),
    ]

    @api.depends('detail_ids.order_qty', 'detail_ids.pending_qty', 'detail_ids.delivered_qty',
                 'detail_ids.move_id')
    def _compute_quantities(self):
        for line in self:
            # An order line can have several pending moves: count its ordered quantity once.
            ordered = {detail.sale_line_id: detail.order_qty for detail in line.detail_ids}
            line.order_qty = sum(ordered.values())
            line.pending_qty = sum(line.detail_ids.mapped('pending_qty'))
            line.delivered_qty = sum(line.detail_ids.mapped('delivered_qty'))

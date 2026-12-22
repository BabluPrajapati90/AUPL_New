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
    sale_order_ids = fields.Many2many('sale.order', compute='_compute_sale_order_ids')
    order_qty = fields.Float(
        compute='_compute_quantities', store=True, digits='Product Unit of Measure')
    pending_qty = fields.Float(
        compute='_compute_quantities', store=True, digits='Product Unit of Measure',
        help="Quantity that was still to be delivered before this document.")
    delivered_qty = fields.Float(
        compute='_compute_quantities', store=True, digits='Product Unit of Measure',
        help="Quantity delivered with this document. Open the row to change it per sales order and lot.")

    _sql_constraints = [
        ('product_unique', 'unique(delivery_id, product_id)', "A product can only appear once per document."),
    ]

    @api.depends('detail_ids.sale_order_id')
    def _compute_sale_order_ids(self):
        for line in self:
            line.sale_order_ids = line.detail_ids.sale_order_id

    @api.depends('detail_ids.order_qty', 'detail_ids.pending_qty', 'detail_ids.delivered_qty',
                 'detail_ids.move_id')
    def _compute_quantities(self):
        for line in self:
            # The rows are per lot: count the quantities of the order and of the transfer once.
            line.order_qty = sum({d.sale_line_id: d.order_qty for d in line.detail_ids}.values())
            line.pending_qty = sum({d.move_id: d.pending_qty for d in line.detail_ids}.values())
            line.delivered_qty = sum(line.detail_ids.mapped('delivered_qty'))

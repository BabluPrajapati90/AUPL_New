from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare


class BulkSaleDeliveryDetail(models.Model):
    _name = 'bulk.sale.delivery.detail'
    _description = 'Bulk Sales Order Delivery Breakup'
    _order = 'line_id, id'
    _rec_name = 'sale_order_id'

    line_id = fields.Many2one(
        'bulk.sale.delivery.line', required=True, ondelete='cascade', index=True)
    delivery_id = fields.Many2one(related='line_id.delivery_id', store=True, index=True)
    company_id = fields.Many2one(related='line_id.company_id', store=True)
    move_id = fields.Many2one(
        'stock.move', string='Stock Move', required=True, readonly=True, ondelete='cascade', index=True)
    picking_id = fields.Many2one(related='move_id.picking_id', string='Transfer')
    sale_line_id = fields.Many2one(related='move_id.sale_line_id', string='Sales Order Line')
    sale_order_id = fields.Many2one(related='move_id.sale_line_id.order_id', string='Sale Order')
    product_id = fields.Many2one(related='move_id.product_id')
    product_uom_id = fields.Many2one(related='product_id.uom_id', string='Unit of Measure')
    tracking = fields.Selection(related='product_id.tracking')
    order_qty = fields.Float(readonly=True, digits='Product Unit of Measure')
    pending_qty = fields.Float(readonly=True, digits='Product Unit of Measure')
    delivered_qty = fields.Float(digits='Product Unit of Measure')
    lot_ids = fields.Many2many(
        'stock.lot', 'bulk_sale_delivery_detail_lot_rel', 'detail_id', 'lot_id',
        string='Lot/Serial Numbers',
        help="Lots to deliver from. When empty, they are chosen by the removal strategy of the product.")

    _sql_constraints = [
        ('move_unique', 'unique(line_id, move_id)', "A stock move can only appear once per document."),
    ]

    @api.constrains('delivered_qty', 'move_id', 'line_id')
    def _check_delivered_qty(self):
        for detail in self.filtered(lambda d: d.delivery_id.delivery_state == 'draft'):
            rounding = detail.product_uom_id.rounding
            if float_compare(detail.delivered_qty, 0, precision_rounding=rounding) < 0:
                raise ValidationError(_("The delivered quantity cannot be negative."))
            if float_compare(detail.delivered_qty, detail.move_id.product_qty, precision_rounding=rounding) > 0:
                raise ValidationError(_(
                    "%(order)s: you cannot deliver %(qty)s of %(product)s, only %(pending)s is pending.",
                    order=detail.sale_order_id.name, qty=detail.delivered_qty,
                    product=detail.product_id.display_name, pending=detail.move_id.product_qty))

    @api.constrains('lot_ids', 'move_id')
    def _check_lot_ids(self):
        for detail in self:
            if any(lot.product_id != detail.product_id for lot in detail.lot_ids):
                raise ValidationError(_(
                    "The selected lots do not belong to product %s.", detail.product_id.display_name))

    def write(self, vals):
        if any(detail.delivery_id.delivery_state != 'draft' for detail in self):
            raise UserError(_("Only draft documents can be changed."))
        return super().write(vals)

    def _is_reserved_as_requested(self):
        """Whether the transfer was already prepared with these quantities and lots. It is then
        left untouched, to keep the packages and boxes entered on it."""
        self.ensure_one()
        move_lines = self.move_id.move_line_ids
        reserved = sum(move_lines.mapped('quantity_product_uom'))
        if float_compare(reserved, self.delivered_qty, precision_rounding=self.product_uom_id.rounding) != 0:
            return False
        if self.tracking == 'none':
            return True
        return all(ml.lot_id for ml in move_lines) and (not self.lot_ids or move_lines.lot_id == self.lot_ids)

    def _allows_negative_stock(self):
        """Exceptions configured with the module stock_no_negative."""
        self.ensure_one()
        product, location = self.product_id, self.move_id.location_id
        return self.tracking == 'none' and 'allow_negative_stock' in product._fields and (
            product.allow_negative_stock
            or product.categ_id.allow_negative_stock
            or location.allow_negative_stock)

    def _reserve_moves(self):
        """Reserve exactly the delivered quantities, from the chosen lots, on the stock moves."""
        to_reserve = self.filtered(lambda d: not d._is_reserved_as_requested())
        # Release first, so that the orders can exchange their reservations.
        to_reserve.move_id.picked = False
        to_reserve.move_id._do_unreserve()
        shortages = defaultdict(float)
        for detail in to_reserve:
            move, uom = detail.move_id, detail.product_uom_id
            if move._should_bypass_reservation():
                move.quantity = uom._compute_quantity(detail.delivered_qty, move.product_uom)
                continue
            missing = detail.delivered_qty
            for lot in detail.lot_ids or [None]:
                if float_compare(missing, 0, precision_rounding=uom.rounding) <= 0:
                    break
                missing -= move._update_reserved_quantity(missing, move.location_id, lot_id=lot, strict=False)
            if float_compare(missing, 0, precision_rounding=uom.rounding) > 0:
                if detail._allows_negative_stock():
                    move.quantity = uom._compute_quantity(detail.delivered_qty, move.product_uom)
                else:
                    shortages[detail] = missing
            move._recompute_state()
        if shortages:
            raise UserError(_("There is not enough stock available to deliver:\n%s", '\n'.join(
                _("- %(product)s for %(order)s: %(missing)s %(uom)s missing in %(location)s%(lots)s",
                  product=detail.product_id.display_name,
                  order=detail.sale_order_id.name,
                  missing=round(missing, 5),
                  uom=detail.product_uom_id.name,
                  location=detail.move_id.location_id.display_name,
                  lots=_(" (lots: %s)", ', '.join(detail.lot_ids.mapped('name'))) if detail.lot_ids else '')
                for detail, missing in shortages.items())))

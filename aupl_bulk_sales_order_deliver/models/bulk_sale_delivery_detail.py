from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, float_is_zero


class BulkSaleDeliveryDetail(models.Model):
    """One row per sales order and lot. Several rows can share the same stock move."""
    _name = 'bulk.sale.delivery.detail'
    _description = 'Bulk Sales Order Delivery Breakup'
    _order = 'line_id, move_id, id'
    _rec_name = 'sale_order_id'

    line_id = fields.Many2one(
        'bulk.sale.delivery.line', required=True, ondelete='cascade', index=True)
    delivery_id = fields.Many2one(related='line_id.delivery_id', store=True, index=True)
    company_id = fields.Many2one(related='line_id.company_id', store=True)
    move_id = fields.Many2one(
        'stock.move', string='Stock Move', required=True, readonly=True, ondelete='cascade', index=True)
    picking_id = fields.Many2one(related='move_id.picking_id', string='Transfer')
    sale_line_id = fields.Many2one(related='move_id.sale_line_id', string='Sales Order Line')
    sale_order_id = fields.Many2one(
        'sale.order', string='Sale Order', compute='_compute_sale_order_id', store=True, readonly=False)
    product_id = fields.Many2one(related='move_id.product_id')
    product_uom_id = fields.Many2one(related='product_id.uom_id', string='Unit of Measure')
    tracking = fields.Selection(related='product_id.tracking')
    order_qty = fields.Float(
        readonly=True, digits='Product Unit of Measure', help="Quantity ordered on the sales order.")
    pending_qty = fields.Float(
        readonly=True, digits='Product Unit of Measure',
        help="Quantity to deliver for the sales order. All its lots together cannot exceed it.")
    lot_id = fields.Many2one('stock.lot', string='Lot/Serial Number')
    delivered_qty = fields.Float(
        digits='Product Unit of Measure', help="Quantity delivered from this lot.")

    @api.depends('move_id')
    def _compute_sale_order_id(self):
        for detail in self:
            detail.sale_order_id = detail.move_id.sale_line_id.order_id or detail.sale_order_id

    @api.onchange('sale_order_id')
    def _onchange_sale_order_id(self):
        """A row added by hand, to deliver one more lot of the selected sales order."""
        if not self.sale_order_id or self.move_id.sale_line_id.order_id == self.sale_order_id._origin:
            return
        Delivery = self.env['bulk.sale.delivery']
        move = Delivery._get_pending_moves(self.sale_order_id._origin).filtered(
            lambda m: m.product_id == self.line_id.product_id._origin)[:1]
        self.move_id = move
        self.order_qty = Delivery._get_ordered_qty(move) if move else 0
        self.pending_qty = move.product_qty

    @api.constrains('delivered_qty')
    def _check_delivered_qty(self):
        for detail in self:
            if float_compare(detail.delivered_qty, 0, precision_rounding=detail.product_uom_id.rounding) < 0:
                raise ValidationError(_("The delivered quantity cannot be negative."))

    @api.constrains('lot_id', 'move_id')
    def _check_lot_id(self):
        for detail in self:
            if detail.lot_id and detail.lot_id.product_id != detail.product_id:
                raise ValidationError(_(
                    "Lot %(lot)s does not belong to product %(product)s.",
                    lot=detail.lot_id.name, product=detail.product_id.display_name))

    def write(self, vals):
        if any(detail.delivery_id.delivery_state != 'draft' for detail in self):
            raise UserError(_("Only draft documents can be changed."))
        return super().write(vals)

    def _check_moves(self):
        """Checks over all the rows of a stock move. They cannot be constraints, because the rows
        are saved one after the other."""
        for move, details in self.grouped('move_id').items():
            uom = move.product_id.uom_id
            info = {'order': move.sale_line_id.order_id.name, 'product': move.product_id.display_name}
            quantity = sum(details.mapped('delivered_qty'))
            if float_compare(quantity, move.product_qty, precision_rounding=uom.rounding) > 0:
                raise ValidationError(_(
                    "%(order)s: you cannot deliver %(qty)s of %(product)s, only %(pending)s is pending.",
                    qty=quantity, pending=move.product_qty, **info))
            if len(details.lot_id) < len(details.filtered('lot_id')):
                raise ValidationError(_(
                    "%(order)s: the same lot of %(product)s is entered on several rows.", **info))
            if move.product_id.tracking == 'serial' and any(
                    detail.lot_id and float_compare(detail.delivered_qty, 1, precision_rounding=uom.rounding) > 0
                    for detail in details):
                raise ValidationError(_(
                    "%(order)s: only 1 unit of %(product)s can be delivered per serial number.", **info))

    def _is_reserved_as_requested(self):
        """Whether the transfer was already prepared with these quantities and lots. It is then
        left untouched, to keep the packages and boxes entered on it."""
        rounding = self.product_uom_id.rounding
        tracked = self.move_id.product_id.tracking != 'none'
        difference = defaultdict(float)
        for detail in self:
            difference[detail.lot_id] += detail.delivered_qty
        for move_line in self.move_id.move_line_ids:
            lot = move_line.lot_id if tracked else self.env['stock.lot']
            difference[lot] -= move_line.quantity_product_uom
        return all(float_is_zero(qty, precision_rounding=rounding) for qty in difference.values())

    def _allows_negative_stock(self):
        """Exceptions configured with the module stock_no_negative."""
        self.ensure_one()
        product, location = self.product_id, self.move_id.location_id
        return self.tracking == 'none' and 'allow_negative_stock' in product._fields and (
            product.allow_negative_stock
            or product.categ_id.allow_negative_stock
            or location.allow_negative_stock)

    def _reserve_moves(self):
        """Reserve exactly the delivered quantity of each row, from its lot, on the stock moves."""
        without_lot = self.filtered(lambda d: d.tracking != 'none' and not d.lot_id)
        if without_lot:
            raise UserError(_(
                "Please select the lot, or click on Refresh to fill it automatically:\n%s",
                '\n'.join(f"- {d.product_id.display_name} ({d.sale_order_id.name})" for d in without_lot)))
        to_reserve = self.browse()
        for details in self.grouped('move_id').values():
            if not details._is_reserved_as_requested():
                to_reserve |= details
        # Release first, so that the orders can exchange their reservations.
        to_reserve.move_id.picked = False
        to_reserve.move_id._do_unreserve()
        shortages = {}
        for detail in to_reserve:
            move, uom = detail.move_id, detail.product_uom_id
            if move._should_bypass_reservation():
                move.quantity = uom._compute_quantity(detail.delivered_qty, move.product_uom)
                continue
            missing = detail.delivered_qty - move._update_reserved_quantity(
                detail.delivered_qty, move.location_id, lot_id=detail.lot_id, strict=False)
            if float_compare(missing, 0, precision_rounding=uom.rounding) > 0:
                if detail._allows_negative_stock():
                    move.quantity = uom._compute_quantity(detail.delivered_qty, move.product_uom)
                else:
                    shortages[detail] = missing
        to_reserve.move_id._recompute_state()
        if shortages:
            raise UserError(_("There is not enough stock available to deliver:\n%s", '\n'.join(
                _("- %(product)s for %(order)s: %(missing)s %(uom)s missing in %(location)s%(lot)s",
                  product=detail.product_id.display_name,
                  order=detail.sale_order_id.name,
                  missing=round(missing, 5),
                  uom=detail.product_uom_id.name,
                  location=detail.move_id.location_id.display_name,
                  lot=_(" (lot %s)", detail.lot_id.name) if detail.lot_id else '')
                for detail, missing in shortages.items())))

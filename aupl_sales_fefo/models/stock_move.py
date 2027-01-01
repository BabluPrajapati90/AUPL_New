import re
from collections import defaultdict

from odoo import _, api, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare, format_date

# Origin written by merge_picking_orders on a merged transfer: "Merged (WH/OUT/00001, WH/OUT/00002)"
MERGED_ORIGIN = 'Merged ('
MAX_ORDERS_IN_MESSAGE = 10


class StockMove(models.Model):
    _inherit = 'stock.move'

    @api.model
    def _check_sales_delivery(self, quantities):
        """Check the sales orders about to be delivered.

        :param dict quantities: quantity about to be delivered together, in the unit of measure of
            the product, per stock move id
        """
        # The orders of other salespersons count too, whatever the user can read.
        Move = self.env['stock.move'].sudo()
        moves = Move.browse(quantities).filtered(
            lambda m: m.sale_line_id
            and m.picking_type_id.code == 'outgoing'
            and not m._is_receipt_return()
            and float_compare(quantities[m.id], 0, precision_rounding=m.product_id.uom_id.rounding) > 0)
        moves._check_job_work_grn()
        if not self.env.user.has_group('aupl_sales_fefo.group_allow_non_fefo_delivery'):
            moves._check_fefo_order(quantities)

    def _is_receipt_return(self):
        """Material sent back to the customer: it keeps the sales order line of the GRN."""
        self.ensure_one()
        return self.origin_returned_move_id.picking_type_id.code == 'incoming'

    # -------------------------------------------------------------------------
    # Job Work: GRN
    # -------------------------------------------------------------------------

    def _check_job_work_grn(self):
        """Refuse the delivery of a Job Work order whose customer material was not received."""
        lines = self.env['sale.order.line'].sudo().union(*(move._get_all_sale_lines() for move in self))
        missing = lines.filtered(lambda l: l.order_id.job_type == 'job_work' and not self._is_grn_received(l))
        if not missing:
            return
        messages = [_("The GRN is not received for these Job Work orders. Validate the GRN before the delivery.")]
        for line in missing.sorted(lambda l: (l.order_id.name, l.id)):
            pending = line.move_ids.filtered(
                lambda m: m._is_grn() and m.state not in ('done', 'cancel')).picking_id
            values = {'order': line.order_id.name, 'product': line.product_id.display_name}
            if pending:
                messages.append(_("- %(order)s, %(product)s: GRN %(grn)s is pending",
                                  grn=', '.join(pending.mapped('name')), **values))
            else:
                messages.append(_("- %(order)s, %(product)s: no GRN found", **values))
        raise ValidationError('\n'.join(messages))

    def _is_grn(self):
        """Receipt from the customer, as opposed to delivered goods that come back."""
        self.ensure_one()
        return self.picking_type_id.code == 'incoming' and not self.origin_returned_move_id

    @api.model
    def _is_grn_received(self, sale_line):
        """Whether material was received, at least in part, for this sales order line."""
        if sale_line.move_ids.filtered(lambda m: m._is_grn() and m.state == 'done' and m.quantity > 0):
            return True
        materials = sale_line.move_ids.filtered(lambda m: m._is_grn()).product_id
        materials |= sale_line.product_id.linked_sfg_id.product_variant_ids
        # Receipts created by hand, and receipts merged by merge_picking_orders.
        receipts = self.env['stock.move'].sudo().search([
            ('product_id', 'in', materials.ids),
            ('company_id', '=', sale_line.company_id.id),
            ('picking_type_id.code', '=', 'incoming'),
            ('origin_returned_move_id', '=', False),
            ('state', '=', 'done'),
            ('quantity', '>', 0),
            '|', '&', ('sale_line_id', '=', False), ('picking_id.sale_order_id', '=', sale_line.order_id.id),
            ('picking_id.origin', '=like', MERGED_ORIGIN + '%'),
        ])
        return any(
            receipt.picking_id.sale_order_id == sale_line.order_id or sale_line in receipt._get_all_sale_lines()
            for receipt in receipts)

    # -------------------------------------------------------------------------
    # FEFO order
    # -------------------------------------------------------------------------

    def _check_fefo_order(self, quantities):
        """Refuse a delivery when the same product is still pending on another sales order line
        with an earlier Dispatch Schedule Date."""
        Move, moves = self.browse(), self
        pending = Move.search([
            ('product_id', 'in', moves.product_id.ids),
            ('company_id', 'in', moves.company_id.ids),
            ('sale_line_id', '!=', False),
            ('picking_id', '!=', False),
            ('picking_type_id.code', '=', 'outgoing'),
            ('state', 'not in', ('draft', 'done', 'cancel')),
            ('product_uom_qty', '>', 0),
        ]).filtered(lambda m: not m._is_receipt_return())
        dates = {move: move._get_fefo_dates() for move in pending | moves}
        remaining = {}
        for move in pending:
            quantity = move.product_qty - quantities.get(move.id, 0)
            if dates[move] and float_compare(quantity, 0, precision_rounding=move.product_id.uom_id.rounding) > 0:
                remaining[move] = quantity

        blocked_by = defaultdict(lambda: Move)
        late_moves = defaultdict(lambda: Move)
        for move in moves.filtered(lambda m: dates[m]):
            # A merged transfer has several dates: all its orders must be due.
            earlier = Move.union(*(
                other for other in remaining
                if other != move
                and other.product_id == move.product_id
                and other.company_id == move.company_id
                and min(dates[other]) < max(dates[move])))
            if earlier:
                blocked_by[move.product_id] |= earlier
                late_moves[move.product_id] |= move
        if blocked_by:
            raise ValidationError(self._get_fefo_message(blocked_by, late_moves, dates, remaining))

    def _get_all_sale_lines(self):
        """Sales order lines of this move. A merged transfer keeps a single line on its
        move, the others are found on the cancelled transfers named in its origin."""
        self.ensure_one()
        pickings = to_read = self.picking_id
        while to_read:
            names = set()
            for origin in to_read.mapped('origin'):
                if origin and origin.startswith(MERGED_ORIGIN):
                    names.update(re.split(r'\s*,\s*', origin[len(MERGED_ORIGIN):].rstrip(')')))
            if not names:
                break
            to_read = pickings.search([
                ('name', 'in', list(names)), ('company_id', '=', self.company_id.id)]) - pickings
            pickings |= to_read
        merged_moves = (pickings - self.picking_id).move_ids.filtered(lambda m: m.product_id == self.product_id)
        return self.sale_line_id | merged_moves.sale_line_id

    def _get_fefo_dates(self):
        """Dispatch Schedule Dates of the sales order lines. Lines without a date are ignored."""
        return [line.do_schedule_date for line in self._get_all_sale_lines() if line.do_schedule_date]

    @api.model
    def _get_fefo_message(self, blocked_by, late_moves, dates, remaining):
        def order_names(move):
            return ', '.join(sorted(move._get_all_sale_lines().order_id.mapped('name')))

        parts = [_("This delivery is not in FEFO order. Orders with an earlier Dispatch Schedule Date "
                   "must be delivered first.")]
        for product, earlier in blocked_by.items():
            lines = [_("Product: %s", product.display_name)]
            for move in late_moves[product].sorted(lambda m: (max(dates[m]), m.id)):
                lines.append(_(
                    "You are delivering %(order)s, dispatch date %(date)s.",
                    order=order_names(move), date=format_date(self.env, max(dates[move]))))
            lines.append(_("Deliver first:"))
            earlier = earlier.sorted(lambda m: (min(dates[m]), m.id))
            for move in earlier[:MAX_ORDERS_IN_MESSAGE]:
                lines.append(_(
                    "- %(order)s, dispatch date %(date)s, %(quantity)g %(uom)s pending (%(transfer)s)",
                    order=order_names(move), date=format_date(self.env, min(dates[move])),
                    quantity=remaining[move], uom=product.uom_id.name, transfer=move.picking_id.name))
            if len(earlier) > MAX_ORDERS_IN_MESSAGE:
                lines.append(_("- and %s more", len(earlier) - MAX_ORDERS_IN_MESSAGE))
            parts.append('\n'.join(lines))
        return '\n\n'.join(parts)

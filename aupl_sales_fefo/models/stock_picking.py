from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def button_validate(self):
        # Before super: the other extensions send emails.
        if not self.env.context.get('skip_sales_delivery_check'):
            self.env['stock.move']._check_sales_delivery(self._get_quantities_to_deliver())
        return super().button_validate()

    def _get_quantities_to_deliver(self):
        """Quantity per move that the validation is going to deliver. Like the standard, everything
        is delivered when nothing is marked as picked, otherwise only what is picked."""
        quantities = {}
        for picking in self:
            moves = picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel') and not m.scrapped)
            picked_moves = moves.filtered('picked')
            for move in picked_moves or moves:
                move_lines = move.move_line_ids
                if picked_moves:
                    move_lines = move_lines.filtered('picked')
                quantity = sum(move_lines.mapped('quantity_product_uom'))
                if not quantity and picking.state == 'draft':
                    quantity = move.product_qty  # filled in by the validation
                quantities[move.id] = quantity
        return quantities

from odoo import models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _get_invoiceable_lines(self, final=False):
        """A bulk delivery only invoices the products it delivered."""
        lines = super()._get_invoiceable_lines(final)
        quantities = self.env.context.get('bulk_delivery_quantities')
        if quantities is None:
            return lines
        return lines.filtered(lambda line: line.id in quantities)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _prepare_invoice_line(self, **optional_values):
        quantities = self.env.context.get('bulk_delivery_quantities') or {}
        if self.id in quantities:
            optional_values['quantity'] = quantities[self.id]
        return super()._prepare_invoice_line(**optional_values)

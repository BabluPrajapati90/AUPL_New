from collections import defaultdict

from odoo import models


class BulkSaleDelivery(models.Model):
    _inherit = 'bulk.sale.delivery'

    def _deliver(self):
        """Check all the orders of the document together, because its transfers are validated one
        by one and in any order."""
        # Outdated or processed documents are refused by super with their own message.
        if self.delivery_state == 'draft' and not self._is_outdated():
            quantities = defaultdict(float)
            for detail in self._get_delivered_details():
                quantities[detail.move_id.id] += detail.delivered_qty
            self.env['stock.move']._check_sales_delivery(quantities)
        return super(BulkSaleDelivery, self.with_context(skip_sales_delivery_check=True))._deliver()

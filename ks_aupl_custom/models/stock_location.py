# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class StockLocation(models.Model):
    _inherit = 'stock.location'

    is_quality_location = fields.Boolean(
        "Is a Quality Check Location?",
        help="Check this box to create a new dedicated Quality Check location"
    )

    is_rejection_location = fields.Boolean(
        "Is a Rejection Location?",
        help="Check this box to create a new dedicated Rejection Stock location"
    )
    is_hold_location = fields.Boolean(
        "Is a Hold Location?",
        help="Check this box to create a new dedicated Hold Stock location"
    )
    is_return_to_customer = fields.Boolean(
        "Is Return to Customer?",
        help="Check this box if this location is used to return rejected material back to the customer."
    )

    short_code = fields.Char('Short Code')
    is_empty = fields.Boolean('Is Empty', compute='_compute_is_empty', search='_search_is_empty')

    jobwork_role = fields.Selection([
        ('receipt', 'Receipt Area'),
        ('quality', 'Quality Area'),
        ('stock', 'Stock Area'),
        ('production', 'Production Area'),
        ('customer', 'Customer / Delivered'),
        ('reject', 'Reject / Scrap'),
        ('inventory', 'Inventory Adjustment'),
        ('transit', 'Transit'),
        ('ignore', 'Ignore in Jobwork'),
    ], string='Jobwork Role',
       help="Role of this location in the Sales Jobwork Reconciliation report. "
            "Leave empty to auto-detect based on usage and name.")

    @property
    def _rec_names_search(self):
        return ['complete_name', 'barcode', 'short_code']

    def _search_is_empty(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise NotImplementedError(_(
                "The search does not support the %(operator)s operator or %(value)s value.",
                operator=operator,
                value=value,
            ))
        groups = self.env['stock.quant']._read_group([
            ('location_id.usage', 'in', ['internal', 'transit'])],
            ['location_id'], ['quantity:sum'])
        location_ids = {loc.id for loc, quantity in groups if quantity >= 0}
        if value and operator == '=' or not value and operator == '!=':
            return [('id', 'not in', list(location_ids))]
        return [('id', 'in', list(location_ids))]

    def _compute_is_empty(self):
        groups = self.env['stock.quant']._read_group(
            [('location_id.usage', 'in', ('internal', 'transit')),
             ('location_id', 'in', self.ids)],
            ['location_id'], ['quantity:sum'])
        groups = dict(groups)
        for location in self:
            location.is_empty = groups.get(location, 0) <= 0

    @api.model
    def _set_return_to_customer_location(self):
        """Hook called from data XML to tag the dispatch rejection location."""
        location = self.search([
            ('name', 'ilike', 'Return to Cust'),
            ('usage', '=', 'internal'),
        ], limit=1)
        if location:
            location.is_return_to_customer = True

    def _jobwork_role_auto(self):
        """Return the auto-detected jobwork role for this location.

        The role is used by the Sales Jobwork Reconciliation report to decide
        whether a stock movement increases/decreases incoming, production or
        delivery buckets.
        """
        self.ensure_one()
        loc = self
        name = (loc.name or '').lower()
        complete = (loc.complete_name or '').lower()
        wh_name = (loc.warehouse_id.name or '').lower()

        # External / virtual locations first
        if loc.usage == 'customer' or 'customer' in name:
            return 'customer'
        if (loc.scrap_location or loc.is_rejection_location or
                loc.is_return_to_customer or 'reject' in name or 'scrap' in name):
            return 'reject'
        if loc.usage == 'inventory' or 'inventory adjustment' in complete or 'untraced' in name:
            return 'inventory'
        if loc.usage == 'production':
            return 'production'
        if loc.usage == 'transit':
            return 'transit'
        if loc.usage == 'supplier':
            return 'ignore'

        # Internal locations
        if loc.usage == 'internal':
            # Reject / scrap already handled above, but double-check for internal names
            if 'rejection' in name or 'return to cust' in name:
                return 'reject'
            if 'incoming' in name or 'receipt' in name or 'goods receipt' in name:
                return 'receipt'
            if 'quality' in name or 'qc' in name or loc.is_quality_location:
                return 'quality'
            # Production / process warehouses: IM, UV, OM, TR, MT, FIX
            if (any(code in wh_name for code in ('wh-im', 'wh-uv', 'wh-om', 'wh-tr', 'wh-mt', 'wh-fix')) or
                    'production' in name or 'shopfloor' in name or 'wip' in name):
                return 'production'
            if 'stock' in name:
                return 'stock'
            # Default internal locations are treated as stock so material is not hidden
            return 'stock'

        return 'ignore'

    def action_jobwork_detect_role(self):
        """Set the jobwork role on the selected locations when it is empty."""
        for loc in self:
            if not loc.jobwork_role:
                role = loc._jobwork_role_auto()
                if role:
                    loc.jobwork_role = role
        return True

    @api.model
    def action_jobwork_detect_all_roles(self):
        """Auto-detect and set jobwork roles for all locations that do not have one."""
        locations = self.search([('jobwork_role', '=', False)])
        for loc in locations:
            role = loc._jobwork_role_auto()
            if role:
                loc.jobwork_role = role
        return True

# -*- coding: utf-8 -*-
from odoo import models, fields, api
from datetime import date


class JobworkSalesReconciliationWizard(models.TransientModel):
    _name = 'jobwork.sales.reconciliation.wizard'
    _description = 'Job Work Sales Reconciliation Wizard'

    customer_id = fields.Many2one('res.partner', string="Customer",
                                  domain="[('customer_rank', '>', 0), ('is_company', '=', True)]",
                                  help="Leave empty to include all customers. Report is grouped by Product only.")
    date_from = fields.Date(string="From Date",
                            help="Start of the reconciliation period. Defaults to the current financial year start.")
    date_to = fields.Date(string="To Date",
                          help="End of the reconciliation period. Defaults to the current financial year end.")
    show_linked_sfg = fields.Boolean(string="Reconcile FG + SFG", default=True,
                                     help="Combine FG quantities into their linked SFG product line.")
    line_ids = fields.One2many('jobwork.sales.reconciliation.line', 'wizard_id', string="Lines")

    def _get_jobwork_stock_location_ids(self):
        """Return IDs of internal locations that count toward SFG/FG actual balance."""
        ids = []
        for loc in self.env['stock.location'].search([]):
            role = loc.jobwork_role or loc._jobwork_role_auto() or 'ignore'
            if role in ('receipt', 'quality', 'stock', 'production') and loc.usage == 'internal':
                ids.append(loc.id)
        return ids

    def _get_jobwork_reject_location_ids(self):
        """Return IDs of locations that count toward rejected balance."""
        ids = []
        for loc in self.env['stock.location'].search([]):
            role = loc.jobwork_role or loc._jobwork_role_auto() or 'ignore'
            if role == 'reject':
                ids.append(loc.id)
        return ids

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        today = date.today()
        if today.month >= 4:
            fy_start = date(today.year, 4, 1)
            fy_end = date(today.year + 1, 3, 31)
        else:
            fy_start = date(today.year - 1, 4, 1)
            fy_end = date(today.year, 3, 31)
        if 'date_from' in fields_list and not res.get('date_from'):
            res['date_from'] = fy_start
        if 'date_to' in fields_list and not res.get('date_to'):
            res['date_to'] = fy_end
        return res

    def _product_key(self, product):
        """Return the product to bucket quantities under."""
        if self.show_linked_sfg and product.product_tmpl_id.linked_sfg_id:
            return product.product_tmpl_id.linked_sfg_id.product_variant_id
        return product

    def _is_fg_or_sfg(self, product):
        """Only FG and SFG products belong on the report."""
        if not product:
            return False
        tmpl = product.product_tmpl_id
        return bool(tmpl.is_fg or tmpl.is_sfg)

    def _jobwork_role(self, location):
        """Return the jobwork role for a location (cached or auto-detected)."""
        if not location:
            return 'ignore'
        return location.jobwork_role or location._jobwork_role_auto() or 'ignore'

    def _is_jobwork_stock_role(self, role):
        """Stock roles whose quantities count toward SFG/FG actual balance."""
        return role in ('receipt', 'quality', 'stock', 'production')

    def _is_reject_location(self, location):
        """Return True for rejection / shop-floor reject locations."""
        if not location:
            return False
        return self._jobwork_role(location) == 'reject' or bool(
            location.is_rejection_location
            or location.is_return_to_customer
            or (location.name and 'reject' in location.name.lower())
        )

    def _sale_orders_for_filter(self):
        domain = [('state', 'not in', ['draft', 'cancel'])]
        if self.customer_id:
            domain.append(('partner_id', 'child_of', self.customer_id.id))
        return self.env['sale.order'].search(domain)

    def _compute_notes(self, incoming_qty, outgoing_qty, balance_qty):
        """Return a short status note for the reconciliation line."""
        if incoming_qty <= 0.001 and outgoing_qty <= 0.001:
            return "No Receipt"
        if outgoing_qty <= 0.001:
            return "Open / No Delivery"
        if abs(balance_qty) <= 0.001:
            return "Fully Delivered"
        if balance_qty > 0:
            return "Partially Delivered"
        return "Over Delivered"

    def _linked_fg_variants(self, product):
        """Return FG product.product records linked to the given SFG/FG product."""
        self.ensure_one()
        if product.product_tmpl_id.is_fg:
            return product.product_tmpl_id.product_variant_ids
        return self.env['product.product'].search([
            ('product_tmpl_id.is_fg', '=', True),
            ('product_tmpl_id.linked_sfg_id', '=', product.product_tmpl_id.id),
        ])

    def _actual_stock_balances(self, product):
        """Return actual current stock quantities for SFG, FG and rejected material.

        Locations are classified by jobwork_role so internal transfers between
        receipt / quality / stock / production areas are included consistently
        with the movement-based expected balance.
        """
        self.ensure_one()
        fg_variants = self._linked_fg_variants(product)
        all_products = product + fg_variants

        def sum_quants(products, location_ids):
            if not location_ids:
                return 0.0
            domain = [
                ('product_id', 'in', products.ids),
                ('quantity', '>', 0),
                ('location_id', 'in', location_ids),
            ]
            groups = self.env['stock.quant'].read_group(domain, ['quantity'], ['product_id'], lazy=False)
            return sum(g['quantity'] for g in groups)

        stock_location_ids = self._get_jobwork_stock_location_ids()
        reject_location_ids = self._get_jobwork_reject_location_ids()
        sfg_balance = sum_quants(product, stock_location_ids)
        fg_balance = sum_quants(fg_variants, stock_location_ids)
        rejected_balance = sum_quants(all_products, reject_location_ids)
        return {
            'sfg_balance': sfg_balance,
            'fg_balance': fg_balance,
            'rejected_balance': rejected_balance,
        }

    def _report_product_ids(self):
        """Return the FG/SFG products to include on the report.

        When a customer is selected, we include products that appear on any
        incoming/outgoing picking for that customer. Their other movements
        (internal, production) are then also counted so the report still balances.
        """
        self.ensure_one()
        base_domain = ['|',
                       ('product_tmpl_id.is_fg', '=', True),
                       ('product_tmpl_id.is_sfg', '=', True)]
        if not self.customer_id:
            products = self.env['product.product'].search(base_domain)
        else:
            # Products touched by the customer's receipts / deliveries
            picking_domain = [
                ('state', '=', 'done'),
                ('partner_id', 'child_of', self.customer_id.id),
                ('picking_type_id.code', 'in', ['incoming', 'outgoing']),
            ]
            pickings = self.env['stock.picking'].search(picking_domain)
            touched_ids = set()
            for ml in pickings.move_line_ids:
                if self._is_fg_or_sfg(ml.product_id):
                    touched_ids.add(self._product_key(ml.product_id).id)
            if not touched_ids:
                return self.env['product.product']
            products = self.env['product.product'].search([('id', 'in', list(touched_ids))])
        return products

    def _compute_report_lines(self):
        """Populate line_ids grouped by Product using pure stock movements.

        No dependency on SO/MO linkage. Movements are classified by picking type
        and location usage so unlinked receipts, deliveries and production moves
        are still captured.
        """
        self.ensure_one()
        self.line_ids.unlink()

        date_from = self.date_from
        date_to = self.date_to

        products = self._report_product_ids()
        if not products:
            return

        # Expand to linked FG variants when reconciling SFG + FG
        product_ids = set(products.ids)
        for product in products:
            if self.show_linked_sfg and product.product_tmpl_id.is_sfg:
                product_ids.update(self._linked_fg_variants(product).ids)
        if not product_ids:
            return

        def move_date(dt):
            if not dt:
                return False
            return fields.Date.to_date(dt) if isinstance(dt, str) else dt.date() if hasattr(dt, 'date') else dt

        def in_period(dt):
            d = move_date(dt)
            if d is False:
                return True
            if date_from and d < date_from:
                return False
            if date_to and d > date_to:
                return False
            return True

        def before_period(dt):
            d = move_date(dt)
            if d is False:
                return False
            if date_from:
                return d < date_from
            return False

        # Fetch all relevant done move lines up to date_to
        ml_domain = [
            ('product_id', 'in', list(product_ids)),
            ('state', '=', 'done'),
        ]
        if date_to:
            ml_domain.append(('date', '<=', '%s 23:59:59' % date_to))

        move_lines = self.env['stock.move.line'].search(ml_domain)

        buckets = {}
        for ml in move_lines:
            product = ml.product_id
            if not product or not self._is_fg_or_sfg(product):
                continue
            product_key = self._product_key(product)
            if product_key.id not in buckets:
                buckets[product_key.id] = {
                    'product': product_key,
                    'initial_qty': 0.0,
                    'incoming_qty': 0.0,
                    'ok_qty': 0.0,
                    'rejected_qty': 0.0,
                    'sfg_consumed_qty': 0.0,
                    'ok_produced_qty': 0.0,
                    'rejected_produced_qty': 0.0,
                    'untraced_qty': 0.0,
                    'sfg_initial_balance': 0.0,
                    'fg_initial_balance': 0.0,
                    'rejected_initial_balance': 0.0,
                    'untraced_initial_balance': 0.0,
                    'move_line_ids': self.env['stock.move.line'],
                }
            b = buckets[product_key.id]
            b['move_line_ids'] |= ml

            is_fg = bool(product.product_tmpl_id.is_fg)
            is_sfg = bool(product.product_tmpl_id.is_sfg)
            qty = ml.quantity or 0.0
            ml_dt = ml.date
            picking = ml.picking_id
            src = ml.location_id
            dest = ml.location_dest_id

            src_role = self._jobwork_role(src)
            dest_role = self._jobwork_role(dest)
            src_is_reject = self._is_reject_location(src)
            dest_is_reject = self._is_reject_location(dest)

            movement_type = None
            signed_qty = qty

            # 1. Deliveries to customer location (outgoing pickings AND internal transfers)
            if dest_role == 'customer':
                if is_fg and src_is_reject:
                    movement_type = 'rejected_delivered'
                elif is_fg or is_sfg:
                    movement_type = 'ok_delivered'

            # 2. Receipts from customer location back into stock (SFG returns)
            elif is_sfg and src_role == 'customer' and dest_role in ('receipt', 'quality', 'stock', 'production'):
                movement_type = 'incoming'

            # 3. Inventory adjustments in/out of stock / reject areas
            elif src_role == 'inventory' and dest_role in ('receipt', 'quality', 'stock', 'production', 'reject'):
                movement_type = 'inventory_in'
                signed_qty = qty
            elif dest_role == 'inventory' and src_role in ('receipt', 'quality', 'stock', 'production', 'reject'):
                movement_type = 'inventory_out'
                signed_qty = -qty

            # 4. Original picking-type based logic (unchanged)
            elif picking:
                code = picking.picking_type_id.code
                if code == 'incoming' and is_sfg:
                    movement_type = 'incoming'
                elif code == 'outgoing' and is_fg:
                    if src_is_reject:
                        movement_type = 'rejected_delivered'
                    else:
                        movement_type = 'ok_delivered'
                elif code == 'internal' and is_fg and dest_is_reject and not src_is_reject:
                    # FG moved to a shop-floor reject location (e.g. UV1/Reject)
                    movement_type = 'rejected_produced'

            # 5. Original no-picking logic (manufacturing / scrap / inventory)
            else:
                if is_sfg and dest.usage == 'production':
                    movement_type = 'sfg_consumed'
                elif is_fg and dest_is_reject and not src_is_reject:
                    # FG moved from stock to a shop-floor reject location
                    movement_type = 'rejected_produced'
                elif is_fg and src.usage == 'production':
                    if dest.scrap_location or dest_is_reject:
                        movement_type = 'rejected_produced'
                    else:
                        movement_type = 'ok_produced'

            if not movement_type:
                continue

            is_before = before_period(ml_dt)
            is_period = in_period(ml_dt)

            if movement_type == 'incoming':
                if is_period:
                    b['incoming_qty'] += qty
                elif is_before:
                    b['sfg_initial_balance'] += qty
            elif movement_type == 'sfg_consumed':
                if is_period:
                    b['sfg_consumed_qty'] += qty
                elif is_before:
                    b['sfg_initial_balance'] -= qty
            elif movement_type == 'ok_produced':
                if is_period:
                    b['ok_produced_qty'] += qty
                elif is_before:
                    b['fg_initial_balance'] += qty
            elif movement_type == 'rejected_produced':
                if is_period:
                    b['rejected_produced_qty'] += qty
                elif is_before:
                    b['rejected_initial_balance'] += qty
            elif movement_type == 'ok_delivered':
                if is_period:
                    b['ok_qty'] += qty
                elif is_before:
                    b['fg_initial_balance'] -= qty
            elif movement_type == 'rejected_delivered':
                if is_period:
                    b['rejected_qty'] += qty
                elif is_before:
                    b['rejected_initial_balance'] -= qty
            elif movement_type in ('inventory_in', 'inventory_out'):
                if is_period:
                    b['untraced_qty'] += signed_qty
                elif is_before:
                    b['untraced_initial_balance'] += signed_qty

        # Build lines
        line_vals = []
        sequence = 1
        for product_id, vals in buckets.items():
            product = vals['product']
            actual = self._actual_stock_balances(product)
            sfg_balance = actual['sfg_balance']
            fg_balance = actual['fg_balance']
            rejected_balance = actual['rejected_balance']
            actual_balance = sfg_balance + fg_balance + rejected_balance

            expected_balance = (
                vals['sfg_initial_balance'] + vals['fg_initial_balance'] +
                vals['rejected_initial_balance'] + vals['untraced_initial_balance'] +
                vals['incoming_qty'] + vals['ok_produced_qty'] + vals['rejected_produced_qty'] +
                vals['untraced_qty'] -
                vals['sfg_consumed_qty'] - vals['ok_qty'] - vals['rejected_qty']
            )
            variance_balance = expected_balance - actual_balance
            untraced_balance = max(variance_balance, 0.0)

            total_produced = vals['ok_produced_qty'] + vals['rejected_produced_qty'] + vals['untraced_qty']
            total_balance = actual_balance + untraced_balance
            rejection_pct = (vals['rejected_produced_qty'] / total_produced) if total_produced else 0.0
            line_vals.append((0, 0, {
                'sequence': sequence,
                'product_id': product.id,
                'initial_qty': vals['sfg_initial_balance'] + vals['fg_initial_balance'] + vals['rejected_initial_balance'] + vals['untraced_initial_balance'],
                'incoming_qty': vals['incoming_qty'],
                'ok_qty': vals['ok_qty'],
                'rejected_qty': vals['rejected_qty'],
                'outgoing_qty': vals['ok_qty'] + vals['rejected_qty'],
                'sfg_consumed_qty': vals['sfg_consumed_qty'],
                'ok_produced_qty': vals['ok_produced_qty'],
                'rejected_produced_qty': vals['rejected_produced_qty'],
                'untraced_qty': vals['untraced_qty'],
                'sfg_balance': sfg_balance,
                'fg_balance': fg_balance,
                'rejected_balance': rejected_balance,
                'actual_balance': actual_balance,
                'expected_balance': expected_balance,
                'variance_balance': variance_balance,
                'untraced_balance': untraced_balance,
                'total_balance': total_balance,
                'balance_qty': total_balance,
                'rejection_pct': rejection_pct,
                'notes': self._compute_notes(vals['incoming_qty'], vals['ok_qty'] + vals['rejected_qty'], total_balance),
                'so_count': 0,
                'move_line_ids': [(6, 0, vals['move_line_ids'].ids)],
            }))
            sequence += 1

        if line_vals:
            self.write({'line_ids': line_vals})

    def action_generate_report(self):
        self.ensure_one()
        self._compute_report_lines()

        title = 'Job Work Sales Reconciliation'
        if self.date_from and self.date_to:
            title += f' ({self.date_from} to {self.date_to})'
        elif self.date_from:
            title += f' (From {self.date_from} to {date.today()})'
        elif self.date_to:
            title += f' (Till {self.date_to})'

        action = self.env.ref('ks_aupl_custom.action_jobwork_sales_reconciliation_line_tree')._get_action_dict()
        action['name'] = title
        action['domain'] = [('wizard_id', '=', self.id)]
        action['context'] = {
            'default_wizard_id': self.id,
            'filters': {
                'customer_id': self.customer_id.id,
                'date_from': self.date_from,
                'date_to': self.date_to,
                'show_linked_sfg': self.show_linked_sfg,
            },
        }
        return action

    def action_refresh_report(self, filters):
        """Refresh report lines from filters sent by the dashboard JS.

        Expected filter keys: customer_id, date_from, date_to, show_linked_sfg
        """
        self.ensure_one()
        self.customer_id = filters.get('customer_id') or False
        self.date_from = filters.get('date_from') or False
        self.date_to = filters.get('date_to') or False
        self.show_linked_sfg = filters.get('show_linked_sfg', False)
        self._compute_report_lines()
        return True


class JobworkSalesReconciliationLine(models.TransientModel):
    _name = 'jobwork.sales.reconciliation.line'
    _description = 'Job Work Sales Reconciliation Line'
    _order = 'sequence, id'

    wizard_id = fields.Many2one('jobwork.sales.reconciliation.wizard', ondelete='cascade')
    sequence = fields.Integer(string="S.No")

    product_id = fields.Many2one('product.product', string="Product", readonly=True)
    product_uom_id = fields.Many2one('uom.uom', "Unit of Measure", related="product_id.uom_id", readonly=True)

    initial_qty = fields.Float(string="Initial Qty", readonly=True,
                               help="Net material with the company before the From Date, calculated from stock movements only (no SO/MO link required).")
    incoming_qty = fields.Float(string="Incoming Qty", readonly=True,
                                help="SFG quantity received through incoming pickings during the period.")
    ok_qty = fields.Float(string="OK Qty", readonly=True,
                          help="OK FG quantity dispatched to customer through outgoing pickings during the period (not from Return-to-Customer location).")
    rejected_qty = fields.Float(string="Rejected Qty", readonly=True,
                                help="Rejected quantity dispatched to customer from 'Return to Customer' location during the period.")
    outgoing_qty = fields.Float(string="Total Outgoing", readonly=True,
                                help="Formula: OK Qty + Rejected Qty.")
    sfg_consumed_qty = fields.Float(string="SFG Consumed", readonly=True,
                                    help="SFG quantity moved to Production location during the period (raw material consumption).")
    ok_produced_qty = fields.Float(string="OK Produced", readonly=True,
                                   help="OK FG quantity moved out of Production location to internal stock during the period.")
    rejected_produced_qty = fields.Float(string="Rejected Produced", readonly=True,
                                         help="Rejected/scrap FG quantity moved to reject locations (e.g. UV1/Reject), scrap locations, or Return-to-Customer locations during the period.")
    untraced_qty = fields.Float(string="Untraced Qty", readonly=True,
                                help="Signed total of inventory adjustments and unclassified movements that change stock but are not receipts, production or deliveries.")
    sfg_balance = fields.Float(string="SFG Balance", readonly=True,
                               help="Actual SFG quantity currently in internal stock (read from stock quants).")
    fg_balance = fields.Float(string="FG Balance", readonly=True,
                              help="Actual OK FG quantity currently in internal stock (read from stock quants of linked FG products).")
    rejected_balance = fields.Float(string="Rejected Balance", readonly=True,
                                    help="Actual rejected quantity currently in reject / shop-floor reject / 'Return to Customer' locations (read from stock quants).")
    actual_balance = fields.Float(string="Actual Balance", readonly=True,
                                  help="Formula: SFG Balance + FG Balance + Rejected Balance. This is the physical stock you actually have right now.")
    expected_balance = fields.Float(string="Expected Balance", readonly=True,
                                    help="Formula: Initial Qty + Incoming + OK Produced + Rejected Produced + Untraced Qty - SFG Consumed - OK Delivered - Rejected Delivered. Locations are classified by jobwork_role.")
    variance_balance = fields.Float(string="Variance", readonly=True,
                                    help="Formula: Expected Balance - Actual Balance. Positive means material is missing/untraced.")
    untraced_balance = fields.Float(string="Untraced Balance", readonly=True,
                                    help="Same as Variance — unaccounted/missing quantity.")
    total_balance = fields.Float(string="Total Balance", readonly=True,
                                 help="Formula: SFG Balance + FG Balance + Rejected Balance + Untraced Balance.")
    balance_qty = fields.Float(string="Balance Qty", readonly=True,
                               help="Same as Total Balance.")
    rejection_pct = fields.Float(string="Rejection %", readonly=True,
                                 help="Formula: Rejected Produced / (OK Produced + Rejected Produced + Untraced Qty).")
    notes = fields.Char(string="Notes", readonly=True,
                        help="Auto-generated status based on movement quantities: Fully Delivered, Partially Delivered, Open / No Delivery, or No Receipt.")
    so_count = fields.Integer(string="SO Count", readonly=True,
                              help="Number of Sale Orders containing this product (currently 0 while report is movement-based).")
    move_line_ids = fields.Many2many('stock.move.line', string="Related Move Lines")

    def action_open_product(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Product',
            'res_model': 'product.product',
            'res_id': self.product_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_show_move_lines(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Stock Move Lines',
            'res_model': 'stock.move.line',
            'view_id': self.env.ref('stock.view_move_line_tree').id,
            'domain': [('id', 'in', self.move_line_ids.ids)],
            'view_mode': 'tree',
            'target': 'new',
        }

    def action_view_details(self):
        self.ensure_one()
        details = self._prepare_detail_lines()
        if not details:
            return {'type': 'ir.actions.act_window_close'}
        detail_lines = self.env['jobwork.sales.reconciliation.detail'].create(details)
        title = 'SO Details: %s' % self.product_id.display_name
        if self.wizard_id.show_linked_sfg:
            title += ' (FG + SFG reconciled)'
        return {
            'type': 'ir.actions.act_window',
            'name': title,
            'res_model': 'jobwork.sales.reconciliation.detail',
            'view_mode': 'tree',
            'view_id': self.env.ref('ks_aupl_custom.view_jobwork_sales_reconciliation_detail_tree').id,
            'domain': [('id', 'in', detail_lines.ids)],
            'target': 'new',
            'context': {'create': False, 'edit': False, 'delete': False},
        }

    def _prepare_detail_lines(self):
        self.ensure_one()
        wizard = self.wizard_id
        sale_orders = wizard._sale_orders_for_filter()
        product = self.product_id
        date_from = wizard.date_from
        date_to = wizard.date_to

        def in_period(dt):
            if not dt:
                return True
            d = fields.Date.to_date(dt) if isinstance(dt, str) else dt.date() if hasattr(dt, 'date') else dt
            if date_from and d < date_from:
                return False
            if date_to and d > date_to:
                return False
            return True

        def move_date(dt):
            return fields.Date.to_date(dt) if isinstance(dt, str) else dt.date() if hasattr(dt, 'date') else dt

        # Map SO info
        so_by_id = {so.id: so for so in sale_orders}
        so_order_qty = {}
        for so in sale_orders:
            so_lines = so.order_line.filtered(lambda l: wizard._product_key(l.product_id).id == product.id)
            so_order_qty[so.id] = sum(so_lines.mapped('product_uom_qty'))

        # Linked FG variants: when the report line is the SFG key, the FG products
        # are the ones whose template points to this SFG via linked_sfg_id.
        if product.product_tmpl_id.is_fg:
            fg_variants = product.product_tmpl_id.product_variant_ids
        else:
            fg_variants = self.env['product.product'].search([
                ('product_tmpl_id.is_fg', '=', True),
                ('product_tmpl_id.linked_sfg_id', '=', product.product_tmpl_id.id),
            ])

        movements = []

        # 1. SFG receipts from customer pickings
        domain = [
            ('state', '=', 'done'),
            ('picking_type_id.code', '=', 'incoming'),
            ('move_line_ids.product_id', 'in', product.ids),
        ]
        if wizard.customer_id:
            domain.append(('partner_id', 'child_of', wizard.customer_id.id))
        for picking in self.env['stock.picking'].search(domain):
            so = picking.sale_id
            so_id = so.id if so and so.id in so_by_id else False
            pdate = move_date(picking.date_done)
            if not in_period(picking.date_done):
                continue
            qty = sum(
                (ml.quantity or 0.0)
                for ml in picking.move_line_ids.filtered(
                    lambda l: l.state == 'done' and l.product_id.id == product.id
                )
            )
            if qty <= 0.001:
                continue
            movements.append({
                'so_id': so_id,
                'order_date': so.date_order.date() if so and so.date_order else False,
                'order_qty': so_order_qty.get(so_id, 0.0) if so_id else 0.0,
                'movement_date': pdate,
                'movement_type': 'SFG Received',
                'document_ref': picking.name,
                'in_qty': qty,
                'out_qty': 0.0,
                'lot_info': '',
            })

        # 2. SFG consumed in MOs
        mo_domain = [('state', '!=', 'cancel')]
        if sale_orders:
            mo_domain.append(('sale_order_id', 'in', sale_orders.ids))
        for mo in self.env['mrp.production'].search(mo_domain):
            mdate = mo.date_finished or mo.date_start
            mdate_date = move_date(mdate)
            if not in_period(mdate):
                continue
            for raw_move in mo.move_raw_ids.filtered(
                lambda m: m.state == 'done' and m.product_id.id == product.id
            ):
                qty = raw_move.quantity or 0.0
                if qty <= 0.001:
                    continue
                so = mo.sale_order_id
                so_id = so.id if so and so.id in so_by_id else False
                movements.append({
                    'so_id': so_id,
                    'order_date': so.date_order.date() if so and so.date_order else False,
                    'order_qty': so_order_qty.get(so_id, 0.0) if so_id else 0.0,
                    'movement_date': mdate_date,
                    'movement_type': 'SFG Consumed',
                    'document_ref': mo.name,
                    'in_qty': 0.0,
                    'out_qty': qty,
                    'lot_info': '',
                })

        # 3. FG produced / rejected / untraced from MOs
        if fg_variants:
            mo_domain = [('state', '!=', 'cancel'), ('product_id', 'in', fg_variants.ids)]
            if sale_orders:
                mo_domain.append(('sale_order_id', 'in', sale_orders.ids))
            for mo in self.env['mrp.production'].search(mo_domain):
                mdate = mo.date_finished or mo.date_start
                mdate_date = move_date(mdate)
                if not in_period(mdate):
                    continue
                so = mo.sale_order_id
                so_id = so.id if so and so.id in so_by_id else False
                base_vals = {
                    'so_id': so_id,
                    'order_date': so.date_order.date() if so and so.date_order else False,
                    'order_qty': so_order_qty.get(so_id, 0.0) if so_id else 0.0,
                    'movement_date': mdate_date,
                    'document_ref': mo.name,
                    'lot_info': '',
                }
                if mo.ok_produced_fg:
                    mov = dict(base_vals, movement_type='OK Produced', in_qty=mo.ok_produced_fg, out_qty=0.0)
                    movements.append(mov)
                if mo.total_fg_scrap:
                    mov = dict(base_vals, movement_type='Rejected Produced', in_qty=mo.total_fg_scrap, out_qty=0.0)
                    movements.append(mov)
                if mo.untraced_qty_fg:
                    mov = dict(base_vals, movement_type='Untraced', in_qty=mo.untraced_qty_fg, out_qty=0.0)
                    movements.append(mov)

        # 4. FG deliveries to customer
        domain = [
            ('state', '=', 'done'),
            ('picking_type_id.code', '=', 'outgoing'),
            ('move_line_ids.product_id', 'in', fg_variants.ids),
        ]
        if wizard.customer_id:
            domain.append(('partner_id', 'child_of', wizard.customer_id.id))
        for picking in self.env['stock.picking'].search(domain):
            so = picking.sale_id
            so_id = so.id if so and so.id in so_by_id else False
            pdate = move_date(picking.date_done)
            if not in_period(picking.date_done):
                continue
            for ml in picking.move_line_ids.filtered(
                lambda l: l.state == 'done' and l.product_id.id in fg_variants.ids
            ):
                qty = ml.quantity or 0.0
                if qty <= 0.001:
                    continue
                is_return = ml.location_id.is_return_to_customer
                move_type = 'Rejected Delivered' if is_return else 'OK Delivered'
                lots = ', '.join(sorted({ml.lot_id.name})) if ml.lot_id else ''
                movements.append({
                    'so_id': so_id,
                    'order_date': so.date_order.date() if so and so.date_order else False,
                    'order_qty': so_order_qty.get(so_id, 0.0) if so_id else 0.0,
                    'movement_date': pdate,
                    'movement_type': move_type,
                    'document_ref': picking.name,
                    'in_qty': 0.0,
                    'out_qty': qty,
                    'lot_info': lots,
                })

        # Add an opening-balance row so the user can see how the running balance starts
        if abs(self.initial_qty) > 0.001:
            movements.append({
                'so_id': False,
                'order_date': False,
                'order_qty': 0.0,
                'movement_date': False,
                'movement_type': 'Opening Balance',
                'document_ref': 'Opening Balance',
                'in_qty': self.initial_qty if self.initial_qty > 0 else 0.0,
                'out_qty': abs(self.initial_qty) if self.initial_qty < 0 else 0.0,
                'lot_info': '',
            })

        # Sort by date then doc and compute running balance
        movements.sort(key=lambda m: (m['movement_date'] or date.min, m['document_ref'] or ''))

        running_balance = 0.0
        vals = []
        for mov in movements:
            running_balance += mov['in_qty'] - mov['out_qty']
            vals.append({
                'so_id': mov['so_id'],
                'order_date': mov['order_date'],
                'order_qty': mov['order_qty'],
                'movement_date': mov['movement_date'],
                'movement_type': mov['movement_type'],
                'document_ref': mov['document_ref'],
                'in_qty': mov['in_qty'],
                'out_qty': mov['out_qty'],
                'lot_info': mov['lot_info'],
                'running_balance': running_balance,
            })
        return vals


class JobworkSalesReconciliationDetail(models.TransientModel):
    _name = 'jobwork.sales.reconciliation.detail'
    _description = 'Job Work Sales Reconciliation Detail'
    _order = 'movement_date, id'

    so_id = fields.Many2one('sale.order', string="Sale Order", readonly=True)
    so_name = fields.Char(related='so_id.name', string="SO Number", readonly=True)
    customer_id = fields.Many2one('res.partner', related='so_id.partner_id', string="Customer", readonly=True)
    order_date = fields.Date(string="Order Date", readonly=True)
    order_qty = fields.Float(string="Order Qty", readonly=True)
    movement_date = fields.Date(string="Movement Date", readonly=True)
    movement_type = fields.Char(string="Movement Type", readonly=True)
    document_ref = fields.Char(string="Document", readonly=True)
    in_qty = fields.Float(string="In Qty", readonly=True)
    out_qty = fields.Float(string="Out Qty", readonly=True)
    lot_info = fields.Char(string="Lots", readonly=True)
    running_balance = fields.Float(string="Running Balance", readonly=True)

    def action_open_so(self):
        self.ensure_one()
        if not self.so_id:
            return {'type': 'ir.actions.act_window_close'}
        return {
            'type': 'ir.actions.act_window',
            'name': 'Sale Order',
            'res_model': 'sale.order',
            'res_id': self.so_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

# -*- coding: utf-8 -*-
import json
import urllib.parse

from odoo import models, fields, api
from datetime import date


class JobWorkReconciliationWizard(models.TransientModel):
    _name = 'jobwork.reconciliation.wizard'
    _description = 'Job Work Reconciliation Wizard'

    customer_id = fields.Many2one('res.partner', string="Customer", required=True, domain="[('customer_rank', '>', 0)]")
    date_from = fields.Date(string="From Date",
                            help="Start of the reconciliation period. Defaults to the current financial year start.")
    date_to = fields.Date(string="To Date",
                          help="End of the reconciliation period. Defaults to the current financial year end.")
    show_linked_sfg = fields.Boolean(string="Reconcile FG + SFG",
                                     help="Combine FG and its linked SFG quantities into one report line.")
    line_ids = fields.One2many('jobwork.reconciliation.line', 'wizard_id', string="Lines")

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

    def _uv_warehouse_ids(self):
        """Return all warehouses that are part of the UV process (UV1, UV2, etc.)."""
        return self.env['stock.warehouse'].search([
            '|', '|',
            ('name', 'ilike', 'UV'),
            ('code', 'ilike', 'UV'),
            ('company_id.name', 'ilike', 'UV'),
        ])

    def _uv_location_ids(self):
        """Return internal locations under UV warehouses."""
        warehouses = self._uv_warehouse_ids()
        if not warehouses:
            return self.env['stock.location']
        return self.env['stock.location'].search([
            ('warehouse_id', 'in', warehouses.ids),
            ('usage', '=', 'internal'),
        ])

    def _store_stock_location(self):
        """Return the main store stock location (STR/Stock)."""
        return self.env.ref('stock.stock_location_stock', raise_if_not_found=False)

    def _product_key(self, product):
        """Return the product to bucket quantities under."""
        if self.show_linked_sfg and product.product_tmpl_id.linked_sfg_id:
            return product.product_tmpl_id.linked_sfg_id.product_variant_id
        return product

    def _is_fg_or_sfg(self, product):
        """Only FG and SFG products belong on the jobwork reconciliation report."""
        if not product:
            return False
        tmpl = product.product_tmpl_id
        return bool(tmpl.is_fg or tmpl.is_sfg)

    def _sale_orders_for_filter(self):
        """Return SOs matching the selected customer and optional date range."""
        domain = [('state', 'not in', ['draft', 'cancel'])]
        if self.customer_id:
            domain.append(('partner_id', 'child_of', self.customer_id.id))
        return self.env['sale.order'].search(domain)

    def _get_so_products(self, sale_orders):
        """Build a set of (so, product) pairs from SO lines, receipts, MOs and deliveries.

        Only FG/SFG products are included on the report.
        """
        pairs = set()
        for so in sale_orders:
            for line in so.order_line:
                if line.product_id and self._is_fg_or_sfg(line.product_id):
                    pairs.add((so, self._product_key(line.product_id)))
            # Receipts / deliveries linked to the SO
            for picking in so.picking_ids.filtered(lambda p: p.state == 'done'):
                for move_line in picking.move_line_ids:
                    product = move_line.product_id
                    if product and self._is_fg_or_sfg(product):
                        pairs.add((so, self._product_key(product)))
        # MOs linked to the SO
        mos = self.env['mrp.production'].search([
            ('sale_order_id', 'in', sale_orders.ids),
            ('state', '!=', 'cancel'),
        ])
        for mo in mos:
            so = mo.sale_order_id
            if so and mo.product_id and self._is_fg_or_sfg(mo.product_id):
                pairs.add((so, self._product_key(mo.product_id)))
            for raw_move in mo.move_raw_ids.filtered(lambda m: m.state == 'done'):
                if raw_move.product_id and self._is_fg_or_sfg(raw_move.product_id):
                    pairs.add((so, self._product_key(raw_move.product_id)))
        return pairs

    def _compute_report_lines(self):
        """Populate line_ids grouped by Customer -> SO -> Product."""
        self.ensure_one()
        self.line_ids.unlink()

        sale_orders = self._sale_orders_for_filter()
        if not sale_orders:
            return

        so_ids = sale_orders.ids
        uv_locations = self._uv_location_ids()
        store_location = self._store_stock_location()
        date_from = self.date_from
        date_to = self.date_to

        pairs = self._get_so_products(sale_orders)
        if not pairs:
            return

        # Group by SO
        so_by_id = {so.id: so for so in sale_orders}

        # Pre-fetch done pickings for these SOs
        pickings = self.env['stock.picking'].search([
            ('sale_id', 'in', so_ids),
            ('state', '=', 'done'),
        ])

        # Pre-fetch MOs
        mos = self.env['mrp.production'].search([
            ('sale_order_id', 'in', so_ids),
            ('state', '!=', 'cancel'),
        ])

        def in_period(dt):
            if not dt:
                return True
            d = fields.Date.to_date(dt) if isinstance(dt, str) else dt.date() if hasattr(dt, 'date') else dt
            if date_from and d < date_from:
                return False
            if date_to and d > date_to:
                return False
            return True

        def before_period(dt):
            if not dt:
                return False
            d = fields.Date.to_date(dt) if isinstance(dt, str) else dt.date() if hasattr(dt, 'date') else dt
            if date_from:
                return d < date_from
            return False

        # Initialize buckets per (so_id, product_id)
        buckets = {}
        for so, product in pairs:
            buckets[(so.id, product.id)] = {
                'so': so,
                'product': product,
                'opening_balance': 0.0,
                'total_incoming': 0.0,
                'uv_issued': 0.0,
                'uv_produced_ok': 0.0,
                'uv_oil_mark': 0.0,
                'uv_moulding_mark': 0.0,
                'uv_process_rejection': 0.0,
                'uv_minus_one': 0.0,
                'uv_untraced': 0.0,
                'dispatch_ok_qty': 0.0,
                'dispatch_rejection': 0.0,
                'dispatch_oil_mark': 0.0,
                'dispatch_moulding_mark': 0.0,
                'dispatch_minus_one': 0.0,
                'move_line_ids': self.env['stock.move.line'],
            }

        # 1. Receipts & deliveries from SO pickings
        for picking in pickings:
            so = picking.sale_id
            if not so or so.id not in so_by_id:
                continue
            pdate = picking.date_done
            code = picking.picking_type_id.code
            for move_line in picking.move_line_ids.filtered(lambda l: l.state == 'done'):
                product = self._product_key(move_line.product_id)
                key = (so.id, product.id)
                if key not in buckets:
                    continue
                qty = move_line.quantity or 0.0
                buckets[key]['move_line_ids'] |= move_line
                if code == 'incoming':
                    if in_period(pdate):
                        buckets[key]['total_incoming'] += qty
                    elif before_period(pdate):
                        buckets[key]['opening_balance'] += qty
                elif code == 'outgoing':
                    if move_line.location_id.is_return_to_customer:
                        if in_period(pdate):
                            buckets[key]['dispatch_rejection'] += qty
                        elif before_period(pdate):
                            buckets[key]['opening_balance'] -= qty
                    else:
                        grade = move_line.lot_id.grade or 'fully_ok'
                        if in_period(pdate):
                            if grade == 'oil_mark':
                                buckets[key]['dispatch_oil_mark'] += qty
                            elif grade == 'moulding_mark':
                                buckets[key]['dispatch_moulding_mark'] += qty
                            elif grade == 'minus_one':
                                buckets[key]['dispatch_minus_one'] += qty
                            else:
                                buckets[key]['dispatch_ok_qty'] += qty
                        elif before_period(pdate):
                            buckets[key]['opening_balance'] -= qty

        # 2. Internal transfers to UV = UV Issued
        if uv_locations:
            # Pickings whose destination is a UV internal location and origin is one of our SOs
            uv_pickings = self.env['stock.picking'].search([
                ('state', '=', 'done'),
                ('location_dest_id', 'in', uv_locations.ids),
                '|',
                ('origin', 'in', sale_orders.mapped('name')),
                ('group_id.sale_id', 'in', so_ids),
            ])
            for picking in uv_pickings:
                # Only count internal transfers (store -> UV), not receipts directly into UV.
                if picking.picking_type_id.code != 'internal':
                    continue
                so = sale_orders.filtered(lambda s: s.name == (picking.origin or ''))[:1] or picking.group_id.sale_id
                if not so:
                    continue
                pdate = picking.date_done
                if not in_period(pdate):
                    continue
                for move_line in picking.move_line_ids.filtered(lambda l: l.state == 'done'):
                    product = self._product_key(move_line.product_id)
                    key = (so.id, product.id)
                    if key not in buckets:
                        continue
                    buckets[key]['uv_issued'] += move_line.quantity or 0.0
                    buckets[key]['move_line_ids'] |= move_line

        # 3. Manufacturing Orders: produced FG and scrap/untraced
        for mo in mos:
            so = mo.sale_order_id
            if not so or so.id not in so_by_id:
                continue
            mo_date = mo.date_start or mo.date_finished
            if not in_period(mo_date):
                continue
            product = self._product_key(mo.product_id)
            key = (so.id, product.id)
            if key not in buckets:
                continue

            # Scrap / rejection / untraced from MO
            buckets[key]['uv_process_rejection'] += mo.total_fg_scrap or 0.0
            buckets[key]['uv_untraced'] += mo.untraced_qty_fg or 0.0

            # Produced FG by grade: child lots created by splitting the MO producing lot
            producing_lot = mo.lot_producing_id
            oil_mark = moulding_mark = minus_one = 0.0
            if producing_lot and producing_lot.child_lot_ids:
                for child_lot in producing_lot.child_lot_ids:
                    qty = child_lot.split_qty or 0.0
                    grade = child_lot.grade or 'fully_ok'
                    if grade == 'oil_mark':
                        oil_mark += qty
                    elif grade == 'moulding_mark':
                        moulding_mark += qty
                    elif grade == 'minus_one':
                        minus_one += qty
            buckets[key]['uv_oil_mark'] += oil_mark
            buckets[key]['uv_moulding_mark'] += moulding_mark
            buckets[key]['uv_minus_one'] += minus_one
            # Whatever remains of the OK FG after graded splits is Fully OK
            buckets[key]['uv_produced_ok'] += max((mo.ok_produced_fg or 0.0) - oil_mark - moulding_mark - minus_one, 0.0)

            for fline in mo.finished_move_line_ids.filtered(lambda l: l.state == 'done'):
                buckets[key]['move_line_ids'] |= fline

        # Build lines
        line_vals = []
        sequence = 1
        for key, vals in buckets.items():
            so = vals['so']
            product = vals['product']

            total_available = vals['opening_balance'] + vals['total_incoming']
            uv_oil_moulding = vals['uv_oil_mark'] + vals['uv_moulding_mark']
            dispatch_oil_moulding = vals['dispatch_oil_mark'] + vals['dispatch_moulding_mark']
            total_dispatched = (
                vals['dispatch_ok_qty'] + vals['dispatch_rejection'] +
                dispatch_oil_moulding + vals['dispatch_minus_one']
            )
            bal_raw_material = total_available - vals['uv_issued']
            bal_ok = vals['uv_produced_ok'] - vals['dispatch_ok_qty']
            bal_rejection = vals['uv_process_rejection'] - vals['dispatch_rejection']
            bal_oil_moulding = uv_oil_moulding - dispatch_oil_moulding
            bal_minus_one = vals['uv_minus_one'] - vals['dispatch_minus_one']
            total_produced = (
                vals['uv_produced_ok'] + vals['uv_oil_mark'] + vals['uv_moulding_mark'] +
                vals['uv_process_rejection'] + vals['uv_minus_one'] + vals['uv_untraced']
            )
            wip_qty = max(vals['uv_issued'] - total_produced, 0.0)

            # Ordered qty: from SO line, or fall back to received qty for job-work SOs without lines
            so_lines = so.order_line.filtered(lambda l: l.product_id == product)
            if not so_lines:
                so_lines = so.order_line.filtered(lambda l: l.product_id == self._product_key(product))
            ordered_qty = sum(so_lines.mapped('product_uom_qty'))
            if not ordered_qty:
                ordered_qty = vals['total_incoming']

            total_balance = bal_raw_material + bal_ok + bal_rejection + bal_oil_moulding + bal_minus_one
            difference = total_available - total_dispatched - total_balance - vals['uv_untraced']

            if abs(difference) < 0.001:
                status = 'Reconciled'
            elif difference > 0:
                status = 'Surplus: %.2f' % difference
            else:
                status = 'Variance: %.2f' % abs(difference)

            line_vals.append((0, 0, {
                'sequence': sequence,
                'so_id': so.id,
                'customer_id': so.partner_id.id,
                'product_id': product.id,
                'ordered_qty': ordered_qty,
                'opening_balance': vals['opening_balance'],
                'total_incoming': vals['total_incoming'],
                'total_available': total_available,
                'wip_qty': wip_qty,
                'uv_issued': vals['uv_issued'],
                'uv_produced_ok': vals['uv_produced_ok'],
                'uv_oil_mark': vals['uv_oil_mark'],
                'uv_moulding_mark': vals['uv_moulding_mark'],
                'uv_process_rejection': vals['uv_process_rejection'],
                'uv_minus_one': vals['uv_minus_one'],
                'uv_untraced': vals['uv_untraced'],
                'dispatch_ok_qty': vals['dispatch_ok_qty'],
                'dispatch_rejection': vals['dispatch_rejection'],
                'dispatch_oil_mark': vals['dispatch_oil_mark'],
                'dispatch_moulding_mark': vals['dispatch_moulding_mark'],
                'dispatch_minus_one': vals['dispatch_minus_one'],
                'total_dispatched': total_dispatched,
                'bal_raw_material': bal_raw_material,
                'bal_ok': bal_ok,
                'bal_rejection': bal_rejection,
                'bal_oil_moulding': bal_oil_moulding,
                'bal_minus_one': bal_minus_one,
                'total_balance': total_balance,
                'difference': difference,
                'status': status,
                'move_line_ids': [(6, 0, vals['move_line_ids'].ids)],
            }))
            sequence += 1

        if line_vals:
            self.write({'line_ids': line_vals})

    def action_generate_report(self):
        self.ensure_one()
        self._compute_report_lines()

        title = 'Job Work Reconciliation'
        if self.date_from and self.date_to:
            title += f' ({self.date_from} to {self.date_to})'
        elif self.date_from:
            title += f' (From {self.date_from} to {date.today()})'
        elif self.date_to:
            title += f' (Till {self.date_to})'

        action = self.env.ref('ks_aupl_custom.action_jobwork_reconciliation_line_tree')._get_action_dict()
        action['name'] = title
        action['domain'] = [('wizard_id', '=', self.id)]
        action['context'] = {
            'default_wizard_id': self.id,
            'search_default_group_by_product': 1,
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


class JobWorkReconciliationLine(models.TransientModel):
    _name = 'jobwork.reconciliation.line'
    _description = 'Job Work Reconciliation Line'
    _order = 'sequence, id'

    wizard_id = fields.Many2one('jobwork.reconciliation.wizard', ondelete='cascade')
    sequence = fields.Integer(string="S.No")

    customer_id = fields.Many2one('res.partner', string="Customer", readonly=True,
                                  help="Customer linked to the Sale Order (sale.order.partner_id).")
    so_id = fields.Many2one('sale.order', string="Sale Order", readonly=True,
                            help="Sale Order against which material is received and dispatched.")
    so_name = fields.Char(related='so_id.name', string="SO Number", readonly=True)
    so_delivery_status = fields.Selection([
        ('open', 'Open'),
        ('partially_delivered', 'Partially Delivered'),
        ('fully_delivered', 'Fully Delivered'),
    ], string="SO Delivery Status", compute='_compute_so_delivery_status', store=True, readonly=True,
        help="Fully Delivered = Total Dispatched >= Total Available; Open = no available quantity; Partially = some dispatch.")

    product_id = fields.Many2one('product.product', string="Product", readonly=True)
    product_uom_id = fields.Many2one('uom.uom', "Unit of Measure", related="product_id.uom_id", readonly=True)

    opening_balance = fields.Float(string="Opening Balance", readonly=True,
                                   help="Customer material with the company at period start = SO receipts before From Date minus SO deliveries before From Date.")
    total_incoming = fields.Float(string="Total Incoming (GRN Qty)", readonly=True,
                                  help="Total received from customer through GRN during the period.")
    total_available = fields.Float(string="Total Available (Opening + GRN)", readonly=True,
                                   help="Formula: Opening Balance + Total Incoming.")
    ordered_qty = fields.Float(string="Ordered Qty", readonly=True,
                               help="Quantity ordered on the Sale Order line for this product. For job-work SOs without lines, defaults to Total Incoming.")
    wip_qty = fields.Float(string="UV WIP Qty", readonly=True,
                           help="Quantity currently in UV process = UV Issued minus total produced/dispatched.")

    uv_issued = fields.Float(string="UV Issued", readonly=True,
                             help="SFG moved from store to UV warehouse for coating during the period.")
    uv_produced_ok = fields.Float(string="UV Produced OK", readonly=True,
                                  help="OK finished quantity produced by UV MOs (lot grade = Fully OK).")
    uv_oil_mark = fields.Float(string="UV Oil Mark", readonly=True,
                               help="Finished quantity graded as Oil Mark during UV production.")
    uv_moulding_mark = fields.Float(string="UV Moulding Mark", readonly=True,
                                    help="Finished quantity graded as Moulding Mark during UV production.")
    uv_process_rejection = fields.Float(string="UV Process Rejection", readonly=True,
                                        help="Rejected/scrap quantity recorded on the UV MO.")
    uv_minus_one = fields.Float(string="UV (-1)", readonly=True,
                                help="Finished quantity graded as (-1) during UV production.")
    uv_untraced = fields.Float(string="UV Untraced", readonly=True,
                               help="Untraced / missing FG quantity recorded on the UV MO.")

    dispatch_ok_qty = fields.Float(string="Dispatch OK Qty", readonly=True,
                                   help="OK quantity dispatched back to customer (lot grade = Fully OK).")
    dispatch_rejection = fields.Float(string="Dispatch Rejection", readonly=True,
                                      help="Rejected quantity sent back to customer via 'Return to Customer' location.")
    dispatch_oil_mark = fields.Float(string="Dispatch Oil Mark", readonly=True,
                                     help="Oil Mark graded quantity dispatched back to customer.")
    dispatch_moulding_mark = fields.Float(string="Dispatch Moulding Mark", readonly=True,
                                          help="Moulding Mark graded quantity dispatched back to customer.")
    dispatch_minus_one = fields.Float(string="Dispatch (-1)", readonly=True,
                                      help="(-1) graded quantity dispatched back to customer.")
    total_dispatched = fields.Float(string="Total Dispatched", readonly=True,
                                    help="Formula: Dispatch OK + Dispatch Rejection + Dispatch Oil Mark + Dispatch Moulding Mark + Dispatch (-1).")

    bal_raw_material = fields.Float(string="Bal Raw Material", readonly=True,
                                    help="Formula: Total Available - UV Issued.")
    bal_ok = fields.Float(string="Bal OK (Fin. Goods)", readonly=True,
                          help="Formula: UV Produced OK - Dispatch OK Qty.")
    bal_rejection = fields.Float(string="Bal Rejection", readonly=True,
                                 help="Formula: UV Process Rejection - Dispatch Rejection.")
    bal_oil_moulding = fields.Float(string="Bal Oil / Moulding", readonly=True,
                                    help="Formula: (UV Oil Mark + UV Moulding Mark) - (Dispatch Oil Mark + Dispatch Moulding Mark).")
    bal_minus_one = fields.Float(string="Bal (-1)", readonly=True,
                                 help="Formula: UV (-1) - Dispatch (-1).")
    total_balance = fields.Float(string="Total Bal With Co.", readonly=True,
                                 help="Formula: Bal Raw Material + Bal OK + Bal Rejection + Bal Oil/Moulding + Bal (-1).")
    difference = fields.Float(string="Difference (Should = 0)", readonly=True,
                              help="Formula: Total Available - Total Dispatched - Total Balance - UV Untraced.")
    status = fields.Char(string="Status", readonly=True,
                         help="Reconciled when Difference is zero; otherwise Surplus or Variance.")

    move_line_ids = fields.Many2many('stock.move.line', string="Related Move Lines")

    @api.depends('total_available', 'total_dispatched')
    def _compute_so_delivery_status(self):
        for line in self:
            available = line.total_available or 0.0
            dispatched = line.total_dispatched or 0.0
            if available <= 0.001:
                line.so_delivery_status = 'open'
            elif abs(available - dispatched) < 0.001 or dispatched >= available:
                line.so_delivery_status = 'fully_delivered'
            elif dispatched > 0.001:
                line.so_delivery_status = 'partially_delivered'
            else:
                line.so_delivery_status = 'open'

    def show_move_lines(self):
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

    def action_open_so(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Sale Order',
            'res_model': 'sale.order',
            'res_id': self.so_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_export_excel(self):
        """Return a URL action that downloads the selected/current report lines as Excel."""
        active_ids = self.env.context.get('active_ids', [])
        active_domain = self.env.context.get('active_domain', [])

        if active_domain and isinstance(active_domain, list):
            domain = list(active_domain)
        elif self:
            domain = [('wizard_id', '=', self[0].wizard_id.id)]
        else:
            domain = []

        params = {'active_domain': json.dumps(domain)}
        if active_ids:
            params['active_ids'] = ','.join(str(x) for x in active_ids)

        query = urllib.parse.urlencode(params)
        return {
            'type': 'ir.actions.act_url',
            'url': '/jobwork_reconciliation_report/download?%s' % query,
            'target': 'download',
        }

import base64
import io
import re
from collections import defaultdict
from datetime import datetime, time

import pytz
import xlsxwriter

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_is_zero, format_date

EXTERNAL_USAGES = ('supplier', 'customer')
MERGED_ORIGIN = 'Merged ('


class JobWorkReconciliationReport(models.TransientModel):
    """ Follow the customer material (SFG) of the job work sales orders by lot: from its receipt,
    through the manufacturing orders that used it, to the deliveries of the finished goods.
    """
    _name = 'job.work.reconciliation.report'
    _description = 'Job Work Material Reconciliation Report'

    print_pdf = fields.Boolean(string='PDF', default=True)
    print_excel = fields.Boolean(string='Excel')
    date_from = fields.Date(string='From Date', required=True,
                            default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(string='To Date', required=True, default=fields.Date.context_today)
    mo_status = fields.Selection([
        ('done', 'Completed Only'),
        ('done_progress', 'Completed and In Progress'),
    ], string='MO Status', required=True, default='done',
        help='Completed Only: the output of open manufacturing orders is not counted, '
             'the material issued to them is shown as In Process.')
    partner_ids = fields.Many2many('res.partner', string='Customers', help='Leave blank for all.')
    product_ids = fields.Many2many('product.product', string='FG Products', help='Leave blank for all.')
    partner_domain = fields.Binary(compute='_compute_domains')
    product_domain = fields.Binary(compute='_compute_domains')
    excel_file = fields.Binary(string='Excel File', readonly=True)

    @api.constrains('date_from', 'date_to')
    def _check_date_range(self):
        for wizard in self:
            if wizard.date_from > wizard.date_to:
                raise ValidationError(_('From Date must be before To Date.'))

    @api.depends('date_from', 'date_to', 'partner_ids')
    @api.depends_context('allowed_company_ids', 'tz')
    def _compute_domains(self):
        for wizard in self:
            # Manufacturing users may have no access to sales orders and only need these names.
            lines = self.env['sale.order.line'].sudo().search(wizard._get_order_domain())
            wizard.partner_domain = [('id', 'in', lines.order_id.partner_id.ids)]
            wizard.product_domain = [('id', 'in', lines.filtered_domain(
                wizard._get_partner_domain()).product_id.ids)]

    @api.onchange('print_pdf')
    def _onchange_print_pdf(self):
        self.print_excel = not self.print_pdf

    @api.onchange('print_excel')
    def _onchange_print_excel(self):
        self.print_pdf = not self.print_excel

    @api.onchange('date_from', 'date_to', 'partner_ids')
    def _onchange_filters(self):
        """ Drop the selected customers and products that the other filters now exclude. """
        self.partner_ids = self.partner_ids.filtered_domain(self.partner_domain)
        self.product_ids = self.product_ids.filtered_domain(self.product_domain)

    # -------------------------------------------------------------------------
    # Filters
    # -------------------------------------------------------------------------

    def _to_utc(self, day, day_time):
        timezone = pytz.timezone(self.env.user.tz or 'UTC')
        local = timezone.localize(datetime.combine(day, day_time))
        return fields.Datetime.to_string(local.astimezone(pytz.utc))

    def _to_local_date(self, moment):
        return fields.Datetime.context_timestamp(self, moment).date() if moment else ''

    def _get_order_domain(self):
        """ Lines of the confirmed job work orders of the date range, taken in the user's timezone. """
        self.ensure_one()
        domain = [
            ('order_id.job_type', '=', 'job_work'),
            ('order_id.state', '=', 'sale'),
            ('company_id', 'in', self.env.companies.ids),
            ('product_id.detailed_type', '=', 'product'),
        ]
        if self.date_from:
            domain.append(('order_id.date_order', '>=', self._to_utc(self.date_from, time.min)))
        if self.date_to:
            domain.append(('order_id.date_order', '<=', self._to_utc(self.date_to, time.max)))
        return domain

    def _get_partner_domain(self):
        return [('order_id.partner_id', 'child_of', self.partner_ids.ids)] if self.partner_ids else []

    def _get_sale_lines(self):
        self.ensure_one()
        domain = self._get_order_domain() + self._get_partner_domain()
        if self.product_ids:
            domain.append(('product_id', 'in', self.product_ids.ids))
        return self.env['sale.order.line'].sudo().search(domain)

    # -------------------------------------------------------------------------
    # Transfers of the sales orders
    # -------------------------------------------------------------------------

    @api.model
    def _is_reject_location(self, location, cache):
        """ The job work role alone is not enough: "Return to Customer" is detected as a customer. """
        if 'reject_locations' not in cache:
            # The store sends the rejected job work pieces to this location.
            cache['reject_locations'] = self.env['stock.picking.type'].sudo().search([
                ('name', '=', 'Production Material Transfer'),
                ('company_id', 'in', self.env.companies.ids),
            ]).default_location_dest_id
        return (location in cache['reject_locations']
                or location.is_rejection_location
                or location.is_return_to_customer
                or location.scrap_location
                or location.jobwork_role == 'reject'
                or 'reject' in (location.name or '').lower())

    @api.model
    def _is_merged(self, picking):
        return (picking.origin or '').startswith(MERGED_ORIGIN)

    @api.model
    def _get_merge_sources(self, picking):
        """ Transfers that were merged into this one. The merge only keeps the sales order of the
        first and the last transfer on the move, while the origin names all the transfers.
        """
        sources, to_read = self.env['stock.picking'].sudo(), picking
        while to_read:
            names = set()
            for origin in to_read.filtered(self._is_merged).mapped('origin'):
                names.update(re.split(r'\s*,\s*', origin[len(MERGED_ORIGIN):].rstrip(')')))
            to_read = sources.search([
                ('name', 'in', list(names)), ('company_id', '=', picking.company_id.id),
            ]) - sources - picking
            sources |= to_read
        return sources

    @api.model
    def _get_material_product(self, sale_line):
        return sale_line.product_id.linked_sfg_id.product_variant_id

    @api.model
    def _split_picking_by_order(self, picking, product, material, cache):
        """ Tell for which sales order lines a product was moved by a transfer.

        :param material: True for the customer material, False for the finished product
        :return: dict {move line: [(sale order line, quantity)]}, quantities in the product's unit.
            The sale order line is empty when the transfer belongs to no sales order.
        """
        key = (picking, product, material)
        if key in cache:
            return cache[key]
        move_lines = picking.move_line_ids.filtered(lambda ml: ml.state == 'done' and ml.product_id == product)
        result = cache[key] = {}
        merged = self._is_merged(picking)
        if merged:
            moves = (self._get_merge_sources(picking) | picking).move_ids.filtered(lambda m: m.product_id == product)
            sale_lines = moves.sale_line_id.sorted(lambda line: (line.order_id.date_order, line.id))
        else:
            order = picking.sale_order_id or picking.sale_id
            sale_lines = order.order_line.filtered(
                lambda line: product == (self._get_material_product(line) if material else line.product_id))
        needs = cache.setdefault('needs', {})
        for move_line in move_lines.sorted('id'):
            quantity = move_line.quantity_product_uom
            if not merged and move_line.move_id.sale_line_id:
                result[move_line] = [(move_line.move_id.sale_line_id, quantity)]
                continue
            shares = result[move_line] = []
            for sale_line in sale_lines:
                if (sale_line, material) not in needs:
                    needs[sale_line, material] = self._get_open_need(sale_line, product, material)
                taken = min(max(needs[sale_line, material], 0.0), quantity)
                if taken:
                    needs[sale_line, material] -= taken
                    quantity -= taken
                    shares.append((sale_line, taken))
            if not float_is_zero(quantity, precision_rounding=product.uom_id.rounding):
                # More than ordered: the surplus goes to the first order.
                shares.append((sale_lines[:1], quantity))
        return result

    @api.model
    def _get_open_need(self, sale_line, product, material):
        """ Ordered quantity that was not received (material) or delivered by its own transfers. """
        ordered = sale_line.product_uom._compute_quantity(
            sale_line.product_uom_qty, sale_line.product_id.uom_id, round=False)
        moved = 0.0
        for move_line in sale_line.move_ids.move_line_ids:
            if (move_line.state != 'done' or move_line.product_id != product
                    or not move_line.picking_id or self._is_merged(move_line.picking_id)):
                continue
            moved += self._get_external_sign(move_line, incoming=material) * move_line.quantity_product_uom
        return ordered - moved

    @api.model
    def _get_external_sign(self, move_line, incoming):
        """ 1 when the goods come in from (or go out to) the customer, -1 for the way back, else 0. """
        from_outside = move_line.location_id.usage in EXTERNAL_USAGES
        to_outside = move_line.location_dest_id.usage in EXTERNAL_USAGES
        sign = from_outside - to_outside
        return sign if incoming else -sign

    # -------------------------------------------------------------------------
    # Material: receipts and use
    # -------------------------------------------------------------------------

    def _get_receipts(self, sale_lines, productions, cache):
        """ Receipts of the material of these orders, and every other receipt of the same lots or of
        the lots used by their manufacturing orders: they are needed to share the lots.
        """
        MoveLine = self.env['stock.move.line'].sudo()
        orders = sale_lines.order_id
        materials = self.env['product.product'].sudo()
        for sale_line in sale_lines:
            materials |= self._get_material_product(sale_line)
        base_domain = [
            ('state', '=', 'done'),
            ('company_id', 'in', self.env.companies.ids),
            ('location_id.usage', 'in', EXTERNAL_USAGES),
            ('location_dest_id.usage', 'not in', EXTERNAL_USAGES),
            ('product_id', 'in', materials.ids),
        ]
        move_lines = MoveLine.search(base_domain + [
            '|', '|', ('move_id.sale_line_id', 'in', sale_lines.ids),
            ('picking_id.sale_order_id', 'in', orders.ids),
            ('picking_id', 'in', self._get_merged_pickings(orders).ids),
        ])
        used_lots = self._get_used_quantities([('production', 'in', productions)], materials)
        lot_ids = set(move_lines.lot_id.ids) | {lot.id for _mo, _product, lot in used_lots if lot}
        move_lines |= MoveLine.search(base_domain + [('lot_id', 'in', list(lot_ids))])

        receipts = []
        for move_line in move_lines.sorted(lambda ml: (ml.date, ml.id)):
            shares = [(self.env['sale.order.line'], move_line.quantity_product_uom)]
            if move_line.picking_id:
                shares = self._split_picking_by_order(
                    move_line.picking_id, move_line.product_id, True, cache)[move_line]
            for sale_line, quantity in shares:
                if sale_line.order_id.job_type != 'job_work':
                    sale_line = sale_line.browse()
                receipts.append({
                    'move_line': move_line,
                    'order': sale_line.order_id,
                    'fg_product': sale_line.product_id,
                    'product': move_line.product_id,
                    'lot': move_line.lot_id,
                    'quantity': quantity,
                    'remaining': quantity,
                    'used': 0.0,
                    'removed': 0.0,
                })
        return receipts

    @api.model
    def _get_merged_pickings(self, orders):
        """ Done transfers into which a transfer of these orders was merged. """
        Picking = self.env['stock.picking'].sudo()
        cancelled = Picking.search([
            ('state', '=', 'cancel'),
            '|', ('sale_id', 'in', orders.ids), ('sale_order_id', 'in', orders.ids),
        ])
        if not cancelled:
            return Picking
        merged = Picking.search([
            ('state', '=', 'done'),
            ('origin', '=like', MERGED_ORIGIN + '%'),
            ('partner_id', 'in', cancelled.partner_id.ids),
        ])
        return merged.filtered(lambda picking: self._get_merge_sources(picking) & cancelled)

    @api.model
    def _get_used_quantities(self, criteria, materials):
        """ Material used by manufacturing orders, searched by order or by lot.

        Completed orders: quantity consumed. Open orders: quantity issued less returned, because the
        consumption is only posted when the order is closed.
        :param criteria: [('production', 'in', orders)] or [('lot', 'in', lots)]
        :return: dict {(manufacturing order, product, lot): quantity in the product's unit}
        """
        (kind, operator, records), = criteria
        used = defaultdict(float)
        if not records:
            return used

        def search(model, production_field, domain):
            field = production_field if kind == 'production' else 'lot_id'
            return self.env[model].sudo().search(domain + [
                (field, operator, records.ids),
                ('product_id', 'in', materials.ids),
                (production_field + '.company_id', 'in', self.env.companies.ids),
            ])

        for move_line in search('stock.move.line', 'move_id.raw_material_production_id', [
            ('state', '=', 'done'),
            ('move_id.scrapped', '=', False),
            ('move_id.raw_material_production_id.state', '=', 'done'),
        ]):
            production = move_line.move_id.raw_material_production_id
            used[production, move_line.product_id, move_line.lot_id] += move_line.quantity_product_uom

        requisition = 'picking_id.material_requisition_id.manufacturing_order'
        for move_line in search('stock.move.line', requisition, [
            ('state', '=', 'done'),
            (requisition + '.state', 'not in', ('done', 'cancel')),
        ]):
            production = move_line.picking_id.material_requisition_id.manufacturing_order
            used[production, move_line.product_id, move_line.lot_id] += move_line.quantity_product_uom
        for line in search('material.return.lines', 'material_return_id.mo_id', [
            ('material_return_id.state', '=', 'done'),
            ('material_return_id.mo_id.state', 'not in', ('done', 'cancel')),
        ]):
            used[line.material_return_id.mo_id, line.product_id, line.lot_id] -= (
                line.uom_id or line.product_id.uom_id)._compute_quantity(
                    line.total_return_qty, line.product_id.uom_id, round=False)
        return used

    def _get_removed_material(self, receipts):
        """ Material that left without being manufactured: sent back to the customer or scrapped.
        :return: list of {'order', 'product', 'lot', 'quantity'}
        """
        lots = self.env['stock.lot'].sudo().browse({receipt['lot'].id for receipt in receipts if receipt['lot']})
        removed = []
        for move_line in self.env['stock.move.line'].sudo().search([
            ('state', '=', 'done'),
            ('lot_id', 'in', lots.ids),
            ('location_id.usage', 'not in', EXTERNAL_USAGES),
            ('move_id.raw_material_production_id', '=', False),
            '|', ('location_dest_id.usage', 'in', EXTERNAL_USAGES), ('move_id.scrapped', '=', True),
        ], order='date, id'):
            if move_line.location_id.scrap_location:
                # Already counted when it was scrapped.
                continue
            removed.append({
                'order': move_line.move_id.sale_line_id.order_id or move_line.picking_id.sale_order_id,
                'fg_product': move_line.move_id.sale_line_id.product_id,
                'product': move_line.product_id,
                'lot': move_line.lot_id,
                'quantity': move_line.quantity_product_uom,
            })
        return removed

    @api.model
    def _allocate_material(self, receipts, used, removed):
        """ Take the material used from the receipts of its lot.

        A lot may be received for several orders: a manufacturing order first uses the material of
        its own product and sales order, then of its own sales order, then the oldest receipt.
        :return: list of allocations {'receipt', 'production', 'quantity'}. The receipt is None for
            the material that was never received, e.g. an opening stock.
        """
        receipts_by_lot = defaultdict(list)
        for receipt in receipts:
            receipts_by_lot[receipt['product'], receipt['lot']].append(receipt)
        demands = [{**vals, 'orders': vals['order'], 'production': None} for vals in removed]
        for (production, product, lot), quantity in sorted(
                used.items(), key=lambda item: (item[0][0].date_start, item[0][0].id, item[0][2].id)):
            demands.append({
                'production': production,
                'orders': production.sale_order_id | production.sale_order_ids,
                'fg_product': production.product_id,
                'product': product,
                'lot': lot,
                'quantity': quantity,
            })
        allocations = []
        priorities = [
            lambda receipt, demand: (receipt['order'] and receipt['order'] in demand['orders']
                                     and receipt['fg_product'] == demand['fg_product']),
            lambda receipt, demand: receipt['order'] and receipt['order'] in demand['orders'],
            # Without a lot there is no proof that the material comes from another order.
            lambda receipt, demand: bool(demand['lot']),
        ]
        for matches in priorities:
            for demand in demands:
                for receipt in receipts_by_lot[demand['product'], demand['lot']]:
                    quantity = min(demand['quantity'], receipt['remaining'])
                    if quantity <= 0 or not matches(receipt, demand):
                        continue
                    demand['quantity'] -= quantity
                    receipt['remaining'] -= quantity
                    receipt['used' if demand['production'] else 'removed'] += quantity
                    if demand['production']:
                        allocations.append({
                            'receipt': receipt, 'production': demand['production'],
                            'product': demand['product'], 'lot': demand['lot'], 'quantity': quantity})
        for demand in demands:
            if demand['production'] and not float_is_zero(
                    demand['quantity'], precision_rounding=demand['product'].uom_id.rounding):
                allocations.append({
                    'receipt': None, 'production': demand['production'],
                    'product': demand['product'], 'lot': demand['lot'], 'quantity': demand['quantity']})
        return allocations

    # -------------------------------------------------------------------------
    # Finished goods: production and delivery
    # -------------------------------------------------------------------------

    def _get_outputs(self, productions, cache):
        """ Good and rejected quantity of each manufacturing order, in the product's unit. """
        lines_by_production = defaultdict(lambda: self.env['mrp.release.production.line'].sudo())
        for line in self.env['mrp.release.production.line'].sudo().search([
            ('mrp_id', 'in', productions.ids), ('record_id.state', '!=', 'draft'),
        ]):
            lines_by_production[line.mrp_id] |= line
        untraced = self.env.ref('ks_aupl_custom.stock_location_untraced', raise_if_not_found=False)
        outputs = {}
        for production in productions:
            good = rejected = 0.0
            for line in lines_by_production[production]:
                # The store may correct the released quantities when it receives them.
                good += line.rev_fg_qty if line.receive else line.fg_qty
                rejected += (line.rev_scrap_qty + line.rev_not_recoverable_qty if line.receive
                             else line.scrap_qty + line.not_recoverable_qty)
            if not lines_by_production[production] and production.state == 'done':
                good = production.qty_producing
            good, rejected = (production.product_uom_id._compute_quantity(
                quantity, production.product_id.uom_id, round=False) for quantity in (good, rejected))
            for scrap in production.scrap_ids:
                # Scrapping goods that were already released as rejected changes nothing.
                if (scrap.state != 'done' or scrap.product_id != production.product_id
                        or self._is_reject_location(scrap.location_id, cache)):
                    continue
                quantity = scrap.product_uom_id._compute_quantity(
                    scrap.scrap_qty, production.product_id.uom_id, round=False)
                good -= quantity
                if scrap.scrap_location_id != untraced:
                    rejected += quantity
            outputs[production] = {'good': good, 'rejected': rejected}
        return outputs

    def _get_deliveries(self, productions, outputs, cache):
        """ Deliveries of the batches of each manufacturing order.
        :return: dict {manufacturing order: [{'picking', 'order', 'lot', 'rejected', 'quantity'}]}
        """
        Lot = self.env['stock.lot'].sudo()
        productions_by_lot = defaultdict(lambda: self.env['mrp.production'].sudo())
        for production in productions:
            lots = production.lot_producing_id | production.move_finished_ids.filtered(
                lambda move: move.product_id == production.product_id).move_line_ids.lot_id
            while lots:
                for lot in lots:
                    productions_by_lot[lot] |= production
                # Graded lots split from the batch.
                lots = Lot.search([('parent_lot_id', 'in', lots.ids)]).filtered(
                    lambda lot: production not in productions_by_lot[lot])
        deliveries = defaultdict(list)
        for move_line in self._search_deliveries([
            ('lot_id', 'in', [lot.id for lot in productions_by_lot]),
            ('product_id', 'in', productions.product_id.ids),
        ]):
            lot_productions = productions_by_lot[move_line.lot_id]
            total_good = sum(outputs[production]['good'] for production in lot_productions)
            for delivery in self._get_delivery_shares(move_line, cache):
                for production in lot_productions:
                    share = outputs[production]['good'] / total_good if total_good else 1 / len(lot_productions)
                    deliveries[production].append({**delivery, 'quantity': delivery['quantity'] * share})
        return deliveries

    def _search_deliveries(self, domain):
        return self.env['stock.move.line'].sudo().search(domain + [
            ('state', '=', 'done'),
            ('company_id', 'in', self.env.companies.ids),
            '|', ('location_id.usage', '=', 'customer'), ('location_dest_id.usage', '=', 'customer'),
        ], order='date, id')

    def _get_delivery_shares(self, move_line, cache):
        """ Quantity delivered per sales order by a move line, negative for a customer return. """
        sign = self._get_external_sign(move_line, incoming=False)
        shares = [(move_line.move_id.sale_line_id, move_line.quantity_product_uom)]
        if move_line.picking_id:
            shares = self._split_picking_by_order(
                move_line.picking_id, move_line.product_id, False, cache)[move_line]
        return [{
            'picking': move_line.picking_id,
            'date': move_line.date,
            'sale_line': sale_line,
            'lot': move_line.lot_id,
            'rejected': sign > 0 and (self._is_reject_location(move_line.location_id, cache)
                                      or self._is_reject_location(move_line.location_dest_id, cache)),
            'quantity': sign * quantity,
        } for sale_line, quantity in shares if sign]

    def _get_order_deliveries(self, sale_lines, cache):
        """ Good quantity delivered against each sales order line, whatever material it is made of. """
        delivered = defaultdict(float)
        for move_line in self._search_deliveries([
            ('product_id', 'in', sale_lines.product_id.ids),
            '|', '|', ('move_id.sale_line_id', 'in', sale_lines.ids),
            ('picking_id.sale_order_id', 'in', sale_lines.order_id.ids),
            ('picking_id', 'in', self._get_merged_pickings(sale_lines.order_id).ids),
        ]):
            for delivery in self._get_delivery_shares(move_line, cache):
                if not delivery['rejected']:
                    delivered[delivery['sale_line']] += delivery['quantity']
        return delivered

    # -------------------------------------------------------------------------
    # Report data
    # -------------------------------------------------------------------------

    @api.model
    def _get_summary_columns(self):
        """ Figures of the report, as (key, label). """
        return [
            ('ordered', _('Ordered')),
            ('so_delivered', _('SO Delivered')),
            ('so_pending', _('SO Pending')),
            ('received', _('Received')),
            ('removed', _('Returned / Scrapped')),
            ('unused', _('Unused')),
            ('in_process', _('In Process')),
            ('good', _('Finished Good')),
            ('rejected', _('Rejected')),
            ('loss', _('Loss')),
            ('delivered', _('Delivered')),
            ('fg_balance', _('FG Balance')),
        ]

    def _get_report_data(self):
        """ Data shared by the PDF and the Excel report: one entry per sales order and FG product. """
        self.ensure_one()
        sale_lines = self._get_sale_lines()
        orders = sale_lines.order_id
        cache = {}
        own_productions = self.env['mrp.production'].sudo().search([
            ('product_id', 'in', sale_lines.product_id.ids), ('state', '!=', 'cancel'),
            '|', ('sale_order_id', 'in', orders.ids), ('sale_order_ids', 'in', orders.ids),
        ])
        receipts = self._get_receipts(sale_lines, own_productions, cache)
        materials = self.env['product.product'].sudo().browse({receipt['product'].id for receipt in receipts})
        for sale_line in sale_lines:
            materials |= self._get_material_product(sale_line)
        lots = self.env['stock.lot'].sudo().browse({receipt['lot'].id for receipt in receipts if receipt['lot']})
        used = self._get_used_quantities([('lot', 'in', lots)], materials)
        used.update(self._get_used_quantities([('production', 'in', own_productions)], materials))
        allocations = self._allocate_material(receipts, used, self._get_removed_material(receipts))

        # All the material of each manufacturing order, to share its output.
        productions = self.env['mrp.production'].sudo().browse({key[0].id for key in used})
        production_totals = defaultdict(float)
        for (production, product, _lot), quantity in self._get_used_quantities(
                [('production', 'in', productions)], materials).items():
            production_totals[production, product] += quantity
        listed = productions if self.mo_status == 'done_progress' else productions.filtered(
            lambda production: production.state == 'done')
        outputs = self._get_outputs(listed, cache)
        deliveries = self._get_deliveries(listed, outputs, cache)
        order_deliveries = self._get_order_deliveries(sale_lines, cache)

        entries = {}
        for sale_line in sale_lines.sorted(lambda line: (line.order_id.date_order, line.order_id.id, line.id)):
            key = (sale_line.order_id, sale_line.product_id)
            entries[key] = entries.get(key, self.env['sale.order.line'].sudo()) | sale_line
        return [
            self._prepare_entry(order, product, lines, receipts, allocations, production_totals,
                                outputs, deliveries, order_deliveries)
            for (order, product), lines in entries.items()
        ]

    def _prepare_entry(self, order, product, sale_lines, receipts, allocations, production_totals,
                       outputs, deliveries, order_deliveries):
        states = dict(self.env['mrp.production']._fields['state']._description_selection(self.env))
        own_receipts = [receipt for receipt in receipts
                        if receipt['order'] == order and receipt['fg_product'] == product]
        own_allocations = [allocation for allocation in allocations
                           if allocation['receipt'] and any(allocation['receipt'] is receipt for receipt in own_receipts)]

        ordered = sum(line.product_uom._compute_quantity(
            line.product_uom_qty, product.uom_id, round=False) for line in sale_lines)
        so_delivered = sum(order_deliveries[line] for line in sale_lines)
        entry = {
            'order': order.name,
            'order_date': self._to_local_date(order.date_order),
            'customer': order.partner_id.display_name,
            'product': product.display_name,
            'material': self._get_material_product(sale_lines[0]).display_name or '',
            'uom': product.uom_id.name,
            'ordered': ordered,
            'so_delivered': so_delivered,
            'so_pending': max(ordered - so_delivered, 0.0),
            'received': sum(receipt['quantity'] for receipt in own_receipts),
            'removed': sum(receipt['removed'] for receipt in own_receipts),
            'unused': sum(receipt['remaining'] for receipt in own_receipts),
            'in_process': 0.0,
            'receipts': [{
                'receipt': receipt['move_line'].picking_id.name or receipt['move_line'].reference or '',
                'date': self._to_local_date(receipt['move_line'].date),
                'challan': receipt['move_line'].picking_id.in_challan_number or '',
                'lot': receipt['lot'].name or '',
                'quantity': receipt['quantity'],
                'used': receipt['used'],
                'removed': receipt['removed'],
                'unused': receipt['remaining'],
            } for receipt in own_receipts],
        }

        usages, delivered = {}, {}
        for allocation in own_allocations:
            production, quantity = allocation['production'], allocation['quantity']
            if production not in outputs:
                entry['in_process'] += quantity
                continue
            total = production_totals[production, allocation['product']]
            share = quantity / total if total else 0.0
            usage = usages.setdefault((production, allocation['lot']), {
                'production': production.name,
                'date': self._to_local_date(production.date_start),
                'state': states.get(production.state, ''),
                'production_orders': self._get_order_names(production),
                'lot': allocation['lot'].name or '',
                **dict.fromkeys(('used', 'in_process', 'good', 'rejected', 'loss'), 0.0),
            })
            good, rejected = (outputs[production][key] * share for key in ('good', 'rejected'))
            usage['used'] += quantity
            usage['good'] += good
            usage['rejected'] += rejected
            usage['loss' if production.state == 'done' else 'in_process'] += quantity - good - rejected
            for delivery in deliveries[production]:
                delivery_order = delivery['sale_line'].order_id
                line = delivered.setdefault(
                    (delivery['picking'], delivery_order, production, delivery['lot'], delivery['rejected']), {
                        'delivery': delivery['picking'].name or '',
                        'date': self._to_local_date(delivery['date']),
                        'delivery_order': delivery_order.name or '',
                        'production': production.name,
                        'lot': delivery['lot'].name or '',
                        'type': _('Rejected') if delivery['rejected'] else _('Good'),
                        'rejected': delivery['rejected'],
                        'quantity': 0.0,
                    })
                line['quantity'] += delivery['quantity'] * share
        entry['usages'] = list(usages.values())
        entry['deliveries'] = list(delivered.values())
        for key in ('in_process', 'good', 'rejected', 'loss'):
            entry[key] = entry.get(key, 0.0) + sum(usage[key] for usage in entry['usages'])
        entry['delivered'] = sum(line['quantity'] for line in entry['deliveries'] if not line['rejected']) or 0.0
        entry['fg_balance'] = entry['good'] - entry['delivered']
        entry['others'] = self._get_other_material(order, product, allocations, outputs)
        return entry

    def _get_other_material(self, order, product, allocations, outputs):
        """ Material of other receipts used in the manufacturing orders of this sales order. """
        others = {}
        for allocation in allocations:
            production, receipt = allocation['production'], allocation['receipt']
            production_orders = production.sale_order_id | production.sale_order_ids
            if (production not in outputs or production.product_id != product or order not in production_orders
                    or (receipt and receipt['order'] in production_orders and receipt['order'])):
                continue
            source = receipt['order'].name if receipt and receipt['order'] else _('No sales order receipt')
            line = others.setdefault((production, allocation['lot'], source), {
                'production': production.name,
                'lot': allocation['lot'].name or '',
                'source': source,
                'quantity': 0.0,
            })
            line['quantity'] += allocation['quantity']
        return list(others.values())

    @api.model
    def _get_order_names(self, production):
        return ', '.join((production.sale_order_id | production.sale_order_ids).mapped('name'))

    @api.model
    def _get_totals(self, entries):
        """ Total of each figure, or None when the products are not all in the same unit. """
        if len(entries) < 2 or len({entry['uom'] for entry in entries}) != 1:
            return None
        return {key: sum(entry[key] for entry in entries) for key, _label in self._get_summary_columns()}

    def _get_filter_labels(self):
        """ Filters printed on top of the report, as (label, value). """
        filters = [
            (_('SO Date'), _('%s to %s', format_date(self.env, self.date_from), format_date(self.env, self.date_to))),
            (_('MO Status'), dict(self._fields['mo_status']._description_selection(self.env))[self.mo_status]),
        ]
        if self.partner_ids:
            filters.append((_('Customers'), ', '.join(self.partner_ids.mapped('display_name'))))
        if self.product_ids:
            filters.append((_('FG Products'), ', '.join(self.product_ids.mapped('display_name'))))
        return filters

    # -------------------------------------------------------------------------
    # Print
    # -------------------------------------------------------------------------

    def action_print(self):
        self.ensure_one()
        if self.print_pdf == self.print_excel:
            raise UserError(_('Please select either PDF or Excel.'))
        if not self._get_sale_lines():
            raise UserError(_('No job work sales order found for the selected filters.'))
        if self.print_pdf:
            return self.env.ref('aupl_manufacturing_flow.action_report_job_work_reconciliation').report_action(self)
        self.excel_file = base64.b64encode(self._generate_excel())
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/excel_file/Job_Work_Material_Reconciliation.xlsx?download=true' % (
                self._name, self.id),
            'target': 'download',
        }

    @api.model
    def _get_detail_sheets(self):
        """ Lists printed below the figures, as (key, title, [(key, label, width)]). """
        return [
            ('receipts', _('Material Received'), [
                ('receipt', _('GRN'), 18), ('date', _('Date'), 12), ('challan', _('Customer Challan'), 18),
                ('lot', _('SFG Lot'), 20), ('quantity', _('Received'), 13), ('used', _('Issued to MO'), 13),
                ('removed', _('Returned / Scrapped'), 13), ('unused', _('Unused'), 13)]),
            ('usages', _('Material Used in MO'), [
                ('production', _('MO Number'), 20), ('date', _('MO Date'), 12), ('state', _('MO Status'), 14),
                ('production_orders', _('SO of the MO'), 18), ('lot', _('SFG Lot'), 20),
                ('used', _('Material Used'), 13), ('in_process', _('In Process'), 13),
                ('good', _('Finished Good'), 13), ('rejected', _('Rejected'), 13), ('loss', _('Loss'), 13)]),
            ('deliveries', _('FG Delivered'), [
                ('delivery', _('Delivery Order'), 18), ('date', _('Date'), 12),
                ('delivery_order', _('SO Delivered'), 18), ('production', _('MO Number'), 20),
                ('lot', _('FG Batch'), 20), ('type', _('Type'), 11), ('quantity', _('Quantity'), 13)]),
            ('others', _('Other Material in MO'), [
                ('production', _('MO Number'), 20), ('lot', _('SFG Lot'), 20),
                ('source', _('Received for SO'), 24), ('quantity', _('Material Used'), 13)]),
        ]

    def _generate_excel(self):
        entries = self._get_report_data()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        digits = self.env['decimal.precision'].precision_get('Product Unit of Measure')
        qty_format = '#,##0.' + '0' * digits if digits else '#,##0'
        formats = {
            'title': workbook.add_format({'bold': True, 'font_size': 14}),
            'bold': workbook.add_format({'bold': True}),
            'header': workbook.add_format({
                'bold': True, 'border': 1, 'bg_color': '#D9E1F2', 'align': 'center', 'valign': 'vcenter',
                'text_wrap': True}),
            'text': workbook.add_format({'border': 1, 'valign': 'top'}),
            'quantity': workbook.add_format({'border': 1, 'valign': 'top', 'num_format': qty_format}),
            'date': workbook.add_format({
                'border': 1, 'valign': 'top', 'num_format': 'dd-mm-yyyy', 'align': 'left'}),
            'total': workbook.add_format({
                'bold': True, 'border': 1, 'bg_color': '#F2F2F2', 'num_format': qty_format}),
        }
        order_columns = [('order', _('Sale Order'), 18), ('product', _('FG Product'), 30)]
        self._write_sheet(
            workbook.add_worksheet(_('Summary')), formats, _('Job Work Material Reconciliation'),
            order_columns + [
                ('order_date', _('SO Date'), 12), ('customer', _('Customer'), 28),
                ('material', _('SFG Material'), 30), ('uom', _('UoM'), 8),
            ] + [(key, label, 13) for key, label in self._get_summary_columns()],
            entries, self._get_totals(entries))
        order_columns.append(('customer', _('Customer'), 28))
        for list_key, title, columns in self._get_detail_sheets():
            rows = [
                {**line, **{key: entry[key] for key, _label, _width in order_columns}}
                for entry in entries for line in entry[list_key]
            ]
            self._write_sheet(workbook.add_worksheet(title), formats, title, order_columns + columns, rows)
        workbook.close()
        return output.getvalue()

    def _write_sheet(self, sheet, formats, title, columns, rows, totals=None):
        sheet.write_string(0, 0, title, formats['title'])
        filters = self._get_filter_labels()
        for row, (label, value) in enumerate(filters, start=1):
            sheet.write_string(row, 0, label, formats['bold'])
            sheet.write_string(row, 1, value)
        header_row = len(filters) + 2
        for col, (_key, label, width) in enumerate(columns):
            sheet.set_column(col, col, width)
            sheet.write_string(header_row, col, label, formats['header'])
        sheet.set_row(header_row, 30)
        # The sales order and the finished product stay visible.
        sheet.freeze_panes(header_row + 1, 2)
        for row, values in enumerate(rows, start=header_row + 1):
            for col, (key, _label, _width) in enumerate(columns):
                value = values[key]
                if isinstance(value, str):
                    # Never let a name that starts with "=" become a formula.
                    sheet.write_string(row, col, value, formats['text'])
                elif isinstance(value, (int, float)):
                    sheet.write_number(row, col, value, formats['quantity'])
                else:
                    sheet.write_datetime(row, col, value, formats['date'])
        sheet.autofilter(header_row, 0, header_row + max(len(rows), 1), len(columns) - 1)
        if totals:
            row = header_row + len(rows) + 1
            for col, (key, _label, _width) in enumerate(columns):
                if key in totals:
                    sheet.write_number(row, col, totals[key], formats['total'])
                else:
                    sheet.write_string(row, col, _('Total') if col == 0 else '', formats['total'])

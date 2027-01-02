import base64
import io
from datetime import datetime, time

import pytz
import xlsxwriter

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, format_date


class ProductConsumptionReport(models.TransientModel):
    _name = 'product.consumption.report'
    _description = 'Product-Wise Consumption Report'

    print_pdf = fields.Boolean(string='PDF', default=True)
    print_excel = fields.Boolean(string='Excel')
    date_from = fields.Date(string='From Date', required=True,
                            default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(string='To Date', required=True, default=fields.Date.context_today)
    mo_status = fields.Selection([
        ('done', 'Completed Only'),
        ('done_progress', 'Completed and In Progress'),
    ], string='MO Status', required=True, default='done')
    component_mode = fields.Selection([
        ('separate', 'Separate'),
        ('combine', 'Combine'),
        ('floor', 'Floor Wise'),
    ], string='Components', required=True, default='separate',
        help='Separate: components are printed for each manufacturing order.\n'
             'Combine: one line per component with its total over all the selected orders.\n'
             'Floor Wise: one line per component and production floor.')
    floor_ids = fields.Many2many('production.floor', string='Production Floors',
                                 help='Production floors of the manufacturing orders. Leave blank for all.')
    category_ids = fields.Many2many('product.category', string='Component Categories',
                                    help='Print only the components of these categories and their subcategories, '
                                         'and only the orders that have such components. Leave blank for all.')
    product_ids = fields.Many2many('product.product', string='Products',
                                   help='Finished products of the manufacturing orders. Leave blank for all.')
    production_ids = fields.Many2many('mrp.production', string='Manufacturing Orders',
                                      help='Leave blank to print every order of the date range and products.')
    category_domain = fields.Binary(compute='_compute_domains')
    product_domain = fields.Binary(compute='_compute_domains')
    production_domain = fields.Binary(compute='_compute_domains')
    excel_file = fields.Binary(string='Excel File', readonly=True)

    @api.constrains('date_from', 'date_to')
    def _check_date_range(self):
        for wizard in self:
            if wizard.date_from > wizard.date_to:
                raise ValidationError(_('From Date must be before To Date.'))

    @api.depends('date_from', 'date_to', 'mo_status', 'floor_ids', 'category_ids', 'product_ids')
    @api.depends_context('allowed_company_ids', 'tz')
    def _compute_domains(self):
        for wizard in self:
            domain = wizard._get_order_domain()
            categories = wizard._get_components(domain).categ_id
            # Parent categories can be selected too: they include their subcategories.
            wizard.category_domain = [('id', 'parent_of', categories.ids)]
            domain += wizard._get_category_domain()
            wizard.product_domain = [('id', 'in', wizard._get_ordered_products(domain).ids)]
            wizard.production_domain = domain + wizard._get_product_domain()

    @api.onchange('print_pdf')
    def _onchange_print_pdf(self):
        self.print_excel = not self.print_pdf

    @api.onchange('print_excel')
    def _onchange_print_excel(self):
        self.print_pdf = not self.print_excel

    @api.onchange('date_from', 'date_to', 'mo_status', 'floor_ids', 'category_ids', 'product_ids')
    def _onchange_filters(self):
        """ Drop the selected categories, products and orders that the other filters now exclude. """
        self.category_ids = self._filter_selection(self.category_ids, self.category_domain)
        self.product_ids = self._filter_selection(self.product_ids, self.product_domain)
        self.production_ids = self._filter_selection(self.production_ids, self.production_domain)

    def _filter_selection(self, records, domain):
        """ Search instead of filtered_domain(), which drops the unsaved records of an onchange
        when the domain is on a category hierarchy.
        """
        matching = records.search([('id', 'in', records.ids)] + domain)
        return records.filtered(lambda record: record._origin in matching)

    def _get_order_domain(self):
        """ Orders of the selected status and floors scheduled in the date range, taken in the user's timezone. """
        self.ensure_one()
        # Orders to close are still in production: they are not completed yet.
        states = ['done'] if self.mo_status == 'done' else ['done', 'progress', 'to_close']
        domain = [('state', 'in', states), ('company_id', 'in', self.env.companies.ids)]
        if self.floor_ids:
            domain.append(('production_flor', 'in', self.floor_ids.mapped('code')))
        if self.date_from:
            domain.append(('date_start', '>=', self._to_utc(self.date_from, time.min)))
        if self.date_to:
            domain.append(('date_start', '<=', self._to_utc(self.date_to, time.max)))
        return domain

    def _get_ordered_products(self, domain):
        groups = self.env['mrp.production']._read_group(domain, ['product_id'])
        return self.env['product.product'].union(*[product for product, in groups])

    def _get_components(self, domain):
        """ Components of the orders matching the domain. """
        orders = self.env['mrp.production'].search(domain)
        groups = self.env['stock.move']._read_group([
            ('raw_material_production_id', 'in', orders.ids),
            ('scrapped', '=', False),
            ('state', '!=', 'cancel'),
        ], ['product_id'])
        return self.env['product.product'].union(*[product for product, in groups])

    def _get_category_domain(self):
        """ Orders with at least one component of the selected categories. """
        if not self.category_ids:
            return []
        return [('move_raw_ids', 'any', [
            ('product_id.categ_id', 'child_of', self.category_ids.ids),
            ('state', '!=', 'cancel'),
        ])]

    def _get_printed_moves(self, production, categories):
        """ Component lines of the order, limited to the given categories when there are any. """
        return production.move_raw_ids.filtered(lambda move: move.state != 'cancel' and (
            not categories or move.product_id.categ_id in categories))

    def _get_product_domain(self):
        return [('product_id', 'in', self.product_ids.ids)] if self.product_ids else []

    def _to_utc(self, day, day_time):
        timezone = pytz.timezone(self.env.user.tz or 'UTC')
        local = timezone.localize(datetime.combine(day, day_time))
        return fields.Datetime.to_string(local.astimezone(pytz.utc))

    def _get_productions(self):
        self.ensure_one()
        domain = self._get_order_domain() + self._get_category_domain() + self._get_product_domain()
        if self.production_ids:
            domain.append(('id', 'in', self.production_ids.ids))
        return self.env['mrp.production'].search(domain).sorted(
            lambda mo: (mo.product_id.display_name or '', mo.date_start, mo.name))

    def _show_cost(self):
        """ The cost on the component lines is restricted to the costing group. """
        return self.env.user.has_group('ks_aupl_custom.group_costing')

    def _get_report_data(self):
        """ Data shared by the PDF and the Excel report: one entry per manufacturing order. """
        self.ensure_one()
        show_cost = self._show_cost()
        states = dict(self.env['mrp.production']._fields['state']._description_selection(self.env))
        floors = dict(self.env['mrp.production']._fields['production_flor']._description_selection(self.env))
        categories = self.category_ids
        if categories:
            categories = categories.search([('id', 'child_of', categories.ids)])
        orders = []
        for production in self._get_productions():
            # Manufacturing users may have no access to sales orders and only need their names.
            production_sudo = production.sudo()
            sale_orders = production_sudo.sale_order_id | production_sudo.sale_order_ids
            customers = production_sudo.customer_id | production_sudo.partner_ids
            lines = [{
                'move': move,
                'component': move.product_id.display_name,
                'component_category': move.product_id.categ_id.display_name,
                'uom': move.product_uom.name,
                'bom_consume_qty': move.bom_consume_qty,
                'issued_qty': move.issued_qty,
                'return_qty': move.return_qty,
                # Same formula as stock.move.act_consume_qty, whose stored value is not
                # refreshed when only the issued quantity changes.
                'act_consume_qty': move.issued_qty - move.return_qty,
                # More consumed than the BOM requires for the produced quantity.
                'excess': self._is_excess(move.issued_qty - move.return_qty, move.bom_consume_qty),
                'quantity': move.quantity,
                'cost': move.cost if show_cost else 0.0,
            } for move in self._get_printed_moves(production, categories)]
            orders.append({
                'name': production.name,
                'date': fields.Datetime.context_timestamp(self, production.date_start).date(),
                'product': production.product_id.display_name,
                'fg_category': production.product_id.categ_id.display_name,
                'fg_uom': production.product_uom_id.name,
                'product_qty': production.product_qty,
                'produced_qty': production.custom_qty_produced,
                'state': states.get(production.state, ''),
                'floor': floors.get(production.production_flor, ''),
                'sale_orders': ', '.join(sale_orders.mapped('name')),
                'customers': ', '.join(customers.mapped('display_name')),
                'currency': production.company_id.currency_id,
                'lines': lines,
                'cost': sum(line['cost'] for line in lines),
            })
        return orders

    def _is_excess(self, consumed_qty, bom_qty):
        digits = self.env['decimal.precision'].precision_get('Product Unit of Measure')
        return float_compare(consumed_qty, bom_qty, precision_digits=digits) > 0

    def _get_combined_data(self, orders):
        """ Merge the lines of the orders into one line per component, in the unit of measure of the
        component: over all the orders, or for each floor in the Floor Wise mode.
        Costs in different currencies cannot be added: they are in separate entries.
        """
        by_floor = self.component_mode == 'floor'
        quantity_keys = ('bom_consume_qty', 'issued_qty', 'return_qty', 'act_consume_qty', 'quantity')
        combined = {}
        for order in orders:
            floor = order['floor'] if by_floor else ''
            components = combined.setdefault((floor, order['currency']), {})
            for line in order['lines']:
                product = line['move'].product_id
                total = components.setdefault(product, {
                    'component': line['component'],
                    'component_category': line['component_category'],
                    'uom': product.uom_id.name,
                    'cost': 0.0,
                    **dict.fromkeys(quantity_keys, 0.0),
                })
                for key in quantity_keys:
                    total[key] += line['move'].product_uom._compute_quantity(
                        line[key], product.uom_id, round=False)
                total['cost'] += line['cost']
        groups = []
        for (floor, currency), components in combined.items():
            lines = sorted(components.values(), key=lambda line: line['component'] or '')
            for line in lines:
                line['excess'] = self._is_excess(line['act_consume_qty'], line['bom_consume_qty'])
            groups.append({
                'floor': floor or _('No Floor'),
                'currency': currency,
                'lines': lines,
                'cost': sum(line['cost'] for line in lines),
            })
        if by_floor:
            # Same order as on the manufacturing order, with the orders without a floor at the end.
            floors = self.env['production.floor'].search([]).mapped('name')
            groups.sort(key=lambda group: floors.index(group['floor']) if group['floor'] in floors else len(floors))
        return groups

    def _get_print_data(self):
        orders = self._get_report_data()
        return orders if self.component_mode == 'separate' else self._get_combined_data(orders)

    def _get_filter_labels(self):
        """ Filters printed on top of the report, as (label, value). """
        filters = [
            (_('Date Range'), self._get_date_range()),
            (_('MO Status'), self._get_mo_status_label()),
        ]
        if self.category_ids:
            # Tell in all the modes that the other components of the orders are not printed.
            filters.append((_('Component Categories'), ', '.join(self.category_ids.mapped('display_name'))))
        if self.component_mode != 'separate':
            # The combined lines do not tell which products and orders they come from.
            filters.append((
                _('Components'), _('Combined') if self.component_mode == 'combine' else _('Floor Wise')))
            if self.floor_ids:
                filters.append((_('Floors'), ', '.join(self.floor_ids.mapped('name'))))
            if self.product_ids:
                filters.append((_('FG Products'), ', '.join(self.product_ids.mapped('display_name'))))
            if self.production_ids:
                filters.append((_('MO Numbers'), ', '.join(self.production_ids.mapped('name'))))
        return filters

    def _get_total_cost(self, orders):
        """ Grand total, or None when the orders are not all in the same currency. """
        if len({order['currency'] for order in orders}) != 1:
            return None
        return sum(order['cost'] for order in orders)

    def _get_date_range(self):
        return _('%s to %s', format_date(self.env, self.date_from), format_date(self.env, self.date_to))

    def _get_mo_status_label(self):
        return dict(self._fields['mo_status']._description_selection(self.env))[self.mo_status]

    def action_print(self):
        self.ensure_one()
        if self.print_pdf == self.print_excel:
            raise UserError(_('Please select either PDF or Excel.'))
        if not self._get_productions():
            raise UserError(_('No manufacturing order found for the selected filters.'))
        if self.print_pdf:
            return self.env.ref('aupl_manufacturing_flow.action_report_product_consumption').report_action(self)
        self.excel_file = base64.b64encode(self._generate_excel())
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/excel_file/Product_Wise_Consumption_Report.xlsx?download=true' % (
                self._name, self.id),
            'target': 'download',
        }

    def _generate_excel(self):
        orders = self._get_print_data()
        show_cost = self._show_cost()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Consumption')

        digits = self.env['decimal.precision'].precision_get('Product Unit of Measure')
        qty_format = '#,##0.' + '0' * digits if digits else '#,##0'
        title = workbook.add_format({'bold': True, 'font_size': 14})
        bold = workbook.add_format({'bold': True})
        header = workbook.add_format({
            'bold': True, 'border': 1, 'bg_color': '#D9E1F2', 'align': 'center', 'valign': 'vcenter', 'text_wrap': True})
        text = workbook.add_format({'border': 1, 'valign': 'top'})
        quantity = workbook.add_format({'border': 1, 'valign': 'top', 'num_format': qty_format})
        date = workbook.add_format({'border': 1, 'valign': 'top', 'num_format': 'dd-mm-yyyy', 'align': 'left'})
        money = workbook.add_format({'border': 1, 'valign': 'top', 'num_format': '#,##0.00'})
        excess = workbook.add_format({
            'border': 1, 'valign': 'top', 'align': 'center', 'bold': True, 'bg_color': '#F4B183'})
        no_excess = workbook.add_format({
            'border': 1, 'valign': 'top', 'align': 'center', 'bold': True, 'bg_color': '#A9D18E'})
        total = workbook.add_format({'bold': True, 'border': 1, 'bg_color': '#F2F2F2', 'num_format': '#,##0.00'})

        # (label, width, key, format): order columns are repeated on each line so that
        # the sheet can be filtered and pivoted. Only leading columns can be frozen,
        # so the order, the finished product with its category and the component come first.
        frozen_columns = [
            (_('MO Number'), 18, 'name', text),
            (_('FG Product'), 26, 'product', text),
            (_('FG Category'), 20, 'fg_category', text),
            (_('Component'), 26, 'component', text),
        ]
        category_columns = [(_('Component Category'), 24, 'component_category', text)]
        order_columns = [
            (_('MO Date'), 12, 'date', date),
            (_('Sale Order'), 18, 'sale_orders', text),
            (_('Customer'), 28, 'customers', text),
            (_('Status'), 14, 'state', text),
            (_('Floor'), 10, 'floor', text),
            (_('FG UoM'), 10, 'fg_uom', text),
            (_('MO Qty'), 12, 'product_qty', quantity),
            (_('Produced Qty'), 12, 'produced_qty', quantity),
        ]
        line_columns = [
            (_('UoM'), 8, 'uom', text),
            (_('BOM Cons. Qty'), 13, 'bom_consume_qty', quantity),
            (_('MR Issued Qty'), 13, 'issued_qty', quantity),
            (_('Returned Qty'), 13, 'return_qty', quantity),
            (_('Act. Cons. Qty'), 13, 'act_consume_qty', quantity),
            (_('Excess'), 9, 'excess', text),
            (_('Consumed Qty'), 13, 'quantity', quantity),
        ]
        if show_cost:
            line_columns.append((_('Cost'), 14, 'cost', money))
        if self.component_mode == 'combine':
            frozen_columns = [(_('Component'), 36, 'component', text)]
            order_columns = []
        elif self.component_mode == 'floor':
            frozen_columns = [
                (_('Floor'), 14, 'floor', text),
                (_('Component'), 36, 'component', text),
            ]
            order_columns = []
        columns = frozen_columns + category_columns + order_columns + line_columns

        sheet.write_string(0, 0, _('Product-Wise Consumption Report'), title)
        filters = self._get_filter_labels()
        for filter_row, (label, value) in enumerate(filters, start=1):
            sheet.write_string(filter_row, 0, label, bold)
            sheet.write_string(filter_row, 1, value)
        header_row = len(filters) + 2
        for col, (label, width, _key, _format) in enumerate(columns):
            sheet.set_column(col, col, width)
            sheet.write_string(header_row, col, label, header)
        sheet.set_row(header_row, 30)
        sheet.freeze_panes(header_row + 1, len(frozen_columns))

        row = header_row + 1
        for order in orders:
            for line in order['lines'] or [{}]:
                values = {**order, 'component': '', 'component_category': '', **{key: '' for _label, _width, key, _format in line_columns}, **line}
                for col, (_label, _width, key, _format) in enumerate(columns):
                    value = values[key]
                    if isinstance(value, bool):
                        sheet.write_string(
                            row, col, _('Yes') if value else _('No'), excess if value else no_excess)
                    elif isinstance(value, str):
                        # Never let a name that starts with "=" become a formula.
                        sheet.write_string(row, col, value, text)
                    elif key == 'date':
                        sheet.write_datetime(row, col, value, _format)
                    else:
                        sheet.write_number(row, col, value, _format)
                row += 1
        sheet.autofilter(header_row, 0, row - 1, len(columns) - 1)

        total_cost = self._get_total_cost(orders) if show_cost else None
        if total_cost is not None:
            last_col = len(columns) - 1
            for col in range(last_col):
                sheet.write_blank(row, col, None, total)
            sheet.write_string(row, 0, _('Total Cost'), total)
            sheet.write_number(row, last_col, total_cost, total)

        workbook.close()
        return output.getvalue()

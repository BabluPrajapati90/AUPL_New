from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tools import float_compare, float_is_zero


class BulkSaleDelivery(models.Model):
    _name = 'bulk.sale.delivery'
    _description = 'Bulk Sales Order Delivery'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Reference No', required=True, readonly=True, copy=False,
        default=lambda self: _('New'))
    company_id = fields.Many2one(
        'res.company', required=True, readonly=True, default=lambda self: self.env.company)
    partner_id = fields.Many2one(
        'res.partner', string='Customer', required=True, tracking=True, check_company=True)
    allowed_sale_order_ids = fields.Many2many(
        'sale.order', compute='_compute_allowed_sale_order_ids',
        help="Confirmed orders of the customer that still have a delivery pending.")
    sale_order_ids = fields.Many2many(
        'sale.order', 'bulk_sale_delivery_sale_order_rel', 'delivery_id', 'order_id',
        string='Sales Orders', copy=False, check_company=True)
    line_ids = fields.One2many(
        'bulk.sale.delivery.line', 'delivery_id', string='Products', copy=False)
    detail_ids = fields.One2many(
        'bulk.sale.delivery.detail', 'delivery_id', string='Sales Order Breakup', copy=False)

    # What happened to the goods. The displayed state also depends on the invoices.
    delivery_state = fields.Selection(
        [('draft', 'Draft'), ('delivered', 'Delivered'), ('closed', 'Closed'), ('cancel', 'Cancelled')],
        required=True, default='draft', copy=False)
    state = fields.Selection(
        [('draft', 'Draft'),
         ('delivered', 'Delivered'),
         ('invoiced', 'Invoice Created'),
         ('done', 'Done'),
         ('cancel', 'Cancelled')],
        compute='_compute_state', store=True, tracking=True, index=True)

    delivered_by_id = fields.Many2one(
        'res.users', string='Delivered By', readonly=True, copy=False)
    delivery_date = fields.Datetime(readonly=True, copy=False)
    single_invoice = fields.Boolean(
        string='One Invoice for All Orders', default=True,
        help="If disabled, one invoice is created per sales order.")
    invoice_ids = fields.Many2many(
        'account.move', 'bulk_sale_delivery_account_move_rel', 'delivery_id', 'move_id',
        string='Invoices', readonly=True, copy=False)
    invoice_count = fields.Integer(compute='_compute_invoice_count', compute_sudo=True)
    picking_count = fields.Integer(compute='_compute_picking_count')

    # -------------------------------------------------------------------------
    # Computes
    # -------------------------------------------------------------------------

    @api.depends('partner_id', 'company_id')
    def _compute_allowed_sale_order_ids(self):
        for delivery in self:
            orders = self.env['sale.order']
            if delivery.partner_id:
                orders = orders.search([
                    ('partner_id', 'child_of', delivery.partner_id.ids),
                    ('company_id', '=', delivery.company_id.id),
                    ('state', '=', 'sale'),
                ])
            delivery.allowed_sale_order_ids = delivery._get_pending_moves(orders).sale_line_id.order_id

    @api.depends('delivery_state', 'invoice_ids.state')
    def _compute_state(self):
        for delivery in self:
            if delivery.delivery_state != 'delivered':
                delivery.state = 'done' if delivery.delivery_state == 'closed' else delivery.delivery_state
                continue
            invoices = delivery.invoice_ids.filtered(lambda m: m.state != 'cancel')
            if not invoices:
                delivery.state = 'delivered'
            elif all(invoice.state == 'posted' for invoice in invoices):
                delivery.state = 'done'
            else:
                delivery.state = 'invoiced'

    @api.depends('invoice_ids')
    def _compute_invoice_count(self):
        for delivery in self:
            delivery.invoice_count = len(delivery.invoice_ids)

    @api.depends('detail_ids.move_id.picking_id', 'delivery_state')
    def _compute_picking_count(self):
        for delivery in self:
            delivery.picking_count = len(delivery._get_pickings())

    # -------------------------------------------------------------------------
    # Onchange, constraints, CRUD
    # -------------------------------------------------------------------------

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        self.sale_order_ids = self.sale_order_ids.filtered(
            lambda order: order._origin in self.allowed_sale_order_ids._origin)

    @api.onchange('partner_id', 'sale_order_ids')
    def _onchange_sale_order_ids(self):
        """Preview the product rows. They are rebuilt on the server when saving."""
        edited = defaultdict(list)
        for detail in self.line_ids.detail_ids:
            edited[detail.move_id._origin.id].append({
                'lot_id': detail.lot_id._origin.id, 'delivered_qty': detail.delivered_qty})
        moves_by_product = self._get_pending_moves(self.sale_order_ids._origin).grouped('product_id')
        commands = [Command.clear()]
        for product, moves in moves_by_product.items():
            details = []
            for move in moves:
                quantities = self._prepare_quantities_vals(move)
                details += [
                    Command.create({**quantities, **vals})
                    for vals in edited.get(move.id) or self._prepare_lot_vals_list(move)]
            commands.append(Command.create({'product_id': product.id, 'detail_ids': details}))
        self.line_ids = commands

    @api.constrains('partner_id', 'sale_order_ids')
    def _check_sale_orders(self):
        for delivery in self:
            customers = self.env['res.partner'].search([('id', 'child_of', delivery.partner_id.ids)])
            for order in delivery.sale_order_ids:
                if order.partner_id not in customers:
                    raise UserError(_(
                        "Sales order %(order)s does not belong to customer %(customer)s.",
                        order=order.name, customer=delivery.partner_id.display_name))
            pending = delivery._get_pending_moves(delivery.sale_order_ids).sale_line_id.order_id
            if not_pending := delivery.sale_order_ids - pending:
                raise UserError(_(
                    "These sales orders have no pending delivery: %s",
                    ', '.join(not_pending.mapped('name'))))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                company_id = vals.get('company_id', self.env.company.id)
                vals['name'] = self.env['ir.sequence'].with_company(company_id).next_by_code(
                    'bulk.sale.delivery') or _('New')
        deliveries = super().create(vals_list)
        deliveries._restore_removed_moves(self.env['bulk.sale.delivery.line'])
        deliveries._sync_lines()
        deliveries.detail_ids._check_moves()
        return deliveries

    def write(self, vals):
        content_fields = {'partner_id', 'company_id', 'sale_order_ids', 'line_ids', 'detail_ids'}
        if content_fields & vals.keys():
            if any(delivery.delivery_state != 'draft' for delivery in self):
                raise UserError(_("Only draft documents can be changed."))
        lines_before = self.line_ids
        res = super().write(vals)
        if 'line_ids' in vals:
            self._restore_removed_moves(lines_before.exists())
        if content_fields & vals.keys():
            self._sync_lines()
            self.detail_ids._check_moves()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_delivered(self):
        if any(delivery.delivery_state not in ('draft', 'cancel') for delivery in self):
            raise UserError(_("Only draft or cancelled documents can be deleted."))

    # -------------------------------------------------------------------------
    # Product rows
    # -------------------------------------------------------------------------

    @api.model
    def _get_pending_moves(self, orders):
        """Outgoing moves that still have to be delivered. The incoming moves (GRN, returns)
        linked to the same order lines are left out."""
        if not orders:
            return self.env['stock.move']
        return self.env['stock.move'].search([
            ('sale_line_id.order_id', 'in', orders.ids),
            ('picking_id', '!=', False),
            ('picking_type_id.code', '=', 'outgoing'),
            ('state', 'not in', ('draft', 'done', 'cancel')),
            ('product_uom_qty', '>', 0),
        ], order='product_id, id')

    @api.model
    def _get_ordered_qty(self, move):
        """Ordered quantity of the order line, in the unit of measure of the product."""
        order_line, product = move.sale_line_id, move.product_id
        if order_line.product_id == product:
            return order_line.product_uom._compute_quantity(order_line.product_uom_qty, product.uom_id)
        # Component of a kit: the order line is expressed in kits, so rely on the moves.
        return sum(order_line.move_ids.filtered(
            lambda m: m.product_id == product and m.picking_type_id.code == 'outgoing' and m.state != 'cancel'
        ).mapped('product_qty'))

    @api.model
    def _prepare_quantities_vals(self, move):
        return {
            'move_id': move.id,
            'order_qty': self._get_ordered_qty(move),
            'pending_qty': move.product_qty,
        }

    @api.model
    def _prepare_lot_vals_list(self, move):
        """One entry per lot reserved on the transfer, or a single one when nothing is reserved."""
        quantities = defaultdict(float)
        for move_line in move.move_line_ids:
            lot = move_line.lot_id if move.product_id.tracking != 'none' else self.env['stock.lot']
            quantities[lot] += move_line.quantity_product_uom
        return [
            {'lot_id': lot.id, 'delivered_qty': quantity}
            for lot, quantity in quantities.items()
        ] or [{'lot_id': False, 'delivered_qty': 0}]

    def _restore_removed_moves(self, lines_before):
        """When the user removes all the rows of an order, keep an empty one instead of proposing
        the reserved quantity again."""
        for line in self.line_ids:
            if not line.detail_ids and line not in lines_before:
                continue
            moves = self._get_pending_moves(line.delivery_id.sale_order_ids).filtered(
                lambda m: m.product_id == line.product_id)
            self.env['bulk.sale.delivery.detail'].create([
                {**self._prepare_quantities_vals(move), 'line_id': line.id}
                for move in moves - line.detail_ids.move_id])

    def _sync_lines(self):
        """Align the rows with the pending stock moves of the selected orders. The rows entered by
        the user are kept as long as the pending quantity did not change."""
        Line = self.env['bulk.sale.delivery.line']
        Detail = self.env['bulk.sale.delivery.detail']
        for delivery in self.filtered(lambda d: d.delivery_state == 'draft'):
            moves = delivery._get_pending_moves(delivery.sale_order_ids)
            delivery.detail_ids.filtered(lambda d: d.move_id not in moves).unlink()
            details_by_move = delivery.detail_ids.grouped('move_id')
            line_by_product = {line.product_id: line for line in delivery.line_ids}
            for move in moves:
                product = move.product_id
                quantities = self._prepare_quantities_vals(move)
                details = details_by_move.get(move)
                if details and all(
                        # The pending quantity is not set yet on the rows added by hand.
                        not detail.pending_qty or float_compare(
                            detail.pending_qty, move.product_qty, precision_rounding=product.uom_id.rounding) == 0
                        for detail in details):
                    details.write(quantities)
                    continue
                if details:
                    details.unlink()
                if product not in line_by_product:
                    line_by_product[product] = Line.create({
                        'delivery_id': delivery.id, 'product_id': product.id})
                Detail.create([
                    {**quantities, **vals, 'line_id': line_by_product[product].id}
                    for vals in self._prepare_lot_vals_list(move)])
            delivery.line_ids.filtered(lambda line: not line.detail_ids).unlink()

    def _is_outdated(self):
        self.ensure_one()
        moves = self._get_pending_moves(self.sale_order_ids)
        return moves != self.detail_ids.move_id or any(
            float_compare(detail.pending_qty, detail.move_id.product_qty,
                          precision_rounding=detail.product_uom_id.rounding) != 0
            for detail in self.detail_ids)

    def _get_delivered_details(self):
        return self.detail_ids.filtered(
            lambda d: not float_is_zero(d.delivered_qty, precision_rounding=d.product_uom_id.rounding))

    def _get_pickings(self):
        self.ensure_one()
        details = self._get_delivered_details() if self.delivery_state in ('delivered', 'closed') else self.detail_ids
        return details.move_id.picking_id

    # -------------------------------------------------------------------------
    # Actions
    # -------------------------------------------------------------------------

    def action_refresh(self):
        """Check the availability on the transfers, like their own button does, then fill the rows
        with the reserved lots and quantities."""
        for delivery in self.filtered(lambda d: d.delivery_state == 'draft'):
            moves = delivery._get_pending_moves(delivery.sale_order_ids)
            moves.filtered(lambda m: m.state != 'assigned')._action_assign()
            delivery.line_ids.unlink()
            delivery.sale_order_ids = [Command.set((delivery.sale_order_ids & moves.sale_line_id.order_id).ids)]

    def action_deliver(self):
        for delivery in self:
            delivery._deliver()
        return True

    def _deliver(self):
        self.ensure_one()
        if self.delivery_state != 'draft':
            raise UserError(_("%s has already been processed.", self.name))
        if not self.sale_order_ids:
            raise UserError(_("Please select at least one sales order."))
        if self._is_outdated():
            raise UserError(_(
                "The pending quantities changed since this document was saved. "
                "Click on Refresh, check the quantities and deliver again."))
        self.detail_ids._check_moves()
        details = self._get_delivered_details()
        if not details:
            raise UserError(_("Please enter a delivered quantity for at least one product."))

        # Check and reserve everything first: validating a transfer can send emails.
        details._reserve_moves()
        pickings = details.move_id.picking_id
        pickings.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')).picked = False
        details.move_id.picked = True

        # One by one, because some of the button_validate extensions expect a single transfer.
        for picking in pickings:
            picking.with_context(skip_backorder=True).button_validate()
            if picking.state != 'done':
                raise UserError(_(
                    "Transfer %s could not be validated automatically. "
                    "Open the transfer and validate it there.", picking.name))

        self.write({
            'delivery_state': 'delivered',
            'delivered_by_id': self.env.user.id,
            'delivery_date': fields.Datetime.now(),
        })
        self.message_post(body=_("Delivered with transfers: %s", ', '.join(pickings.mapped('name'))))

    def action_create_invoice(self):
        self.ensure_one()
        user = self.env.user
        if not (user.has_group('sales_team.group_sale_salesman') or user.has_group('account.group_account_invoice')):
            raise AccessError(_("Only sales or billing users can create invoices."))
        if self.state != 'delivered':
            raise UserError(_("Invoices can only be created for delivered documents."))
        quantities = self._get_quantities_to_invoice()
        if not quantities:
            raise UserError(_("The quantities delivered with this document are already invoiced."))
        orders = self.env['sale.order.line'].browse(quantities).order_id
        # Job work checks of ks_aupl_custom (SFG item code, HSN and cost); the returned action is not needed.
        if hasattr(orders, 'action_create_invoice_custom'):
            orders.action_create_invoice_custom()
        invoices = orders.with_context(bulk_delivery_quantities=quantities)._create_invoices(
            grouped=not self.single_invoice)
        if not invoices:
            raise UserError(_("No invoice could be created for these sales orders."))
        self.sudo().invoice_ids = [Command.link(invoice.id) for invoice in invoices]
        self.sudo()._link_invoices_to_transfers(invoices.sudo())
        return self.action_view_invoices()

    def _get_quantities_to_invoice(self):
        """Quantity delivered with this document per sales order line, in the unit of the line.
        What was already invoiced on the order, e.g. in advance, is not invoiced again."""
        self.ensure_one()
        quantities = {}
        for line, details in self._get_delivered_details().grouped('sale_line_id').items():
            if details.product_id == line.product_id:
                quantity = line.product_id.uom_id._compute_quantity(
                    sum(details.mapped('delivered_qty')), line.product_uom, rounding_method='HALF-UP')
            else:  # kit: its components were delivered, but the kit is invoiced
                quantity = line.qty_delivered - line.qty_invoiced
            quantity = min(quantity, line.qty_to_invoice)
            if float_compare(quantity, 0, precision_rounding=line.product_uom.rounding) > 0:
                quantities[line.id] = quantity
        return quantities

    def _link_invoices_to_transfers(self, invoices):
        """Fill the delivery information that ks_aupl_custom prints on the e-invoice and COA."""
        details = self._get_delivered_details()
        for invoice in invoices:
            if 'delivery_order_id' in invoice._fields and not invoice.delivery_order_id:
                orders = invoice.invoice_line_ids.sale_line_ids.order_id
                picking = details.filtered(lambda d: d.sale_order_id in orders).move_id.picking_id
                if len(picking) == 1:
                    invoice.delivery_order_id = picking
            if 'delivered_move_line_ids' not in invoice.invoice_line_ids._fields:
                continue
            for line in invoice.invoice_line_ids.filtered(lambda l: l.sale_line_ids and not l.delivered_move_line_ids):
                line_details = details.filtered(
                    lambda d: d.sale_line_id in line.sale_line_ids and d.product_id == line.product_id)
                move_lines = line_details.move_id.move_line_ids.filtered('lot_id')
                delivered = sum(move_lines.mapped('quantity_product_uom'))
                invoiced = line.product_uom_id._compute_quantity(line.quantity, line.product_id.uom_id)
                # Leave the choice to the user when the invoice also covers other deliveries.
                if move_lines and float_compare(
                        delivered, invoiced, precision_rounding=line.product_id.uom_id.rounding) == 0:
                    line.write({
                        'delivered_move_line_ids': [Command.set(move_lines.ids)],
                        'ok_qty': delivered,
                    })

    def action_close(self):
        """Finish a delivery whose orders have nothing left to invoice, e.g. invoiced in advance."""
        if not self.env.user.has_group('aupl_bulk_sales_order_deliver.group_bulk_delivery_manager'):
            raise AccessError(_("Only managers can close a document without an invoice."))
        for delivery in self:
            if delivery.state != 'delivered':
                raise UserError(_("Only delivered documents can be closed."))
            to_invoice = self.env['sale.order.line'].browse(delivery._get_quantities_to_invoice()).order_id
            if to_invoice:
                raise UserError(_(
                    "These sales orders still have to be invoiced: %s", ', '.join(to_invoice.mapped('name'))))
        self.delivery_state = 'closed'

    def action_cancel(self):
        if any(delivery.delivery_state != 'draft' for delivery in self):
            raise UserError(_(
                "Only draft documents can be cancelled. Use a return on the transfer to take delivered goods back."))
        self.delivery_state = 'cancel'

    def action_draft(self):
        if any(delivery.delivery_state != 'cancel' for delivery in self):
            raise UserError(_("Only cancelled documents can be reset to draft."))
        self.delivery_state = 'draft'
        self.action_refresh()

    def action_view_pickings(self):
        self.ensure_one()
        return self._get_records_action(
            'stock.action_picking_tree_all', self._get_pickings(), 'stock.view_picking_form')

    def action_view_invoices(self):
        self.ensure_one()
        return self._get_records_action(
            'account.action_move_out_invoice_type', self.sudo().invoice_ids, 'account.view_move_form')

    def _get_records_action(self, action_xmlid, records, form_xmlid):
        action = self.env['ir.actions.actions']._for_xml_id(action_xmlid)
        action['context'] = {'create': False}
        action['domain'] = [('id', 'in', records.ids)]
        if len(records) == 1:
            action.update({
                'views': [(self.env.ref(form_xmlid).id, 'form')], 'view_mode': 'form', 'res_id': records.id})
        return action

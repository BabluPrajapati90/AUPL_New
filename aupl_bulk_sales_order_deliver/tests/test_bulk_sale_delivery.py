from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import Form, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestBulkSaleDelivery(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.env.user.groups_id |= cls.env.ref('aupl_bulk_sales_order_deliver.group_bulk_delivery_manager')
        cls.env.user.groups_id |= cls.env.ref('sales_team.group_sale_manager')
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.customer = cls.env['res.partner'].create({'name': 'Bulk Customer'})
        cls.other_customer = cls.env['res.partner'].create({'name': 'Other Customer'})
        cls.product_1, cls.product_2 = cls.env['product.product'].create([
            {'name': name, 'type': 'product', 'invoice_policy': 'delivery', 'list_price': 10, 'taxes_id': False}
            for name in ('Cap', 'Bottle')])
        cls.product_lot = cls.env['product.product'].create({
            'name': 'Lot Jar', 'type': 'product', 'tracking': 'lot', 'invoice_policy': 'delivery',
            'list_price': 5, 'taxes_id': False})
        cls.lot_1, cls.lot_2 = cls.env['stock.lot'].create([
            {'name': name, 'product_id': cls.product_lot.id, 'company_id': cls.env.company.id}
            for name in ('L1', 'L2')])
        cls._add_stock(cls.product_1, 100)
        cls._add_stock(cls.product_2, 100)
        cls._add_stock(cls.product_lot, 30, cls.lot_1)
        cls._add_stock(cls.product_lot, 30, cls.lot_2)

    @classmethod
    def _add_stock(cls, product, quantity, lot=None):
        cls.env['stock.quant']._update_available_quantity(product, cls.stock, quantity, lot_id=lot)

    def _create_order(self, lines, partner=None, confirm=True):
        order = self.env['sale.order'].create({
            'partner_id': (partner or self.customer).id,
            'order_line': [
                Command.create({'product_id': product.id, 'product_uom_qty': qty}) for product, qty in lines],
        })
        if confirm:
            order.action_confirm()
        return order

    def _create_delivery(self, orders, **vals):
        return self.env['bulk.sale.delivery'].create({
            'partner_id': self.customer.id, 'sale_order_ids': [Command.set(orders.ids)], **vals})

    def _detail(self, delivery, order, product=None):
        return delivery.detail_ids.filtered(
            lambda d: d.sale_order_id == order and (not product or d.product_id == product))

    # Selection and product rows

    def test_only_pending_orders_of_customer(self):
        pending = self._create_order([(self.product_1, 5)])
        self._create_order([(self.product_1, 5)], confirm=False)
        self._create_order([(self.product_1, 5)], partner=self.other_customer)
        delivered = self._create_order([(self.product_1, 5)])
        delivered.picking_ids.button_validate()
        cancelled = self._create_order([(self.product_1, 5)])
        cancelled._action_cancel()
        delivery = self.env['bulk.sale.delivery'].new({'partner_id': self.customer.id})
        self.assertEqual(delivery.allowed_sale_order_ids._origin, pending)

    def test_wrong_orders_are_refused(self):
        other = self._create_order([(self.product_1, 5)], partner=self.other_customer)
        draft = self._create_order([(self.product_1, 5)], confirm=False)
        for order in (other, draft):
            with self.assertRaises(UserError):
                self._create_delivery(order)

    def test_common_products_are_merged(self):
        order_1 = self._create_order([(self.product_1, 10), (self.product_2, 4)])
        order_2 = self._create_order([(self.product_1, 15)])
        with Form(self.env['bulk.sale.delivery']) as form:
            form.partner_id = self.customer
            form.sale_order_ids.add(order_1)
            form.sale_order_ids.add(order_2)
            self.assertEqual(len(form.line_ids), 2)
        delivery = form.record
        self.assertNotEqual(delivery.name, 'New')
        self.assertRecordValues(delivery.line_ids.sorted(lambda line: line.product_id.id), [
            {'product_id': self.product_1.id, 'order_qty': 25, 'pending_qty': 25, 'delivered_qty': 25},
            {'product_id': self.product_2.id, 'order_qty': 4, 'pending_qty': 4, 'delivered_qty': 4},
        ])
        self.assertEqual(len(delivery.line_ids.sorted(lambda line: line.product_id.id)[0].detail_ids), 2)
        self.assertEqual(delivery.detail_ids.sale_order_id, order_1 | order_2)

    def test_removing_an_order_keeps_edited_quantities(self):
        order_1 = self._create_order([(self.product_1, 10)])
        order_2 = self._create_order([(self.product_1, 15)])
        delivery = self._create_delivery(order_1 | order_2)
        self._detail(delivery, order_1).delivered_qty = 3
        delivery.sale_order_ids = [Command.unlink(order_2.id)]
        self.assertRecordValues(delivery.line_ids, [{'order_qty': 10, 'pending_qty': 10, 'delivered_qty': 3}])

    def test_incoming_moves_are_ignored(self):
        """ks_aupl_custom links the GRN of job work orders to the same order lines."""
        order = self._create_order([(self.product_1, 10)])
        in_type = self.warehouse.in_type_id
        supplier = self.env.ref('stock.stock_location_suppliers')
        self.env['stock.picking'].create({
            'picking_type_id': in_type.id, 'location_id': supplier.id, 'location_dest_id': self.stock.id,
            'move_ids': [Command.create({
                'name': 'GRN', 'product_id': self.product_2.id, 'product_uom_qty': 10,
                'location_id': supplier.id, 'location_dest_id': self.stock.id,
                'sale_line_id': order.order_line.id})],
        }).action_confirm()
        delivery = self._create_delivery(order)
        self.assertEqual(delivery.line_ids.product_id, self.product_1)

    def test_other_unit_of_measure(self):
        order = self._create_order([(self.product_1, 2)], confirm=False)
        order.order_line.product_uom = self.env.ref('uom.product_uom_dozen')
        order.action_confirm()
        delivery = self._create_delivery(order)
        self.assertRecordValues(delivery.line_ids, [{'order_qty': 24, 'pending_qty': 24}])
        delivery.detail_ids.delivered_qty = 12
        delivery.action_deliver()
        self.assertEqual(delivery.detail_ids.delivered_qty, 12)
        self.assertEqual(order.order_line.qty_delivered, 1)

    # Delivery

    def test_full_delivery(self):
        order_1 = self._create_order([(self.product_1, 10), (self.product_2, 4)])
        order_2 = self._create_order([(self.product_1, 15)])
        delivery = self._create_delivery(order_1 | order_2)
        delivery.action_deliver()
        self.assertEqual(delivery.state, 'delivered')
        self.assertEqual(delivery.delivered_by_id, self.env.user)
        self.assertTrue(delivery.delivery_date)
        self.assertEqual(set((order_1 | order_2).picking_ids.mapped('state')), {'done'})
        self.assertEqual((order_1 | order_2).order_line.mapped('qty_delivered'), [10, 4, 15])
        self.assertEqual(delivery.picking_count, 2)
        with self.assertRaises(UserError):
            delivery.action_deliver()
        with self.assertRaises(UserError):
            delivery.unlink()
        with self.assertRaises(UserError):
            delivery.detail_ids[0].delivered_qty = 1

    def test_partial_delivery_and_backorder(self):
        order_1 = self._create_order([(self.product_1, 10), (self.product_2, 4)])
        order_2 = self._create_order([(self.product_1, 15)])
        delivery = self._create_delivery(order_1 | order_2)
        self._detail(delivery, order_1, self.product_1).delivered_qty = 6
        self._detail(delivery, order_1, self.product_2).delivered_qty = 0
        self._detail(delivery, order_2).delivered_qty = 0
        delivery.action_deliver()
        self.assertEqual(order_1.order_line.mapped('qty_delivered'), [6, 0])
        self.assertEqual(order_2.order_line.qty_delivered, 0)
        self.assertEqual(order_2.picking_ids.state, 'assigned', "An order without quantity is left untouched")
        self.assertEqual(delivery.picking_count, 1)

        second = self._create_delivery(order_1 | order_2)
        self.assertRecordValues(second.line_ids.sorted(lambda line: line.product_id.id), [
            {'order_qty': 25, 'pending_qty': 19}, {'order_qty': 4, 'pending_qty': 4}])
        second.action_deliver()
        self.assertEqual((order_1 | order_2).order_line.mapped('qty_delivered'), [10, 4, 15])

    def test_quantity_limits(self):
        order = self._create_order([(self.product_1, 10)])
        delivery = self._create_delivery(order)
        with self.assertRaises(ValidationError):
            delivery.detail_ids.delivered_qty = -1
        delivery.detail_ids.delivered_qty = 11
        with self.assertRaisesRegex(ValidationError, 'only 10'):
            delivery.action_deliver()
        delivery.detail_ids.delivered_qty = 0
        with self.assertRaises(UserError):
            delivery.action_deliver()

    def test_shortage_blocks_everything(self):
        order_1 = self._create_order([(self.product_2, 5)])
        order_2 = self._create_order([(self.product_1, 101)])
        delivery = self._create_delivery(order_1 | order_2)
        self.assertEqual(self._detail(delivery, order_2).delivered_qty, 100, "Only the reserved quantity is proposed")
        self._detail(delivery, order_2).delivered_qty = 101
        with self.assertRaisesRegex(UserError, 'not enough stock'), self.cr.savepoint():
            delivery.action_deliver()
        self.assertEqual(delivery.state, 'draft')
        self.assertNotIn('done', (order_1 | order_2).picking_ids.mapped('state'))

    def test_outdated_document(self):
        order_1 = self._create_order([(self.product_1, 10)])
        order_2 = self._create_order([(self.product_1, 5)])
        delivery = self._create_delivery(order_1 | order_2)
        order_1.picking_ids.button_validate()
        with self.assertRaisesRegex(UserError, 'Refresh'):
            delivery.action_deliver()
        delivery.action_refresh()
        self.assertEqual(delivery.sale_order_ids, order_2)
        delivery.action_deliver()
        self.assertEqual(delivery.state, 'delivered')

    def _lots(self, delivery, order):
        return {d.lot_id: d.delivered_qty for d in self._detail(delivery, order)}

    def _save_rows(self, delivery, commands):
        """Save like the form does, through the document."""
        delivery.line_ids = [Command.update(delivery.line_ids.id, {'detail_ids': commands})]

    def test_one_row_per_lot(self):
        order = self._create_order([(self.product_lot, 40)])
        delivery = self._create_delivery(order)
        self.assertEqual(self._lots(delivery, order), {self.lot_1: 30, self.lot_2: 10})
        self.assertRecordValues(delivery.line_ids, [{'order_qty': 40, 'pending_qty': 40, 'delivered_qty': 40}])
        row_1, row_2 = delivery.detail_ids
        # The first row to be saved exceeds the pending quantity until the second one is saved.
        self._save_rows(delivery, [
            Command.update(row_2.id, {'delivered_qty': 25}), Command.update(row_1.id, {'delivered_qty': 15})])
        delivery.action_deliver()
        self.assertEqual(
            {ml.lot_id: ml.quantity for ml in order.picking_ids.move_line_ids}, {self.lot_1: 15, self.lot_2: 25})
        self.assertEqual(order.order_line.qty_delivered, 40)

    def test_exchange_lots_between_orders(self):
        order_1 = self._create_order([(self.product_lot, 10)])
        order_2 = self._create_order([(self.product_lot, 20)])
        delivery = self._create_delivery(order_1 | order_2)
        self._detail(delivery, order_1).lot_id = self.lot_2
        delivery.action_deliver()
        self.assertEqual(order_1.picking_ids.move_line_ids.lot_id, self.lot_2)
        self.assertEqual(order_2.picking_ids.move_line_ids.lot_id, self.lot_1)

    def test_add_a_lot_in_the_form(self):
        order = self._create_order([(self.product_lot, 20)])
        delivery = self._create_delivery(order)
        with Form(delivery) as form, form.line_ids.edit(0) as line:
            with line.detail_ids.edit(0) as detail:
                detail.delivered_qty = 5
            with line.detail_ids.new() as detail:
                detail.sale_order_id = order
                self.assertEqual(detail.pending_qty, 20)
                detail.lot_id = self.lot_2
                detail.delivered_qty = 8
        self.assertEqual(self._lots(delivery, order), {self.lot_1: 5, self.lot_2: 8})
        self.assertRecordValues(delivery.line_ids, [{'order_qty': 20, 'pending_qty': 20, 'delivered_qty': 13}])
        delivery.action_deliver()
        self.assertEqual(order.order_line.qty_delivered, 13)
        self.assertEqual(self._get_backorder(order).move_ids.product_uom_qty, 7)

    def _get_backorder(self, order):
        return order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))

    def test_row_checks(self):
        order = self._create_order([(self.product_lot, 20)])
        delivery = self._create_delivery(order)
        row = {'move_id': order.picking_ids.move_ids.id, 'delivered_qty': 1}
        for lot in (self.lot_1, self.lot_2):  # same lot twice, then more than the pending quantity
            with self.assertRaises(ValidationError), self.cr.savepoint():
                self._save_rows(delivery, [Command.create({**row, 'lot_id': lot.id})])
        other_lot = self.env['stock.lot'].create({
            'name': 'X', 'product_id': self.product_1.id, 'company_id': self.env.company.id})
        with self.assertRaises(ValidationError):
            delivery.detail_ids.lot_id = other_lot
        delivery.detail_ids.lot_id = False
        with self.assertRaisesRegex(UserError, 'select the lot'):
            delivery.action_deliver()

    def test_lot_shortage(self):
        order = self._create_order([(self.product_lot, 40)])
        delivery = self._create_delivery(order)
        self._save_rows(delivery, [
            Command.delete(delivery.detail_ids[1].id), Command.update(delivery.detail_ids[0].id, {'delivered_qty': 40})])
        with self.assertRaisesRegex(UserError, 'lot L1'), self.cr.savepoint():
            delivery.action_deliver()

    def test_removed_order_rows_stay_empty(self):
        order_1 = self._create_order([(self.product_lot, 10)])
        order_2 = self._create_order([(self.product_lot, 10)])
        delivery = self._create_delivery(order_1 | order_2)
        self._save_rows(delivery, [Command.delete(self._detail(delivery, order_1).id)])
        self.assertEqual(self._detail(delivery, order_1).delivered_qty, 0)
        delivery.action_deliver()
        self.assertEqual(order_1.picking_ids.state, 'assigned')
        self.assertEqual(order_2.picking_ids.state, 'done')

    def test_refresh_checks_availability(self):
        order = self._create_order([(self.product_lot, 100), (self.product_1, 120)])
        order.picking_ids.do_unreserve()
        delivery = self._create_delivery(order)
        self.assertEqual(self._lots(delivery, order), {self.env['stock.lot']: 0})
        self.assertEqual(sum(delivery.line_ids.mapped('delivered_qty')), 0)
        delivery.action_refresh()
        self.assertEqual({d.lot_id: d.delivered_qty for d in self._detail(delivery, order, self.product_lot)},
                         {self.lot_1: 30, self.lot_2: 30})
        self.assertEqual(self._detail(delivery, order, self.product_1).delivered_qty, 100)
        lot_3 = self.env['stock.lot'].create({
            'name': 'L3', 'product_id': self.product_lot.id, 'company_id': self.env.company.id})
        self._add_stock(self.product_lot, 50, lot_3)
        delivery.action_refresh()
        self.assertEqual({d.lot_id: d.delivered_qty for d in self._detail(delivery, order, self.product_lot)},
                         {self.lot_1: 30, self.lot_2: 30, lot_3: 40})
        delivery.action_deliver()
        self.assertEqual(sum(order.order_line.mapped('qty_delivered')), 200)

    def test_serial_numbers(self):
        product = self.env["product.product"].create({"name": "Serial", "type": "product", "tracking": "serial"})
        serials = self.env['stock.lot'].create([
            {'name': f'SN{i}', 'product_id': product.id, 'company_id': self.env.company.id} for i in range(3)])
        for serial in serials:
            self._add_stock(product, 1, serial)
        order = self._create_order([(product, 3)])
        delivery = self._create_delivery(order)
        self.assertEqual(self._lots(delivery, order), dict.fromkeys(serials, 1))
        self._save_rows(delivery, [Command.update(delivery.detail_ids[0].id, {'delivered_qty': 0})])
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self._save_rows(delivery, [Command.update(delivery.detail_ids[1].id, {'delivered_qty': 2})])
        delivery.action_deliver()
        self.assertEqual(order.picking_ids.filtered(lambda p: p.state == 'done').move_line_ids.lot_id, serials[1:])

    def test_prepared_transfer_is_kept(self):
        order = self._create_order([(self.product_1, 10)])
        package = self.env['stock.quant.package'].create({'name': 'BOX-1'})
        order.picking_ids.move_line_ids.result_package_id = package
        self._create_delivery(order).action_deliver()
        self.assertEqual(order.picking_ids.move_line_ids.result_package_id, package)

    # Invoicing and states

    def test_single_invoice_and_done(self):
        order_1 = self._create_order([(self.product_1, 10)])
        order_2 = self._create_order([(self.product_1, 15)])
        delivery = self._create_delivery(order_1 | order_2)
        with self.assertRaises(UserError):
            delivery.action_create_invoice()
        delivery.action_deliver()
        delivery.action_create_invoice()
        invoice = delivery.invoice_ids
        self.assertEqual(len(invoice), 1)
        self.assertEqual(sum(invoice.invoice_line_ids.mapped('quantity')), 25)
        self.assertEqual(delivery.state, 'invoiced')
        with self.assertRaises(UserError):
            delivery.action_create_invoice()
        invoice.action_post()
        self.assertEqual(delivery.state, 'done')
        invoice.button_draft()
        self.assertEqual(delivery.state, 'invoiced')
        invoice.button_cancel()
        self.assertEqual(delivery.state, 'delivered')
        delivery.action_create_invoice()
        self.assertEqual(delivery.state, 'invoiced')

    def test_invoice_only_delivered_products(self):
        """Products invoiced on ordered quantities must also follow the delivered quantity."""
        (self.product_1 | self.product_2 | self.product_lot).invoice_policy = 'order'
        service = self.env['product.product'].create({
            'name': 'Packing', 'type': 'service', 'invoice_policy': 'order', 'taxes_id': False})
        order_1 = self._create_order([(self.product_1, 10), (self.product_2, 4), (service, 1)])
        order_2 = self._create_order([(self.product_1, 15), (self.product_lot, 40)])
        order_3 = self._create_order([(self.product_1, 5)])
        delivery = self._create_delivery(order_1 | order_2 | order_3)
        self._detail(delivery, order_1, self.product_1).delivered_qty = 6
        self._detail(delivery, order_1, self.product_2).delivered_qty = 0
        self._detail(delivery, order_3).delivered_qty = 0
        delivery.action_deliver()
        delivery.action_create_invoice()
        invoiced = {
            (line.sale_line_ids.order_id, line.product_id): line.quantity
            for line in delivery.invoice_ids.invoice_line_ids}
        self.assertEqual(invoiced, {
            (order_1, self.product_1): 6,
            (order_2, self.product_1): 15,
            (order_2, self.product_lot): 40,  # delivered from two lots, invoiced on one line
        })

        second = self._create_delivery(order_1)
        second.action_refresh()
        second.action_deliver()
        second.action_create_invoice()
        self.assertEqual(
            {line.product_id: line.quantity for line in second.invoice_ids.invoice_line_ids},
            {self.product_1: 4, self.product_2: 4})

    def test_earlier_deliveries_are_not_invoiced(self):
        order = self._create_order([(self.product_1, 10)])
        first = self._create_delivery(order)
        first.detail_ids.delivered_qty = 3
        first.action_deliver()
        second = self._create_delivery(order)
        second.action_refresh()
        second.action_deliver()
        second.action_create_invoice()
        self.assertEqual(second.invoice_ids.invoice_line_ids.quantity, 7)
        first.action_create_invoice()
        self.assertEqual(first.invoice_ids.invoice_line_ids.quantity, 3)

    def test_quantity_invoiced_in_advance(self):
        self.product_1.invoice_policy = 'order'
        order = self._create_order([(self.product_1, 10)])
        order._create_invoices()
        delivery = self._create_delivery(order)
        delivery.action_deliver()
        with self.assertRaisesRegex(UserError, 'already invoiced'):
            delivery.action_create_invoice()
        delivery.action_close()
        self.assertEqual(delivery.state, 'done')

    def test_invoice_in_unit_of_the_order(self):
        order = self._create_order([(self.product_1, 2)], confirm=False)
        order.order_line.product_uom = self.env.ref('uom.product_uom_dozen')
        order.action_confirm()
        delivery = self._create_delivery(order)
        delivery.detail_ids.delivered_qty = 12
        delivery.action_deliver()
        delivery.action_create_invoice()
        self.assertEqual(delivery.invoice_ids.invoice_line_ids.quantity, 1)

    def test_invoice_per_order_and_deleted_invoices(self):
        orders = self._create_order([(self.product_1, 10)]) | self._create_order([(self.product_1, 15)])
        delivery = self._create_delivery(orders, single_invoice=False)
        delivery.action_deliver()
        delivery.action_create_invoice()
        self.assertEqual(len(delivery.invoice_ids), 2)
        delivery.invoice_ids[0].action_post()
        self.assertEqual(delivery.state, 'invoiced')
        draft = delivery.invoice_ids.filtered(lambda m: m.state == 'draft')
        draft.unlink()
        self.assertEqual(delivery.state, 'done')

    def test_deleted_only_invoice(self):
        delivery = self._create_delivery(self._create_order([(self.product_1, 10)]))
        delivery.action_deliver()
        delivery.action_create_invoice()
        delivery.invoice_ids.unlink()
        self.assertEqual(delivery.state, 'delivered')

    def test_close_without_invoice(self):
        self.product_1.invoice_policy = 'order'
        order = self._create_order([(self.product_1, 10)])
        delivery = self._create_delivery(order)
        delivery.action_deliver()
        with self.assertRaises(UserError):
            delivery.action_close()
        order._create_invoices()
        delivery.action_close()
        self.assertEqual(delivery.state, 'done')

    def test_cancel_and_reset(self):
        delivery = self._create_delivery(self._create_order([(self.product_1, 10)]))
        delivery.action_cancel()
        self.assertEqual(delivery.state, 'cancel')
        delivery.action_draft()
        self.assertEqual(delivery.state, 'draft')
        delivery.action_deliver()
        with self.assertRaises(UserError):
            delivery.action_cancel()

    # Access rights

    def test_access_rights(self):
        order = self._create_order([(self.product_1, 10)])
        company = {'company_id': self.env.company.id, 'company_ids': [Command.set(self.env.company.ids)]}
        group = 'aupl_bulk_sales_order_deliver.group_bulk_delivery_user'
        user = new_test_user(self.env, 'bulk_user', groups=group, **company)
        billing = new_test_user(self.env, 'bulk_billing', groups='account.group_account_invoice', **company)
        employee = new_test_user(self.env, 'bulk_employee', groups='base.group_user', **company)

        delivery = self._create_delivery(self.env['sale.order']).with_user(user)
        delivery = delivery.create({'partner_id': self.customer.id, 'sale_order_ids': [Command.set(order.ids)]})
        with self.assertRaises(AccessError):
            delivery.with_user(employee).read(['name'])
        with self.assertRaises(AccessError):
            delivery.unlink()
        delivery.action_deliver()
        with self.assertRaises(AccessError):
            delivery.action_create_invoice()
        with self.assertRaises(AccessError):
            delivery.action_close()
        delivery.with_user(billing).action_create_invoice()
        self.assertEqual(delivery.state, 'invoiced')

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
        for quantity in (11, -1):
            with self.assertRaises(ValidationError):
                delivery.detail_ids.delivered_qty = quantity
        delivery.detail_ids.delivered_qty = 0
        with self.assertRaises(UserError):
            delivery.action_deliver()

    def test_shortage_blocks_everything(self):
        order_1 = self._create_order([(self.product_2, 5)])
        order_2 = self._create_order([(self.product_1, 101)])
        delivery = self._create_delivery(order_1 | order_2)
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

    def test_chosen_lots(self):
        order_1 = self._create_order([(self.product_lot, 10)])
        order_2 = self._create_order([(self.product_lot, 25)])
        delivery = self._create_delivery(order_1 | order_2)
        self.assertEqual(self._detail(delivery, order_1).lot_ids, self.lot_1, "Lots come from the transfer")
        self._detail(delivery, order_1).lot_ids = self.lot_2
        self._detail(delivery, order_2).lot_ids = self.lot_1
        delivery.action_deliver()
        self.assertEqual(order_1.picking_ids.move_line_ids.lot_id, self.lot_2)
        self.assertEqual(order_2.picking_ids.move_line_ids.lot_id, self.lot_1)

    def test_lot_shortage_and_wrong_lot(self):
        order = self._create_order([(self.product_lot, 40)])
        delivery = self._create_delivery(order)
        delivery.detail_ids.lot_ids = self.lot_1
        with self.assertRaisesRegex(UserError, 'not enough stock'), self.cr.savepoint():
            delivery.action_deliver()
        delivery.detail_ids.lot_ids = False
        delivery.action_deliver()
        self.assertEqual(delivery.detail_ids.lot_ids, self.lot_1 | self.lot_2)
        other_lot = self.env['stock.lot'].create({
            'name': 'X', 'product_id': self.product_1.id, 'company_id': self.env.company.id})
        order = self._create_order([(self.product_lot, 1)])
        with self.assertRaises(ValidationError):
            self._create_delivery(order).detail_ids.lot_ids = other_lot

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

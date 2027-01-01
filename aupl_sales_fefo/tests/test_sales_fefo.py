from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestSalesFefo(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env, 'fefo_user', groups='aupl_bulk_sales_order_deliver.group_bulk_delivery_user')
        cls.manager = new_test_user(
            cls.env, 'fefo_manager', groups='aupl_bulk_sales_order_deliver.group_bulk_delivery_user,'
                                            'aupl_sales_fefo.group_allow_non_fefo_delivery')
        cls.stock = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id
        cls.customer, cls.other_customer = cls.env['res.partner'].create([
            {'name': 'Customer'}, {'name': 'Other Customer'}])
        cls.product_1, cls.product_2 = cls.env['product.product'].create([
            {'name': name, 'type': 'product'} for name in ('Cap', 'Bottle')])
        cls.material = cls.env['product.product'].create({'name': 'Customer Material', 'type': 'product'})
        cls.product_2.linked_sfg_id = cls.material.product_tmpl_id
        for product in (cls.product_1, cls.product_2):
            cls.env['stock.quant']._update_available_quantity(product, cls.stock, 100)

    def _create_order(self, days, products=None, partner=None, qty=10):
        """Confirmed order to dispatch in this number of days, None for no date."""
        date = days is not None and fields.Date.today() + timedelta(days=days)
        order = self.env['sale.order'].create({
            'partner_id': (partner or self.customer).id,
            'order_line': [Command.create({
                'product_id': product.id, 'product_uom_qty': qty, 'do_schedule_date': date,
            }) for product in products or self.product_1],
        })
        order.action_confirm()
        return order

    def _validate(self, orders, user=None):
        pickings = orders.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        return pickings.with_user(user or self.user).button_validate()

    def _bulk_deliver(self, orders, user=None, quantities=None):
        delivery = self.env['bulk.sale.delivery'].with_user(user or self.user).create({
            'partner_id': self.customer.id, 'sale_order_ids': [Command.set(orders.ids)]})
        for order, quantity in (quantities or {}).items():
            delivery.detail_ids.filtered(lambda d: d.sale_order_id == order).delivered_qty = quantity
        delivery.action_deliver()
        return delivery

    def assertDelivered(self, orders):
        self.assertEqual(set(orders.picking_ids.mapped('state')), {'done'})

    # Direct transfer

    def test_direct_order(self):
        late, early = self._create_order(5), self._create_order(2, partner=self.other_customer)
        with self.assertRaisesRegex(ValidationError, early.name):
            self._validate(late)
        self.assertEqual(late.picking_ids.state, 'assigned')
        self._validate(early)
        self._validate(late)
        self.assertDelivered(early | late)

    def test_same_date_other_product_and_no_date(self):
        self._create_order(2, products=self.product_2)
        self._create_order(None)
        self._create_order(5)
        order = self._create_order(5)
        self._validate(order)
        no_date = self._create_order(None)
        self._validate(no_date)
        self.assertDelivered(order | no_date)

    def test_cancelled_order_does_not_block(self):
        early, late = self._create_order(2), self._create_order(5)
        early._action_cancel()
        self._validate(late)
        self.assertDelivered(late)

    def test_unavailable_order_blocks(self):
        early, late = self._create_order(2, qty=500), self._create_order(5)
        early.picking_ids.do_unreserve()
        late.picking_ids.action_assign()
        with self.assertRaises(ValidationError):
            self._validate(late)

    def test_partial_early_delivery_blocks(self):
        early, late = self._create_order(2), self._create_order(5)
        early.picking_ids.move_ids.quantity = 4
        early.picking_ids.with_context(skip_backorder=True).button_validate()
        with self.assertRaisesRegex(ValidationError, '6 Units'):
            self._validate(late)
        self._validate(early)
        self._validate(late)
        self.assertDelivered(early | late)

    def test_only_picked_products_are_checked(self):
        self._create_order(2)
        late = self._create_order(5, products=self.product_1 | self.product_2)
        late.picking_ids.move_ids.filtered(lambda m: m.product_id == self.product_2).picked = True
        late.picking_ids.with_user(self.user).with_context(skip_backorder=True).button_validate()
        self.assertEqual(late.order_line.mapped('qty_delivered'), [0, 10])

    def test_several_transfers_together(self):
        early, middle, late = self._create_order(2), self._create_order(3), self._create_order(5)
        with self.assertRaisesRegex(ValidationError, middle.name):
            self._validate(late | early)
        self._validate(late | middle | early)
        self.assertDelivered(early | middle | late)

    def test_group_can_deliver_out_of_order(self):
        early, late, later = self._create_order(2), self._create_order(5), self._create_order(6)
        self._validate(late, user=self.manager)
        self._bulk_deliver(later, user=self.manager)
        self.assertDelivered(late | later)
        self.assertEqual(early.picking_ids.state, 'assigned')

    def test_return_and_receipt_are_not_checked(self):
        done = self._create_order(5)
        self._validate(done)
        self._create_order(2)
        wizard = self.env['stock.return.picking'].with_context(
            active_id=done.picking_ids.id, active_model='stock.picking').create({})
        picking = self.env['stock.picking'].browse(wizard._create_returns()[0])
        picking.move_ids.quantity = 10
        picking.with_user(self.user).button_validate()
        self.assertEqual(picking.state, 'done')

    def test_merged_transfer(self):
        if 'merge.picking' not in self.env:
            self.skipTest('merge_picking_orders is not installed')
        orders = first, second, third = [self._create_order(days) for days in (2, 8, 9)]
        middle = self._create_order(5)
        pickings = self.env['stock.picking'].union(*(order.picking_ids for order in orders))
        wizard = self.env['merge.picking'].create({'merge_picking_ids': [Command.set(pickings.ids)]})
        merged = self.env['stock.picking'].browse(wizard.action_merge()['res_id'])
        merged.action_assign()
        with self.assertRaisesRegex(ValidationError, middle.name):
            merged.with_user(self.user).button_validate()
        with self.assertRaisesRegex(ValidationError, ', '.join(o.name for o in orders)):
            self._validate(middle)
        self._validate(middle, user=self.manager)
        merged.with_user(self.user).button_validate()
        self.assertEqual(merged.state, 'done')

    # Job Work: GRN

    def _create_job_work_order(self, days=5, grn=True, destination=None):
        """Job Work order with its GRN, like the confirmation of ks_aupl_custom creates it."""
        order = self._create_order(days, products=self.product_2)
        order.job_type = 'job_work'
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'incoming'), ('company_id', '=', self.env.company.id)], limit=1)
        locations = {
            'location_id': self.env.ref('stock.stock_location_suppliers').id,
            'location_dest_id': (destination or self.stock).id,
        }
        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id, 'partner_id': self.customer.id, 'origin': order.name, **locations,
            'move_ids': [Command.create({
                'name': self.material.name, 'product_id': self.material.id, 'product_uom_qty': 10,
                'sale_line_id': grn and order.order_line.id, **locations})],
        })
        picking.action_confirm()
        return order, picking

    def _receive(self, picking, quantity=10):
        picking.move_ids.quantity = quantity
        picking.with_context(skip_backorder=True).button_validate()
        self.assertEqual(picking.state, 'done')

    def _get_delivery(self, order):
        return order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')

    def test_job_work_grn(self):
        order, grn = self._create_job_work_order()
        delivery = self._get_delivery(order)
        for user in (self.user, self.manager):
            with self.assertRaisesRegex(ValidationError, grn.name):
                delivery.with_user(user).button_validate()
            with self.assertRaisesRegex(ValidationError, grn.name):
                self._bulk_deliver(order, user=user)
        self._receive(grn, quantity=4)
        self._bulk_deliver(order)
        self.assertEqual(delivery.state, 'done')

    def _set_three_steps(self):
        warehouse = self.stock.warehouse_id
        warehouse.reception_steps = 'three_steps'
        return warehouse.wh_input_stock_loc_id

    def _get_grn_step(self, grn, step):
        """Receipt (0), quality check (1) or stock (2) transfer."""
        moves = grn.move_ids
        for _step in range(step):
            moves = moves.move_dest_ids
        return moves.picking_id.filtered(lambda p: p.state not in ('done', 'cancel'))

    def test_job_work_three_transfers(self):
        order, grn = self._create_job_work_order(destination=self._set_three_steps())
        delivery = self._get_delivery(order)
        for step in range(3):
            transfer = self._get_grn_step(grn, step)
            self.assertEqual(len(transfer), 1)
            for user in (self.user, self.manager):
                with self.assertRaisesRegex(ValidationError, transfer.name):
                    delivery.with_user(user).button_validate()
                with self.assertRaisesRegex(ValidationError, transfer.name):
                    self._bulk_deliver(order, user=user)
            self._receive(transfer, quantity=4)
        self._bulk_deliver(order)
        self.assertEqual(delivery.state, 'done')

    def test_job_work_material_on_hold(self):
        order, grn = self._create_job_work_order(destination=self._set_three_steps())
        self._receive(grn)
        self._receive(self._get_grn_step(grn, 1))
        transfer = self._get_grn_step(grn, 2)
        hold = self.env['stock.location'].create({
            'name': 'Hold', 'location_id': self.stock.warehouse_id.view_location_id.id, 'is_hold_location': True})
        transfer.location_dest_id = hold
        transfer.move_ids.location_dest_id = hold
        transfer.move_line_ids.location_dest_id = hold
        self._receive(transfer)
        with self.assertRaisesRegex(ValidationError, 'did not reach the stock'):
            self._get_delivery(order).with_user(self.user).button_validate()
        release = self.env['stock.picking'].create({
            'picking_type_id': self.stock.warehouse_id.int_type_id.id, 'origin': order.name,
            'location_id': hold.id, 'location_dest_id': self.stock.id,
            'move_ids': [Command.create({
                'name': self.material.name, 'product_id': self.material.id, 'product_uom_qty': 10,
                'location_id': hold.id, 'location_dest_id': self.stock.id})],
        })
        release.action_confirm()
        self._receive(release)
        self._get_delivery(order).with_user(self.user).button_validate()
        self.assertEqual(self._get_delivery(order).state, 'done')

    def test_job_work_merged_receipt_three_transfers(self):
        if 'merge.picking' not in self.env:
            self.skipTest('merge_picking_orders is not installed')
        location = self._set_three_steps()
        (order_1, grn_1), (order_2, grn_2) = [
            self._create_job_work_order(destination=location) for _i in range(2)]
        wizard = self.env['merge.picking'].create({'merge_picking_ids': [Command.set((grn_1 | grn_2).ids)]})
        merged = self.env['stock.picking'].browse(wizard.action_merge()['res_id'])
        deliveries = self._get_delivery(order_1) | self._get_delivery(order_2)
        for step in range(3):
            transfer = self._get_grn_step(merged, step)
            for delivery in deliveries:
                with self.assertRaisesRegex(ValidationError, transfer.name):
                    delivery.with_user(self.user).button_validate()
            self._receive(transfer, quantity=20)
        deliveries.with_user(self.user).button_validate()
        self.assertEqual(set(deliveries.mapped('state')), {'done'})

    def test_job_work_cancelled_grn(self):
        order, grn = self._create_job_work_order()
        grn.action_cancel()
        with self.assertRaisesRegex(ValidationError, 'no GRN found'):
            self._get_delivery(order).with_user(self.user).button_validate()

    def test_job_work_grn_created_by_hand(self):
        order, grn = self._create_job_work_order(grn=False)
        with self.assertRaises(ValidationError):
            self._get_delivery(order).with_user(self.user).button_validate()
        self._receive(grn)
        self._get_delivery(order).with_user(self.user).button_validate()
        self.assertEqual(self._get_delivery(order).state, 'done')

    def test_job_work_merged_grn(self):
        if 'merge.picking' not in self.env:
            self.skipTest('merge_picking_orders is not installed')
        (order_1, grn_1), (order_2, grn_2) = self._create_job_work_order(), self._create_job_work_order()
        wizard = self.env['merge.picking'].create({'merge_picking_ids': [Command.set((grn_1 | grn_2).ids)]})
        merged = self.env['stock.picking'].browse(wizard.action_merge()['res_id'])
        deliveries = self._get_delivery(order_1) | self._get_delivery(order_2)
        with self.assertRaises(ValidationError):
            deliveries.with_user(self.user).button_validate()
        self._receive(merged, quantity=20)
        deliveries.with_user(self.user).button_validate()
        self.assertEqual(set(deliveries.mapped('state')), {'done'})

    def test_material_returned_to_customer_is_not_checked(self):
        _early, early_grn = self._create_job_work_order(2)
        _late, late_grn = self._create_job_work_order(5)
        returns = self.env['stock.picking']
        for grn in (early_grn, late_grn):
            self._receive(grn)
            wizard = self.env['stock.return.picking'].with_context(
                active_id=grn.id, active_model='stock.picking').create({})
            returns |= returns.browse(wizard._create_returns()[0])
        late_return = returns[1]
        self.assertEqual(late_return.picking_type_code, 'outgoing')
        self.assertTrue(late_return.move_ids.sale_line_id)
        late_return.move_ids.quantity = 10
        late_return.with_user(self.user).button_validate()
        self.assertEqual(late_return.state, 'done')

    # Bulk Sales Order Deliver

    def test_bulk_order(self):
        early, late = self._create_order(2, partner=self.other_customer), self._create_order(5)
        with self.assertRaisesRegex(ValidationError, early.name):
            self._bulk_deliver(late)
        self._validate(early)
        self.assertEqual(self._bulk_deliver(late).delivery_state, 'delivered')
        self.assertDelivered(late)

    def test_bulk_orders_together(self):
        # Crossed dates: neither transfer could be validated before the other one.
        order_1, order_2 = self._create_order(2, products=self.product_1 | self.product_2), self._create_order(
            5, products=self.product_1 | self.product_2)
        order_1.order_line[1].do_schedule_date = fields.Date.today() + timedelta(days=9)
        self._bulk_deliver(order_1 | order_2)
        self.assertDelivered(order_1 | order_2)

    def test_bulk_partial_early_order(self):
        early, late = self._create_order(2), self._create_order(5)
        with self.assertRaisesRegex(ValidationError, '7 Units'):
            self._bulk_deliver(early | late, quantities={early: 3})
        self._bulk_deliver(early | late, quantities={late: 3})
        self.assertDelivered(early)

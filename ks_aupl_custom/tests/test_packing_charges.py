# -*- coding: utf-8 -*-

from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPackingCharges(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.packing_product = cls.env.ref('ks_aupl_custom.product_product_packing_charge')
        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Packing Customer',
            'customer_rank': 1,
        })

        def _make_product(name):
            return cls.env['product.product'].create({
                'name': name,
                'detailed_type': 'product',
                'sale_ok': True,
                'is_fg': True,
                'aupl_product_type': 'job_work',
                'list_price': 10.0,
            })

        cls.product_a = _make_product('Test JW Product A')
        cls.product_b = _make_product('Test JW Product B')

        cls.env['packing.charges'].create([{
            'customer_id': cls.partner.id,
            'product_id': cls.product_a.product_tmpl_id.id,
            'packing_unit_price': 0.25,
        }, {
            'customer_id': cls.partner.id,
            'product_id': cls.product_b.product_tmpl_id.id,
            'packing_unit_price': 0.50,
        }])

        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'job_type': 'job_work',
            'order_line': [
                (0, 0, {'product_id': cls.product_a.id, 'product_uom_qty': 100, 'price_unit': 10.0}),
                (0, 0, {'product_id': cls.product_b.id, 'product_uom_qty': 200, 'price_unit': 20.0}),
            ],
        })
        cls.line_a = cls.order.order_line.filtered(lambda l: l.product_id == cls.product_a)
        cls.line_b = cls.order.order_line.filtered(lambda l: l.product_id == cls.product_b)

    def _open_wizard(self, order=None):
        order = order or self.order
        Wizard = self.env['sale.packing.charge.wizard'].with_context(default_sale_order_id=order.id)
        return Wizard.create(Wizard.default_get(['sale_order_id', 'line_ids']))

    def _packing_lines(self, order=None):
        order = order or self.order
        return order.order_line.filtered(lambda l: l.product_id == self.packing_product)

    def test_01_default_get_prefills_lines(self):
        wizard = self._open_wizard()
        self.assertEqual(len(wizard.line_ids), 2)
        row_a = wizard.line_ids.filtered(lambda l: l.product_id == self.product_a)
        row_b = wizard.line_ids.filtered(lambda l: l.product_id == self.product_b)
        self.assertEqual(row_a.sale_line_id, self.line_a)
        self.assertEqual(row_b.sale_line_id, self.line_b)
        self.assertAlmostEqual(row_a.qty, 100.0)
        self.assertAlmostEqual(row_b.qty, 200.0)
        self.assertAlmostEqual(row_a.unit_price, 0.25)
        self.assertAlmostEqual(row_b.unit_price, 0.50)

    def test_02_apply_creates_one_packing_line_per_product(self):
        wizard = self._open_wizard()
        wizard.action_apply()
        packing_lines = self._packing_lines()
        self.assertEqual(len(packing_lines), 2)
        pl_a = packing_lines.filtered(lambda l: l.packing_for_line_id == self.line_a)
        pl_b = packing_lines.filtered(lambda l: l.packing_for_line_id == self.line_b)
        self.assertEqual(len(pl_a), 1)
        self.assertEqual(len(pl_b), 1)
        self.assertAlmostEqual(pl_a.price_unit, 0.25)
        self.assertAlmostEqual(pl_a.product_uom_qty, 100.0)
        self.assertAlmostEqual(pl_b.price_unit, 0.50)
        self.assertAlmostEqual(pl_b.product_uom_qty, 200.0)
        self.assertIn(self.product_a.display_name, pl_a.name)

    def test_03_apply_is_idempotent_and_updates_prices(self):
        wizard = self._open_wizard()
        wizard.action_apply()
        wizard = self._open_wizard()
        row_a = wizard.line_ids.filtered(lambda l: l.product_id == self.product_a)
        row_a.unit_price = 0.75
        wizard.action_apply()
        packing_lines = self._packing_lines()
        self.assertEqual(len(packing_lines), 2)
        pl_a = packing_lines.filtered(lambda l: l.packing_for_line_id == self.line_a)
        self.assertAlmostEqual(pl_a.price_unit, 0.75)

    def test_04_packing_line_sequence_follows_product_line(self):
        wizard = self._open_wizard()
        wizard.action_apply()
        sorted_lines = self.order.order_line.sorted(lambda l: (l.sequence, l.id))
        ordered_products = [l.product_id for l in sorted_lines]
        for product in (self.product_a, self.product_b):
            idx = ordered_products.index(product)
            self.assertEqual(ordered_products[idx + 1], self.packing_product)

    def test_05_qty_sync_on_write(self):
        wizard = self._open_wizard()
        wizard.action_apply()
        self.line_a.write({'product_uom_qty': 500})
        pl_a = self._packing_lines().filtered(lambda l: l.packing_for_line_id == self.line_a)
        self.assertAlmostEqual(pl_a.product_uom_qty, 500.0)

    def test_06_price_survives_qty_sync(self):
        wizard = self._open_wizard()
        wizard.action_apply()
        self.line_a.write({'product_uom_qty': 500})
        pl_a = self._packing_lines().filtered(lambda l: l.packing_for_line_id == self.line_a)
        self.assertAlmostEqual(pl_a.price_unit, 0.25)

    def test_07_packing_line_deleted_with_product_line(self):
        wizard = self._open_wizard()
        wizard.action_apply()
        pl_b = self._packing_lines().filtered(lambda l: l.packing_for_line_id == self.line_b)
        self.line_b.unlink()
        self.assertFalse(pl_b.exists())

    def test_08_apply_removes_legacy_unlinked_packing_line(self):
        self.env['sale.order.line'].create({
            'order_id': self.order.id,
            'product_id': self.packing_product.id,
            'name': 'Packing Charges',
            'price_unit': 999.0,
            'product_uom_qty': 1,
        })
        wizard = self._open_wizard()
        wizard.action_apply()
        packing_lines = self._packing_lines()
        self.assertEqual(len(packing_lines), 2)
        self.assertFalse(packing_lines.filtered(lambda l: l.price_unit == 999.0))

    def test_09_update_on_product_writes_master_and_posts_chatter(self):
        wizard = self._open_wizard()
        row_a = wizard.line_ids.filtered(lambda l: l.product_id == self.product_a)
        row_a.unit_price = 1.25
        wizard.action_update_product_and_apply()
        master = self.env['packing.charges'].search([
            ('customer_id', '=', self.partner.id),
            ('product_id', '=', self.product_a.product_tmpl_id.id)], limit=1)
        self.assertAlmostEqual(master.packing_unit_price, 1.25)
        note = self.product_a.product_tmpl_id.message_ids.filtered(
            lambda m: 'Packing charge' in (m.body or '') and '1.25' in (m.body or ''))
        self.assertTrue(note)
        self.assertIn(self.order.name, note[0].body)

    def test_10_update_on_product_creates_master_record(self):
        product_c = self.env['product.product'].create({
            'name': 'Test JW Product C',
            'detailed_type': 'product',
            'sale_ok': True,
            'is_fg': True,
            'aupl_product_type': 'job_work',
            'list_price': 30.0,
        })
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'job_type': 'job_work',
            'order_line': [
                (0, 0, {'product_id': product_c.id, 'product_uom_qty': 50, 'price_unit': 30.0}),
            ],
        })
        wizard = self._open_wizard(order)
        row_c = wizard.line_ids.filtered(lambda l: l.product_id == product_c)
        self.assertAlmostEqual(row_c.unit_price, 0.0)
        row_c.unit_price = 2.0
        wizard.action_update_product_and_apply()
        master = self.env['packing.charges'].search([
            ('customer_id', '=', self.partner.id),
            ('product_id', '=', product_c.product_tmpl_id.id)], limit=1)
        self.assertTrue(master)
        self.assertAlmostEqual(master.packing_unit_price, 2.0)

# -*- coding: utf-8 -*-
"""Tests for imex_inventory_report with warehouse filter, UoM merge, and scrap exclusion."""

from datetime import date, timedelta

from odoo.tests.common import TransactionCase
from odoo import fields


class TestImexInventoryReport(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # Warehouses
        cls.warehouse_a = cls.env["stock.warehouse"].create({
            "name": "Test Warehouse A",
            "code": "TWA",
        })
        cls.warehouse_b = cls.env["stock.warehouse"].create({
            "name": "Test Warehouse B",
            "code": "TWB",
        })

        cls.location_stock_a = cls.warehouse_a.lot_stock_id
        cls.location_stock_b = cls.warehouse_b.lot_stock_id
        cls.location_customer = cls.env.ref("stock.stock_location_customers")
        cls.location_supplier = cls.env.ref("stock.stock_location_suppliers")

        # Product
        cls.product = cls.env["product.product"].create({
            "name": "Test Product",
            "type": "product",
            "categ_id": cls.env.ref("product.product_category_all").id,
        })

        # Date range covering today
        cls.date_from = date.today() - timedelta(days=7)
        cls.date_to = date.today() + timedelta(days=7)

    def _create_receipt(self, warehouse, product, qty):
        """Create and validate a receipt into the warehouse stock location."""
        picking_type_in = warehouse.in_type_id
        picking = self.env["stock.picking"].create({
            "picking_type_id": picking_type_in.id,
            "location_id": self.location_supplier.id,
            "location_dest_id": warehouse.lot_stock_id.id,
            "move_ids_without_package": [(0, 0, {
                "name": product.name,
                "product_id": product.id,
                "product_uom_qty": qty,
                "product_uom": product.uom_id.id,
                "location_id": self.location_supplier.id,
                "location_dest_id": warehouse.lot_stock_id.id,
            })],
        })
        picking.action_confirm()
        picking.action_assign()
        for move_line in picking.move_line_ids:
            move_line.quantity = qty
        picking.button_validate()
        return picking

    def _create_delivery(self, warehouse, product, qty):
        """Create and validate a delivery out of the warehouse stock location.

        Stock must already exist in the warehouse.
        """
        picking_type_out = warehouse.out_type_id
        picking = self.env["stock.picking"].create({
            "picking_type_id": picking_type_out.id,
            "location_id": warehouse.lot_stock_id.id,
            "location_dest_id": self.location_customer.id,
            "move_ids_without_package": [(0, 0, {
                "name": product.name,
                "product_id": product.id,
                "product_uom_qty": qty,
                "product_uom": product.uom_id.id,
                "location_id": warehouse.lot_stock_id.id,
                "location_dest_id": self.location_customer.id,
            })],
        })
        picking.action_confirm()
        picking.action_assign()
        for move_line in picking.move_line_ids:
            move_line.quantity = qty
        picking.button_validate()
        return picking

    def _run_report(self, warehouse=None, location=None, exclude_scrap_reject=False):
        """Run the report wizard and return the report records."""
        wizard_vals = {
            "date_from": self.date_from,
            "date_to": self.date_to,
            "warehouse_id": warehouse.id if warehouse else False,
            "location_id": location.id if location else False,
            "is_groupby_location": True,
            "exclude_scrap_reject": exclude_scrap_reject,
        }
        wizard = self.env["imex.inventory.report.wizard"].create(wizard_vals)
        self.env["imex.inventory.report"].init_results(wizard)
        return self.env["imex.inventory.report"].search([
            ("product_id", "=", self.product.id)
        ])

    # -------------------------------------------------------------------------
    # Test Cases
    # -------------------------------------------------------------------------

    def test_report_warehouse_a_only(self):
        """Receipt in Warehouse A should appear only in A's report."""
        self._create_receipt(self.warehouse_a, self.product, 100)

        lines = self._run_report(warehouse=self.warehouse_a)
        self.assertEqual(len(lines), 1, "Expected one report line for Warehouse A")
        self.assertAlmostEqual(lines.initial, 0.0, places=2, msg="Opening should be 0")
        self.assertAlmostEqual(lines.product_in, 100.0, places=2, msg="Incoming should be 100")
        self.assertAlmostEqual(lines.product_out, 0.0, places=2, msg="Outgoing should be 0")
        self.assertAlmostEqual(lines.balance, 100.0, places=2, msg="Balance should be 100")

    def test_report_warehouse_b_excludes_a(self):
        """Receipt in Warehouse A must NOT appear in Warehouse B report."""
        self._create_receipt(self.warehouse_a, self.product, 100)

        lines = self._run_report(warehouse=self.warehouse_b)
        self.assertFalse(lines, "Warehouse B report should be empty when stock is only in A")

    def test_report_two_warehouses_isolated(self):
        """Stock in separate warehouses should not mix."""
        self._create_receipt(self.warehouse_a, self.product, 100)
        self._create_receipt(self.warehouse_b, self.product, 200)

        lines_a = self._run_report(warehouse=self.warehouse_a)
        self.assertEqual(len(lines_a), 1, "Expected one line for Warehouse A")
        self.assertEqual(lines_a.location, self.location_stock_a,
                         "Warehouse A report should show A's stock location")
        self.assertAlmostEqual(lines_a.balance, 100.0, places=2)

        lines_b = self._run_report(warehouse=self.warehouse_b)
        self.assertEqual(len(lines_b), 1, "Expected one line for Warehouse B")
        self.assertEqual(lines_b.location, self.location_stock_b,
                         "Warehouse B report should show B's stock location")
        self.assertAlmostEqual(lines_b.balance, 200.0, places=2)

    def test_report_with_location_overrides_warehouse(self):
        """Selecting a specific location within a warehouse should narrow the report."""
        self._create_receipt(self.warehouse_a, self.product, 100)

        lines = self._run_report(warehouse=self.warehouse_a, location=self.location_stock_a)
        self.assertEqual(len(lines), 1)
        self.assertAlmostEqual(lines.balance, 100.0, places=2)

    def test_report_no_filter_includes_all_internal(self):
        """Without warehouse or location, report should include all internal locations."""
        self._create_receipt(self.warehouse_a, self.product, 100)
        self._create_receipt(self.warehouse_b, self.product, 200)

        lines = self._run_report()
        # Should return 2 lines (one per location) because is_groupby_location=True
        self.assertEqual(len(lines), 2, "Expected two lines when grouping by location")
        total_balance = sum(lines.mapped("balance"))
        self.assertAlmostEqual(total_balance, 300.0, places=2, msg="Total balance should be 300")

    def test_report_incoming_and_outgoing(self):
        """Verify incoming and outgoing are computed correctly."""
        # First receive stock, then deliver part of it
        self._create_receipt(self.warehouse_a, self.product, 100)
        self._create_delivery(self.warehouse_a, self.product, 30)

        lines = self._run_report(warehouse=self.warehouse_a)
        self.assertEqual(len(lines), 1)
        self.assertAlmostEqual(lines.initial, 0.0, places=2)
        self.assertAlmostEqual(lines.product_in, 100.0, places=2)
        self.assertAlmostEqual(lines.product_out, 30.0, places=2)
        self.assertAlmostEqual(lines.balance, 70.0, places=2)

    def test_report_opening_balance(self):
        """Moves before date_from should contribute to opening balance only."""
        # Create a receipt today (inside date range)
        self._create_receipt(self.warehouse_a, self.product, 100)

        # Run report with date_from in the future so today's move is BEFORE date_from
        future_date = date.today() + timedelta(days=7)
        wizard = self.env["imex.inventory.report.wizard"].create({
            "date_from": future_date,
            "date_to": future_date + timedelta(days=1),
            "warehouse_id": self.warehouse_a.id,
            "is_groupby_location": True,
        })
        self.env["imex.inventory.report"].init_results(wizard)
        lines = self.env["imex.inventory.report"].search([
            ("product_id", "=", self.product.id)
        ])

        self.assertEqual(len(lines), 1)
        self.assertAlmostEqual(lines.initial, 100.0, places=2, msg="Opening should contain the past move")
        self.assertAlmostEqual(lines.product_in, 0.0, places=2, msg="Incoming should be 0")
        self.assertAlmostEqual(lines.balance, 100.0, places=2)

    def test_report_merges_uom_lines(self):
        """Product with moves in different UoMs should merge into one line in default UoM."""
        uom_kg = self.env.ref("uom.product_uom_kgm")
        uom_g = self.env.ref("uom.product_uom_gram")

        product_kg = self.env["product.product"].create({
            "name": "Test Product KG",
            "type": "product",
            "uom_id": uom_kg.id,
            "uom_po_id": uom_kg.id,
            "categ_id": self.env.ref("product.product_category_all").id,
        })

        # Receipt 1: 100 kg (default UoM)
        self._create_receipt(self.warehouse_a, product_kg, 100)

        # Receipt 2: 500 g = 0.5 kg
        picking = self.env["stock.picking"].create({
            "picking_type_id": self.warehouse_a.in_type_id.id,
            "location_id": self.location_supplier.id,
            "location_dest_id": self.warehouse_a.lot_stock_id.id,
            "move_ids_without_package": [(0, 0, {
                "name": product_kg.name,
                "product_id": product_kg.id,
                "product_uom_qty": 500,
                "product_uom": uom_g.id,
                "location_id": self.location_supplier.id,
                "location_dest_id": self.warehouse_a.lot_stock_id.id,
            })],
        })
        picking.action_confirm()
        picking.action_assign()
        for move_line in picking.move_line_ids:
            move_line.quantity = 500
        picking.button_validate()

        # Run report
        wizard = self.env["imex.inventory.report.wizard"].create({
            "date_from": self.date_from,
            "date_to": self.date_to,
            "warehouse_id": self.warehouse_a.id,
            "is_groupby_location": True,
        })
        self.env["imex.inventory.report"].init_results(wizard)
        lines = self.env["imex.inventory.report"].search([
            ("product_id", "=", product_kg.id)
        ])

        self.assertEqual(len(lines), 1, "Same product with different move UoMs should merge into one line")
        self.assertAlmostEqual(lines.balance, 100.5, places=2, msg="100 kg + 500 g = 100.5 kg")
        self.assertEqual(lines.product_uom, uom_kg, "UoM should be the product's default (kg)")

    def test_report_exclude_scrap_reject(self):
        """Exclude scrap/reject locations when checkbox is enabled."""
        location_model = self.env["stock.location"]
        if "scrap_location" not in location_model._fields:
            self.skipTest("scrap_location field not available (ks_aupl_custom not installed)")

        # Create a scrap location under warehouse_a
        scrap_loc = location_model.create({
            "name": "Test Scrap",
            "usage": "internal",
            "location_id": self.warehouse_a.view_location_id.id,
            "warehouse_id": self.warehouse_a.id,
            "scrap_location": True,
        })

        # Receive 100 into main stock and 50 into scrap
        self._create_receipt(self.warehouse_a, self.product, 100)
        scrap_picking = self.env["stock.picking"].create({
            "picking_type_id": self.warehouse_a.in_type_id.id,
            "location_id": self.location_supplier.id,
            "location_dest_id": scrap_loc.id,
            "move_ids_without_package": [(0, 0, {
                "name": self.product.name,
                "product_id": self.product.id,
                "product_uom_qty": 50,
                "product_uom": self.product.uom_id.id,
                "location_id": self.location_supplier.id,
                "location_dest_id": scrap_loc.id,
            })],
        })
        scrap_picking.action_confirm()
        scrap_picking.action_assign()
        for move_line in scrap_picking.move_line_ids:
            move_line.quantity = 50
        scrap_picking.button_validate()

        # Without exclusion: should see 2 lines (stock + scrap)
        lines_all = self._run_report(warehouse=self.warehouse_a, exclude_scrap_reject=False)
        self.assertEqual(len(lines_all), 2, "Expected stock + scrap lines")
        scrap_line = lines_all.filtered(lambda l: l.location == scrap_loc)
        self.assertEqual(len(scrap_line), 1, "Scrap location should appear")
        self.assertAlmostEqual(scrap_line.balance, 50.0, places=2)

        # With exclusion: should see only 1 line (stock only)
        lines_filtered = self._run_report(warehouse=self.warehouse_a, exclude_scrap_reject=True)
        self.assertEqual(len(lines_filtered), 1, "Expected only stock line when excluding scrap")
        self.assertNotIn(scrap_loc, lines_filtered.mapped("location"), "Scrap location should be excluded")
        self.assertAlmostEqual(sum(lines_filtered.mapped("balance")), 100.0, places=2)

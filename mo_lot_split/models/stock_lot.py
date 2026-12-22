# -*- coding: utf-8 -*-
from odoo import models, fields


class StockLot(models.Model):
    _inherit = 'stock.lot'

    grade = fields.Selection([
        ('fully_ok', 'Fully OK'),
        ('oil_mark', 'Oil Mark'),
        ('other_mark', 'Other Mark'),
        ('moulding_mark', 'Moulding Mark'),
        ('minus_one', '(-1)'),
    ], string='Quality Grade', index=True, help="Quality grade assigned during post-production lot splitting.")

    split_qty = fields.Float(
        string='Split Quantity', default=0.0,
        help='Quantity originally assigned to this lot when it was created by splitting a parent lot.'
    )

    parent_lot_id = fields.Many2one(
        'stock.lot', string='Parent Lot', index=True,
        help="The original production lot from which this lot was split."
    )
    child_lot_ids = fields.One2many(
        'stock.lot', 'parent_lot_id', string='Child Lots',
        help="Lots created by splitting this parent lot into graded sub-lots."
    )
    child_lot_count = fields.Integer(string='Child Lot Count', compute='_compute_child_lot_count')

    def _compute_child_lot_count(self):
        for lot in self:
            lot.child_lot_count = len(lot.child_lot_ids)

    def name_get(self):
        """Include available quantity in lot display name for dropdowns."""
        self.browse(self.ids)
        if not self:
            return super().name_get()

        # Pre-read all relevant quants for these lots in one query
        quants = self.env['stock.quant'].search([
            ('lot_id', 'in', self.ids),
            '|',
            ('location_id.usage', '=', 'internal'),
            '&', ('location_id.usage', '=', 'transit'), ('location_id.company_id', '!=', False)
        ])

        # Build availability map: lot_id -> total available qty
        avail_by_lot = {}
        for quant in quants:
            avail_by_lot[quant.lot_id.id] = avail_by_lot.get(quant.lot_id.id, 0.0) + quant.available_quantity

        res = []
        for lot in self:
            name = lot.name
            qty = avail_by_lot.get(lot.id, 0.0)
            if qty:
                # Format quantity nicely: drop .0 for whole numbers
                qty_str = str(int(qty)) if float(qty).is_integer() else str(qty)
                name = f"{name} - Avail: {qty_str}"
            res.append((lot.id, name))
        return res

# -*- coding: utf-8 -*-
from odoo import api, fields, models

class ProformaLine(models.Model):
    _name = 'proforma.line'
    _description = 'Proforma Invoice Line'
    sale_order_id = fields.Many2one('sale.order')
    sale_order_line_id = fields.Many2one('sale.order.line')
    product_id = fields.Many2one(related='sale_order_line_id.product_id')
    product_type = fields.Selection(related='product_id.detailed_type')
    company_id = fields.Many2one(
        related='sale_order_id.company_id',
        depends=['sale_order_id.company_id'],
        store=True, index=True, precompute=True)
    company_currency_id = fields.Many2one(
        related='company_id.currency_id',depends=['company_id.currency_id'],
    )
    name = fields.Char(string='Description')
    quantity = fields.Float(string='Quantity', digits=(16, 2))
    price_unit = fields.Float(string='Unit Price', digits=(16, 3))
    price_subtotal = fields.Monetary(string='Tax excl.', compute='_compute_total', store=True, currency_field='company_currency_id')
    tax_ids = fields.Many2many('account.tax', string='Taxes')
    price_total = fields.Monetary(string='Tax incl.', compute='_compute_total', store=True,currency_field='company_currency_id')
    discount = fields.Float(string="Discount (%)")
    no_of_boxes = fields.Integer(string="No. Of Boxes")
    ok_qty = fields.Integer('OK Qty', help="OK Qty produced in all batches", copy=False)
    sale_line_id = fields.Many2one('sale.order.line', string="Sale Order Line ID")
    tax_amt = fields.Monetary(string='Tax Amt', compute='_compute_total', store=True, currency_field='company_currency_id')


    @api.depends('quantity','price_unit', 'tax_ids')
    def _compute_total(self):
        for line in self:
            price_unit = line.price_unit
            if line.discount and line.discount != 0:
                price_unit = price_unit - (price_unit * (line.discount/100) )

            amount_list = [t.compute_all(price_unit=price_unit, quantity=line.quantity) for t in line.tax_ids]
            tax_incl = sum(item['total_included'] for item in amount_list)
            tax_excl = sum(item['total_excluded'] for item in amount_list)
            tax_amt = tax_incl - tax_excl

            line.price_total = tax_incl
            line.price_subtotal = tax_excl
            line.tax_amt = tax_amt
            if not line.tax_ids and line.company_currency_id:
                tax_none = line.company_currency_id.round(price_unit * line.quantity)
                line.price_total = tax_none
                line.price_subtotal = tax_none


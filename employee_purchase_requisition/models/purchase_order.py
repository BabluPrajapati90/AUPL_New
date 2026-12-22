# -*- coding: utf-8 -*-

from odoo import fields, models


class PurchaseOrder(models.Model):
    """Class to add new field in purchase order"""

    _inherit = 'purchase.order'

    requisition_order_ids = fields.Many2many(
        'employee.purchase.requisition',
        string='Requisition Order', copy=False,
        help='Set a requisition Order')

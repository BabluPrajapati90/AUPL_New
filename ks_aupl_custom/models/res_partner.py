# -*- coding: utf-8 -*-

from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    delivery_distance = fields.Integer('Distance')
    is_transporter = fields.Boolean('Is Transporter')
    is_po_not_required = fields.Boolean('PO Not Required')

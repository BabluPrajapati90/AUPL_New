# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class UoM(models.Model):
    _inherit = "uom.uom"

    def _compute_quantity(self, qty, to_unit, round=True, rounding_method='UP', raise_if_failure=True):
        if self.name == 'g' and rounding_method != 'UP':
            rounding_method = 'UP'
        res = super(UoM,self)._compute_quantity(qty, to_unit, round=round, rounding_method=rounding_method, raise_if_failure=raise_if_failure)
        return res

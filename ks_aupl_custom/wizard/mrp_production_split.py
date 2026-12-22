# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
import datetime
import math

from odoo import models, fields, api, Command
from odoo.tools import float_round


class MrpProductionSplit(models.TransientModel):
    _inherit = 'mrp.production.split'

    bom_id = fields.Many2one('mrp.bom',related="production_id.bom_id", store=True)
    production_per_hour = fields.Integer('Production per Hours', compute="compute_production_per_hour",readonly=False)
    shift_hours = fields.Float('Shift Hours', default=12.0)
    computed_split = fields.Integer('Computed Split',compute='compute_split_count')

    @api.depends('bom_id')
    def compute_production_per_hour(self):
        for rec in self:
            if rec.bom_id and rec.bom_id.production_per_hour:
                rec.production_per_hour = rec.bom_id.production_per_hour
            else:
                rec.production_per_hour = 0

    @api.depends('production_per_hour', 'shift_hours')
    def compute_split_count(self):
        for wizard in self:
            if wizard.production_per_hour and wizard.shift_hours and  wizard.product_qty > (wizard.production_per_hour * wizard.shift_hours):
                wizard.computed_split = math.ceil(wizard.product_qty / (wizard.production_per_hour * wizard.shift_hours))
            else:
                wizard.computed_split = 1

    @api.depends('computed_split','production_per_hour', 'shift_hours')
    def _compute_details(self):
        for wizard in self:
            commands = [Command.clear()]
            if wizard.computed_split < 1 or not wizard.production_id:
                wizard.production_detailed_vals_ids = commands
                continue

            max_quantity_per_shift = wizard.production_per_hour * wizard.shift_hours
            remaining_quantity = wizard.product_qty
            date_start = wizard.production_id.date_start

            while remaining_quantity > max_quantity_per_shift:
                commands.append(Command.create({
                    'quantity': max_quantity_per_shift,
                    'user_id': wizard.production_id.user_id,
                    'date': date_start,
                }))
                remaining_quantity = float_round(remaining_quantity - max_quantity_per_shift,
                                                 precision_rounding=wizard.product_uom_id.rounding)
                date_start += datetime.timedelta(hours=wizard.shift_hours)  # Increment by shift hours

            if remaining_quantity > 0:  # Final batch with remaining quantity
                commands.append(Command.create({
                    'quantity': remaining_quantity,
                    'user_id': wizard.production_id.user_id,
                    'date': date_start,
                }))

            wizard.production_detailed_vals_ids = commands
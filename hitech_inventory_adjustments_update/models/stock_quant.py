from odoo import models, fields, api

class StockQuant(models.Model):
    _inherit = 'stock.quant'

    def action_inventory_adjustement_name_update(self):
        return {
            'name': 'Inventory Adjustment Wizard',
            'type': 'ir.actions.act_window',
            'res_model': 'inventory.adjustments.update.wizard',
            'view_mode': 'form',
            'target': 'new',
        }


class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_update_account_sequence(self):
        return {
            'name': 'Inventory Adjustment Wizard',
            'type': 'ir.actions.act_window',
            'res_model': 'inventory.adjustments.update.wizard',
            'view_mode': 'form',
            'target': 'new',
        }
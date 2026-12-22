# models/update_sol_wizard.py

from odoo import models, fields, api

class UpdateSaleOrderLineWizard(models.TransientModel):
    _name = 'update.sol.wizard'
    _description = 'Update Sale Order Line Fields'

    sale_order_line_id = fields.Many2one('sale.order.line', string="Order Line", required=True)

    customer_product_name = fields.Char('C. Product Name')
    customer_price_unit = fields.Float('SFG Cost')
    hsn_code = fields.Char('SFG HSN')
    customer_item_code = fields.Char('SFG Item Code')

    def action_update_sol_fields(self):
        self.sale_order_line_id.write({
            'customer_product_name': self.customer_product_name,
            'customer_price_unit': self.customer_price_unit,
            'hsn_code': self.hsn_code,
            'customer_item_code': self.customer_item_code,
        })
        return {'type': 'ir.actions.act_window_close'}

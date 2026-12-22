from odoo import models, fields, api
import csv
import base64
import logging
from io import StringIO
from odoo.exceptions import ValidationError, UserError

class InventoryAdjustmentsUpdateWizard(models.TransientModel):
    _name = 'inventory.adjustments.update.wizard'
    _description = 'Inventory Adjustments Update Wizard'

    csv_file = fields.Binary(string='CSV File', required=True)

    def update_stock_quant(self):
        if self.csv_file:
            csv_data = base64.b64decode(self.csv_file)
            csv_file = StringIO(csv_data.decode('utf-8'))

            reader = csv.DictReader(csv_file)

            lst = []
            for row in reader:
                product = row.get('Product Name')
                lot = row.get('Lot Number')
                location = row.get('Location')
                quantity = row.get('Physical Qty')
                # reason = row.get('Remarks')

                # product_id = self.env['product.product'].search([('name', '=', product)], limit=1)
                product_id = self.env['product.product'].search([('id', '=', product)], limit=1)
                # product_id = self.env['product.product'].search([('display_name', '=', product)])
                lot_d = self.env['stock.lot'].search([('name', '=', lot),('product_id', '=', product_id.id)], limit=1)
                if product_id:
                    # if not lot_d:
                    #     vals = {
                    #         'name' : lot,
                    #         'product_id' : product_id.id
                    #     }
                    #     lot_d = self.env['stock.lot'].create(vals)
                    location_id = self.env['stock.location'].search([('complete_name', '=', location)], limit=1)

                    vals = {
                            'product_id' : product_id.id,   
                            'lot_id' : lot_d.id,
                            'location_id' : location_id.id,
                            'inventory_quantity_auto_apply' : float(quantity),
                            # 'adjustment_reason' : reason,
                        }
                    quant_id = self.env['stock.quant'].create(vals)
                else:
                    lst.append(product)

        # raise UserError(lst)
        return {'type': 'ir.actions.act_window_close'}

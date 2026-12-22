from odoo import models, fields


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    no_of_boxes_required = fields.Boolean(
        string='No. of Boxes Required',
        default=False,
        help='Indicates whether boxes are required for this product.'
    )
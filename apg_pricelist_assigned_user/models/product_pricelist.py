from odoo import fields, models


class ProductPricelist(models.Model):
    _inherit = 'product.pricelist'

    assigned_user_id = fields.Many2one(
        comodel_name='res.users',
        string='Assigned User',
        default=lambda self: self.env.user,
        tracking=True,
        ondelete='set null',
        help='Only this assigned salesperson can access this pricelist.',
    )

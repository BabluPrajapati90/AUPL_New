from odoo import api, fields, models, _


class HrLoan(models.Model):
    """ Model for managing loan requests."""
    _inherit = 'hr.loan'

    generate_advance_id = fields.Many2one('generate.advance.sheet', string='Advance Sheet Reference')
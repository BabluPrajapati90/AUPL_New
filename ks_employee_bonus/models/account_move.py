from odoo import models, fields, api


class AccountMove(models.Model):
    _inherit = 'account.move'

    disbursal_id = fields.Many2one('bonus.disbursal', 'Bonus Disbursal')

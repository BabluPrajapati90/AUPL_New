from odoo import api, models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    purchase_requisition_manager = fields.Many2one('res.users',string='Default Purchase Manager',
                                                config_parameter='purchase_requisition_manager')

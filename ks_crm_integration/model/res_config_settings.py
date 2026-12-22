from odoo import models, fields, api


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    default_user_id = fields.Many2one('res.users', string="Default Salesperson",
                                      default_model='crm.lead',
                                      config_parameter='ks_crm_integration.default_salesperson_id',
                                      help="Select the default salesperson for new leads")

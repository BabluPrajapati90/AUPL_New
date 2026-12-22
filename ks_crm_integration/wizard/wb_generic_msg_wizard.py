from odoo import models, fields, api, _


class WBGenericMsgWizard(models.TransientModel):
    _name = 'wb.generic.msg.wizard'
    _description = 'wizard'
    name = fields.Text(string='Description')

    def action_ok(self):
        return self.env.ref('ks_tradeindia_integration.crm_lead_action_pipeline_trade_india_lead')._get_action_dict()

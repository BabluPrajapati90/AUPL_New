from datetime import timedelta

from odoo import api, fields, models, _


class WBTradeIndiaOperation(models.TransientModel):
    _name = "wb.trade.india.operation"
    _description = "Trade India Operation"

    name = fields.Many2one("wb.trade.india", string="Instance", required=True, index=True)
    start_date = fields.Date("Start Date", required=True, default=fields.datetime.now().today())
    end_date = fields.Date("End Date", required=True, default=fields.datetime.now().today() + timedelta(days=1))

    def do_action(self):
        rtn = self.env['crm.lead'].wbLeadTradeindia(start_dt= self.start_date, end_dt= self.end_date)
        custom_message = f"Total {rtn['records']} records created. \n" \
                         f"{rtn['message']}"

        return {
            'name': _('Trade India Status'),
            'type': 'ir.actions.act_window',
            'res_model': 'wb.generic.msg.wizard',
            'view_mode': 'form',
            'view_id': self.env.ref('ks_crm_integration.view_generic_msg_wizard_form').id,
            'target': 'new',
            'context': {
                'default_custom_action': "tradeindia",
                'default_name': custom_message,
            }
        }

from odoo import api, fields, models, _
from odoo.tools.safe_eval import safe_eval, test_python_expr


class CrmTeam(models.Model):
    _inherit = 'crm.team'

    def action_trade_india_update_to_pipeline(self):
        action = self.env['ir.actions.actions']._for_xml_id('ks_tradeindia_integration.crm_lead_action_pipeline_trade_india')
        user_team_id = self.env.user.sale_team_id.id
        if user_team_id:
            # To ensure that the team is readable in multi company
            user_team_id = self.search([('id', '=', user_team_id)], limit=1).id
        else:
            user_team_id = self.search([], limit=1).id
            action['help'] = "<p class='o_view_nocontent_smiling_face'>%s</p><p>" % _("Create an Opportunity")
            if user_team_id:
                if self.user_has_groups('sales_team.group_sale_manager'):
                    action['help'] += "<p>%s</p>" % _("""As you are a member of no Sales Team, you are showed the Pipeline of the <b>first team by default.</b>
                                           To work with the CRM, you should <a name="%d" type="action" tabindex="-1">join a team.</a>""",
                                                      self.env.ref('sales_team.crm_team_action_config').id)
                else:
                    action['help'] += "<p>%s</p>" % _("""As you are a member of no Sales Team, you are showed the Pipeline of the <b>first team by default.</b>
                                           To work with the CRM, you should join a team.""")
        action_context = safe_eval(action['context'], {'uid': self.env.uid})
        if user_team_id:
            action_context['default_team_id'] = user_team_id

        action['context'] = action_context

        return action

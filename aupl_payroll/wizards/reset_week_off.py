from odoo import models, fields


class ResetWeekOff(models.TransientModel):
    _name = 'reset.week.off.wizard'
    _description = 'Reset Week Off'

    reset_from = fields.Date(string='Reset From', required=True, default=fields.Date.today,
                             help="Date from which the weekly off reset becomes effective.")

    def action_reset_week_off(self):
        active_ids = self._context.get('active_ids', [])
        hr_contracts = self.env['hr.contract'].browse(active_ids)
        hr_contracts.reset_week_off(reset_from=self.reset_from)
        return {'type': 'ir.actions.act_window_close'}

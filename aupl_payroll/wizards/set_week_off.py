from odoo import api, models, fields
from datetime import date

class SetWeekOff(models.TransientModel):
    _name = 'weekly.off.wizard'
    _description = 'Set Week Off'

    wiz_weekly_off = fields.Selection([
        ('0', 'Monday'),
        ('1', 'Tuesday'),
        ('2', 'Wednesday'),
        ('3', 'Thursday'),
        ('4', 'Friday'),
        ('5', 'Saturday'),
        ('6', 'Sunday')
    ], string='Week Off', default='0', required=True)
    wiz_sec_weekly_off = fields.Selection([
        ('0', 'Monday'),
        ('1', 'Tuesday'),
        ('2', 'Wednesday'),
        ('3', 'Thursday'),
        ('4', 'Friday'),
        ('5', 'Saturday'),
        ('6', 'Sunday')
    ], string='2nd Week Off')
    effective_from = fields.Date(string='Effective From', required=True, default=date.today())

    # @api.constrains('effective_from')
    # def _check_effective_date(self):
    #     if self.effective_from < date.today():
    #         raise models.ValidationError("Effective date cannot be in the past.")

    def set_weekly_off(self):
        active_ids = self._context.get('active_ids', [])
        hr_contracts = self.env['hr.contract'].browse(active_ids)
        
        for contract in hr_contracts:
            # Create new week off record
            create_val = {
                'contract_id': contract.id,
                'date_from': self.effective_from,
                'weekly_off': self.wiz_weekly_off,
            }
            if self.wiz_sec_weekly_off:
                create_val['sec_weekly_off'] = self.wiz_sec_weekly_off
            self.env['employee.week.off'].create(create_val)
            
            # Update contract's default weekly offs
            # contract.weekly_off = self.wiz_weekly_off
            # contract.sec_weekly_off = self.wiz_sec_weekly_off

        return {'type': 'ir.actions.act_window_close'}

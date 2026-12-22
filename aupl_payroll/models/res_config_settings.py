from odoo import models, fields, api


class ResCompany(models.Model):
    _inherit = 'res.company'

    lunch_time = fields.Float('Lunch Time', '(16,2)')

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    employee_payroll_advice_email = fields.Char(string='Payroll Advice Email',
                                                config_parameter='employee_payroll_advice_email')
    aupl_hr_user_id = fields.Many2one('res.users',
                                        string='HR user',config_parameter='aupl_hr_user_id')
    lunch_time = fields.Float('Lunch Time','(16,2)',help="Add lunch hours")

    @api.model
    def get_values(self):
        res = super(ResConfigSettings, self).get_values()
        company = self.env.company
        res.update({
            'lunch_time': company.lunch_time
        })
        return res

    def set_values(self):
        super().set_values()
        company = self.env.company
        # Done this way to have all the values written at the same time,
        # to avoid recomputing the overtimes several times with
        # invalid company configurations
        fields_to_check = [
            'lunch_time',
        ]
        if any(self[field] != company[field] for field in fields_to_check):
            company.write({field: self[field] for field in fields_to_check})

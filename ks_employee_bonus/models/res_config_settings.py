from email.policy import default

from odoo import models, fields, api


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    bonus_partner_id = fields.Many2one(
        'res.partner',
        string="Default Bonus Partner",
        config_parameter='ks_employee_bonus.bonus_partner_id',
        help="Select the default partner to be associated with bonus records. This partner will be used as the default when creating bonus entries."
    )
    bonus_journal_id = fields.Many2one(
        'account.journal',
        string="Default Bonus Journal",
        config_parameter='ks_employee_bonus.bonus_journal_id',
        help="Select the default journal to record bonus transactions. This journal will be used when processing bonus payments."
    )
    bonus_expense_id = fields.Many2one(
        'account.account',
        string="Default Bonus Expense",
        config_parameter='ks_employee_bonus.bonus_expense_id',
        help="Select the default expense account for recording bonus expenses. This account will track the costs associated with bonuses."
    )

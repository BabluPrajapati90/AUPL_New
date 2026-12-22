from odoo import models, fields, api

from ast import literal_eval



class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    hide_odoo_pdf = fields.Boolean('Hide Odoo Default PDF', config_parameter='ks_aupl_custom.hide_odoo_pdf')
    accounting_email_partners = fields.Many2many(
        'res.partner',
        string="Accounting Email Partners",
        related='company_id.accounting_email_partners',
        readonly=False
    )
    document_no = fields.Char('Document No', config_parameter='ks_aupl_custom.document_no')
    effective_date = fields.Datetime('Effective Date', config_parameter='ks_aupl_custom.effective_date')
    revision_no = fields.Char('Revision No', config_parameter='ks_aupl_custom.revision_no')
    revised_on = fields.Datetime('Revised On', config_parameter='ks_aupl_custom.revised_on')
    approved_by = fields.Many2one('hr.employee', config_parameter='ks_aupl_custom.approved_by_emp')
    prepared_by = fields.Many2one('hr.employee', config_parameter='ks_aupl_custom.prepared_by_emp')

    power_unit_rate = fields.Float('Power Unit Rate',config_parameter='ks_aupl_custom.power_unit_rate')
    diesel_unit_rate = fields.Float('Diesel Unit Rate',config_parameter='ks_aupl_custom.diesel_unit_rate')
    interest_amount_per_shift = fields.Float('Interest Amount Per Shift', config_parameter='ks_aupl_custom.interest_amount_per_shift')
    misc_expense_percent = fields.Float('Poly/Misc Percent', config_parameter='ks_aupl_custom.misc_expense_percent')
    diwali_bonus_percent = fields.Float('Diwali Bonus Percent', config_parameter='ks_aupl_custom.diwali_bonus_percent')
    overhead_percent = fields.Float('Overhead Percent', config_parameter='ks_aupl_custom.overhead_percent')
    daily_wage = fields.Integer('Daily Wage',help="Daily wage of casual labour", config_parameter='ks_aupl_custom.daily_wage')
    # Sale Field
    sale_email_to_ids = fields.Many2many(
        'res.users',
        string="BOM Creation Users",
    )

    user_ids_setting = fields.Many2many(
        'res.users','setting_user_id_rel','setting_config_id','setting_users_id',
        string="Sales Team Users",)

    #Store Person Field
    store_person_email_to_ids = fields.Many2many(
        'res.users', 'store_user_rel', 'user_id', 'store_id',
        string="Store Users",
    )

    @api.model
    def get_values(self):
        res = super(ResConfigSettings, self).get_values()
        with_user = self.env['ir.config_parameter'].sudo()
        res_users_email = with_user.get_param('ks_aupl_custom.sale_email_to_ids')
        store_users_email = with_user.get_param('ks_aupl_custom.store_person_email_to_ids')
        res.update(sale_email_to_ids=[(6, 0, literal_eval(res_users_email))] if res_users_email else False, )

        user_ids_setting = with_user.get_param('ks_aupl_custom.user_ids_setting')
        res.update(
            user_ids_setting=[(6, 0, literal_eval(user_ids_setting))] if user_ids_setting else False,
        )

        res.update(store_person_email_to_ids=[(6, 0, literal_eval(store_users_email))] if store_users_email else False, )
        return res

    def set_values(self):
        res = super(ResConfigSettings, self).set_values()
        self.env['ir.config_parameter'].sudo().set_param('ks_aupl_custom.sale_email_to_ids', self.sale_email_to_ids.ids)
        self.env['ir.config_parameter'].sudo().set_param('ks_aupl_custom.user_ids_setting', self.user_ids_setting.ids)
        self.env['ir.config_parameter'].sudo().set_param('ks_aupl_custom.store_person_email_to_ids', self.store_person_email_to_ids.ids)
        return res







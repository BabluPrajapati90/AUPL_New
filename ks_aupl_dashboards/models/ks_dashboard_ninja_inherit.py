from odoo import models, fields, api

class KsDashboardNinjaBoard(models.Model):
    _inherit = 'ks_dashboard_ninja.board'

    ks_date_filter_selection = fields.Selection(selection_add=[
        ('t_fiscal_year', 'This Financial Year'),
        ('n_fiscal_year', 'Next Financial Year'),
        ('ls_fiscal_year', 'Last Financial Year'),
    ], ondelete={'t_fiscal_year': 'set default', 'n_fiscal_year': 'set default', 'ls_fiscal_year': 'set default'})

class KsDashboardNinjaItems(models.Model):
    _inherit = 'ks_dashboard_ninja.item'

    ks_date_filter_selection = fields.Selection(selection_add=[
        ('t_fiscal_year', 'This Financial Year'),
        ('n_fiscal_year', 'Next Financial Year'),
        ('ls_fiscal_year', 'Last Financial Year'),
    ], ondelete={'t_fiscal_year': 'set default', 'n_fiscal_year': 'set default', 'ls_fiscal_year': 'set default'})
    ks_date_filter_selection_2 = fields.Selection(selection_add=[
        ('t_fiscal_year', 'This Financial Year'),
        ('n_fiscal_year', 'Next Financial Year'),
        ('ls_fiscal_year', 'Last Financial Year'),
    ], ondelete={'t_fiscal_year': 'set default', 'n_fiscal_year': 'set default', 'ls_fiscal_year': 'set default'})

    @api.depends('ks_date_filter_selection')
    def ks_get_record_count(self):
        super(KsDashboardNinjaItems, self).ks_get_record_count()

    @api.depends('ks_date_filter_selection')
    def ks_get_chart_data(self):
        super(KsDashboardNinjaItems, self).ks_get_chart_data()

    @api.depends('ks_date_filter_selection')
    def ks_get_list_view_data(self):
        super(KsDashboardNinjaItems, self).ks_get_list_view_data()

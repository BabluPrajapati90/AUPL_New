from odoo import api, models, fields
from dateutil.relativedelta import relativedelta


class SupplierPerformanceWizard(models.TransientModel):
    _name = 'supplier.performance.wizard'
    _description = "Wizard for Supplier Performance"

    date_from = fields.Date(string="Date From", required=True)
    date_to = fields.Date(string="Date To", required=True)

    def download_supplier_performance_report(self):
        date_from = self.date_from
        date_to = self.date_to
        return {
            'type': 'ir.actions.act_url',
            'url': f'/supplier_performance_report/download?date_from={date_from}&date_to={date_to}',
            'target': 'new',
        }

    @api.onchange('date_from')
    def _onchange_date_from(self):
        if self.date_from:
            next_month = self.date_from + relativedelta(months=1)
            last_day_of_month = next_month.replace(day=1) - relativedelta(days=1)
            self.date_to = last_day_of_month
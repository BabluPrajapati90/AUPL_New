import logging
from odoo import models, api

_logger = logging.getLogger(__name__)

class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        report = self
        if not report and report_ref:
            if isinstance(report_ref, (str, int)):
                report = self.env['ir.actions.report']._get_report_from_name(report_ref)
            else:
                report = report_ref
        
        if report and report.model == 'hr.payslip':
            ids = res_ids or (data and data.get('res_ids')) or (data and data.get('active_ids'))
            if ids:
                payslips = self.env['hr.payslip'].browse(ids)
                for payslip in payslips:
                    payslip._generate_download_log()
                
        return super(IrActionsReport, self)._render_qweb_pdf(report_ref, res_ids, data)

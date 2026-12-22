# -*- coding: utf-8 -*-

from odoo import api, fields, models, _


class ReportCOAInspection(models.AbstractModel):
    _name = 'report.ks_aupl_custom.report_invoice_pre_dispatch_inspection'
    _description = 'Report COA'

    @api.model
    def _get_report_values(self, docids, data=None):
        if data:
            docids = data.get('docs')
        return {
            'doc_ids': docids,
            'doc_model': 'stock.move.line',
            'docs': self.env['stock.move.line'].browse(docids),
        }


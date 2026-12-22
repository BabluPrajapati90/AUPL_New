# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging

from odoo import models

_logger = logging.getLogger(__name__)


class L10nInGSTReturnPeriod(models.Model):
    _inherit = "l10n_in.gst.return.period"

    def _get_gstr1_hsn_json(self, journal_items, tax_details_by_move):
        # TO OVERRIDE on Point of sale for get details by product
        """
            This method is return hsn json as below
            Here invoice lines are grouped by GST treatment type, product HSN code, product unit code and GST tax rate.
            {'data/hsn_b2b/hsn_b2c': [{
                'num': 1,
                'hsn_sc': '94038900',
                'uqc': 'UNT',
                'rt': 5.0,
                'qty': 10.0,
                'txval': 40000.0,
                'iamt': 0.0,
                'samt': 1000.0,
                'camt': 1000.0,
                'csamt': 0.0
                }]
            }
        """
        uoms = self.env['uom.uom'].browse(journal_items.product_uom_id.ids)
        uoms.fetch(['l10n_in_code'])
        hsn_json = {}
        hsn_new_schema_apply_date = self._get_hsn_new_schema_apply_date()
        if self.start_date < hsn_new_schema_apply_date:
            hsn_json = {'data': {}}
        else:
            hsn_json = {'hsn_b2b': {}, 'hsn_b2c': {}}
        for move_id in journal_items.mapped('move_id'):
            # We sum value of invoice and credit note
            # so we need positive value for invoice and nagative for credit note
            tax_details = tax_details_by_move.get(move_id, {})
            if 'data' in hsn_json:
                hsn_section = 'data'
            elif move_id.l10n_in_gst_treatment in {'regular', 'composition', 'deemed_export', 'uin_holders', 'special_economic_zone'}:
                hsn_section = 'hsn_b2b'
            else:
                hsn_section = 'hsn_b2c'
            for line, line_tax_details in tax_details.items():
                tax_rate = line_tax_details['gst_tax_rate']
                if tax_rate.is_integer():
                    tax_rate = int(tax_rate)

                # Job-work lines are invoiced as a service even though the invoice line
                # product is storable. Use the linked service product for GST reporting.
                is_jobwork_service = line.move_id.job_type == 'job_work' and line.service_product_id
                is_service = line.product_id.type == 'service' or is_jobwork_service
                hsn_product = line.service_product_id if is_jobwork_service else line.product_id
                hsn_code = hsn_product.l10n_in_hsn_code

                if is_service:
                    # Services / SAC codes must report UQC as NA and quantity as 0
                    uqc = "NA"
                else:
                    uqc = uoms.browse(line.product_uom_id.id).l10n_in_code and uoms.browse(line.product_uom_id.id).l10n_in_code.split("-")[0] or "OTH"

                group_key = "%s-%s-%s" %(
                    tax_rate, hsn_code, uqc)
                hsn_json[hsn_section].setdefault(group_key, {
                    "hsn_sc": self.env["account.edi.format"]._l10n_in_edi_extract_digits(hsn_code),
                    "uqc": uqc,
                    "rt": tax_rate,
                    "qty": 0.00, "txval": 0.00, "iamt": 0.00, "samt": 0.00, "camt": 0.00, "csamt": 0.00})
                hsn_data = hsn_json[hsn_section][group_key]
                if not is_service:
                    if move_id.move_type in ('in_refund', 'out_refund'):
                        hsn_data['qty'] -= line.quantity
                    else:
                        hsn_data['qty'] += line.quantity
                hsn_data['txval'] += line_tax_details.get('base_amount', 0.00) * -1
                hsn_data['iamt'] += line_tax_details.get('igst', 0.00) * -1
                hsn_data['samt'] += line_tax_details.get('cgst', 0.00) * -1
                hsn_data['camt'] += line_tax_details.get('sgst', 0.00) * -1
                hsn_data['csamt'] += line_tax_details.get('cess', 0.00) * -1
        return hsn_json

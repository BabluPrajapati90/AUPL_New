# -*- coding: utf-8 -*-
from odoo import models

class AccountEdiFormat(models.Model):
    _inherit = "account.edi.format"

    def _get_l10n_in_edi_line_details(self, index, line, line_tax_details):
        res = super(AccountEdiFormat,self)._get_l10n_in_edi_line_details(index, line, line_tax_details)
        if line.move_id.job_type == 'job_work' and line.service_product_id:
            res['IsServc'] = "Y"
            res["HsnCd"] = self._l10n_in_edi_extract_digits(line.service_product_id.l10n_in_hsn_code)
            res["Unit"] = "OTH"
            if line.customer_product_name:
                res["PrdDesc"] = line.customer_product_name
        return res

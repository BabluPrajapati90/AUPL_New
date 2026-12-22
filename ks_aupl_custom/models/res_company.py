# -*- coding: utf-8 -*-

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    def get_bank_format(self):
        return f"""  <ol>                    
                    <li>
                        Beneficiary Name: Aadinath UV Pack Private Limited
                        Bank Name: Yes Bank
                        Account No: 034863700000583
                        Account Type: Current Account
                        IFSC Code: YESB0000348
                        Branch: AG-23, Shalimar Bagh New Delhi-110088
                    </li> 
                    </ol>
                """

    accounting_email_partners = fields.Many2many(
        'res.partner',
        string="Accounting Email Partners"
    )

    social_skype = fields.Char('Skype ID', default='aadinathindustries')
    tin_no = fields.Char('TIN No',default='07410303711')
    msme_no = fields.Char('MSME No.' , default='UDYAM-DL-04-0009552')
    bank_details = fields.Html('Bank Details',default='get_bank_format')

# -*- coding: utf-8 -*-

from odoo import http
from odoo.http import request
import io
import ast
import base64
from openpyxl import load_workbook

class YesBankExcelBillsController(http.Controller):
    @http.route('/yes_bank_excel_bills/download/', type='http', auth='user')
    def download_yes_bank_excel(self, **kwargs):
        bill_ids = ast.literal_eval(kwargs.get('bill_ids').strip("'"))
        account_bills = request.env['account.move'].search([('id', 'in', bill_ids)])
        bank_sheet = request.env['ir.attachment'].sudo().search([
            ('mimetype', '=', 'application/vnd.ms-excel.sheet.macroenabled.12')
        ], limit=1)
        if not bank_sheet:
            return request.make_response("No file found.", status=404)
        sheet_data = base64.b64decode(bank_sheet.datas)
        output = io.BytesIO(sheet_data)
        workbook = load_workbook(output)
        sheet = workbook.active
        row = 3
        for bills in account_bills:
            sheet[f'B{row}'] = bills.partner_id.bank_ids.acc_holder_name
            sheet[f'C{row}'] = bills.partner_id.bank_ids.acc_number
            sheet[f'D{row}'] = bills.partner_id.bank_ids.bank_id.bic
            sheet[f'E{row}'] = bills.amount_residual
            sheet[
                f'F{row}'] = 'NEFT'
            row += 1
        modified_sheet = io.BytesIO()
        workbook.save(modified_sheet)
        modified_sheet.seek(0)
        response = request.make_response(
            modified_sheet.getvalue(),
            headers=[
                ('Content-Type', 'application/vnd.ms-excel.sheet.macroenabled.12'),
                ('Content-Disposition', 'attachment; filename="yes_bank_excel.xlsm"')
            ]
        )
        modified_sheet.close()
        return response

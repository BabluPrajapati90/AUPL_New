from odoo import api, models, fields
from odoo import http
from odoo.http import request
import io
import xlsxwriter
import ast
from odoo.exceptions import ValidationError
from openpyxl import Workbook
import base64
from openpyxl import load_workbook


class AdviceExcelController(http.Controller):
    @http.route('/advice_excel/download/', type='http', auth='user')
    def generate_advice_excel(self, **kwargs):
        ids = kwargs.get('advice_ids').strip("'")
        advice_ids = ast.literal_eval(ids)
        advices = request.env['hr.payroll.advice'].search([('id', 'in', advice_ids)])
        default_payroll_advice_email = request.env['ir.config_parameter'].sudo().get_param(
            'employee_payroll_advice_email')
        if not default_payroll_advice_email:
            raise ValidationError("Please set a default payroll advice email in configuration")
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet()
        format_header_1 = workbook.add_format(
            {'bold': True, 'bg_color': 'yellow', 'font_size': 8, 'border': 1, 'valign': 'top'})
        format_header_1.set_text_wrap()
        format_header_2 = workbook.add_format(
            {'bold': True, 'bg_color': '#99ccff', 'font_size': 8, 'border': 1, 'valign': 'top'})
        format_header_2.set_text_wrap()
        normal_format_header = workbook.add_format({'border': 1, 'font_size': 8, 'valign': 'top'})
        normal_format_header.set_text_wrap()
        normal_format = workbook.add_format({'border': 1, 'font_size': 8, 'align': 'center'})
        date_format = workbook.add_format({'border': 1, 'font_size': 8, 'num_format': 'dd/mm/yyyy'})
        worksheet.set_column('A:B', 20)
        worksheet.set_column('C:M', 8)
        worksheet.set_column('N:N', 20)
        worksheet.set_column('O:AC', 10)
        worksheet.set_row(0, 100)
        headers = [
            """Transaction Type 
N – NEFT 
R – RTGS 
I - Within HDFC transfer""",
            "Beneficiary Code (Mandatory In case of within HDFC transfer and need to mention beneficiary account number)",
            "Beneficiary Account Number",
            "Amount to be transferred",
            "Beneficiary Name (Upto 40 character without any special character)",
            "Drawee Location",
            "Print Location",
            "Bene Address 1",
            "Bene Address 2",
            "Bene Address 3",
            "Bene Address 4",
            "Bene Address 5",
            "Instruction Reference Number",
            "Customer Reference Number (Which needs to be reflected in statement upto character upto 20)",
            "Payment details 1",
            "Payment details 2",
            "Payment details 3",
            "Payment details 4",
            "Payment details 5",
            "Payment details 6",
            "Payment details 7",
            "Cheque Number",
            "Transaction Date (DD/MM/YYYY)",
            "MICR Number",
            "IFSC Code",
            "Beneficiary Bank Name",
            "Beneficiary Bank Branch Name",
            "Beneficiary email id",
            "Emp Id"
        ]
        for payroll_advice in advices:
            advice_line_ids = payroll_advice.mapped('line_ids')
            if advice_line_ids:
                for col_num, header in enumerate(headers):
                    if col_num == 1:
                        worksheet.write(0, col_num, header, format_header_2)
                    elif col_num in [5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19, 20, 22]:
                        worksheet.write(0, col_num, header, normal_format_header)
                    else:
                        worksheet.write(0, col_num, header, format_header_1)

                start_row = 2
                for advice_line in advice_line_ids:
                    if payroll_advice.bank_id.name == advice_line.employee_id.bank_account_id.bank_id.name:
                        a_value = 'I'
                    else:
                        a_value = 'N'
                    beneficiary_name = (advice_line.employee_id.name or "")[:40]
                    customer_reference_number = (advice_line.employee_id.name or "")[:20]
                    worksheet.write(f'A{start_row}', a_value, normal_format)
                    worksheet.write(f'B{start_row}', advice_line.name if a_value == 'I' else "", normal_format)
                    worksheet.write(f'C{start_row}', advice_line.name if advice_line.name else "", normal_format)
                    worksheet.write(f'D{start_row}', advice_line.bysal if advice_line.bysal else "", normal_format)
                    worksheet.write(f'E{start_row}', beneficiary_name if beneficiary_name else "", normal_format)
                    worksheet.write(f'F{start_row}', "", normal_format)
                    worksheet.write(f'G{start_row}', "", normal_format)
                    worksheet.write(f'H{start_row}', "", normal_format)
                    worksheet.write(f'I{start_row}', "", normal_format)
                    worksheet.write(f'J{start_row}', "", normal_format)
                    worksheet.write(f'K{start_row}', "", normal_format)
                    worksheet.write(f'L{start_row}', "", normal_format)
                    worksheet.write(f'M{start_row}', "", normal_format)
                    worksheet.write(f'N{start_row}', customer_reference_number if customer_reference_number else "",
                                    normal_format)
                    worksheet.write(f'O{start_row}', "", normal_format)
                    worksheet.write(f'P{start_row}', "", normal_format)
                    worksheet.write(f'Q{start_row}', "", normal_format)
                    worksheet.write(f'R{start_row}', "", normal_format)
                    worksheet.write(f'S{start_row}', "", normal_format)
                    worksheet.write(f'T{start_row}', "", normal_format)
                    worksheet.write(f'U{start_row}', "", normal_format)
                    worksheet.write(f'V{start_row}', "", normal_format)
                    worksheet.write(f'X{start_row}', "", normal_format)
                    worksheet.write(f'W{start_row}', payroll_advice.date if payroll_advice.date.strftime('%d/%m/%Y') else "", date_format)
                    worksheet.write(f'Y{start_row}', advice_line.ifsc_code if advice_line.ifsc_code else "",
                                    normal_format)
                    worksheet.write(f'Z{start_row}',
                                    advice_line.employee_id.bank_account_id.bank_id.name if advice_line.employee_id.bank_account_id.bank_id else "",
                                    normal_format)
                    worksheet.write(f'AA{start_row}',
                                    advice_line.employee_id.bank_account_id.bank_id.street if advice_line.employee_id.bank_account_id.bank_id.street else "",
                                    normal_format)
                    if advice_line.employee_id.work_email:
                        worksheet.write(f'AB{start_row}', advice_line.employee_id.work_email, normal_format)
                    elif default_payroll_advice_email:
                        worksheet.write(f'AB{start_row}', default_payroll_advice_email, normal_format)
                    else:
                        worksheet.write(f'AB{start_row}', '', normal_format)
                    worksheet.write(f'AC{start_row}',
                                    int(advice_line.employee_id.biometric_no) if advice_line.employee_id.biometric_no else "",
                                    normal_format)

                    start_row += 1
        workbook.close()
        file_content = output.getvalue()
        output.close()

        response = request.make_response(
            file_content,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="Advice_Excel.xlsx"')
            ]
        )
        return response


class YesBankExcelController(http.Controller):
    @http.route('/yes_bank_excel/download/', type='http', auth='user')
    def download_yes_bank_excel(self, **kwargs):
        import ast
        advice_ids = ast.literal_eval(kwargs.get('advice_ids').strip("'"))
        payroll_advices = request.env['hr.payroll.advice'].search([('id', 'in', advice_ids)])

        # Step 1: Create new workbook
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "YES Bank Format"

        # Step 2: Add headers
        headers = ['Employee Name', 'Account Number', 'IFSC Code', 'Amount', 'Mode']
        sheet.append(headers)

        # Step 3: Fill data
        for advice in payroll_advices:
            for line in advice.line_ids:
                row_data = [
                    line.employee_id.name,
                    line.name,
                    line.ifsc_code,
                    line.bysal,
                    'NEFT' if line.employee_id.bank_account_id.bank_id.id == advice.bank_id.id else ''
                ]
                sheet.append(row_data)

        # Step 4: Save to buffer
        output = io.BytesIO()
        workbook.save(output)
        output.seek(0)

        # Step 5: Return as download response
        return request.make_response(
            output.getvalue(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="yes_bank_report.xlsx"')
            ]
        )



class HrPayrollAdvice(models.Model):
    _inherit = 'hr.payroll.advice'

    def generate_advice_excel(self):
        advice_ids = self.ids
        return {
            'type': 'ir.actions.act_url',
            'url': f'/advice_excel/download?advice_ids={advice_ids}',
            'target': 'new',
        }

    def generate_yes_bank_excel(self):
        advice_ids = self.ids
        return {
            'type': 'ir.actions.act_url',
            'url': f'/yes_bank_excel/download?advice_ids={advice_ids}',
            'target': 'new',
        }

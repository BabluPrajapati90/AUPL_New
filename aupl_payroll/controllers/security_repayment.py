from odoo import http
from odoo.http import request
import io
import xlsxwriter
import ast
from odoo.exceptions import ValidationError
import base64
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

class BonusExcelController(http.Controller):
    @http.route('/security_repayment/download/', type='http', auth='user')
    def generate_security_repaymentl(self, **kwargs):
        ids = kwargs.get('repayment_ids').strip("'")
        bonus_disbursal_ids = ast.literal_eval(ids)
        bonus_disbursals = request.env['security.repayment'].search([('id', 'in', bonus_disbursal_ids)])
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
        worksheet.set_column('O:AB', 10)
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
            "Beneficiary email id"
        ]
        for bonus_disbursal in bonus_disbursals:
            bonus_line_ids = bonus_disbursal.mapped('cumulative_line_ids')
            if bonus_line_ids:
                for col_num, header in enumerate(headers):
                    if col_num == 1:
                        worksheet.write(0, col_num, header, format_header_2)
                    elif col_num in [5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19, 20, 22]:
                        worksheet.write(0, col_num, header, normal_format_header)
                    else:
                        worksheet.write(0, col_num, header, format_header_1)

                start_row = 2
                for bonus_line in bonus_line_ids:
                    if not bonus_line.employee_id.bank_account_id:
                        continue
                    employee_bank = bonus_line.employee_id.bank_account_id
                    if bonus_disbursal.bank_id.bank_id.name == bonus_line.employee_id.bank_account_id.bank_id.name:
                        a_value = 'I'
                    else:
                        a_value = 'N'
                    beneficiary_name = (bonus_line.employee_id.name or "")[:40]
                    customer_reference_number = (bonus_line.employee_id.name or "")[:20]
                    worksheet.write(f'A{start_row}', a_value, normal_format)
                    worksheet.write(f'B{start_row}', employee_bank.acc_number if a_value == 'I' else "", normal_format)
                    worksheet.write(f'C{start_row}', employee_bank.acc_number if employee_bank else "", normal_format)
                    worksheet.write(f'D{start_row}', bonus_line.security_amt if bonus_line.security_amt else "", normal_format)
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
                    worksheet.write(f'W{start_row}', bonus_disbursal.repayment_date if bonus_disbursal.repayment_date else "", date_format)
                    worksheet.write(f'Y{start_row}', employee_bank.bank_id.bic if employee_bank.bank_id else "",
                                    normal_format)
                    worksheet.write(f'Z{start_row}',
                                    employee_bank.bank_id.name if employee_bank.bank_id else "",
                                    normal_format)
                    worksheet.write(f'AA{start_row}',
                                    employee_bank.bank_id.street if employee_bank.bank_id.street else "",
                                    normal_format)
                    if bonus_line.employee_id.work_email:
                        worksheet.write(f'AB{start_row}', bonus_line.employee_id.work_email, normal_format)
                    elif default_payroll_advice_email:
                        worksheet.write(f'AB{start_row}', default_payroll_advice_email, normal_format)
                    else:
                        worksheet.write(f'AB{start_row}', '', normal_format)

                    start_row += 1
        workbook.close()
        file_content = output.getvalue()
        output.close()

        response = request.make_response(
            file_content,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="Security_repayment_hdfc.xlsx"')
            ]
        )
        return response




class YesBankExcelController(http.Controller):
    @http.route('/yes_bank_security_repayment/download/', type='http', auth='user')
    def download_yes_bank_excel(self, **kwargs):
        bonus_disbursal_ids = ast.literal_eval(kwargs.get('repayment_ids').strip("'"))
        bonus_disbursals = request.env['security.repayment'].search([('id', 'in', bonus_disbursal_ids)])

        # Create a new workbook and sheet
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Security Repayment"
        # Write header
        sheet.append(['Beneficiary Name', 'Beneficiary A/c No.', 'IFS Code', 'Amount', 'Remarks'])

        # Write data rows
        for bonus_disbursal in bonus_disbursals:
            for bonus_line in bonus_disbursal.cumulative_line_ids:
                employee = bonus_line.employee_id
                bank = employee.bank_account_id
                if not bank:
                    continue
                sheet.append([
                    employee.name,
                    bank.acc_number,
                    bank.bank_id.bic,
                    bonus_line.security_amt,
                    'Security Repayment'
                ])

        # Save to BytesIO
        output = io.BytesIO()
        for col in range(1, sheet.max_column + 1):
            col_letter = get_column_letter(col)
            sheet.column_dimensions[col_letter].width = 40
        workbook.save(output)
        output.seek(0)

        # Return Excel as downloadable file
        return request.make_response(
            output.getvalue(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="Security_repayment_yes_bank_excel.xlsx"')
            ]
        )


    @http.route('/no_bank_security_repayment/download', type='http', auth='user')
    def download_advance_sheet(self, **kwargs):
        ids = kwargs.get('repayment_ids').strip("'")
        bonus_disbursal_ids = ast.literal_eval(ids)
        bonus_disbursals = request.env['security.repayment'].search([('id', 'in', bonus_disbursal_ids)])

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet()
        worksheet.set_column('A:H', 20)
        worksheet.set_column('A2:A2', 4)
        worksheet.set_column('B2:H2', 20)
        worksheet.set_row(0, 40)

        format_header = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'font_size': 12
        })

        format_main = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'bg_color': '#1E4E79', 'font_color': 'white', 'font_size': 12
        })

        format_col = workbook.add_format({
            'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'font_size': 12
        })

        col_headers = [
            ("A2", "Sr no."), ("B2", "Emp. Code"), ("C2", "Employee Name"),
            ("D2", "Father's Name"),
            ("E2", "Security Amount"),
            ("F2", "Signature")
        ]

        for col, text in col_headers:
            worksheet.write(col, text, format_main)
            worksheet.set_row(1, 30)

        worksheet.merge_range('A1:F1',
                              f"SECURITY REPAYMENT FOR EMPLOYEE HAVING NO BANK ACC.",
                              format_header)
        sr_no = 1
        end_row = 0
        sum_of_final_bonus_amt = 0.0
        for i, product in enumerate(bonus_disbursals.cumulative_line_ids,
                                    start=0):
            if product.employee_id.bank_account_id:
                continue
            worksheet.set_row(i - 1, 30)
            worksheet.write(f'A{i}', sr_no, format_col)
            worksheet.write(f'B{i}', product.employee_id.biometric_no if product.employee_id.biometric_no else None, format_col)
            worksheet.write(f'C{i}', product.employee_id.name, format_col)
            worksheet.write(f'D{i}', product.employee_id.employee_father_name if product.employee_id.employee_father_name else None, format_col)
            worksheet.write(f'E{i}', product.security_amt, format_col)
            worksheet.write(f'F{i}', '', format_col)
            sr_no += 1
            end_row = i
            sum_of_final_bonus_amt += product.security_amt


        worksheet.write(f'A{end_row + 1}', None, format_header)
        worksheet.write(f'B{end_row + 1}', None, format_header)
        worksheet.write(f'C{end_row + 1}', None, format_header)
        worksheet.write(f'D{end_row + 1}', "Grand Total", format_header)

        worksheet.write(f'E{end_row + 1}', sum_of_final_bonus_amt, format_header)

        worksheet.write(f'F{end_row + 1}', None, format_header)
        worksheet.set_row(end_row, 30)
        workbook.close()

        file_content = output.getvalue()
        output.close()
        base64_file_content = base64.b64encode(file_content).decode('utf-8')

        response = request.make_response(
            base64.b64decode(base64_file_content),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="Security_repayment_Sheet.xlsx"')
            ]
        )
        return response


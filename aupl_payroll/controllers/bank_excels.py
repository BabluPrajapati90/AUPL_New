
import ast
import io

import xlsxwriter
from openpyxl import Workbook

from odoo import http, fields
from odoo.exceptions import ValidationError
from odoo.http import request


class BankExcelController(http.Controller):

    @http.route('/advice_excel_genric/download/', type='http', auth='user')
    def generate_advice_excel(self, **kwargs):
        slip_ids_str = kwargs.get('ids', '').strip("'")
        slip_ids = ast.literal_eval(slip_ids_str) if slip_ids_str else []

        if not slip_ids:
            raise ValidationError("No Payslip IDs provided.")

        # Fetch payslip batches and payslips
        payslip_ids = request.env['hr.payslip'].browse(slip_ids)

        # Get bank object, not just ID
        company_partner = request.env.company.partner_id
        bank_account = company_partner.bank_ids[:1]  # First bank account
        bank_obj = bank_account.bank_id if bank_account else False

        default_payroll_advice_email = request.env['ir.config_parameter'].sudo().get_param(
            'employee_payroll_advice_email')
        if not default_payroll_advice_email:
            raise ValidationError("Please set a default payroll advice email in configuration")

        # Create Excel file
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet()

        # Formats
        format_header_1 = workbook.add_format({'bold': True, 'bg_color': 'yellow', 'font_size': 8, 'border': 1, 'valign': 'top'})
        format_header_2 = workbook.add_format({'bold': True, 'bg_color': '#99ccff', 'font_size': 8, 'border': 1, 'valign': 'top'})
        normal_format_header = workbook.add_format({'border': 1, 'font_size': 8, 'valign': 'top'})
        normal_format = workbook.add_format({'border': 1, 'font_size': 8, 'align': 'center'})
        date_format = workbook.add_format({'border': 1, 'font_size': 8, 'num_format': 'dd/mm/yyyy'})

        # Column sizes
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

        # Write headers (only once)
        for col_num, header in enumerate(headers):
            if col_num == 1:
                worksheet.write(0, col_num, header, format_header_2)
            elif col_num in [5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19, 20, 22]:
                worksheet.write(0, col_num, header, normal_format_header)
            else:
                worksheet.write(0, col_num, header, format_header_1)

        # Start writing data from row 1
        row = 1

        for slip in payslip_ids:
            emp = slip.employee_id
            bank_account = emp.bank_account_id
            if slip.salary_mode != 'bank' or not bank_account or not bank_account.acc_number:
                continue

            payslip_line = request.env['hr.payslip.line'].search([('slip_id', '=', slip.id), ('code', '=', 'NET')], limit=1)
            if not payslip_line:
                continue

            is_same_bank = (
                bank_obj and bank_account.bank_id
                and (bank_obj.bic or '')[:4].upper() != ''
                and (bank_obj.bic or '')[:4].upper() == (bank_account.bank_id.bic or '')[:4].upper()
            )
            txn_type = 'I' if is_same_bank else 'N'
            acc_number = bank_account.acc_number
            ifsc = bank_account.bank_bic or ''
            amount = payslip_line.total
            beneficiary_name = (emp.name or '')[:40]
            customer_ref = (emp.name or '')[:20]
            email = emp.work_email or default_payroll_advice_email or ''
            emp_id = emp.biometric_no or ''

            today = fields.Date.today()

            data = [
                txn_type,
                acc_number if txn_type == 'I' else '',
                acc_number,
                amount,
                beneficiary_name,
                '', '', '', '', '', '', '',
                '',  # Instruction Ref
                customer_ref,
                '', '', '', '', '', '', '',
                '',  # Cheque No
                today,
                '',  # MICR
                ifsc,
                bank_account.bank_id.name if bank_account.bank_id else '',
                bank_account.bank_id.street if bank_account.bank_id else '',
                email,
                emp_id
            ]

            for col_num, value in enumerate(data):
                if col_num == 22:
                    worksheet.write_datetime(row, col_num, value, date_format)
                else:
                    worksheet.write(row, col_num, value, normal_format)

            row += 1

        workbook.close()
        file_content = output.getvalue()
        output.close()

        return request.make_response(
            file_content,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="HDFC_advice.xlsx"')
            ]
        )

    @http.route('/yes_bank_excel_generic/download/', type='http', auth='user')
    def download_yes_bank_excel(self, **kwargs):
        # Read batch IDs
        slip_ids_str = kwargs.get('ids', '').strip("'")
        slip_ids = ast.literal_eval(slip_ids_str) if slip_ids_str else []

        if not slip_ids:
            raise ValidationError("No Payslip IDs provided.")

        # Fetch payslip batches and payslips
        payslips = request.env['hr.payslip'].browse(slip_ids)

        # Get company bank for comparison
        company_partner = request.env.company.partner_id
        company_bank_account = company_partner.bank_ids[:1]
        company_bank = company_bank_account.bank_id if company_bank_account else False

        if not company_bank:
            raise ValidationError("Company does not have a bank configured.")

        # Create workbook and sheet
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "YES Bank Format"

        # Headers
        headers = ['Employee Name', 'Account Number', 'IFSC Code', 'Amount', 'Mode']
        sheet.append(headers)

        # Fill rows
        for slip in payslips:
            emp = slip.employee_id
            bank_account = emp.bank_account_id

            # Validate if employee has bank info and salary via bank
            if slip.salary_mode != 'bank' or not bank_account or not bank_account.acc_number:
                continue

            # Get NET pay line
            payslip_line = request.env['hr.payslip.line'].search([
                ('slip_id', '=', slip.id),
                ('code', '=', 'NET')
            ], limit=1)

            if not payslip_line:
                continue

            # Prepare data
            emp_name = emp.name
            acc_number = bank_account.acc_number
            ifsc = bank_account.bank_bic or ''
            amount = payslip_line.total
            mode = 'NEFT' if company_bank and bank_account.bank_id and bank_account.bank_id.id == company_bank.id else ''

            # Append to sheet
            sheet.append([emp_name, acc_number, ifsc, amount, mode])

        # Save to buffer
        output = io.BytesIO()
        workbook.save(output)
        output.seek(0)

        # Return response
        return request.make_response(
            output.getvalue(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="YES_Bank_advice.xlsx"')
            ]
        )



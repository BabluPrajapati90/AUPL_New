import ast
import io
from datetime import date

import xlsxwriter
from dateutil.relativedelta import relativedelta
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from odoo import http
from odoo.exceptions import ValidationError
from odoo.http import request


class BonusExcelController(http.Controller):
    @http.route('/bonus_hdfc_excel/download/', type='http', auth='user')
    def generate_bonus_excel(self, **kwargs):
        bonus_ids = ast.literal_eval(kwargs.get('bonus_ids').strip("'"))
        bonuses = request.env['employee.bonus'].search([('id', 'in', bonus_ids)])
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
        for bonus in bonuses:
            bonus_line_ids = bonus.mapped('employee_list')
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
                    if bonus.bank_id and bonus.bank_id.bank_id and \
                            bonus.bank_id.bank_id.name == employee_bank.bank_id.name:
                        a_value = 'I'
                    else:
                        a_value = 'N'
                    beneficiary_name = (bonus_line.employee_id.name or "")[:40]
                    customer_reference_number = (bonus_line.employee_id.name or "")[:20]
                    worksheet.write(f'A{start_row}', a_value, normal_format)
                    worksheet.write(f'B{start_row}', employee_bank.acc_number if a_value == 'I' else "", normal_format)
                    worksheet.write(f'C{start_row}', employee_bank.acc_number if employee_bank else "", normal_format)
                    worksheet.write(f'D{start_row}', bonus_line.roundoff_bonus_amt if bonus_line.roundoff_bonus_amt else "",
                                    normal_format)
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
                    worksheet.write(f'W{start_row}', date.today(), date_format)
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
                ('Content-Disposition', 'attachment; filename="Bonus_Excel.xlsx"')
            ]
        )
        return response


class YesBankExcelController(http.Controller):
    @http.route('/bonus_yes_bank_excel/download/', type='http', auth='user')
    def download_yes_bank_excel(self, **kwargs):
        bonus_ids = ast.literal_eval(kwargs.get('bonus_ids').strip("'"))
        bonuses = request.env['employee.bonus'].search([('id', 'in', bonus_ids)])

        # Create a new workbook and sheet
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Bonus"
        # Write header
        sheet.append(['Beneficiary Name', 'Beneficiary A/c No.', 'IFS Code', 'Amount', 'Remarks'])

        # Write data rows
        for bonus in bonuses:
            for bonus_line in bonus.employee_list:
                employee = bonus_line.employee_id
                bank = employee.bank_account_id
                if not bank:
                    continue
                sheet.append([
                    employee.name,
                    bank.acc_number,
                    bank.bank_id.bic,
                    bonus_line.roundoff_bonus_amt,
                    'Bonus'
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
                ('Content-Disposition', 'attachment; filename="Bonus_yes_bank_excel.xlsx"')
            ]
        )


class BonusMonthlyReportController(http.Controller):
    @http.route('/bonus_monthly_report/download/', type='http', auth='user')
    def download_monthly_report(self, **kwargs):
        bonus_ids = ast.literal_eval(kwargs.get('bonus_ids').strip("'"))
        bonuses = request.env['employee.bonus'].search([('id', 'in', bonus_ids)])
        if not bonuses:
            raise ValidationError("No bonus record selected.")

        # Build the list of month buckets covering all selected bonus records
        date_start = min(bonuses.mapped('from_date'))
        date_end = max(bonuses.mapped('to_date'))
        months = []
        cursor = date_start.replace(day=1)
        while cursor <= date_end:
            months.append(cursor)
            cursor += relativedelta(months=1)

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('Monthly Bonus')

        format_header = workbook.add_format(
            {'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
             'bg_color': '#1E4E79', 'font_color': 'white'})
        format_label = workbook.add_format({'bold': True, 'border': 1})
        format_merged = workbook.add_format({'bold': True, 'border': 1, 'valign': 'vcenter'})
        format_amount = workbook.add_format({'border': 1, 'num_format': '#,##0'})
        format_total_label = workbook.add_format({'bold': True, 'border': 1, 'bg_color': '#D9E1F2'})
        format_total = workbook.add_format({'bold': True, 'border': 1, 'bg_color': '#D9E1F2', 'num_format': '#,##0'})

        worksheet.set_column(0, 0, 30)
        worksheet.set_column(1, 1, 14)
        worksheet.set_column(2, 2, 18)
        worksheet.set_column(3, 3, 10)
        worksheet.set_column(4, len(months) + 6, 12)

        # Header: Employee | Biometric Code | Department | Type | months | Gift | Total | Round-off
        worksheet.write(0, 0, 'Employee', format_header)
        worksheet.write(0, 1, 'Biometric Code', format_header)
        worksheet.write(0, 2, 'Department', format_header)
        worksheet.write(0, 3, '', format_header)
        for index, month in enumerate(months):
            worksheet.write(0, 4 + index, month.strftime('%b-%y'), format_header)
        gift_col = 4 + len(months)
        total_col = gift_col + 1
        roundoff_col = total_col + 1
        worksheet.write(0, gift_col, 'Gift', format_header)
        worksheet.write(0, total_col, 'Total', format_header)
        worksheet.write(0, roundoff_col, 'Round-off', format_header)

        # Collect per employee, per month: basic (monthly_salary) and bonus (bonus_amt)
        sub_lines = bonuses.mapped('sub_bonus_line')
        employees = sub_lines.mapped('employee_id').sorted(key=lambda e: e.name or '')
        gift_by_employee = {}
        roundoff_by_employee = {}
        for line in bonuses.mapped('employee_list'):
            gift_by_employee.setdefault(line.employee_id.id, 0.0)
            gift_by_employee[line.employee_id.id] += line.gift_amt
            roundoff_by_employee.setdefault(line.employee_id.id, 0.0)
            roundoff_by_employee[line.employee_id.id] += line.roundoff_bonus_amt
        row = 1
        grand_basic = {month: 0.0 for month in months}
        grand_bonus = {month: 0.0 for month in months}
        grand_gift = 0.0
        grand_roundoff = 0.0
        for employee in employees:
            emp_lines = sub_lines.filtered(lambda line: line.employee_id == employee)
            gift_amt = gift_by_employee.get(employee.id, 0.0)
            roundoff_amt = roundoff_by_employee.get(employee.id, 0.0)
            basic_row = row
            bonus_row = row + 1
            worksheet.merge_range(basic_row, 0, bonus_row, 0, employee.name or '', format_merged)
            worksheet.merge_range(basic_row, 1, bonus_row, 1, employee.biometric_no or '', format_merged)
            worksheet.merge_range(basic_row, 2, bonus_row, 2,
                                  employee.department_id.name or '', format_merged)
            worksheet.write(basic_row, 3, 'Basic', format_label)
            worksheet.write(bonus_row, 3, 'Bonus', format_label)
            basic_total = 0.0
            bonus_total = 0.0
            for index, month in enumerate(months):
                month_lines = emp_lines.filtered(
                    lambda line: line.payslip_id.date_from
                    and line.payslip_id.date_from.year == month.year
                    and line.payslip_id.date_from.month == month.month)
                basic = sum(month_lines.mapped('monthly_salary'))
                bonus_amt = sum(month_lines.mapped('bonus_amt'))
                worksheet.write(basic_row, 4 + index, basic, format_amount)
                worksheet.write(bonus_row, 4 + index, bonus_amt, format_amount)
                basic_total += basic
                bonus_total += bonus_amt
                grand_basic[month] += basic
                grand_bonus[month] += bonus_amt
            worksheet.write(bonus_row, gift_col, gift_amt, format_amount)
            worksheet.write(basic_row, total_col, basic_total, format_amount)
            worksheet.write(bonus_row, total_col, bonus_total + gift_amt, format_amount)
            worksheet.write(bonus_row, roundoff_col, roundoff_amt, format_amount)
            grand_gift += gift_amt
            grand_roundoff += roundoff_amt
            row += 2

        # Grand total rows
        worksheet.merge_range(row, 0, row + 1, 0, 'Grand Total', format_total_label)
        worksheet.write(row, 3, 'Basic', format_total_label)
        worksheet.write(row + 1, 3, 'Bonus', format_total_label)
        for index, month in enumerate(months):
            worksheet.write(row, 4 + index, grand_basic[month], format_total)
            worksheet.write(row + 1, 4 + index, grand_bonus[month], format_total)
        worksheet.write(row + 1, gift_col, grand_gift, format_total)
        worksheet.write(row, total_col, sum(grand_basic.values()), format_total)
        worksheet.write(row + 1, total_col, sum(grand_bonus.values()) + grand_gift, format_total)
        worksheet.write(row + 1, roundoff_col, grand_roundoff, format_total)

        workbook.close()
        file_content = output.getvalue()
        output.close()

        return request.make_response(
            file_content,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="Bonus_Monthly_Report.xlsx"')
            ]
        )

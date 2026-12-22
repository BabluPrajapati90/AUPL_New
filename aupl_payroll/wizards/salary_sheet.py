import ast
import base64
import calendar
import io
from datetime import datetime, timedelta
from io import BytesIO
from math import floor,ceil

import pandas as pd
import xlsxwriter
from dateutil.relativedelta import relativedelta
from xlsxwriter.utility import xl_col_to_name

from odoo import api, models, fields
from odoo import http
from odoo.exceptions import ValidationError, UserError
from odoo.http import request


class SalarySheetController(http.Controller):
    def create_regular_pay_worksheet(self, payslips, date_from, date_to, public_holiday_dates):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet()
        worksheet.set_column('B:BB', 20)
        worksheet.set_column('A:A', 3.71)
        worksheet.set_column('B2:E2', 20)
        worksheet.set_column('F:G', 10)
        worksheet.set_column('AM2:AV2', 15)
        worksheet.set_column('H:AL', 3.71)
        worksheet.set_row(1, 40)

        # Adding cell Formatting
        normal_format = workbook.add_format({'align': 'center', 'valign': 'vcenter', 'text_wrap': True, 'border': 1})

        format_header = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'font_size': 16
        })

        format_main = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'bg_color': '#1E4E79', 'font_color': 'white', 'font_size': 12
        })

        left_align_format = workbook.add_format({'align': 'left', 'valign': 'vcenter', 'border': 1})

        col_headers = [
            ("A2", "SR NO"), ("B2", "EMP CODE"), ("C2", "EMPLOYEE NAME"),
            ("D2", "FATHER's NAME"), ("E2", "DEPARTMENT"),
            ("F2", "DUTY HRs"), ("G2", ""),
            ("H2", "1"), ("I2", "2"), ("J2", "3"), ("K2", "4"),
            ("L2", "5"), ("M2", "6"), ("N2", "7"), ("O2", "8"),
            ("P2", "9"), ("Q2", "10"), ("R2", "11"), ("S2", "12"),
            ("T2", "13"), ("U2", "14"), ("V2", "15"), ("W2", "16"),
            ("X2", "17"), ("Y2", "18"), ("Z2", "19"),
            ("AA2", "20"), ("AB2", "21"), ("AC2", "22"),
            ("AD2", "23"), ("AE2", "24"), ("AF2", "25"), ("AG2", "26"),
            ("AH2", "27"), ("AI2", "28"), ("AJ2", "29"), ("AK2", "30"),
            ("AL2", "31"),
            ("AM2", "PRESENT DAYS"), ("AN2", "OT HRS"),
            ("AO2", "SAL RATES"),
            ("AP2", "SALARY EARN"), ("AQ2", "OT EARN"),("AR2", "REIMBURSEMENT"),
            ("AS2", "TOTAL EARN"),
            ("AT2", "PF"), ("AU2", "ESIC"),
            ("AV2", "ADVANCE Bank"), ("AW2", "ADVANCE Cash"),
            ("AX2", "OTHER"), ("AY2", "SECURITY"), ("AZ2", "TDS"),
            ("BA2", "BANK SALARY"),("BB2", "CASH SALARY"),("BC2", "TOTAL GROSS"),
            ("BD2", "LWF"),
           ]

        for col, text in col_headers:
            worksheet.write(col, text, format_main)

        worksheet.merge_range('C1:AI1', f"SALARY SHEET FOR THE MONTH OF {date_from.strftime('%B-%Y').upper()} - REGULAR PAY",
                              format_header)

        serial_number = 1
        start_row = 3
        for payslip in payslips:
            payslip.ensure_one()
            attendances = request.env['salary.ot.calculation'].search(
                [('date', '>=', payslip.date_from), ('date', '<=', payslip.date_to), ('employee_id', '=', payslip.employee_id.id)])
            net_bank_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'NET')
            net_cash_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'NETCASH')
            overtime_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'OVRTM')
            gross_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'GROSS')
            salary_adv_bank_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SALARY_ADV_BNK')
            salary_adv_cash_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SALARY_ADV_CSH')
            reimbursement_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'REIMBURSEMENT')
            add_amt_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'ADDAMT')
            remb_amt = sum(reimbursement_salary_rule.mapped('amount')) if reimbursement_salary_rule else 0.0
            add_amt = sum(add_amt_salary_rule.mapped('amount')) if add_amt_salary_rule else 0.0
            reimbursement_amt = remb_amt + add_amt

            total_gross_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'TOTAL_GROSS')
            tds_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'TDS')

            security_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SECURITY')
            esic_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'ESICF')
            pf_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'EPMF')
            other_ded_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'OTHR_DED')
            lwf_rule = payslip.line_ids.filtered(lambda line: line.code == 'LWF')

            # Cache frequently used amounts
            gross_amount = sum(gross_salary_rule.mapped('amount')) if gross_salary_rule else 0.0
            ovrtm_amount = sum(overtime_salary_rule.mapped('amount')) if overtime_salary_rule else 0.0
            pf_amount = sum(pf_salary_rule.mapped('amount')) if pf_salary_rule else 0.0
            esic_amount = sum(esic_salary_rule.mapped('amount')) if esic_salary_rule else 0.0
            adv_bank_amount = sum(salary_adv_bank_salary_rule.mapped('amount')) if salary_adv_bank_salary_rule else 0.0
            adv_cash_amount = sum(salary_adv_cash_salary_rule.mapped('amount')) if salary_adv_cash_salary_rule else 0.0
            other_ded_amount = sum(other_ded_salary_rule.mapped('amount')) if other_ded_salary_rule else 0.0
            security_amount = sum(security_salary_rule.mapped('amount')) if security_salary_rule else 0.0
            tds_amount = sum(tds_salary_rule.mapped('amount')) if tds_salary_rule else 0.0
            net_bank_amount = sum(net_bank_salary_rule.mapped('amount')) if net_bank_salary_rule else 0.0
            net_cash_amount = sum(net_cash_salary_rule.mapped('amount')) if net_cash_salary_rule else 0.0
            total_gross_amount = sum(total_gross_salary_rule.mapped('amount')) if total_gross_salary_rule else 0.0
            lwf_amount = sum(lwf_rule.mapped('amount')) if lwf_rule else 0.0

            # For merging and writing the data in the rows
            for row in range(start_row, start_row + 2, 2):
                worksheet.write(f'G{row}', "Attendance", normal_format)
                worksheet.write(f'G{row + 1}', "Overtime", normal_format)
                worksheet.merge_range(f"A{row}:A{row + 1}", serial_number, normal_format)
                worksheet.merge_range(f"B{row}:B{row + 1}",
                                      int(payslip.employee_id.biometric_no) if payslip.employee_id.biometric_no else '',
                                      normal_format)
                worksheet.merge_range(f"C{row}:C{row + 1}", payslip.employee_id.name, left_align_format)
                worksheet.merge_range(f"D{row}:D{row + 1}",
                                      payslip.employee_id.employee_father_name if payslip.employee_id.employee_father_name else '',
                                      left_align_format)
                worksheet.merge_range(f"E{row}:E{row + 1}",
                                      payslip.employee_id.department_id.name if payslip.employee_id.department_id.name else '',
                                      normal_format)
                worksheet.merge_range(f"F{row}:F{row + 1}",
                                      payslip.contract_id.duty_hours if payslip.contract_id.duty_hours else '',
                                      normal_format)

                worksheet.merge_range(f"AM{row}:AM{row + 1}",
                                      (payslip.total_days),normal_format)
                worksheet.merge_range(f"AN{row}:AN{row + 1}",
                                      round(payslip.overtime_hrs, 2) , normal_format)
                worksheet.merge_range(f"AO{row}:AO{row + 1}", payslip.contract_id.actual_salary_rate if payslip.contract_id else '',
                                      normal_format)
                gross_without_ot = gross_amount - ovrtm_amount if gross_salary_rule else None

                actual_salary_rate = payslip.contract_id.actual_salary_rate
                basic_by_actual_salary = ''
                ot_by_actual_salary = ''
                if actual_salary_rate:
                    basic_by_actual_salary = round(actual_salary_rate / payslip.days_in_month * payslip.total_days)
                    ot_by_actual_salary = round(actual_salary_rate / 30 / payslip.contract_id.duty_hours * round(payslip.overtime_hrs, 2))
                worksheet.merge_range(f"AP{row}:AP{row + 1}", basic_by_actual_salary or '', normal_format)
                worksheet.merge_range(f"AQ{row}:AQ{row + 1}", ot_by_actual_salary or '', normal_format)

                worksheet.merge_range(f"AR{row}:AR{row + 1}", reimbursement_amt if reimbursement_amt else '',
                                      normal_format)
                worksheet.merge_range(f"AS{row}:AS{row + 1}", gross_amount - remb_amt if gross_salary_rule else '',
                                      normal_format)

                worksheet.merge_range(f"AT{row}:AT{row + 1}",
                                      pf_amount if pf_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AU{row}:AU{row + 1}",
                                      esic_amount if esic_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AV{row}:AV{row + 1}",
                                      adv_bank_amount if salary_adv_bank_salary_rule else '', normal_format
                                      )
                worksheet.merge_range(f"AW{row}:AW{row + 1}",
                                      adv_cash_amount if salary_adv_cash_salary_rule else '',
                                      normal_format
                                      )
                worksheet.merge_range(f"AX{row}:AX{row + 1}",
                                      other_ded_amount if other_ded_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AY{row}:AY{row + 1}",
                                      security_amount if security_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AZ{row}:AZ{row + 1}",
                                      tds_amount if tds_salary_rule else '',
                                      normal_format)

                if payslip.salary_mode:
                    cash_amt = net_cash_amount if net_cash_salary_rule else 0
                    worksheet.merge_range(f"BA{row}:BA{row + 1}",
                                          net_bank_amount if net_bank_salary_rule else '',
                                          normal_format)
                    worksheet.merge_range(f"BB{row}:BB{row + 1}", cash_amt if cash_amt else '',normal_format)
                else:
                    worksheet.merge_range(f"BA{row}:BA{row + 1}", 'ADD SAL MODE', normal_format)
                    worksheet.merge_range(f"BB{row}:BB{row + 1}", 'ADD SAL MODE', normal_format)

                worksheet.merge_range(f"BC{row}:BC{row + 1}",
                                      total_gross_amount if total_gross_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"BD{row}:BD{row + 1}",
                                      lwf_amount if lwf_rule else '', normal_format
                                      )

                if not attendances:
                    continue
                self.fill_attendance(payslip, col_headers, attendances, worksheet, row, date_from, workbook,
                                     normal_format, public_holiday_dates,date_to)
                serial_number += 1
            start_row += 2

        workbook.close()

        file_content = output.getvalue()
        output.close()
        base64_file_content = base64.b64encode(file_content).decode('utf-8')

        response = request.make_response(
            base64.b64decode(base64_file_content),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', f'''attachment; filename="{date_from.strftime('%B-%Y').upper()}_Regular_Pay_Salary_Sheet.xlsx"''')
            ]
        )
        return response

    def regular_salary_sheet_hide_attendance(self, payslips, date_from, date_to):

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet()
        worksheet.set_column('B:BB', 20)
        worksheet.set_column('A:A', 20)
        worksheet.set_column('B2:E2', 20)
        worksheet.set_column('F:G', 20)
        worksheet.set_column('AM2:AV2', 20)
        worksheet.set_column('H:AL', 20)
        worksheet.set_row(1, 40)

        # Adding cell Formatting
        normal_format = workbook.add_format({'align': 'center', 'valign': 'vcenter', 'text_wrap': True, 'border': 1})

        format_header = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'font_size': 16
        })

        format_main = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'bg_color': '#1E4E79', 'font_color': 'white', 'font_size': 12
        })

        left_align_format = workbook.add_format({'align': 'left', 'valign': 'vcenter', 'border': 1})

        col_headers = [
            ("A2", "SR NO"), ("B2", "EMP CODE"), ("C2", "EMPLOYEE NAME"),
            ("D2", "FATHER's NAME"), ("E2", "DEPARTMENT"),
            ("F2", "DESIGNATION"), ("G2", "ESIC NO."),
            ("H2", "EPF NO."), ("I2", "UAN"), ("J2", "BASIC"), ("K2", "HRA"),
            ("L2", "T.A."), ("M2", "OTHER"), ("N2", "TOTAL RATE"), ("O2", "Day"),
            ("P2", "BASIC"), ("Q2", "HRA"),
            ("R2", "T.A."), ("S2", "OTHER"), 
            ("T2", "TOTAL SALARY"), ("U2", "OT INCOME"), ("V2", "TOTAL EARN"), ("W2", "Employer ESIC"),
            ("X2", "Employer PF"), ("Y2", "ESIC"), ("Z2", "PF"), ("AA2", "LWF"),
            ("AB2", "ADVANCE"), ("AC2", "Other Ded."), ("AD2", "NET PAY"),("AE2", "LWFE"), ("AF2", "REIMBURSEMENT")
           ]

        for col, text in col_headers:
            worksheet.write(col, text, format_main)

        worksheet.merge_range('C1:AI1',
                              f"SALARY SHEET FOR THE MONTH OF {date_from.strftime('%B-%Y').upper()} - REGULAR PAY",
                              format_header)

        serial_number = 1
        start_row = 2
        for payslip in payslips:
            # if not payslip.contract_id.l10n_in_esic_amount:
            #     continue
            payslip.ensure_one()
            contract_id = payslip.contract_id

            contract_basic = contract_id.wage
            contract_hra = contract_id.house_rent_allowance
            contract_conv = contract_id.conveyance_allowance
            contract_other = contract_id.other_allowance
            contract_total = contract_basic + contract_hra + contract_conv + contract_other

            gross_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'GROSS')
            # worked_day = payslip.adjusted_days
            worked_day = payslip.total_days

            month_basic = round(contract_id.wage/payslip.days_in_month*worked_day)
            month_hra = round(contract_id.house_rent_allowance/payslip.days_in_month*worked_day)
            month_conv = round(contract_id.conveyance_allowance/payslip.days_in_month*worked_day)
            month_other = round(contract_id.other_allowance/payslip.days_in_month*worked_day)
            total_salary = month_basic+month_hra+month_conv+month_other

            gross_amount = sum(gross_salary_rule.mapped('amount')) if gross_salary_rule else 0.0

            # esicf_percent = payslip._rule_parameter('l10n_in_esicf_percent')
            # pf_percent_company = payslip._rule_parameter('l10n_in_pf_percent_company')
            # esic_percent = contract_id.l10n_in_esic_amount
            # pf_ctb_percent = payslip._rule_parameter('l10n_in_pf_percent')

            salary_adv_bank_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SALARY_ADV_BNK')
            salary_adv_cash_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SALARY_ADV_CSH')
            employee_esic = payslip.line_ids.filtered(lambda line: line.code == 'ESICF')
            employer_esic = payslip.line_ids.filtered(lambda line: line.code == 'ESICFS')
            employee_pf_line = payslip.line_ids.filtered(lambda line: line.code == 'EPMF')
            employer_pf_line = payslip.line_ids.filtered(lambda line: line.code == 'PFE')
            lwf_line = payslip.line_ids.filtered(lambda line: line.code == 'LWF')
            lwfe_line = payslip.line_ids.filtered(lambda line: line.code == 'LWFE')
            other_ded_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'OTHR_DED')
            security_ded_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SECURITY')
            reimbursement_ded_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'REIMBURSEMENT')
            serpt_ded_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SERPT')


            # Cache frequently used amounts
            advance = sum(salary_adv_bank_salary_rule.mapped('amount')) + sum(salary_adv_cash_salary_rule.mapped('amount'))
            employer_pf = sum(employer_pf_line.mapped('amount')) if employer_pf_line else 0
            if employer_pf > 3250:
                employer_pf = 3250
            pf = sum(employee_pf_line.mapped('amount')) if employee_pf_line else 0
            if pf > 3000:
                pf = 3000
            lwf_amount = sum(lwf_line.mapped('amount')) if lwf_line else 0.0
            other_ded_amount = sum(other_ded_salary_rule.mapped('amount')) if other_ded_salary_rule else 0.0
            security_amount = sum(security_ded_salary_rule.mapped('amount')) if security_ded_salary_rule else 0.0
            serpt_amount = sum(serpt_ded_salary_rule.mapped('amount')) if serpt_ded_salary_rule else 0.0
            reimbursement_amount = sum(reimbursement_ded_salary_rule.mapped('amount')) if reimbursement_ded_salary_rule else 0.0
            lwfe_amount = sum(lwfe_line.mapped('amount')) if lwfe_line else 0.0

            incentive = max(gross_amount - total_salary - reimbursement_amount - serpt_amount,0)        
            remb_amt = serpt_amount + reimbursement_amount
            # employer_esic_amount = ceil(total_salary * esicf_percent) if employer_esic else 0
            # esic = ceil((total_salary * esic_percent)/100) if employee_esic else 0
            employer_esic_amount = sum(employer_esic.mapped('amount')) if employer_esic else 0.0
            esic = sum(employee_esic.mapped('amount')) if employee_esic else 0.0

            net_salary = gross_amount - (abs(esic) + abs(pf) + abs(lwf_amount) + abs(advance) + abs(other_ded_amount) + abs(security_amount))

            worksheet.write(start_row, 0, serial_number, normal_format)
            worksheet.write(start_row, 1, int(payslip.employee_id.biometric_no) if payslip.employee_id.biometric_no else '', normal_format)
            worksheet.write(start_row, 2, payslip.employee_id.name, left_align_format)
            worksheet.write(start_row, 3, payslip.employee_id.employee_father_name or '', left_align_format)
            worksheet.write(start_row, 4, payslip.employee_id.department_id.name or '', normal_format)
            worksheet.write(start_row, 5, payslip.employee_id.job_id.name or '', normal_format)
            worksheet.write(start_row, 6, payslip.employee_id.l10n_in_esic_number or '', normal_format)
            worksheet.write(start_row, 7, payslip.employee_id.epf_no or '', normal_format)
            worksheet.write(start_row, 8, payslip.employee_id.l10n_in_uan or '', normal_format)
            worksheet.write(start_row, 9, contract_basic or '', normal_format)
            worksheet.write(start_row, 10, contract_hra or '', normal_format)
            worksheet.write(start_row, 11, contract_conv or '', normal_format)
            worksheet.write(start_row, 12, contract_other or '', normal_format)
            worksheet.write(start_row, 13, contract_total or '', normal_format)
            worksheet.write(start_row, 14, worked_day or '', normal_format)
            worksheet.write(start_row, 15, month_basic or '', normal_format)
            worksheet.write(start_row, 16, month_hra or '', normal_format)
            worksheet.write(start_row, 17, month_conv or '', normal_format)
            worksheet.write(start_row, 18, month_other or '', normal_format)
            worksheet.write(start_row, 19, total_salary or '', normal_format)
            worksheet.write(start_row, 20, incentive or '', normal_format)
            worksheet.write(start_row, 21, gross_amount if gross_salary_rule else '', normal_format)
            worksheet.write(start_row, 22, abs(employer_esic_amount) if employer_esic_amount else '', normal_format)
            worksheet.write(start_row, 23, abs(employer_pf) if employer_pf else '', normal_format)
            worksheet.write(start_row, 24, abs(esic) if esic else '', normal_format)
            worksheet.write(start_row, 25, abs(pf) if pf else '', normal_format)
            worksheet.write(start_row, 26, abs(lwf_amount) if lwf_line else '', normal_format)
            worksheet.write(start_row, 27, abs(advance) or '', normal_format)
            worksheet.write(start_row, 28, abs(other_ded_amount) if other_ded_salary_rule else '', normal_format)
            worksheet.write(start_row, 29, net_salary or '', normal_format)
            worksheet.write(start_row, 30, abs(lwfe_amount) if lwf_line else '' or '', normal_format)
            worksheet.write(start_row, 31, abs(remb_amt) if remb_amt else '', normal_format)
            start_row += 1
            serial_number += 1

        workbook.close()

        file_content = output.getvalue()
        output.close()
        base64_file_content = base64.b64encode(file_content).decode('utf-8')

        response = request.make_response(
            base64.b64decode(base64_file_content),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', f'''attachment; filename="{date_from.strftime('%B-%Y').upper()}_Regular_Pay_Salary_Sheet.xlsx"''')
            ]
        )
        return response

    def create_ctc_worksheet(self,payslips, date_from, date_to, public_holiday_dates):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet()
        worksheet.set_column('B:BB', 20)
        worksheet.set_column('A:A', 3.71)
        worksheet.set_column('B2:E2', 20)
        worksheet.set_column('F:G', 10)
        worksheet.set_column('AM2:AV2', 15)
        worksheet.set_column('H:AL', 3.71)
        worksheet.set_row(1, 40)

        # Adding cell Formatting
        normal_format = workbook.add_format({'align': 'center', 'valign': 'vcenter', 'text_wrap': True, 'border': 1})

        format_header = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'font_size': 16
        })

        format_main = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'bg_color': '#1E4E79', 'font_color': 'white', 'font_size': 12
        })

        left_align_format = workbook.add_format({'align': 'left', 'valign': 'vcenter', 'border': 1})
        col_headers = [
            ("A2", "SR NO"), ("B2", "EMP CODE"), ("C2", "EMPLOYEE NAME"),
            ("D2", "FATHER's NAME"), ("E2", "DEPARTMENT"),
            ("F2", "DUTY HRs"), ("G2", ""),
            ("H2", "1"), ("I2", "2"), ("J2", "3"), ("K2", "4"),
            ("L2", "5"), ("M2", "6"), ("N2", "7"), ("O2", "8"),
            ("P2", "9"), ("Q2", "10"), ("R2", "11"), ("S2", "12"),
            ("T2", "13"), ("U2", "14"), ("V2", "15"), ("W2", "16"),
            ("X2", "17"), ("Y2", "18"), ("Z2", "19"),
            ("AA2", "20"), ("AB2", "21"), ("AC2", "22"),
            ("AD2", "23"), ("AE2", "24"), ("AF2", "25"), ("AG2", "26"),
            ("AH2", "27"), ("AI2", "28"), ("AJ2", "29"), ("AK2", "30"),
            ("AL2", "31"),
            ("AM2", "PRESENT DAYS"), ("AN2", "OT HRS"),
            ("AO2", "SAL RATES"),("AP2", "SALARY EARN"), ("AQ2", "OT EARN"),("AR2", "REIMBURSEMENT"),
            ("AS2", "TOTAL EARN"),
            ("AT2", "BONUS"), ("AU2", "GRATUITY"), ("AV2", "INSURANCE"),
            ("AW2", "SECURITY"),("AX2", "TDS"),
            ("AY2", "OTHER DED."),("AZ2", "ADVANCE"),
            ("BA2", "TOTAL DED."),
            ("BB2", "BANK TRANSFER"),("BC2", "TOTAL GROSS"),
            ("BD2", "LWF"),("BE2", "PF"),
        ]



        for col, text in col_headers:
            worksheet.write(col, text, format_main)

        worksheet.merge_range('C1:AI1', f"SALARY SHEET FOR THE MONTH OF {date_from.strftime('%B-%Y').upper()} - CTC",
                              format_header)

        serial_number = 1
        start_row = 3
        for payslip in payslips:
            payslip.ensure_one()
            attendances = request.env['salary.ot.calculation'].search(
                [('date', '>=', payslip.date_from), ('date', '<=', payslip.date_to), ('employee_id', '=', payslip.employee_id.id)])
            net_bank_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'NET')
            overtime_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'OVRTM')
            gross_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'GROSS')
            salary_adv_bank_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SALARY_ADV_BNK')
            salary_adv_cash_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SALARY_ADV_CSH')
            bonus_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'BONUS')
            gratuity_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'GRATUITY')
            med_insurance_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'INS')
            other_ded_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'OTHR_DED')
            security_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SECURITY')
            reimbursement_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'REIMBURSEMENT')
            lwf_rule = payslip.line_ids.filtered(lambda line: line.code == 'LWF')
            pf_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'EPMF')

            add_amt_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'ADDAMT')
            remb_amt = sum(reimbursement_salary_rule.mapped('amount')) if reimbursement_salary_rule else 0.0
            add_amt = sum(add_amt_salary_rule.mapped('amount')) if add_amt_salary_rule else 0.0
            reimbursement_amt = remb_amt + add_amt

            total_gross_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'TOTAL_GROSS')
            tds_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'TDS')

            # Cache frequently used amounts
            gross_amount = sum(gross_salary_rule.mapped('amount')) if gross_salary_rule else 0.0
            ovrtm_amount = sum(overtime_salary_rule.mapped('amount')) if overtime_salary_rule else 0.0
            net_bank_amount = sum(net_bank_salary_rule.mapped('amount')) if net_bank_salary_rule else 0.0
            total_deduction_amt = net_bank_amount - gross_amount
            bonus_amount = sum(bonus_salary_rule.mapped('amount')) if bonus_salary_rule else 0.0
            gratuity_amount = sum(gratuity_salary_rule.mapped('amount')) if gratuity_salary_rule else 0.0
            med_insurance_amount = sum(med_insurance_salary_rule.mapped('amount')) if med_insurance_salary_rule else 0.0
            security_amount = sum(security_salary_rule.mapped('amount')) if security_salary_rule else 0.0
            tds_amount = sum(tds_salary_rule.mapped('amount')) if tds_salary_rule else 0.0
            other_ded_amount = sum(other_ded_salary_rule.mapped('amount')) if other_ded_salary_rule else 0.0
            adv_bank_amount = sum(salary_adv_bank_salary_rule.mapped('amount')) if salary_adv_bank_salary_rule else 0.0
            adv_cash_amount = sum(salary_adv_cash_salary_rule.mapped('amount')) if salary_adv_cash_salary_rule else 0.0
            total_gross_amount = sum(total_gross_salary_rule.mapped('amount')) if total_gross_salary_rule else 0.0
            lwf_amount = sum(lwf_rule.mapped('amount')) if lwf_rule else 0.0
            pf_amount = sum(pf_salary_rule.mapped('amount')) if pf_salary_rule else 0.0

            # For merging and writing the data in the rows
            for row in range(start_row, start_row + 2, 2):
                worksheet.write(f'G{row}', "Attendance", normal_format)
                worksheet.write(f'G{row + 1}', "Overtime", normal_format)
                worksheet.merge_range(f"A{row}:A{row + 1}", serial_number, normal_format)
                worksheet.merge_range(f"B{row}:B{row + 1}",
                                      int(payslip.employee_id.biometric_no) if payslip.employee_id.biometric_no else '',
                                      normal_format)
                worksheet.merge_range(f"C{row}:C{row + 1}", payslip.employee_id.name, left_align_format)
                worksheet.merge_range(f"D{row}:D{row + 1}",
                                      payslip.employee_id.employee_father_name if payslip.employee_id.employee_father_name else '',
                                      left_align_format)
                worksheet.merge_range(f"E{row}:E{row + 1}",
                                      payslip.employee_id.department_id.name if payslip.employee_id.department_id.name else '',
                                      normal_format)
                worksheet.merge_range(f"F{row}:F{row + 1}",
                                      payslip.contract_id.duty_hours if payslip.contract_id.duty_hours else '',
                                      normal_format)

                worksheet.merge_range(f"AM{row}:AM{row + 1}",
                                      (payslip.total_days),normal_format)
                worksheet.merge_range(f"AN{row}:AN{row + 1}",
                                      round(payslip.overtime_hrs, 2) , normal_format)
                worksheet.merge_range(f"AO{row}:AO{row + 1}",
                                      payslip.contract_id.actual_salary_rate if payslip.contract_id else '',
                                      normal_format)
                gross_without_ot = gross_amount - ovrtm_amount if gross_salary_rule else None

                worksheet.merge_range(f"AP{row}:AP{row + 1}", gross_without_ot if gross_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AQ{row}:AQ{row + 1}",
                                      ovrtm_amount if overtime_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AR{row}:AR{row + 1}",
                                      reimbursement_amt if reimbursement_amt else '',
                                      normal_format)
                worksheet.merge_range(f"AS{row}:AS{row + 1}", gross_amount if gross_salary_rule else '',
                                      normal_format)

                worksheet.merge_range(f"AT{row}:AT{row + 1}", bonus_amount if bonus_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AU{row}:AU{row + 1}",
                                      gratuity_amount if gratuity_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AV{row}:AV{row + 1}",
                                      med_insurance_amount if med_insurance_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AW{row}:AW{row + 1}",
                                      security_amount if security_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AX{row}:AX{row + 1}",
                                      tds_amount if tds_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AY{row}:AY{row + 1}",
                                      other_ded_amount if other_ded_salary_rule else '',
                                      normal_format)
                advance = adv_bank_amount + adv_cash_amount
                worksheet.merge_range(f"AZ{row}:AZ{row + 1}", advance if advance else '',normal_format)

                worksheet.merge_range(f"BA{row}:BA{row + 1}",
                                      total_deduction_amt if total_deduction_amt else '',
                                      normal_format)
                worksheet.merge_range(f"BB{row}:BB{row + 1}",
                                      net_bank_amount if net_bank_salary_rule else '', normal_format
                                      )
                worksheet.merge_range(f"BC{row}:BC{row + 1}",
                                      total_gross_amount if total_gross_salary_rule else '', normal_format
                                      )
                worksheet.merge_range(f"BD{row}:BD{row + 1}",
                                      lwf_amount if lwf_rule else '', normal_format
                                      )
                worksheet.merge_range(f"BE{row}:BE{row + 1}",
                                      pf_amount if pf_salary_rule else '', normal_format
                                      )

                if not attendances:
                    continue

                self.fill_attendance(payslip, col_headers, attendances, worksheet, row, date_from, workbook,
                                     normal_format, public_holiday_dates,date_to)
                serial_number += 1
            start_row += 2

        workbook.close()

        file_content = output.getvalue()
        output.close()
        base64_file_content = base64.b64encode(file_content).decode('utf-8')

        response = request.make_response(
            base64.b64decode(base64_file_content),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', f'''attachment; filename="{date_from.strftime('%B-%Y').upper()}_CTC_Salary_Sheet.xlsx"''')
            ]
        )
        return response

    def create_contractor_pay_worksheet(self, payslips, date_from, date_to, public_holiday_dates):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet()
        worksheet.set_column('B:BB', 20)
        worksheet.set_column('A:A', 3.71)
        worksheet.set_column('B2:E2', 20)
        worksheet.set_column('F:G', 10)
        worksheet.set_column('AM2:BB2', 15)
        worksheet.set_column('H:AL', 3.71)
        worksheet.set_row(1, 40)

        # Adding cell Formatting
        normal_format = workbook.add_format({'align': 'center', 'valign': 'vcenter', 'text_wrap': True, 'border': 1})

        format_header = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'font_size': 16
        })

        format_main = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'bg_color': '#1E4E79', 'font_color': 'white', 'font_size': 12
        })

        format_one = workbook.add_format(
            {'bold': True, 'bg_color': '#FFD965', 'border': 1, 'align': 'center', 'valign': 'vcenter'})
        format_two = workbook.add_format(
            {'bold': True, 'bg_color': '#7030A0', 'border': 1, 'align': 'center', 'valign': 'vcenter'})
        format_three = workbook.add_format(
            {'bold': True, 'bg_color': 'red', 'border': 1, 'align': 'center', 'valign': 'vcenter'})
        format_four = workbook.add_format(
            {'bold': True, 'bg_color': '#92D050', 'border': 1, 'align': 'center', 'valign': 'vcenter'})

        left_align_format = workbook.add_format({'align': 'left', 'valign': 'vcenter', 'border': 1})

        worksheet.merge_range('AM1:AR1', 'Earnings', format_one)
        worksheet.merge_range('AS1:AU1', 'LEGAL', format_two)
        worksheet.merge_range('AV1:AZ1', 'Deductions', format_three)
        worksheet.merge_range('BA1:BB1', 'Payable', format_four)

        col_headers = [
            ("A2", "SR NO"), ("B2", "EMP CODE"), ("C2", "EMPLOYEE NAME"),
            ("D2", "FATHER's NAME"), ("E2", "DEPARTMENT"),
            ("F2", "DUTY HRs"), ("G2", ""),
            ("H2", "1"), ("I2", "2"), ("J2", "3"), ("K2", "4"),
            ("L2", "5"), ("M2", "6"), ("N2", "7"), ("O2", "8"),
            ("P2", "9"), ("Q2", "10"), ("R2", "11"), ("S2", "12"),
            ("T2", "13"), ("U2", "14"), ("V2", "15"), ("W2", "16"),
            ("X2", "17"), ("Y2", "18"), ("Z2", "19"),
            ("AA2", "20"), ("AB2", "21"), ("AC2", "22"),
            ("AD2", "23"), ("AE2", "24"), ("AF2", "25"), ("AG2", "26"),
            ("AH2", "27"), ("AI2", "28"), ("AJ2", "29"), ("AK2", "30"),
            ("AL2", "31"), ("AM2", "PRESENT DAYS"), ("AN2", "OT HRS"), ("AO2", "SAL RATES"),
            ("AP2", "SALARY EARN"), ("AQ2", "OT EARN"),
            ("AR2", "TOTAL EARN"), ("AS2", "ON RECORD"),
            ("AT2", "DAYS"), ("AU2", "EARN AS PER RECORD"),
            ("AV2", "PF"), ("AW2", "ESIC"),
            ("AX2", "ADVANCE Bank"), ("AY2", "ADVANCE Cash"),
            ("AZ2", "OTHER"), ("BA2", "BANK SALARY"),
            ("BB2", "CASH SALARY"),("BC2", "REIMBURSEMENT"),("BD2", "TOTAL GROSS"),
            ("BE2", "LWF"),
        ]

        for col, text in col_headers:
            worksheet.write(col, text, format_main)

        worksheet.merge_range('C1:AI1', f"SALARY SHEET FOR THE MONTH OF {date_from.strftime('%B-%Y').upper()} - CONTRACTOR PAY",
                              format_header)

        serial_number = 1
        start_row = 3
        for payslip in payslips:
            payslip.ensure_one()
            attendances = request.env['salary.ot.calculation'].search(
                [('date', '>=', payslip.date_from), ('date', '<=', payslip.date_to), ('employee_id', '=', payslip.employee_id.id)])

            net_bank_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'NET')
            net_cash_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'NETCASH')
            pf_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'EPMF')
            esic_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'ESICF')
            other_deduction_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'OTHR_DED')
            overtime_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'OVRTM')
            on_record_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'ORBASIC')
            basic_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'BASIC')
            salary_adv_cash_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SALARY_ADV_CSH')
            salary_adv_bank_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SALARY_ADV_BNK')
            reimbursement_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'REIMBURSEMENT')
            lwf_rule = payslip.line_ids.filtered(lambda line: line.code == 'LWF')
            gross_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'GROSS')

            add_amt_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'ADDAMT')
            remb_amt = sum(reimbursement_salary_rule.mapped('amount')) if reimbursement_salary_rule else 0.0
            add_amt = sum(add_amt_salary_rule.mapped('amount')) if add_amt_salary_rule else 0.0
            reimbursement_amt = remb_amt + add_amt

            total_gross_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'TOTAL_GROSS')
            gross_amount = sum(gross_salary_rule.mapped('amount')) if gross_salary_rule else 0.0
            if total_gross_salary_rule:
                total_gross = sum(total_gross_salary_rule.mapped('amount'))
            else:
                total_gross = gross_amount

            # Cache frequently used amounts
            basic_amount = sum(basic_salary_rule.mapped('amount')) if basic_salary_rule else 0.0
            ovrtm_amount = sum(overtime_salary_rule.mapped('amount')) if overtime_salary_rule else 0.0
            on_record_amount = sum(on_record_salary_rule.mapped('amount')) if on_record_salary_rule else 0.0
            pf_amount = sum(pf_salary_rule.mapped('amount')) if pf_salary_rule else 0.0
            esic_amount = sum(esic_salary_rule.mapped('amount')) if esic_salary_rule else 0.0
            adv_bank_amount = sum(salary_adv_bank_salary_rule.mapped('amount')) if salary_adv_bank_salary_rule else 0.0
            adv_cash_amount = sum(salary_adv_cash_salary_rule.mapped('amount')) if salary_adv_cash_salary_rule else 0.0
            other_ded_amount = sum(other_deduction_salary_rule.mapped('amount')) if other_deduction_salary_rule else 0.0
            net_bank_amount = sum(net_bank_salary_rule.mapped('amount')) if net_bank_salary_rule else 0.0
            net_cash_amount = sum(net_cash_salary_rule.mapped('amount')) if net_cash_salary_rule else 0.0
            lwf_amount = sum(lwf_rule.mapped('amount')) if lwf_rule else 0.0

            # For merging and writing the data in the rows
            for row in range(start_row, start_row + 2, 2):
                worksheet.write(f'G{row}', "Attendance", normal_format)
                worksheet.write(f'G{row + 1}', "Overtime", normal_format)
                worksheet.merge_range(f"A{row}:A{row + 1}", serial_number, normal_format)
                worksheet.merge_range(f"B{row}:B{row + 1}",
                                      int(payslip.employee_id.biometric_no) if payslip.employee_id.biometric_no else '',
                                      normal_format)
                worksheet.merge_range(f"C{row}:C{row + 1}", payslip.employee_id.name, left_align_format)
                worksheet.merge_range(f"D{row}:D{row + 1}",
                                      payslip.employee_id.employee_father_name if payslip.employee_id.employee_father_name else '',
                                      left_align_format)
                worksheet.merge_range(f"E{row}:E{row + 1}",
                                      payslip.employee_id.department_id.name if payslip.employee_id.department_id.name else '',
                                      normal_format)
                worksheet.merge_range(f"F{row}:F{row + 1}",
                                      payslip.contract_id.duty_hours if payslip.contract_id.duty_hours else '',
                                      normal_format)

                worksheet.merge_range(f"AM{row}:AM{row + 1}",
                                      (payslip.total_days) ,
                                      normal_format)
                worksheet.merge_range(f"AN{row}:AN{row + 1}",
                                      round(payslip.overtime_hrs, 2) , normal_format)
                worksheet.merge_range(f"AO{row}:AO{row + 1}", payslip.contract_id.wage if payslip.contract_id.wage else '',
                                      normal_format)
                worksheet.merge_range(f"AP{row}:AP{row + 1}", basic_amount if basic_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AQ{row}:AQ{row + 1}",
                                      ovrtm_amount if overtime_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AR{row}:AR{row + 1}",
                                      basic_amount + ovrtm_amount if basic_salary_rule and overtime_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AS{row}:AS{row + 1}",
                                      payslip.contract_id.on_record_salary if payslip.contract_id.on_record_salary else '',
                                      normal_format)
                worksheet.merge_range(f"AT{row}:AT{row + 1}",
                                      (floor(
                                          payslip.adjusted_days)) if payslip.contract_id.on_record_salary else '',
                                      normal_format)
                worksheet.merge_range(f"AU{row}:AU{row + 1}",
                                      on_record_amount if on_record_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AV{row}:AV{row + 1}",
                                      pf_amount if pf_salary_rule else '', normal_format)
                worksheet.merge_range(f"AW{row}:AW{row + 1}",
                                      esic_amount if esic_salary_rule else '', normal_format)
                worksheet.merge_range(f"AX{row}:AX{row + 1}",
                                      adv_bank_amount if salary_adv_bank_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AY{row}:AY{row + 1}",
                                      adv_cash_amount if salary_adv_cash_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AZ{row}:AZ{row + 1}",
                                      other_ded_amount if other_deduction_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"BA{row}:BA{row + 1}",
                                      net_bank_amount if net_bank_salary_rule else '', normal_format)
                worksheet.merge_range(f"BB{row}:BB{row + 1}",
                                      net_cash_amount if net_cash_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"BC{row}:BC{row + 1}",
                                      reimbursement_amt if reimbursement_amt else '',
                                      normal_format)
                worksheet.merge_range(f"BD{row}:BD{row + 1}",
                                      total_gross if total_gross else '',
                                      normal_format)
                worksheet.merge_range(f"BE{row}:BE{row + 1}",
                                      lwf_amount if lwf_rule else '', normal_format
                                      )

                if not attendances:
                    continue
                self.fill_attendance(payslip,col_headers,attendances,worksheet,row,date_from,workbook,normal_format, public_holiday_dates,date_to)
                serial_number += 1
            start_row += 2

        workbook.close()

        file_content = output.getvalue()
        output.close()
        base64_file_content = base64.b64encode(file_content).decode('utf-8')

        response = request.make_response(
            base64.b64decode(base64_file_content),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', f'''attachment; filename="{date_from.strftime('%B-%Y').upper()}_Contractor_Pay_Salary_Sheet.xlsx"''')
            ]
        )
        return response

    def create_contractor_pay_worksheet_hide(self, payslips, date_from, date_to, public_holiday_dates):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet()
        worksheet.set_column('B:BB', 20)
        worksheet.set_column('A:A', 3.71)
        worksheet.set_column('B2:E2', 20)
        worksheet.set_column('F:G', 10)
        worksheet.set_column('AM2:BB2', 15)
        worksheet.set_column('H:AL', 3.71)
        worksheet.set_row(1, 40)

        # Adding cell Formatting
        normal_format = workbook.add_format({'align': 'center', 'valign': 'vcenter', 'text_wrap': True, 'border': 1})

        format_header = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'font_size': 16
        })

        format_main = workbook.add_format({
            'bold': True, 'border': 1, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'bg_color': '#1E4E79', 'font_color': 'white', 'font_size': 12
        })

        format_one = workbook.add_format(
            {'bold': True, 'bg_color': '#FFD965', 'border': 1, 'align': 'center', 'valign': 'vcenter'})
        format_two = workbook.add_format(
            {'bold': True, 'bg_color': '#7030A0', 'border': 1, 'align': 'center', 'valign': 'vcenter'})
        format_three = workbook.add_format(
            {'bold': True, 'bg_color': 'red', 'border': 1, 'align': 'center', 'valign': 'vcenter'})
        format_four = workbook.add_format(
            {'bold': True, 'bg_color': '#92D050', 'border': 1, 'align': 'center', 'valign': 'vcenter'})

        left_align_format = workbook.add_format({'align': 'left', 'valign': 'vcenter', 'border': 1})

        worksheet.merge_range('AM1:AR1', 'Earnings', format_one)
        worksheet.merge_range('AS1:AU1', 'LEGAL', format_two)
        worksheet.merge_range('AV1:AZ1', 'Deductions', format_three)
        worksheet.merge_range('BA1:BB1', 'Payable', format_four)

        col_headers = [
            ("A2", "SR NO"), ("B2", "EMP CODE"), ("C2", "EMPLOYEE NAME"),
            ("D2", "FATHER's NAME"), ("E2", "DEPARTMENT"),
            ("F2", "DUTY HRs"), ("G2", ""),
            ("H2", "1"), ("I2", "2"), ("J2", "3"), ("K2", "4"),
            ("L2", "5"), ("M2", "6"), ("N2", "7"), ("O2", "8"),
            ("P2", "9"), ("Q2", "10"), ("R2", "11"), ("S2", "12"),
            ("T2", "13"), ("U2", "14"), ("V2", "15"), ("W2", "16"),
            ("X2", "17"), ("Y2", "18"), ("Z2", "19"),
            ("AA2", "20"), ("AB2", "21"), ("AC2", "22"),
            ("AD2", "23"), ("AE2", "24"), ("AF2", "25"), ("AG2", "26"),
            ("AH2", "27"), ("AI2", "28"), ("AJ2", "29"), ("AK2", "30"),
            ("AL2", "31"), ("AM2", "PRESENT DAYS"), ("AN2", "OT HRS"), ("AO2", "SAL RATES"),
            ("AP2", "SALARY EARN"), ("AQ2", "OT EARN"),
            ("AR2", "TOTAL EARN"), ("AS2", "ON RECORD"),
            ("AT2", "DAYS"), ("AU2", "EARN AS PER RECORD"),
            ("AV2", "PF"), ("AW2", "ESIC"),
            ("AX2", "ADVANCE Bank"), ("AY2", "ADVANCE Cash"),
            ("AZ2", "OTHER"), ("BA2", "BANK SALARY"),
            ("BB2", "CASH SALARY"),("BC2", "LWFE"),("BD2", "LWF"), ]

        for col, text in col_headers:
            worksheet.write(col, text, format_main)

        worksheet.merge_range('C1:AI1', f"SALARY SHEET FOR THE MONTH OF {date_from.strftime('%B-%Y').upper()} - CONTRACTOR PAY",
                              format_header)
        # Test
        serial_number = 1
        start_row = 3
        for payslip in payslips:
            payslip.ensure_one()
            attendances = request.env['salary.ot.calculation'].search(
                [('date', '>=', payslip.date_from), ('date', '<=', payslip.date_to), ('employee_id', '=', payslip.employee_id.id)])

            net_bank_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'NET')
            net_cash_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'NETCASH')
            pf_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'EPMF')
            esic_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'ESICF')
            other_deduction_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'OTHR_DED')
            overtime_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'OVRTM')
            on_record_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'ORBASIC')
            basic_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'BASIC')
            salary_adv_cash_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SALARY_ADV_CSH')
            salary_adv_bank_salary_rule = payslip.line_ids.filtered(lambda line: line.code == 'SALARY_ADV_BNK')
            lwf_rule = payslip.line_ids.filtered(lambda line: line.code == 'LWF')
            lwfe_rule = payslip.line_ids.filtered(lambda line: line.code == 'LWFE')

            # Cache frequently used amounts
            basic_amount = sum(basic_salary_rule.mapped('amount')) if basic_salary_rule else 0.0
            ovrtm_amount = sum(overtime_salary_rule.mapped('amount')) if overtime_salary_rule else 0.0
            on_record_amount = sum(on_record_salary_rule.mapped('amount')) if on_record_salary_rule else 0.0
            pf_amount = sum(pf_salary_rule.mapped('amount')) if pf_salary_rule else 0.0
            esic_amount = sum(esic_salary_rule.mapped('amount')) if esic_salary_rule else 0.0
            adv_bank_amount = sum(salary_adv_bank_salary_rule.mapped('amount')) if salary_adv_bank_salary_rule else 0.0
            adv_cash_amount = sum(salary_adv_cash_salary_rule.mapped('amount')) if salary_adv_cash_salary_rule else 0.0
            other_ded_amount = sum(other_deduction_salary_rule.mapped('amount')) if other_deduction_salary_rule else 0.0
            net_bank_amount = sum(net_bank_salary_rule.mapped('amount')) if net_bank_salary_rule else 0.0
            net_cash_amount = sum(net_cash_salary_rule.mapped('amount')) if net_cash_salary_rule else 0.0
            lwfe_amount = sum(lwfe_rule.mapped('amount')) if lwfe_rule else 0.0
            lwf_amount = sum(lwf_rule.mapped('amount')) if lwf_rule else 0.0

            # For merging and writing the data in the rows
            for row in range(start_row, start_row + 2, 2):
                worksheet.write(f'G{row}', "Attendance", normal_format)
                worksheet.write(f'G{row + 1}', "Overtime", normal_format)
                worksheet.merge_range(f"A{row}:A{row + 1}", serial_number, normal_format)
                worksheet.merge_range(f"B{row}:B{row + 1}",
                                      int(payslip.employee_id.biometric_no) if payslip.employee_id.biometric_no else '',
                                      normal_format)
                worksheet.merge_range(f"C{row}:C{row + 1}", payslip.employee_id.name, left_align_format)
                worksheet.merge_range(f"D{row}:D{row + 1}",
                                      payslip.employee_id.employee_father_name if payslip.employee_id.employee_father_name else '',
                                      left_align_format)
                worksheet.merge_range(f"E{row}:E{row + 1}",
                                      payslip.employee_id.department_id.name if payslip.employee_id.department_id.name else '',
                                      normal_format)
                worksheet.merge_range(f"F{row}:F{row + 1}",
                                      payslip.contract_id.duty_hours if payslip.contract_id.duty_hours else '',
                                      normal_format)

                worksheet.merge_range(f"AM{row}:AM{row + 1}",
                                      (payslip.total_days) ,
                                      normal_format)
                worksheet.merge_range(f"AN{row}:AN{row + 1}",
                                      round(payslip.overtime_hrs, 2) , normal_format)
                worksheet.merge_range(f"AO{row}:AO{row + 1}", payslip.contract_id.wage if payslip.contract_id.wage else '',
                                      normal_format)
                worksheet.merge_range(f"AP{row}:AP{row + 1}", basic_amount if basic_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AQ{row}:AQ{row + 1}",
                                      ovrtm_amount if overtime_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AR{row}:AR{row + 1}",
                                      basic_amount + ovrtm_amount if basic_salary_rule and overtime_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AS{row}:AS{row + 1}",
                                      payslip.contract_id.on_record_salary if payslip.contract_id.on_record_salary else '',
                                      normal_format)
                worksheet.merge_range(f"AT{row}:AT{row + 1}",
                                      (floor(
                                          payslip.adjusted_days)) if payslip.contract_id.on_record_salary else '',
                                      normal_format)
                worksheet.merge_range(f"AU{row}:AU{row + 1}",
                                      on_record_amount if on_record_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AV{row}:AV{row + 1}",
                                      pf_amount if pf_salary_rule else '', normal_format)
                worksheet.merge_range(f"AW{row}:AW{row + 1}",
                                      esic_amount if esic_salary_rule else '', normal_format)
                worksheet.merge_range(f"AX{row}:AX{row + 1}",
                                      adv_bank_amount if salary_adv_bank_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AY{row}:AY{row + 1}",
                                      adv_cash_amount if salary_adv_cash_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"AZ{row}:AZ{row + 1}",
                                      other_ded_amount if other_deduction_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"BA{row}:BA{row + 1}",
                                      net_bank_amount if net_bank_salary_rule else '', normal_format)
                worksheet.merge_range(f"BB{row}:BB{row + 1}",
                                      net_cash_amount if net_cash_salary_rule else '',
                                      normal_format)
                worksheet.merge_range(f"BC{row}:BC{row + 1}",
                                      lwfe_amount if lwfe_rule else '', normal_format
                                      )
                worksheet.merge_range(f"BD{row}:BD{row + 1}",
                                      lwf_amount if lwf_rule else '', normal_format
                                      )
                if not attendances:
                    continue
                # self.fill_attendance(payslip,col_headers,attendances,worksheet,row,date_from,workbook,normal_format, public_holiday_dates,date_to)
                serial_number += 1
            start_row += 2

        workbook.close()

        file_content = output.getvalue()
        output.close()
        base64_file_content = base64.b64encode(file_content).decode('utf-8')

        response = request.make_response(
            base64.b64decode(base64_file_content),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', f'''attachment; filename="{date_from.strftime('%B-%Y').upper()}_Contractor_Pay_Salary_Sheet.xlsx"''')
            ]
        )
        return response

    def fill_attendance(self, payslip, col_headers, attendances, worksheet, row, date_from, workbook, normal_format,public_holiday_dates,date_to):
        # Define all required formats once
        formats = {
            'public_holiday': workbook.add_format(
                {'bg_color': 'green', 'border': 1, 'align': 'center', 'valign': 'vcenter'}),
            'paid_leave': workbook.add_format(
                {'bg_color': '#d4edda', 'border': 1, 'align': 'center', 'valign': 'vcenter', 'font_color': '#155724'}),
            'unpaid_leave': workbook.add_format(
                {'bg_color': '#ffc7ce', 'border': 1, 'align': 'center', 'valign': 'vcenter', 'font_color': '#9c0006'}),
            'na': workbook.add_format(
                {'bg_color': '#9c0006', 'border': 1, 'align': 'center', 'valign': 'vcenter', 'font_color': '#ffc7ce'}),
            'weekly_off': workbook.add_format(
                {'bg_color': '#ed7d31', 'border': 1, 'align': 'center', 'valign': 'vcenter'}),
            'penalty_weekly_off': workbook.add_format(
                {'bg_color': '#ffeb9c', 'border': 1, 'align': 'center', 'valign': 'vcenter', 'font_color': '#ff0000'}),
            'half_day': workbook.add_format(
                {'bg_color': '#fff3cd', 'border': 1, 'align': 'center', 'valign': 'vcenter', 'font_color': '#856404'}),
        }

        start_col, end_col = 7, 37

        # Cache weekly off days
        week_off = payslip.contract_id.get_week_off_for_date(date_from)
        weekly_off = int(week_off.get('weekly_off'))
        sec_weekly_off = int(week_off.get('sec_weekly_off') or -1)

        penalty_dates = set(payslip.penalty_week_offs.split(', ')) if payslip.penalty_week_offs else set()
        # Fractional leave values (0.5 for half-day leaves, 1.0 for full days)
        leave_day_fractions = payslip.employee_id.get_leave_day_fractions(date_from.date(), date_to.date())
        paid_leave_fractions = payslip.employee_id.get_leave_day_fractions(
            date_from.date(), date_to.date(), paid_only=True)
        paid_leave_dates = set(paid_leave_fractions)
        unpaid_leave_dates = set(leave_day_fractions) - paid_leave_dates
        num_days = calendar.monthrange(date_from.year, date_from.month)[1]
        today = fields.Date.today()

        for col in range(start_col, end_col + 1):
            col_letter = xlsxwriter.utility.xl_col_to_name(col)
            try:
                col_day = int(col_headers[col][1])
            except (IndexError, ValueError):
                continue

            if col_day > num_days:
                worksheet.write(f'{col_letter}{row}', '', normal_format)
                worksheet.write(f'{col_letter}{row + 1}', '', normal_format)
                continue

            date_in_month = date_from.date().replace(day=col_day)
            is_future_date = date_in_month > today
            is_before_doj = date_in_month < payslip.employee_id.doj
            is_after_relieving_date = payslip.employee_id.relieving_date and date_in_month > payslip.employee_id.relieving_date

            if (not payslip.date_from <= date_in_month <= payslip.date_to) or is_future_date or is_before_doj or is_after_relieving_date:
                worksheet.write(f'{col_letter}{row}', '', normal_format)
                worksheet.write(f'{col_letter}{row + 1}', '', normal_format)
                continue

            is_penalty = date_in_month.strftime('%d/%m/%Y') in penalty_dates

            attendance = next((att for att in attendances if att.date.day == col_day), None)

            if attendance:
                att_count = round(attendance.attendance_count, 2)
                # Paid leave on a worked day: a half-day leave adds on top
                # (1.0 worked + 0.5 leave shows 1.5, same as the payslip);
                # a full-day paid leave only tops the day up to 1.
                if att_count and date_in_month in paid_leave_fractions:
                    paid_fraction = paid_leave_fractions[date_in_month]
                    if paid_fraction < 1.0:
                        att_count = round(att_count + paid_fraction, 2)
                    else:
                        att_count = round(min(att_count + paid_fraction, 1.0), 2)
                ot_hours = round(attendance.ot_hours, 2) or ''

                if att_count == 0.0:
                    # working on holiday
                    #ot is applicable
                    if ot_hours and attendance.is_holiday:
                        worksheet.write(f'{col_letter}{row}', 'H',formats['public_holiday'])
                        worksheet.write(f'{col_letter}{row + 1}', ot_hours, normal_format)
                    # working on Weekly off
                    elif ot_hours or attendance.is_week_off:
                        format_type = 'penalty_weekly_off' if is_penalty else 'weekly_off'
                        worksheet.write(f'{col_letter}{row}', "W", formats[format_type])
                        worksheet.write(f'{col_letter}{row + 1}', ot_hours, normal_format)
                    else:
                        worksheet.write(f'{col_letter}{row}', 'NA', formats['na'])
                        worksheet.write(f'{col_letter}{row + 1}', "", normal_format)
                elif att_count > 0 and attendance.is_holiday:
                    worksheet.write(f'{col_letter}{row}', 'H' + ('1' if att_count == 1.0 else str(att_count)),
                                    formats['public_holiday'])
                    worksheet.write(f'{col_letter}{row + 1}', '', normal_format)
                elif att_count > 0 and attendance.is_week_off:
                    worksheet.write(f'{col_letter}{row}','W' + ('1' if att_count == 1.0 else str(att_count)), formats['weekly_off'])
                    worksheet.write(f'{col_letter}{row + 1}', '', normal_format)
                else:
                    worksheet.write(f'{col_letter}{row}', 1 if att_count == 1.0 else att_count, normal_format)
                    worksheet.write(f'{col_letter}{row + 1}', ot_hours, normal_format)

            else:
                if date_in_month in public_holiday_dates:
                    worksheet.write(f'{col_letter}{row}', 'H', formats['public_holiday'])
                elif date_in_month.weekday() in [weekly_off, sec_weekly_off]:
                    format_type = 'penalty_weekly_off' if is_penalty else 'weekly_off'
                    # A half-day leave on a weekly off shows its fraction but
                    # keeps the weekly-off color (same rule as the attendance
                    # report; the day is still paid once as a weekly off).
                    fraction = leave_day_fractions.get(date_in_month, 0.0)
                    worksheet.write(f'{col_letter}{row}',
                                    fraction if 0 < fraction < 1 else "W",
                                    formats[format_type])
                elif date_in_month in paid_leave_dates:
                    paid_fraction = paid_leave_fractions.get(date_in_month, 1.0)
                    if paid_fraction < 1:
                        worksheet.write(f'{col_letter}{row}', paid_fraction, formats['half_day'])
                    else:
                        worksheet.write(f'{col_letter}{row}', "P", formats['paid_leave'])
                elif date_in_month in unpaid_leave_dates:
                    unpaid_fraction = leave_day_fractions.get(date_in_month, 1.0)
                    worksheet.write(f'{col_letter}{row}',
                                    unpaid_fraction if unpaid_fraction < 1 else "A",
                                    formats['unpaid_leave'])
                else:
                    worksheet.write(f'{col_letter}{row}', "A", formats['unpaid_leave'])
                worksheet.write(f'{col_letter}{row + 1}', "", normal_format)


    @http.route('/salary_sheet/download', type='http', auth='user')
    def download_salary_sheet(self, **kwargs):
        date_from = kwargs.get('date_from')
        date_to = kwargs.get('date_to')
        department_ids = ast.literal_eval(kwargs.get('department_ids', '').strip("'")) if kwargs.get('department_ids') else []
        category_ids = ast.literal_eval(kwargs.get('category_ids', '').strip("'")) if kwargs.get('category_ids') else []
        structure_id = int(kwargs.get('structure_id'))
        aupl_employee_type = kwargs.get('aupl_employee_type')
        salary_mode = kwargs.get('salary_mode')
        hide_attendance_param =  kwargs.get('hide_attendance')
        hide_attendance =  False if hide_attendance_param == 'False' else True

        if date_from and date_to:
            date_from = datetime.strptime(date_from, '%Y-%m-%d')
            date_to = datetime.strptime(date_to, '%Y-%m-%d')

        public_holiday_dates = request.env['resource.calendar.leaves'].get_public_holidays()

        worker_structure = request.env.ref('aupl_payroll.aupl_payroll_employee_salary_structure')
        regular_structure = request.env.ref('aupl_payroll.aupl_payroll_new_worker_salary_structure')
        ctc_structure = request.env.ref('aupl_payroll.aupl_payroll_staff_ctc_salary_structure')

        domain = [('date_from', '>=', date_from), ('date_to', '<=', date_to),('struct_id','=',structure_id),('state', 'not in', ['cancel'])]
        if department_ids:
            domain.append(('department_id', 'in', department_ids))
        if category_ids:
            domain.append(('employee_id.category_ids', 'in', category_ids))
        if aupl_employee_type:
            domain.append(('employee_id.aupl_employee_type', '=', aupl_employee_type))
        if salary_mode:
            domain.append(('salary_mode', '=', salary_mode))


        payslips = request.env['hr.payslip'].search(domain)

        if not payslips:
            raise ValidationError('No Payslips found for the selected date range.')
        try:
            payslips = sorted(payslips,key=lambda p: (p.employee_id.department_id.name or '', int(p.employee_id.biometric_no)))
            if structure_id == regular_structure.id and not hide_attendance:
                return self.create_regular_pay_worksheet(payslips, date_from, date_to, public_holiday_dates)
            elif structure_id == ctc_structure.id and not hide_attendance:
                return self.create_ctc_worksheet(payslips, date_from, date_to, public_holiday_dates)
            elif structure_id == worker_structure.id and not hide_attendance:
                return self.create_contractor_pay_worksheet(payslips, date_from, date_to, public_holiday_dates)
            elif structure_id == worker_structure.id and hide_attendance:
                return self.create_contractor_pay_worksheet_hide(payslips, date_from, date_to, public_holiday_dates)
            elif structure_id == regular_structure.id  and hide_attendance:
                return self.regular_salary_sheet_hide_attendance(payslips, date_from, date_to)
            return None

        except Exception as e :
            raise ValidationError(str(e))

    @http.route('/download/punctuality_report/<int:wizard_id>', type='http', auth='user')
    def download_punctuality_report(self, wizard_id, **kwargs):
        wizard = request.env['punctuality.report.wizard'].browse(wizard_id)
        if not wizard or not wizard.preview_file:
            return request.not_found()

        file_data = base64.b64decode(wizard.preview_file)
        file_name = wizard.file_name or "punctuality_report.xlsx"
        return request.make_response(
            file_data,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="%s"' % file_name),
            ]
        )

class SalarySheetWizard(models.TransientModel):
    _name = 'salary.sheet.wizard'
    _description = 'Salary Sheet Wizard'

    date_from = fields.Date(string="Date From")
    date_to = fields.Date(string="Date To")
    department_ids = fields.Many2many('hr.department', string="Department")
    structure_id = fields.Many2one('hr.payroll.structure', 'Salary Structure', required=True)
    aupl_employee_type = fields.Selection([('staff', 'Staff'), ('labour', 'Labour')], string="Aupl Employee Type")
    hide_attendance = fields.Boolean('Hide Attendance')
    salary_mode = fields.Selection([('bank', 'Bank'),('cash', 'Cash')],'Salary Mode')
    category_ids = fields.Many2many('hr.employee.category', string='Tags')
    employee_count = fields.Integer(string='Employee Count', compute='_compute_employee_count')

    @api.depends('date_from', 'date_to', 'structure_id', 'department_ids', 'aupl_employee_type', 'salary_mode', 'category_ids')
    def _compute_employee_count(self):
        for wizard in self:
            if not (wizard.date_from and wizard.date_to and wizard.structure_id):
                wizard.employee_count = 0
                continue
            domain = [
                ('date_from', '>=', wizard.date_from),
                ('date_to', '<=', wizard.date_to),
                ('struct_id', '=', wizard.structure_id.id),
                ('state', 'not in', ['cancel']),
            ]
            if wizard.department_ids:
                domain.append(('department_id', 'in', wizard.department_ids.ids))
            if wizard.aupl_employee_type:
                domain.append(('employee_id.aupl_employee_type', '=', wizard.aupl_employee_type))
            if wizard.salary_mode:
                domain.append(('salary_mode', '=', wizard.salary_mode))
            if wizard.category_ids:
                domain.append(('employee_id.category_ids', 'in', wizard.category_ids.ids))
            payslips = self.env['hr.payslip'].search(domain)
            wizard.employee_count = len(payslips.mapped('employee_id'))

    @api.onchange('date_from')
    def _onchange_date_from(self):
        if self.date_from:
            next_month = self.date_from + relativedelta(months=1)
            last_day_of_month = next_month.replace(day=1) - relativedelta(days=1)
            self.date_to = last_day_of_month

    def download_salary_sheet(self):
        query_params = {
            'date_from': self.date_from,
            'date_to': self.date_to,
            'structure_id': self.structure_id.id,
            'hide_attendance': self.hide_attendance
        }
        if self.salary_mode:
            query_params['salary_mode'] = self.salary_mode
        if self.aupl_employee_type:
            query_params['aupl_employee_type'] = self.aupl_employee_type
        if self.department_ids:
            query_params['department_ids'] = self.department_ids.ids
        if self.category_ids:
            query_params['category_ids'] = self.category_ids.ids

        query_string = '&'.join(f"{key}={value}" for key, value in query_params.items())
        return {
            'type': 'ir.actions.act_url',
            'url': f'/salary_sheet/download?{query_string}',
            'target': 'new',
        }

class PunctualityReportWizard(models.TransientModel):
    _name = 'punctuality.report.wizard'
    _description = 'Punctuality Report'

    date_from = fields.Date(string="Date From")
    date_to = fields.Date(string="Date To")
    department_ids = fields.Many2many('hr.department', string="Department")
    aupl_employee_type = fields.Selection([('staff', 'Staff'), ('labour', 'Labour')], string="Aupl Employee Type")
    file_name =fields.Char('File Name')
    preview_file = fields.Binary('Preview')

    @api.onchange('date_from')
    def _onchange_date_from(self):
        if self.date_from:
            next_month = self.date_from + relativedelta(months=1)
            last_day_of_month = next_month.replace(day=1) - relativedelta(days=1)
            self.date_to = last_day_of_month

    def download_punctuality_report(self):
        """Generate Punctuality Report for Employees with early_in > 0 and late_in <= 0.0833 (5 minutes)"""
        time_now = datetime.now() + timedelta(hours=5.5)
        datetime_str = time_now.strftime("%d-%m-%Y_%H-%M-%S")
        file_name = f'Punctuality_Report_{datetime_str}.xlsx'
        file_buffer = BytesIO()

        # Prepare parameters
        employee_type = self.aupl_employee_type
        department_id = tuple(self.department_ids.ids)
        department_names = ', '.join(self.department_ids.mapped('name'))
        date_from_str = self.date_from.strftime("%Y-%m-%d")
        date_to_str = self.date_to.strftime("%Y-%m-%d")
        date_from = self.date_from.strftime("%d-%m-%Y")
        date_to = self.date_to.strftime("%d-%m-%Y")

        # Helper function to get SQL and params
        def build_queries(emp_type, dept_id):
            base_condition = "WHERE late_in <= 0.1"
            total_condition = "WHERE 1=1"
            params = []

            if emp_type:
                base_condition += " AND emp.aupl_employee_type = %s"
                total_condition += " AND emp.aupl_employee_type = %s"
                params.append(emp_type)
            if dept_id:
                base_condition += " AND soc.department_id in %s"
                total_condition += " AND soc.department_id in %s"
                params.append(dept_id)

            base_condition += " AND soc.date BETWEEN %s AND %s"
            total_condition += " AND soc.date BETWEEN %s AND %s"
            params += [date_from_str, date_to_str]

            query1 = f"""
                SELECT emp.biometric_no AS punch_code,
                    COUNT(*) AS occurrence_count
                FROM salary_ot_calculation soc
                JOIN hr_employee emp ON emp.id = soc.employee_id
                {base_condition}
                GROUP BY  emp.biometric_no
            """

            query2 = f"""
                SELECT emp.biometric_no AS punch_code,
                    MIN(emp.name) AS employee_name,
                    MIN(dp.name->>'en_US') AS department_name,
                    COUNT(DISTINCT soc.date) AS total_count
                FROM salary_ot_calculation soc
                JOIN hr_employee emp ON emp.id = soc.employee_id
                left join hr_department dp on dp.id = soc.department_id
                {total_condition}
                GROUP BY emp.biometric_no
            """

            return query1, query2, tuple(params)

        query1, query2, params = build_queries(employee_type, department_id)

        # Execute queries and load into DataFrames
        self.env.cr.execute(query1, params)
        result1 = self.env.cr.fetchall()
        df_occurrence = pd.DataFrame(result1, columns=['Punch Code','Occurrence Count'])

        self.env.cr.execute(query2, params)
        result2 = self.env.cr.fetchall()
        df_total = pd.DataFrame(result2, columns=['Punch Code', 'Employee Name','Department Name', 'Total Count'])

        # Merge data and calculate punctuality
        df = pd.merge(df_occurrence, df_total, on='Punch Code', how='outer').fillna(0)
        df['Occurrence Count'] = df['Occurrence Count'].astype(int)
        df['Total Count'] = df['Total Count'].astype(int)

        if df.empty or df['Total Count'].sum() == 0:
            raise UserError("No data found for the given criteria.")

        # Keep all rows, even if Occurrence Count is 0
        df['Punctuality'] = df['Occurrence Count'].astype(str) + '/' + df['Total Count'].astype(str)
        df['Punctuality Rate (%)'] = df.apply(
            lambda row: round((row['Occurrence Count'] / row['Total Count']) * 100, 2)
            if row['Total Count'] > 0 else 0, axis=1
        )
        df = df.sort_values(by='Punctuality Rate (%)', ascending=False)
        df = df[['Punch Code', 'Employee Name', 'Department Name', 'Punctuality', 'Punctuality Rate (%)']]

        # Export to Excel
        with pd.ExcelWriter(file_buffer, engine='xlsxwriter') as writer:
            workbook = writer.book
            worksheet = workbook.add_worksheet('Punctuality Report')
            writer.sheets['Punctuality Report'] = worksheet
            bold_format = workbook.add_format({'bold': True})
            normal_format = workbook.add_format()

            metadata = [
                ['Punctuality Report'],
                ['Date Range:', f'{date_from} to {date_to}'],
                ['Employee Type:', employee_type.capitalize() if employee_type  else ''],
                ['Departments:', department_names or ''],
            ]
            for row_num, row_data in enumerate(metadata):
                if len(row_data) == 1:
                    # Title row – fully bold
                    worksheet.write(row_num, 0, row_data[0], bold_format)
                else:
                    # Key in bold, value in normal
                    worksheet.write(row_num, 0, row_data[0], bold_format)
                    worksheet.write(row_num, 1, row_data[1], normal_format)
            start_row = len(metadata) + 1
            df.to_excel(writer, sheet_name='Punctuality Report', startrow=start_row, index=False)
            worksheet.set_column('A:F', 25)
        file_buffer.seek(0)
        encoded_file = base64.b64encode(file_buffer.read())
        wizard = self.create({
            'preview_file': encoded_file,
            'file_name': file_name,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/download/punctuality_report/{wizard.id}',
            'target': 'new',
        }


from markupsafe import Markup
from odoo import models, fields, _, api
from datetime import datetime, timedelta
from odoo.exceptions import UserError
from odoo.http import request
import io
import base64
from odoo.osv import expression

import xlsxwriter
from odoo import http
from datetime import datetime

class AdvanceSheet(http.Controller):

    @http.route('/advance_sheet/download', type='http', auth='user')
    def download_advance_sheet(self, **kwargs):
        date_from = kwargs.get('date_from')

        if date_from:
            date_from = datetime.strptime(date_from, '%Y-%m-%d')

        advance_sheet_record = request.env['generate.advance.sheet'].browse(int(kwargs.get('id')))

        advance_sheet_record.sudo().message_post(body=_("Advance Sheet Excel has been downloaded."))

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
            'text_wrap': True,'font_size': 12
        })

        col_headers = [
            ("A2", "Sr no."), ("B2", "Emp. Code"), ("C2", "Employee Name"),
            ("D2", "Father's Name"), ("E2", "Department"), ("F2", "Present Days"),
            ("G2", "Advance Bank"), ("H2", "Advance Cash"),
            ("I2", "Signature")
        ]

        for col, text in col_headers:
            worksheet.write(col, text, format_main)
            worksheet.set_row(1, 30)

        worksheet.merge_range('D1:F1',
                              f"ADVANCE SHEET FOR THE MONTH OF {date_from.strftime('%B-%Y').upper()}",
                              format_header)
        sr_no = 1
        end_row = 0
        sum_of_advance_bank = 0.0
        sum_of_advance_cash = 0.0
        sum_of_present_days = 0.0
        for i, product in enumerate(advance_sheet_record.advance_sheet_ids,
                                        start=3):
            worksheet.set_row(i-1, 30)
            worksheet.write(f'A{i}', sr_no, format_col)
            worksheet.write(f'B{i}', int(product.emp_code), format_col)
            worksheet.write(f'C{i}', product.employee_id.name, format_col)
            worksheet.write(f'D{i}', product.emp_father_name if product.emp_father_name else None, format_col)
            worksheet.write(f'E{i}', product.department_id.name if product.department_id else None, format_col)
            worksheet.write(f'F{i}', round(product.present_days, 2), format_col)
            worksheet.write(f'G{i}', product.advance_bank, format_col)
            worksheet.write(f'H{i}', product.advance_cash, format_col)
            worksheet.write(f'I{i}', '', format_col)
            sr_no += 1
            end_row = i
            sum_of_advance_bank += product.advance_bank
            sum_of_advance_cash += product.advance_cash
            sum_of_present_days += product.present_days
        worksheet.write(f'A{end_row+1}', None, format_header)
        worksheet.write(f'B{end_row+1}', None, format_header)
        worksheet.write(f'C{end_row + 1}', None, format_header)
        worksheet.write(f'D{end_row + 1}', None, format_header)
        worksheet.write(f'E{end_row + 1}', None, format_header)
        worksheet.write(f'F{end_row + 1}',"Grand Total", format_header)
        worksheet.write(f'G{end_row + 1}', sum_of_advance_bank, format_header)
        worksheet.write(f'H{end_row + 1}', sum_of_advance_cash, format_header)
        worksheet.write(f'I{end_row + 1}', None, format_header)
        worksheet.set_row(end_row, 30)
        workbook.close()

        file_content = output.getvalue()
        output.close()
        base64_file_content = base64.b64encode(file_content).decode('utf-8')

        response = request.make_response(
            base64.b64decode(base64_file_content),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', f'''attachment; filename="{date_from.strftime('%B-%Y').upper()}_Advance_Sheet.xlsx"''')
            ]
        )
        return response

    @http.route('/advance_sheet/advice_excel/download', type='http', auth='user')
    def generate_advice_excel(self, **kwargs):
        id = kwargs.get('id')
        advance_sheet = request.env['generate.advance.sheet'].browse(int(id))

        advance_sheet.sudo().message_post(body=_("HDFC Advice Excel sheet has been downloaded."))

        default_payroll_advice_email = request.env['ir.config_parameter'].sudo().get_param(
            'employee_payroll_advice_email')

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

        for col_num, header in enumerate(headers):
            if col_num == 1:
                worksheet.write(0, col_num, header, format_header_2)
            elif col_num in [5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19, 20, 22]:
                worksheet.write(0, col_num, header, normal_format_header)
            else:
                worksheet.write(0, col_num, header, format_header_1)

        excel_row = 2
        for line in advance_sheet.advance_sheet_ids:
            if line.advance_bank > 0:
                a_value = 'N'
                source_bic = (advance_sheet.bank_id.bic or '')[:4].upper() if advance_sheet.bank_id else ''
                dest_bic = (line.employee_id.bank_account_id.bank_id.bic or '')[:4].upper()
                if source_bic and dest_bic and source_bic == dest_bic:
                    a_value = 'I'

                beneficiary_name = (line.employee_id.name or "")[:40]
                customer_reference_number = (line.employee_id.name or "")[:20]

                worksheet.write(f'A{excel_row}', a_value, normal_format)
                worksheet.write(f'B{excel_row}', line.employee_id.bank_account_id.acc_number if a_value == 'I' else "",
                                normal_format)
                worksheet.write(f'C{excel_row}', line.employee_id.bank_account_id.acc_number or "", normal_format)
                worksheet.write(f'D{excel_row}', line.advance_bank, normal_format)
                worksheet.write(f'E{excel_row}', beneficiary_name, normal_format)
                worksheet.write(f'F{excel_row}', "", normal_format)
                worksheet.write(f'G{excel_row}', "", normal_format)
                worksheet.write(f'H{excel_row}', "", normal_format)
                worksheet.write(f'I{excel_row}', "", normal_format)
                worksheet.write(f'J{excel_row}', "", normal_format)
                worksheet.write(f'K{excel_row}', "", normal_format)
                worksheet.write(f'L{excel_row}', "", normal_format)
                worksheet.write(f'M{excel_row}', "", normal_format)
                worksheet.write(f'N{excel_row}', customer_reference_number, normal_format)
                worksheet.write(f'O{excel_row}', "", normal_format)
                worksheet.write(f'P{excel_row}', "", normal_format)
                worksheet.write(f'Q{excel_row}', "", normal_format)
                worksheet.write(f'R{excel_row}', "", normal_format)
                worksheet.write(f'S{excel_row}', "", normal_format)
                worksheet.write(f'T{excel_row}', "", normal_format)
                worksheet.write(f'U{excel_row}', "", normal_format)
                worksheet.write(f'V{excel_row}', "", normal_format)
                worksheet.write(f'X{excel_row}', "", normal_format)
                worksheet.write(f'W{excel_row}',
                                advance_sheet.date_of_generation if advance_sheet.date_of_generation else "",
                                date_format)
                worksheet.write(f'Y{excel_row}', line.employee_id.bank_account_id.bank_id.bic or "", normal_format)
                worksheet.write(f'Z{excel_row}', line.employee_id.bank_account_id.bank_id.name or "", normal_format)
                worksheet.write(f'AA{excel_row}', line.employee_id.bank_account_id.bank_id.street or "", normal_format)

                if line.employee_id.work_email:
                    worksheet.write(f'AB{excel_row}', line.employee_id.work_email, normal_format)
                elif default_payroll_advice_email:
                    worksheet.write(f'AB{excel_row}', default_payroll_advice_email, normal_format)
                else:
                    worksheet.write(f'AB{excel_row}', '', normal_format)

                worksheet.write(f'AC{excel_row}',
                                int(line.employee_id.biometric_no) if line.employee_id.biometric_no else "",
                                normal_format)

                excel_row += 1

        workbook.close()
        file_content = output.getvalue()
        output.close()

        response = request.make_response(
            file_content,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="Advance_Advice_Excel.xlsx"')
            ]
        )
        return response

    @http.route('/advance_sheet/yes_bank_excel/download', type='http', auth='user')
    def download_yes_bank_excel(self, **kwargs):
        id = kwargs.get('id')
        advance_sheet = request.env['generate.advance.sheet'].browse(int(id))

        advance_sheet.sudo().message_post(body=_("Yes Bank Advice Excel sheet has been downloaded."))

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet()

        headers = ['Employee Name', 'Account Number', 'IFSC Code', 'Amount', 'Mode']
        for col_num, header in enumerate(headers):
            worksheet.write(0, col_num, header)

        excel_row = 1
        for line in advance_sheet.advance_sheet_ids:
            if line.advance_bank > 0:
                row_data = [
                    line.employee_id.name,
                    line.employee_id.bank_account_id.acc_number,
                    line.employee_id.bank_account_id.bank_id.bic or "",
                    line.advance_bank,
                    'NEFT' if line.employee_id.bank_account_id.bank_id.id == advance_sheet.bank_id.id else ''
                ]
                for col_num, cell_value in enumerate(row_data):
                    worksheet.write(excel_row, col_num, cell_value)
                excel_row += 1

        workbook.close()
        file_content = output.getvalue()
        output.close()

        response = request.make_response(
            file_content,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="yes_bank_report.xlsx"')
            ]
        )
        return response


class GenerateAdvanceSheet(models.Model):
    _name = 'generate.advance.sheet'
    _description = 'Generate Advance Sheet'
    _inherit = ['mail.thread']
    _order = 'date_of_generation desc'

    name = fields.Char(string='Name', compute='_compute_name')
    date_of_generation = fields.Date(string='Date of Generation',default=datetime.today(), tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirm', 'Confirmed'),
        ('advance_generated', 'Advance Generated'),
        ('cancel', 'Cancelled')], string='Status', default='draft',readonly=True, copy=False, index=True, tracking=True)
    advance_sheet_ids = fields.One2many('advance.sheet', 'generate_advance_id',string='Employee Sheet', tracking=True)
    number_loan_entries = fields.Integer('Loan Entries',compute='compute_number_loan_entries')
    department_ids = fields.Many2many('hr.department', string="Departments")
    category_ids = fields.Many2many('hr.employee.category', string='Tags')
    structure_type_id = fields.Many2one('hr.payroll.structure.type', string='Salary Structure Type')
    advance_line_count = fields.Integer('Advance Line Count',compute='compute_advance_line_count')
    aupl_employee_type = fields.Selection([('staff', 'Staff'), ('labour', 'Labour')], string="Aupl Employee Type")
    total_adv_bank = fields.Float('Total Advance Bank',compute='compute_total_adv_bank')
    total_adv_cash = fields.Float('Total Advance Cash',compute='compute_total_adv_cash')
    bank_id = fields.Many2one('res.bank', string='Bank', default=lambda self: self.env.company.partner_id.bank_ids[:1].bank_id)
    
    def compute_total_adv_bank(self):
        for rec in self:
            rec.total_adv_bank = sum(rec.advance_sheet_ids.mapped('advance_bank'))

    def compute_total_adv_cash(self):
        for rec in self:
            rec.total_adv_cash = sum(rec.advance_sheet_ids.mapped('advance_cash'))

    @api.depends('structure_type_id', 'aupl_employee_type', 'date_of_generation')
    def _compute_name(self):
        for rec in self:
            parts = []
            if rec.date_of_generation:
                parts.append(rec.date_of_generation.strftime('%B %Y'))  # e.g., May 2025
            if rec.structure_type_id:
                parts.append(rec.structure_type_id.name)
            if rec.aupl_employee_type:
                # Get the label from selection field
                label = dict(self._fields['aupl_employee_type'].selection).get(rec.aupl_employee_type)
                if label:
                    parts.append(label)
            rec.name = ' - '.join(parts)

    def compute_advance_line_count(self):
        for rec in self:
            rec.advance_line_count = len(rec.advance_sheet_ids)

    def action_advance_line(self):
        action = self.env.ref('aupl_payroll.action_advance_sheet_tree')._get_action_dict()
        action['domain'] = [('generate_advance_id', '=', self.id)]
        return action

    def action_loan_entries(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Loan Entries"),
            "res_model": "hr.loan",
            'view_mode': 'tree,form',
            "context": {
                "create": 0
            },
            "domain": [('generate_advance_id', '=', self.id)]
        }

    def compute_number_loan_entries(self):
        self.number_loan_entries = self.env['hr.loan'].search_count([('generate_advance_id', '=', self.id)])

    def action_print_advance_sheet(self):
        date_from = self.date_of_generation.replace(day=1)
        date_to = self.date_of_generation-timedelta(days=1)
        return {
            'type': 'ir.actions.act_url',
            'url': f'/advance_sheet/download?date_from={date_from}&date_to={date_to}&id={self.id}',
            'target': 'new',
        }

    def generate_advice_excel(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/advance_sheet/advice_excel/download?id={self.id}',
            'target': 'new',
        }

    def generate_yes_bank_excel(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/advance_sheet/yes_bank_excel/download?id={self.id}',
            'target': 'new',
        }

    def action_confirm(self):
        for rec in self:
            rec.state = 'confirm'

    def action_delete_all_line(self):
        for rec in self:
            if rec.advance_sheet_ids:
                rec.advance_sheet_ids.unlink()

    def action_advance_generated(self):
        self.ensure_one()

        if not self.advance_sheet_ids:
            raise UserError(_("There are no advance sheet records. Loan records cannot be generated."))

        # Cancel existing approved loans linked to this advance
        # existing_loans = self.env['hr.loan'].search([
        #     ('generate_advance_id', '=', self.id),
        #     ('state', '=', 'approve')
        # ])
        # if existing_loans:
        #     existing_loans.write({'state': 'cancel', 'generate_advance_id': False})

        Loan = self.env['hr.loan'].sudo()
        for rec in self.advance_sheet_ids:
            for disbursal_type, amount in [('sal_adv_bank', rec.advance_bank), ('sal_adv_cash', rec.advance_cash)]:
                if amount > 0.0:
                    loan = Loan.create({
                        'employee_id': rec.employee_id.id,
                        'date': self.date_of_generation,
                        'loan_amount': amount,
                        'payment_date': self.date_of_generation,
                        'disbursal_type': disbursal_type,
                        'generate_advance_id': self.id
                    })
                    loan.action_compute_installment()
                    loan.action_submit()
                    loan.action_approve()
                    rec.loan_id = loan.id

        self.message_post(body=_("Advance generated: Loans created for eligible employees."))
        self.state = 'advance_generated'

    def action_cancel(self):
        for rec in self:
            existing_loan_ids = self.env['hr.loan'].search(
                [('generate_advance_id', '=', self.id), ('state', '=', 'approve')])
            if existing_loan_ids:
                existing_loan_ids.state = 'cancel'
                existing_loan_ids.generate_advance_id = False
            if rec.advance_sheet_ids:
                rec.advance_sheet_ids.loan_id = None
            rec.state = 'cancel'


    def action_set_to_draft(self):
        for rec in self:
            rec.state = 'draft'

    def action_load_employees(self):
        if self.advance_sheet_ids:
            self.advance_sheet_ids.unlink()
        domain = [('allow_advance','=',True)]
        if self.department_ids:
            domain = expression.AND([
                domain,
                [('department_id', 'child_of', self.department_ids.ids)]
            ])
        if self.category_ids:
            domain = expression.AND([
                domain,
                [('category_ids', 'in', self.category_ids.ids)]
            ])
        if self.structure_type_id:
            domain = expression.AND([
                domain,
                [('contract_ids.structure_type_id', '=', self.structure_type_id.id)]
            ])
        if self.aupl_employee_type:
            domain = expression.AND([
                domain,
                [('aupl_employee_type', '=', self.aupl_employee_type)]
            ])

        employees = self.env['hr.employee'].search(domain)
        date_from = self.date_of_generation.replace(day=1)
        for emp in employees:
            salary_records = emp.get_total_days(date_from, self.date_of_generation)
            if salary_records > 21.0:
                advance_criteria = self.env['advance.criteria'].search(
                    [('attendance_from', '<=', 21.0),
                     ('attendance_to', '>=', 21.0)])
            else:
                advance_criteria = self.env['advance.criteria'].search(
                    [('attendance_from', '<=', salary_records),
                     ('attendance_to', '>=', salary_records)])
            if salary_records:
                advance_sheet = {
                    'generate_advance_id': self.id,
                    'employee_id': emp.id,
                    'present_days': salary_records,
                    'advance_bank': advance_criteria.advance_limit if emp.disbursal_type == 'sal_adv_bank' or not emp.disbursal_type else 0.0,
                    'advance_cash': advance_criteria.advance_limit if emp.disbursal_type == 'sal_adv_cash' else 0.0
                }
                self.env['advance.sheet'].sudo().create(advance_sheet)

        self.message_post(body=_("Employees loaded successfully. Total lines: %s") % len(self.advance_sheet_ids))


class AdvanceSheet(models.Model):
    _name = 'advance.sheet'
    _description = 'Advance Sheet'

    generate_advance_id = fields.Many2one('generate.advance.sheet',string='Generate Advance', required=True, ondelete='cascade', index=True, copy=False)
    employee_id = fields.Many2one('hr.employee', string='Employee Name')
    department_id = fields.Many2one(related="employee_id.department_id", string='Department')
    emp_code = fields.Char('Emp.code' , related='employee_id.biometric_no')
    emp_father_name = fields.Char("Father's Name",related='employee_id.employee_father_name')
    present_days = fields.Float('Present Days')
    advance_bank = fields.Float('Advance Bank')
    advance_cash = fields.Float('Advance Cash')
    loan_id = fields.Many2one('hr.loan',string='Loan')


    def unlink(self):
        for record in self:
            # If loan_id is present, post a message on the loan's chatter
            if record.generate_advance_id:
                employee_name = record.employee_id.name if record.employee_id else "Unknown Employee"
                message = f"Record for Employee '{employee_name}' has been deleted from the advance sheet."
                # Posting the message to the loan's chatter
                record.generate_advance_id.message_post(body=message)
        return super().unlink()

    def write(self, vals):
        result = super(AdvanceSheet, self).write(vals)  # Call write first

        for record in self:
            changes = []

            if 'advance_cash' in vals and record.advance_cash != vals['advance_cash']:
                changes.append(f"Advance Cash: {record.advance_cash} → {vals['advance_cash']}")

            if 'advance_bank' in vals and record.advance_bank != vals['advance_bank']:
                changes.append(f"Advance Bank: {record.advance_bank} → {vals['advance_bank']}")

            if changes and record.generate_advance_id:
                employee_name = record.employee_id.display_name or "Unknown Employee"
                message = f"Advance sheet for employee <b>{employee_name}</b> was modified:<br/>"
                message += "<br/>".join([f"• {change}" for change in changes])
                record.generate_advance_id.message_post(body=Markup(message))

        return result  # Moved outside the loop
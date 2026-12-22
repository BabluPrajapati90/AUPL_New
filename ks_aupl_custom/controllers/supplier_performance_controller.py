# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request
import io
import base64
import xlsxwriter
from datetime import datetime
from odoo.exceptions import ValidationError


class SupplierPerformanceController(http.Controller):
    @http.route('/supplier_performance_report/download', type='http', auth='user')
    def download_supplier_performance_report(self, date_from, date_to, **kwargs):
        if date_from and date_to:
            date_from = datetime.strptime(date_from, '%Y-%m-%d')
            date_to = datetime.strptime(date_to, '%Y-%m-%d')
        stock_pickings = request.env['stock.picking'].search([
            ('state', '=', 'done'),
            ('date_done', '>=', date_from),
            ('date_done', '<=', date_to)
        ])

        if not stock_pickings:
            raise ValidationError("No supplies in the selected Date Range")

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output)
        worksheet = workbook.add_worksheet()
        main_header_format = workbook.add_format({
            'align': 'center',
            'text_wrap': True,
            'border': 1,
            'bold': True,
            'font_size': 14,
            'bg_color': 'yellow'
        })
        heading_format = workbook.add_format({'bold': True, 'font_size': 9})
        table_heading_format = workbook.add_format({
            'border': 1,
            'bold': True,
            'font_size': 9,
            'align': 'center'
        })
        table_content_format = workbook.add_format({
            'font_size': 8,
            'align': 'center',
            'border': 1
        })

        worksheet.set_column('A:A', 30)
        worksheet.set_row(0, 20)
        worksheet.set_row(5, 15)
        worksheet.set_column('B:D', 25)
        worksheet.set_column('E:E', 40)
        worksheet.set_column('F:F', 20)
        worksheet.set_column('G:G', 30)
        worksheet.set_column('H:K', 22)
        worksheet.merge_range('A1:H1', "SUPPLIER PERFORMANCE DATA", main_header_format)
        worksheet.write('A3', f"PERFORMANCE PERIOD: {date_from.strftime('%b %y')} - {date_to.strftime('%b %y')}",
                        heading_format)

        headings = [
            "SUPPLIER NAME",
            "TOTAL NO. OF UNITS SUPPLIED",
            "NO. OF UNITS REJECTED",
            "QUALITY MARKS",
            "NO. OF UNITS WITH LESSER QUANTITY THAN PO",
            "QUANTITY MARKS",
            "NO. OF UNITS WITH LATE DELIVERY",
            "DELIVERY MARKS",
            "TOTAL MARKS",
            "GRADE",
        ]

        for col, heading in enumerate(headings):
            worksheet.write(4, col, heading, table_heading_format)

        row = 5
        partners = stock_pickings.mapped('partner_id')
        for partner in partners:
            worksheet.write(row, 0, partner.name, table_content_format)
            line_ids = stock_pickings.filtered(lambda x: x.partner_id == partner).move_ids_without_package

            # 1. TOTAL NO. OF SUPPLIES
            total_supplies = sum(line_ids.mapped('quantity'))
            worksheet.write(row, 1, total_supplies, table_content_format)

            # 2. NO. OF REJECTED SUPPLIES
            rejected_supplies = sum(line_ids.mapped('rejected_quantity'))
            worksheet.write(row, 2, rejected_supplies, table_content_format)

            # 3. QUALITY MARKS
            quality_marks = self.calculate_marks(rejected_supplies, total_supplies, 40)
            worksheet.write(row, 3, quality_marks, table_content_format)

            # 4. NO. OF SUPPLIES WITH LESSER QUANTITY THAN PO
            lesser_qty_supplies = sum(line_ids.filtered(
                lambda x: x.product_uom_qty > x.quantity and x.partner_id == partner).mapped('quantity'))
            worksheet.write(row, 4, lesser_qty_supplies, table_content_format)

            # 5. QUANTITY MARKS
            quantity_marks = self.calculate_marks(lesser_qty_supplies, total_supplies, 30)
            worksheet.write(row, 5, quantity_marks, table_content_format)

            # 6. NO. OF SUPPLIES WITH LATE DELIVERY
            late_delivery_supplies = sum(line_ids.filtered(
                lambda x: x.picking_id.scheduled_date.date() < x.picking_id.date_done.date() and x.partner_id == partner
            ).mapped('quantity'))
            worksheet.write(row, 6, late_delivery_supplies, table_content_format)

            # 7. DELIVERY MARKS
            delivery_marks = self.calculate_marks(late_delivery_supplies, total_supplies, 30)
            worksheet.write(row, 7, delivery_marks, table_content_format)

            # 8. TOTAL MARKS
            total_marks = quality_marks + quantity_marks + delivery_marks
            worksheet.write(row, 8, total_marks, table_content_format)

            # 9. GRADE
            grade = self.calculate_grade(quality_marks, quantity_marks, delivery_marks)
            worksheet.write(row, 9, grade, table_content_format)

            row += 1

        workbook.close()
        file_content = output.getvalue()
        output.close()
        base64_file_content = base64.b64encode(file_content).decode('utf-8')
        response = request.make_response(
            base64.b64decode(base64_file_content),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="supplier_performance_report.xlsx"')
            ]
        )
        return response

    # Function to calculate quality, quantity and delivery marks
    def calculate_marks(self, field1, field2, max_marks):
        if field1 == 0:
            return max_marks
        percentage = (field1 / field2) * 100
        marks = 0
        if percentage < 5:
            marks = max_marks
        elif 5 <= percentage < 10:
            marks = max_marks - 10
        elif percentage >= 10:
            marks = 0
        return marks

    # Function to calculate grade
    def calculate_grade(self, quality_marks, quantity_marks, delivery_marks):
        percentage = (quality_marks + quantity_marks + delivery_marks)
        if percentage >= 80:
            return 'A'
        elif 80 >= percentage >= 60:
            return 'B'
        elif percentage < 60:
            return 'C'

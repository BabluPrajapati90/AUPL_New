# -*- coding: utf-8 -*-
import base64
import io
import json
import urllib.parse

import xlsxwriter
from odoo import http
from odoo.http import request


class IMMaterialReconciliationController(http.Controller):
    """Download IM Material Reconciliation report as Excel."""

    @http.route('/im_material_reconciliation_report/download', type='http', auth='user')
    def download_report(self, active_domain='[]', active_ids='', **kwargs):
        domain = json.loads(active_domain or '[]')
        line_env = request.env['mrp.material.reconciliation.line']

        # If specific records are selected, export those; otherwise export all visible lines.
        if active_ids:
            ids = [int(x) for x in active_ids.split(',') if x.isdigit()]
            if domain:
                lines = line_env.search(domain).filtered(lambda l: l.id in ids)
            else:
                lines = line_env.browse(ids)
        else:
            lines = line_env.search(domain)

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('IM Material Reconciliation')

        # Formats
        title_format = workbook.add_format({
            'bold': True, 'font_size': 14, 'align': 'center', 'valign': 'vcenter',
            'bg_color': '#FFC000', 'border': 1,
        })
        header_format = workbook.add_format({
            'bold': True, 'font_size': 9, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'bg_color': '#F2F2F2', 'border': 1,
        })
        base_cell_format = workbook.add_format({
            'font_size': 9, 'align': 'center', 'valign': 'vcenter', 'border': 1,
        })
        base_left_cell_format = workbook.add_format({
            'font_size': 9, 'align': 'left', 'valign': 'vcenter', 'border': 1,
        })
        base_number_format = workbook.add_format({
            'font_size': 9, 'align': 'right', 'valign': 'vcenter', 'border': 1,
            'num_format': '0.00',
        })
        total_name_format = workbook.add_format({
            'bold': True, 'font_size': 9, 'align': 'left', 'valign': 'vcenter',
            'border': 1, 'bg_color': '#E7E6E6',
        })
        total_number_format = workbook.add_format({
            'bold': True, 'font_size': 9, 'align': 'right', 'valign': 'vcenter',
            'border': 1, 'bg_color': '#E7E6E6', 'num_format': '0.00',
        })

        # Light alternating group colors keyed by MO
        group_colors = ['#FFF9E6', '#E6F7FF']
        group_formats = {}
        for color in group_colors:
            group_formats[color] = {
                'cell': workbook.add_format({
                    'font_size': 9, 'align': 'center', 'valign': 'vcenter',
                    'border': 1, 'bg_color': color,
                }),
                'left': workbook.add_format({
                    'font_size': 9, 'align': 'left', 'valign': 'vcenter',
                    'border': 1, 'bg_color': color,
                }),
                'number': workbook.add_format({
                    'font_size': 9, 'align': 'right', 'valign': 'vcenter',
                    'border': 1, 'num_format': '0.00', 'bg_color': color,
                }),
            }

        # Title
        worksheet.merge_range(0, 0, 0, 17, 'IM Material Reconciliation Report', title_format)
        worksheet.set_row(0, 25)

        headers = [
            'SO Number', 'MO Number', 'MO Start Date', 'Customer', 'Item Name',
            'Ordered/Produced', 'OK/Rej/Untraced', 'Material TYPE', 'MB Ratio',
            'Per Pcs Weight', 'BOM Item', 'UOM', 'Qty As Per BOM',
            'Qty Issued From Store', 'Qty Actual Consumption',
            'Qty Returned To Store', 'Qty Balance At Workshop',
            'Difference Between BOM And Actual',
        ]

        for col, header in enumerate(headers):
            worksheet.write(2, col, header, header_format)
        worksheet.set_row(2, 45)

        # Column widths
        worksheet.set_column(0, 0, 16)   # SO Number
        worksheet.set_column(1, 1, 16)   # MO Number
        worksheet.set_column(2, 2, 16)   # MO Start Date
        worksheet.set_column(3, 3, 22)   # Customer
        worksheet.set_column(4, 4, 28)   # Item Name
        worksheet.set_column(5, 5, 18)   # Ordered/Produced
        worksheet.set_column(6, 6, 18)   # OK/Rej/Untraced
        worksheet.set_column(7, 7, 16)   # Material TYPE
        worksheet.set_column(8, 8, 12)   # MB Ratio
        worksheet.set_column(9, 9, 14)   # Per Pcs Weight
        worksheet.set_column(10, 10, 28) # BOM Item
        worksheet.set_column(11, 11, 10) # UOM
        worksheet.set_column(12, 17, 20) # numeric columns

        current_mo = None
        color_index = -1

        for row_idx, line in enumerate(lines, start=3):
            is_total = line.is_total_row

            if is_total:
                cell_fmt = total_name_format
                left_fmt = total_name_format
                num_fmt = total_number_format
            else:
                # Change color each time the MO changes
                if line.mo_id != current_mo:
                    current_mo = line.mo_id
                    color_index = (color_index + 1) % len(group_colors)
                color = group_colors[color_index]
                cell_fmt = group_formats[color]['cell']
                left_fmt = group_formats[color]['left']
                num_fmt = group_formats[color]['number']

            material_type_label = ''
            if line.material_type:
                material_type_label = dict(
                    line._fields['material_type']._description_selection(line.env)
                ).get(line.material_type, line.material_type)

            values = [
                line.so_name or '',
                line.mo_name or '',
                line.mo_start_date.strftime('%d-%m-%Y') if line.mo_start_date else '',
                line.customer_id.name or '',
                line.product_id.display_name or '',
                line.ordered_produced or '',
                line.ok_rej_untraced or '',
                material_type_label,
                line.mb_ratio,
                line.per_pcs_weight,
                line.bom_component_name or '',
                line.uom_id.name or '',
                line.bom_qty,
                line.issued_qty,
                line.consumed_qty,
                line.returned_qty,
                line.balance_qty,
                line.difference_qty,
            ]

            for col_idx, value in enumerate(values):
                if isinstance(value, (int, float)):
                    worksheet.write(row_idx, col_idx, value, num_fmt)
                elif col_idx in (4, 10, 11):  # left aligned text columns
                    worksheet.write(row_idx, col_idx, value, left_fmt)
                else:
                    worksheet.write(row_idx, col_idx, value, cell_fmt)

        workbook.close()
        file_content = output.getvalue()
        output.close()

        filename = 'IM_Material_Reconciliation_Report.xlsx'
        return request.make_response(
            file_content,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="%s"' % filename),
            ]
        )

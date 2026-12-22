# -*- coding: utf-8 -*-
import io
import json

import xlsxwriter
from odoo import http
from odoo.http import request


class JobworkReconciliationController(http.Controller):
    """Download Jobwork Reconciliation report as Excel."""

    @http.route('/jobwork_reconciliation_report/download', type='http', auth='user')
    def download_report(self, active_domain='[]', active_ids='', **kwargs):
        domain = json.loads(active_domain or '[]')
        line_env = request.env['jobwork.reconciliation.line']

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
        worksheet = workbook.add_worksheet('Jobwork Reconciliation')

        # Formats
        title_format = workbook.add_format({
            'bold': True, 'font_size': 14, 'align': 'center', 'valign': 'vcenter',
            'bg_color': '#FFC000', 'border': 1,
        })
        header_format = workbook.add_format({
            'bold': True, 'font_size': 9, 'align': 'center', 'valign': 'vcenter',
            'text_wrap': True, 'bg_color': '#F2F2F2', 'border': 1,
        })
        cell_format = workbook.add_format({
            'font_size': 9, 'align': 'center', 'valign': 'vcenter', 'border': 1,
        })
        number_format = workbook.add_format({
            'font_size': 9, 'align': 'right', 'valign': 'vcenter', 'border': 1,
            'num_format': '0.00',
        })

        # Title
        worksheet.merge_range(0, 0, 0, 29, 'Jobwork Reconciliation Report', title_format)
        worksheet.set_row(0, 25)

        headers = [
            'S.No', 'Customer', 'SO Number', 'SO Delivery Status', 'Product', 'Unit',
            'Ordered Qty', 'Opening Balance', 'Total Incoming (GRN Qty)', 'Total Available (Opening + GRN)',
            'UV WIP Qty', 'UV Issued', 'UV Produced OK', 'UV Oil Mark', 'UV Moulding Mark',
            'UV Process Rejection', 'UV (-1)', 'UV Untraced',
            'Dispatch OK Qty', 'Dispatch Rejection', 'Dispatch Oil Mark',
            'Dispatch Moulding Mark', 'Dispatch (-1)', 'Total Dispatched',
            'Bal Raw Material', 'Bal OK (Fin. Goods)', 'Bal Rejection',
            'Bal Oil / Moulding', 'Bal (-1)', 'Total Bal With Co.',
            'Difference (Should = 0)', 'Status',
        ]

        for col, header in enumerate(headers):
            worksheet.write(2, col, header, header_format)
        worksheet.set_row(2, 45)

        # Column widths
        worksheet.set_column(0, 0, 6)    # S.No
        worksheet.set_column(1, 1, 22)   # Customer
        worksheet.set_column(2, 2, 16)   # SO Number
        worksheet.set_column(3, 3, 18)   # SO Delivery Status
        worksheet.set_column(4, 4, 28)   # Product
        worksheet.set_column(5, 5, 10)   # Unit
        worksheet.set_column(6, 30, 14)  # numeric columns
        worksheet.set_column(31, 31, 18) # Status

        float_fields = {
            'ordered_qty', 'opening_balance', 'total_incoming', 'total_available',
            'wip_qty', 'uv_issued', 'uv_produced_ok', 'uv_oil_mark', 'uv_moulding_mark',
            'uv_process_rejection', 'uv_minus_one', 'uv_untraced',
            'dispatch_ok_qty', 'dispatch_rejection', 'dispatch_oil_mark',
            'dispatch_moulding_mark', 'dispatch_minus_one', 'total_dispatched',
            'bal_raw_material', 'bal_ok', 'bal_rejection', 'bal_oil_moulding',
            'bal_minus_one', 'total_balance', 'difference',
        }

        for row_idx, line in enumerate(lines, start=3):
            values = [
                line.sequence,
                line.customer_id.name or '',
                line.so_name or '',
                dict(line._fields['so_delivery_status']._description_selection(line.env)).get(
                    line.so_delivery_status, line.so_delivery_status or ''),
                line.product_id.display_name or '',
                line.product_uom_id.name or '',
                line.ordered_qty,
                line.opening_balance,
                line.total_incoming,
                line.total_available,
                line.wip_qty,
                line.uv_issued,
                line.uv_produced_ok,
                line.uv_oil_mark,
                line.uv_moulding_mark,
                line.uv_process_rejection,
                line.uv_minus_one,
                line.uv_untraced,
                line.dispatch_ok_qty,
                line.dispatch_rejection,
                line.dispatch_oil_mark,
                line.dispatch_moulding_mark,
                line.dispatch_minus_one,
                line.total_dispatched,
                line.bal_raw_material,
                line.bal_ok,
                line.bal_rejection,
                line.bal_oil_moulding,
                line.bal_minus_one,
                line.total_balance,
                line.difference,
                line.status or '',
            ]

            for col_idx, value in enumerate(values):
                fmt = number_format if isinstance(value, (int, float)) else cell_format
                worksheet.write(row_idx, col_idx, value, fmt)

        workbook.close()
        file_content = output.getvalue()
        output.close()

        filename = 'Jobwork_Reconciliation_Report.xlsx'
        return request.make_response(
            file_content,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename="%s"' % filename),
            ]
        )

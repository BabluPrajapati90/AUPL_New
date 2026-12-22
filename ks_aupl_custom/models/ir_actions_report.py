import base64
import io
import os
from PIL import Image
from PyPDF2 import PdfFileReader, PdfFileWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from odoo import models, _, exceptions


class IrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    def _convert_image_to_pdf(self, image_data):
        """Convert image to PDF using a temporary file approach to avoid BytesIO issues"""
        try:
            # Create a temporary file
            temp_img_path = "/tmp/temp_image_" + os.urandom(8).hex()
            with open(temp_img_path, 'wb') as f:
                f.write(image_data)

            # Open with PIL to get dimensions
            image = Image.open(temp_img_path)
            width, height = image.size

            # Create PDF
            pdf_buffer = io.BytesIO()
            c = canvas.Canvas(pdf_buffer, pagesize=(width, height))
            c.drawImage(temp_img_path, 0, 0, width=width, height=height)
            c.save()

            # Clean up
            os.remove(temp_img_path)

            pdf_buffer.seek(0)
            return pdf_buffer.getvalue()
        except Exception as e:
            # Log the error but don't stop execution
            print(f"Error converting image to PDF: {str(e)}")
            # Try to clean up temp file if it exists
            try:
                if os.path.exists(temp_img_path):
                    os.remove(temp_img_path)
            except:
                pass
            return None

    def _is_pdf_file(self, file_data):
        """Check if the file is a PDF by examining its header"""
        return file_data.startswith(b'%PDF')

    def _merge_pdfs_custom(self, invoice_obj, record_id, data=None):
        writer = PdfFileWriter()

        """Page 1: Delivery Note"""
        delivery_note = super(IrActionsReport, self)._render_qweb_pdf(
            'ks_aupl_custom.action_report_aupl_delivery_report', record_id)
        if delivery_note:
            delivery_note_reader = PdfFileReader(io.BytesIO(delivery_note[0]))
            for page in delivery_note_reader.pages:
                writer.addPage(page)

        """Page 2: E way bill"""
        delivery_order = invoice_obj.delivery_order_id
        eway_bill_id = delivery_order.l10n_in_ewaybill_id if delivery_order else None

        if eway_bill_id:
            eway_bill = super(IrActionsReport, self)._render_qweb_pdf(
                'l10n_in_ewaybill_stock.action_report_ewaybill', eway_bill_id[0].id)

            if eway_bill:
                eway_bill_reader = PdfFileReader(io.BytesIO(eway_bill[0]))
                for page in eway_bill_reader.pages:
                    writer.addPage(page)

        """Page 3: Process uploaded file (PDF or image) from PO from SO"""
        if invoice_obj.job_order_pdf:
            try:
                file_data = base64.b64decode(invoice_obj.job_order_pdf)

                # Check if the uploaded file is a PDF
                if self._is_pdf_file(file_data):
                    # Process as PDF
                    job_order_reader = PdfFileReader(io.BytesIO(file_data))
                    if job_order_reader:
                        for page in job_order_reader.pages:
                            writer.addPage(page)
                else:
                    # Process as image - convert to PDF first
                    pdf_data = self._convert_image_to_pdf(file_data)
                    if pdf_data:
                        job_order_reader = PdfFileReader(io.BytesIO(pdf_data))
                        if job_order_reader:
                            for page in job_order_reader.pages:
                                writer.addPage(page)
            except Exception as e:
                # Log error but continue with other pages
                print(f"Error processing job order document: {str(e)}")

        """Page 4: Reconciliation sheet from Invoice"""
        reconciliation_sheet = super(IrActionsReport, self)._render_qweb_pdf(
            'ks_aupl_custom.action_report_aupl_reconciliation_report', record_id)
        if reconciliation_sheet:
            reconciliation_sheet_reader = PdfFileReader(io.BytesIO(reconciliation_sheet[0]))
            for page in reconciliation_sheet_reader.pages:
                writer.addPage(page)

        merged_stream = io.BytesIO()
        writer.write(merged_stream)
        merged_pdf = merged_stream.getvalue()
        return merged_pdf, data['report_type']

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        result = super(IrActionsReport, self)._render_qweb_pdf(report_ref, res_ids, data)
        if not res_ids:
            return result
        if not isinstance(res_ids, list):
            return result
        for record_id in res_ids:
            if report_ref and report_ref == 'ks_aupl_custom.report_aupl_job_work_invoice':
                invoice = self.env['account.move'].browse(record_id)
                if invoice.job_type != 'job_work':
                    raise exceptions.UserError(_('This is job work invoice please select correct option'))
                else:
                    result = self._merge_pdfs_custom(invoice, record_id, data)
            if report_ref and report_ref == 'ks_aupl_custom.report_material_gate_pass_document':
                stock_picking = self.env['stock.picking'].browse(record_id)
                if stock_picking.state != 'done':
                    raise exceptions.UserError(_('Gate pass only printed once delivery done/validated'))
        return result
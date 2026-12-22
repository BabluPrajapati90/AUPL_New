from odoo import models, fields, api
from odoo.exceptions import ValidationError

class InspectionReport(models.Model):
    _name = 'inspection.report'
    _description = 'Inspection Report'

    reference_number = fields.Char(string='Unique Reference Number', default=lambda self:self.env['ir.sequence'].next_by_code('quality.inspection'))

    picking_id = fields.Many2one('stock.picking', string='Stock Picking')
    product_id = fields.Many2one('product.product', string='Product')
    po_challan_number = fields.Char(string='PO/SO/Challan Number', related='picking_id.origin', store=True)
    partner_id = fields.Many2one('res.partner', related='picking_id.rel_partner_id',store=True)
    # partner_name = fields.Char(string='Customer/Supplier Name', related='partner_id.name')
    material_type = fields.Selection(related='product_id.material_type', string='Raw Material Type')
    quantity = fields.Float(string='Quantity', default=0.0, digits=(16, 2))
    original_qty = fields.Float(string='Demand Qty', default=0.0, digits=(16, 2))
    quality_status = fields.Selection([
        ('acceptable', 'Acceptable'),
        ('un_acceptable', 'Un-Acceptable'),
        ('acceptable_under_deviation', 'Acceptable Under Deviation'),
        ('hold_for_decision', 'Hold for Decision')
    ], string='Quality Status')

    qc_checker_name = fields.Many2one('hr.employee', string='QC Checker Name')
    nature_of_inspection = fields.Selection([
        ('visual_inspection', 'VISUAL INSPECTION'),
        ('dimension_measurement', 'DIMENSION MEASUREMENT'),
        ('supplier_coa', 'SUPPLIER COA'),
        ('internal_lab_test_report', 'INTERNAL LAB TEST REPORT'),
        ('external_lab_test_report', 'EXTERNAL LAB TEST REPORT')
    ], string='Nature of Inspection/Testing')

    photo_ids = fields.Many2many('ir.attachment', string='Photos',
                                 domain=[('mimetype', 'in', ['image/jpeg', 'image/png', 'image/jpg'])])
    picking_state = fields.Selection(related="picking_id.state", store=True)

    @api.constrains('photo_ids')
    def _check_photo_types(self):
        for record in self:
            for attachment in record.photo_ids:
                if attachment.mimetype not in ['image/jpeg', 'image/png', 'image/jpg']:
                    raise ValidationError("Only JPG, JPEG, and PNG image formats are allowed.")

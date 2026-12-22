from math import floor
from odoo import api, models, fields

class PackingType(models.Model):
    _name = 'packing.type'

    name = fields.Char(string="Name")

class CoaInspection(models.Model):

    _name = 'coa.inspection'
    _description = "COA Inspection Report"

    product_id = fields.Many2one('product.product', string="Product")
    demanded_qty = fields.Float(string="Quantity", digits=(16, 2))
    sample_size = fields.Integer(compute='get_sample_size_value', store=True)
    critical_val = fields.Float(string="Critical", digits=(16, 2))
    critical_no_of_defects = fields.Float(compute='_compute_number_of_defects', string="Defect Count (Critical)", digits=(16, 2))
    # critical_defect_percentage = fields.Float(compute='_compute_number_of_defects', string="% Defect(Critical)", digits=(16, 2))
    major_val = fields.Float(string="Major", digits=(16, 2))
    major_no_of_defects = fields.Float(compute='_compute_number_of_defects', string="Defect Count (Major)", digits=(16, 2))
    # major_defect_percentage = fields.Float(compute='_compute_number_of_defects', string="% Defect(Major)", digits=(16, 2))
    minor_val = fields.Float(string="Minor", digits=(16, 2))
    minor_no_of_defects = fields.Float(compute='_compute_number_of_defects', string="Defect Count (Minor)", digits=(16, 2))
    # minor_defect_percentage = fields.Float(compute='_compute_number_of_defects', string="% Defect(Minor)", digits=(16, 2))
    color_val = fields.Selection([("pass", "Pass"), ("fail", "Fail")],string="Color")
    tape_test_val = fields.Selection([("pass", "Pass"), ("fail", "Fail")], string="Tape Test")
    moisture_val = fields.Selection([("pass", "Pass"), ("fail", "Fail")], string="Moisture")
    packing = fields.Selection([("tube", "Tube"), ("shrink_tight", "Shrink Tight"), ("tray", "Tray"), ("single", "Single Piece Packing")], string="Packing")
    packing_id = fields.Many2one('packing.type', string="Packing")
    # type_of_defect = fields.Selection([('visual', 'Visual'), ('reliability_test', 'Reliability Test')], string='Type of Defect')
    inverse_id_requisition = fields.Many2one('employee.purchase.requisition')
    coa_attachment_ids = fields.Many2many('ir.attachment',string='COA Attachment')
    rt_line = fields.One2many('reliability.test.line', 'coa_inspection_id')


    def _compute_number_of_defects(self):
        for rec in self:
            sample_size = rec.sample_size
            customer_id = self.inverse_id_requisition.partner_id
            product_inspection_details = self.env['quality.inspection'].search([
                ('product_template_id', '=', rec.product_id.product_tmpl_id.id),
                ('customer_id', '=', customer_id.id)], limit=1)
            if product_inspection_details and sample_size:
                # Calculate critical defects and percentages
                rec.critical_no_of_defects = floor((product_inspection_details.critical_val / 100) * sample_size)
                # rec.critical_defect_percentage = rec.critical_no_of_defects / sample_size * 100

                # Calculate major defects and percentages
                rec.major_no_of_defects = floor((product_inspection_details.major_val / 100) * sample_size)
                # rec.major_defect_percentage = rec.major_no_of_defects / sample_size * 100

                # Calculate minor defects and percentages
                rec.minor_no_of_defects = floor((product_inspection_details.minor_val / 100) * sample_size)
                # rec.minor_defect_percentage = rec.minor_no_of_defects / sample_size * 100
            else:
                rec.critical_no_of_defects = False
                # rec.critical_defect_percentage = False
                rec.major_no_of_defects = False
                # rec.major_defect_percentage = False
                rec.minor_no_of_defects = False
                # rec.minor_defect_percentage = False

    @api.depends('inverse_id_requisition.product_qty')
    def get_sample_size_value(self):
        for rec in self:
            if rec.inverse_id_requisition.product_qty:
                sampling_scheme = self.env['sample.scheme'].search(
                    [('sample_from', '<=', rec.inverse_id_requisition.product_qty),
                     ('sample_to', '>=', rec.inverse_id_requisition.product_qty)])
                rec.sample_size = sampling_scheme.sample_size

class ReliabilityTestLine(models.Model):
    _inherit = 'reliability.test.line'

    actual = fields.Many2one('reliability.test.expected','Actual')
    coa_inspection_id = fields.Many2one('coa.inspection',copy=False)
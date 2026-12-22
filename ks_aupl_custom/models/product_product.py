# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError

class ProductCategory(models.Model):
    _inherit = 'product.category'

    im_report_column = fields.Selection([
        ('granules', 'Granules'),
        ('master_batch', 'Master Batch'),
        ('polybag_hm', 'Polybag (HM, 18" x 22")'),
        ('polybag_ld', 'Polybag (LD, 45" x 29")'),
        ('plastic_blister_tray', 'Plastic Blister Tray'),
        ('tablet_cap_spring', 'Tablet Cap Spring'),
        ('tablet_logo_tikki', '30mm Tablet Logo Tikki'),
        ('corrugated_box', '7 Ply Corrugated Box (23"x16"x13")'),
        ('other', 'Other'),
    ], string='IM Report Column', default='other',
        help='Default IM Material Reconciliation report column for all products in this category.')


class ProductProduct(models.Model):
    _inherit = 'product.product'

    display_name = fields.Char(store=True)
    customer_id = fields.Many2one(related='product_tmpl_id.customer_id')

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        if not name:
            return super(ProductProduct, self).name_search(name, args, operator, limit)

        domain = [
            '|', 
            ('name', operator, name), 
            ('display_name', operator, name),
        ]
        return super(ProductProduct, self).name_search(name='', args=domain + (args or []), operator=operator, limit=limit)


class ProductTemplate(models.Model):
    _inherit = "product.template"

    moq = fields.Integer('Minimum Order Quantity')
    is_sfg = fields.Boolean('Is SFG?')
    is_fg = fields.Boolean('Is FG?')
    is_mould = fields.Boolean('Is Mould?')
    packing_charges_ids = fields.One2many('packing.charges', 'product_id', string='Packing Charges')
    is_sub_product = fields.Boolean('Is Sub Product')
    tracking = fields.Selection(tracking=True)
    name = fields.Char(tracking=True)

    customer_id = fields.Many2one('res.partner',domain=[('is_company', '=', True)])

    aupl_product_type = fields.Selection(
        [('manufacture', 'Self Production'), ('buy', 'Buy'), 
        ('job_work','Job Work'), ('maintenance','Maintenance'),
        ('fixture','Fixture'),('by_product','By Product')],
        string='AUPL Product Type'
    )
    material_type = fields.Selection([
        ('job_work', 'Job Work'),
        ('raw_material', 'Raw Material'),
        ('master_batch', 'Master Batch'),
        ('packing', 'Packing'),
        ('consumable_material', 'Consumable'),
        ('spare_parts', 'Spare Parts'),
        ('oil_geases_ink', 'Oil/Greases/Ink'),
        ('office_stationary', 'Office Stationary'),
    ], string='Raw Material Type')
    im_report_column = fields.Selection([
        ('granules', 'Granules'),
        ('master_batch', 'Master Batch'),
        ('polybag_hm', 'Polybag (HM, 18" x 22")'),
        ('polybag_ld', 'Polybag (LD, 45" x 29")'),
        ('plastic_blister_tray', 'Plastic Blister Tray'),
        ('tablet_cap_spring', 'Tablet Cap Spring'),
        ('tablet_logo_tikki', '30mm Tablet Logo Tikki'),
        ('corrugated_box', '7 Ply Corrugated Box (23"x16"x13")'),
        ('other', 'Other'),
    ], string='IM Report Column', default='other',
        help='Maps this product to a column in the IM Material Reconciliation report.')
    linked_sfg_id = fields.Many2one('product.template', string="Linked SFG",copy=False)
    coa_inspection_ids = fields.One2many('quality.inspection', 'product_template_id', string="COA Inspection")

    """Added this field to auto set the product based on type and to avoid user error"""

    def create_product_sfg(self):
        for record in self:
            if record.aupl_product_type in ['job_work', 'manufacture'] and record.is_fg:
                sfg_name = f'SFG - {record.name}'

                # Determine category based on product type
                category_xmlid = (
                    'ks_aupl_custom.product_category_job_work_sfg'
                    if record.aupl_product_type == 'job_work'
                    else 'ks_aupl_custom.product_category_sfg'
                )

                sfg_id = self.env['product.template'].create({
                    'name': sfg_name,
                    'is_sfg': True,
                    'aupl_product_type': record.aupl_product_type,
                    'detailed_type': 'product',
                    'invoice_policy': 'order',
                    'uom_id': record.uom_id.id,
                    'uom_po_id': record.uom_po_id.id,
                    'sale_ok': False,
                    'purchase_ok': False,
                    'tracking': 'lot',
                    'route_ids': [(5, 0, 0)],
                    'categ_id': self.env.ref(category_xmlid).id
                })
                sfg_id.route_ids = [(5, 0, 0)]
                record.linked_sfg_id = sfg_id.id

    def action_view_linked_sfg(self):
        """
        Smart button action to view linked SFG
        """
        self.ensure_one()

        return {
            'name': 'Linked SFG',
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'product.template',
            'res_id': self.linked_sfg_id.id,
            'view_id': self.env.ref('product.product_template_only_form_view').id,
            'target': 'current',
        }

    @api.onchange('route_ids','tracking')
    def onchange_route_tracking_ids(self):
        for rec in self:
            if rec.aupl_product_type in ['job_work', 'manufacture','fixture'] and sum([self.is_sfg, self.is_fg, self.is_mould]) == 1 and (rec._origin.route_ids != rec.route_ids or rec._origin.tracking != rec.tracking):
                raise ValidationError('You cannot change the configuration in routes or tracking')

    @api.constrains('is_sfg', 'is_fg', 'is_mould', 'aupl_product_type','is_sub_product')
    def _update_tracking_route_ids(self):
        for rec in self:
            if rec._context.get('stop_recursion'):
                continue
            # Reset to default
            if rec.detailed_type == 'product' and not rec.aupl_product_type:
                raise ValidationError("Please select an AUPL product type (Manufacture or Buy).")

            rec.route_ids = [(5, 0, 0)]
            rec.tracking = 'none'
            

            # Buy type handling
            if rec.aupl_product_type == 'buy':
                rec.route_ids = [(6, 0, [self.env.ref('purchase_stock.route_warehouse0_buy').id])]
                rec.sale_ok = False
                rec.purchase_ok = True
                continue

            # Manufacturing routes and tracking
            if rec.aupl_product_type in ['job_work', 'manufacture']:
                # Mould handling
                
                if rec.aupl_product_type == 'job_work' and  not ( (rec.sale_ok and rec.is_fg) or (not rec.sale_ok and rec.is_sfg)):
                    raise ValidationError("Job Work product must be FG/SFG with Can be Sold set")
      
                if rec.aupl_product_type == 'manufacture' and not (rec.is_fg or rec.is_sfg or rec.is_mould):
                    raise ValidationError("Self Production product must be FG/SFG/Mould")
                if rec.is_mould:
                    rec.tracking = 'serial'
                    rec.route_ids = [(6, 0, [
                        self.env.ref('mrp.route_warehouse0_manufacture').id,
                        self.env.ref('stock.route_warehouse0_mto').id
                    ])]
                    if rec.aupl_product_type == 'manufacture':
                        rec.categ_id = self.env.ref('ks_aupl_custom.product_category_job_work_mould').id

                # Finished Goods handling
                elif rec.is_fg:
                    rec.tracking = 'lot'
                    rec.route_ids = [(6, 0, [
                        self.env.ref('mrp.route_warehouse0_manufacture').id,
                        self.env.ref('stock.route_warehouse0_mto').id
                    ])]
                    if rec.aupl_product_type == 'manufacture':
                        rec.categ_id = self.env.ref('ks_aupl_custom.product_category_fg').id

                # Semi-Finished Goods handling
                elif rec.is_sfg:
                    rec.tracking = 'lot'
                    rec.route_ids = [(5, 0, 0)]
                    if rec.aupl_product_type == 'manufacture':
                        rec.categ_id = self.env.ref('ks_aupl_custom.product_category_sfg').id

            # Job Work Category Assignment
            if rec.aupl_product_type == 'job_work':
                if rec.is_fg:
                    rec.categ_id = self.env.ref('ks_aupl_custom.product_category_job_work_fg').id
                elif rec.is_sfg:
                    rec.categ_id = self.env.ref('ks_aupl_custom.product_category_job_work_sfg').id
                elif rec.is_mould:
                    rec.categ_id = self.env.ref('ks_aupl_custom.product_category_job_work_mould').id
            
            if rec.aupl_product_type in ['fixture']:
                rec.tracking = 'lot'
                rec.route_ids = [(6, 0, [
                        self.env.ref('mrp.route_warehouse0_manufacture').id,
                        self.env.ref('stock.route_warehouse0_mto').id
                    ])]
                rec = rec.with_context(stop_recursion=True)
                rec.is_sfg = False
                rec.is_fg = False
                rec.is_mould = False
            
            if rec.is_sub_product:
                rec.route_ids = [(6, 0, [
                        self.env.ref('mrp.route_warehouse0_manufacture').id,
                        self.env.ref('stock.route_warehouse0_mto').id
                    ])]

    @api.onchange('is_sfg', 'is_fg', 'is_mould')
    def onchange_any_sfg_uv_mould(self):
        true_count = sum([self.is_sfg, self.is_fg, self.is_mould])
        if true_count > 1:
            raise ValidationError("You can only select one of 'Is SFG', 'Is UV', or 'Is Mould' as True.")

class QualityInspection(models.Model):
    _name = 'quality.inspection'
    _description = 'Quality Inspection'

    product_id = fields.Many2one('product.product', string='Product Name')
    product_template_id = fields.Many2one('product.template', string='Product Template Name')
    customer_id = fields.Many2one('res.partner', string='Customer Name', domain="[('customer_rank', '>', 0), ('is_company', '=', True)]")
    type_of_defect = fields.Selection([('visual', 'Visual'),('reliability_test', 'Reliability Test')], string='Type of Defect', default='visual')
    defect_types = fields.Selection([
        ('critical', 'Critical'),
        ('major', 'Major'),
        ('minor', 'Minor'),
        ('colour', 'Colour'),
        ('tape_test', 'Tape Test'),
        ('moisture', 'Moisture'),
    ], string='Defect Types')
    value_of_visual = fields.Float('Visual Specifications')
    value_of_rt = fields.Char('RT Specifications')
    critical_val = fields.Float(string="Critical")
    major_val = fields.Float(string="Major")
    minor_val = fields.Float(string="Minor")
    rt_line = fields.One2many('reliability.test.line', 'qi_id')


class ReliabilityTestLine(models.Model):
    _name = 'reliability.test.line'
    _description = 'Reliability Test Line'

    test_name = fields.Many2one('reliability.test','Test Name')
    expected = fields.Many2one('reliability.test.expected','Expected')
    qi_id = fields.Many2one('quality.inspection', copy=False)

class ReliabilityTest(models.Model):
    _name = 'reliability.test'
    _description = 'Reliability Test'

    name = fields.Char('Name')


class ReliabilityTestExpected(models.Model):
    _name = 'reliability.test.expected'
    _description = 'Reliability Test Expected'

    name = fields.Char('Name')

class PackingCharges(models.Model):
    _name = 'packing.charges'
    _description = 'Packing Charges'

    product_id = fields.Many2one('product.template', string='Product')
    customer_id = fields.Many2one('res.partner', string='Customer', domain="[('customer_rank', '>', 0),('is_company', '=', True)]" )
    packing_unit_price = fields.Float("Packing Unit Price")

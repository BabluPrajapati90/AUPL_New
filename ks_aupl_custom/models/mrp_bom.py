from odoo import api,models, fields
from odoo.exceptions import UserError
import ast


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    production_per_hour = fields.Integer('Production per Hours', default=False, required=True,tracking=True)
    is_bom_added = fields.Boolean('Is BoM Added',copy=False)
    fixture_product_id = fields.Many2one('product.product','Fixture Product')
    mould_product_id = fields.Many2one('product.product','Mould Product')
    picking_type_id = fields.Many2one(tracking=True,copy=False)
    weight_per_pcs = fields.Float(string='Weight Per Pcs', digits=(16, 4), tracking=True,
                                  help='Weight of one finished piece. Updating this field updates the product template weight.')

    @api.onchange('weight_per_pcs')
    def _onchange_weight_per_pcs(self):
        for rec in self:
            if rec.product_tmpl_id and rec.weight_per_pcs:
                rec.product_tmpl_id.weight = rec.weight_per_pcs

    @api.model
    def create(self, vals):
        res = super(MrpBom, self).create(vals)
        if 'weight_per_pcs' in vals and res.product_tmpl_id:
            res.product_tmpl_id.weight = vals['weight_per_pcs']
        linked_sfg_id = res.product_tmpl_id.linked_sfg_id
        if linked_sfg_id:
            component_id = self.env['product.product'].search([('product_tmpl_id', '=', linked_sfg_id.id)])
            if component_id:
                self.env['mrp.bom.line'].create({
                    'product_id': component_id.id,
                    'bom_id': res.id,
                    'product_qty': res.product_qty
                })
        return res

    def write(self, vals):
        res = super(MrpBom, self).write(vals)
        if 'weight_per_pcs' in vals:
            for rec in self:
                if rec.product_tmpl_id:
                    rec.product_tmpl_id.weight = vals['weight_per_pcs']
        return res

    @api.constrains('production_per_hour','product_tmpl_id')
    def check_product_type_constraint(self):
        for rec in self:
            if (rec.product_tmpl_id.is_fg or rec.product_tmpl_id.is_sfg) and rec.production_per_hour <= 0:
                raise UserError('Please set production per hour for product')

    @api.constrains('product_tmpl_id','picking_type_id')
    def duplicate_bom(self):
        for rec in self:
            if rec.product_tmpl_id and rec.picking_type_id:
                product_id = rec.product_tmpl_id.id
                route = rec.picking_type_id.id
                query = """select id from mrp_bom where product_tmpl_id = %s and picking_type_id = %s and picking_type_id is not null and active =True"""
                params = (product_id,route,)
                self._cr.execute(query,params)
                bom_ids = self._cr.fetchall()
                bom_id_list = [bom[0] for bom in bom_ids]
                if bom_id_list:
                    if not (len(bom_id_list) == 1 and self.id in bom_id_list):
                        raise UserError('A BOM already exists for this Product and Route')

    def _product_report_column(self, product):
        """Return the IM report column for a product (mirror of wizard logic)."""
        if product.im_report_column and product.im_report_column != 'other':
            return product.im_report_column
        if product.categ_id.im_report_column and product.categ_id.im_report_column != 'other':
            return product.categ_id.im_report_column
        return 'other'

    def action_compute_weight_per_pcs_from_granules(self):
        """Compute and set Weight Per Pcs (in grams) from the BOM's Granules component.

        Formula: Total Granules qty / BOM product qty
        Assumes the BOM granule quantity is already expressed in grams for the lot.
        """
        for bom in self:
            granule_lines = bom.bom_line_ids.filtered(
                lambda line: self._product_report_column(line.product_id) == 'granules'
            )
            if granule_lines and bom.product_qty:
                total_granules = sum(line.product_qty for line in granule_lines)
                # Result is the weight per finished piece in grams.
                bom.weight_per_pcs = total_granules / bom.product_qty
            else:
                bom.weight_per_pcs = 0.0

    def action_notify_salesperson(self):
        
        email_to = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.user_ids_setting')
        if email_to:
            email_to_list = ast.literal_eval(email_to)
            email_list = []
            for rec in email_to_list:
                user_id = self.env['res.users'].browse(rec)
                email_list.append(user_id.partner_id.email)
            email_to = email_list[0]
            email_list.remove(email_to)
            email_cc = ', '.join(rec for rec in email_list if rec)
            context_data = {'email_to': email_to,
                            'email_cc': email_cc
                            }
            template_id = self.env.ref('ks_aupl_custom.bom_add_mail_template')
            for rec in self:
                template_id.with_context(context_data).send_mail(rec.id, force_send=True)
                rec.is_bom_added = True
                rec.message_post(body=f"BOM Confirmation email sent to Sales Team")
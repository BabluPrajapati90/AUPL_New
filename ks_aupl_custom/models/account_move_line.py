# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    service_color = fields.Many2one('color.color', 'Color')
    service_product_id = fields.Many2one('product.product', 'Service')
    customer_price_unit = fields.Float('C. Unit Price',digits='Product Price')
    hsn_code = fields.Char(string="C. HSN",
                           help="Harmonized System Nomenclature/Services Accounting Code")
    detailed_type = fields.Selection(related='product_id.detailed_type')

    product_packaging_id = fields.Many2one(
        comodel_name='product.packaging',
        string="Packaging"
    )
    product_packaging_qty = fields.Float(
        string="Packaging Quantity")

    customer_item_code = fields.Char('C. ItemCode')

    rejected_qty = fields.Float(
        string="Rejected Quantity")
    rejected_box_qty = fields.Float(
        string="Rej. Box Qty")
    return_qty = fields.Integer('Return Qty')
    sample_size = fields.Integer('Sample Size', compute='get_sample_size_value', store=True)
    remarks = fields.Text('Remarks')
    lot_ids = fields.Many2many('stock.lot', string="Batch",
                               compute='_compute_lot_ids_from_move_lines',
                               store=True,
                               readonly=False,
                               help="Lots are automatically synced from the selected delivered move lines.")
    sale_line_id = fields.Many2one('sale.order.line', 'Sale Line')
    lot_ids_domain = fields.Char(default="[('id','in',[])]")
    delivered_move_line_ids = fields.Many2many(
        'stock.move.line',
        'account_move_line_stock_move_line_rel',
        'account_move_line_id',
        'stock_move_line_id',
        string="Delivered Move Lines",
        help="Select the actual delivered stock move lines to print on the e-invoice and COA."
    )
    delivered_move_line_ids_domain = fields.Char(
        compute='_compute_delivered_move_line_ids_domain',
        default="[('id','in',[])]"
    )
    ok_qty = fields.Integer('OK Qty', help="OK Qty produced in selected batches", copy=False)
    ok_box = fields.Integer('OK Box', help="OK boxes", copy=False)
    customer_product_name = fields.Char('C. Product Name', tracking=True)

    def get_delivered_move_lines(self):
        """Return the manually selected delivered move lines for this invoice line.

        If nothing has been selected, falls back to the delivered move lines derived
        from the Sale Order line or the invoice's Delivery Order.
        """
        self.ensure_one()
        if self.delivered_move_line_ids:
            return self.delivered_move_line_ids
        move_lines = self.env['stock.move.line']
        if self.sale_line_id:
            move_lines |= self.sale_line_id.move_ids.move_line_ids.filtered(
                lambda sml: sml.state == 'done' and sml.picking_code == 'outgoing' and sml.lot_id
            )
        # Fallback: delivery order linked directly on the invoice header.
        if self.move_id.delivery_order_id:
            move_lines |= self.move_id.delivery_order_id.move_line_ids.filtered(
                lambda sml: sml.state == 'done' and sml.product_id == self.product_id and sml.lot_id
            )
        return move_lines

    @api.depends('sale_line_id', 'move_id.delivery_order_id', 'product_id')
    def _compute_delivered_move_line_ids_domain(self):
        for rec in self:
            domain_ids = []
            if rec.sale_line_id:
                domain_ids = rec.sale_line_id.move_ids.move_line_ids.filtered(
                    lambda sml: sml.state == 'done' and sml.picking_code == 'outgoing' and sml.lot_id
                ).ids
            elif rec.move_id.delivery_order_id:
                domain_ids = rec.move_id.delivery_order_id.move_line_ids.filtered(
                    lambda sml: sml.state == 'done' and sml.product_id == rec.product_id and sml.lot_id
                ).ids
            rec.delivered_move_line_ids_domain = str([('id', 'in', domain_ids)])

    @api.depends('delivered_move_line_ids', 'delivered_move_line_ids.lot_id')
    def _compute_lot_ids_from_move_lines(self):
        for rec in self:
            # Only overwrite lots when move lines are explicitly selected.
            # This preserves lots auto-filled from SO when no move line is selected yet.
            if rec.delivered_move_line_ids:
                rec.lot_ids = [(6, 0, rec.delivered_move_line_ids.lot_id.ids)]

    def get_delivered_qty_for_lot(self, lot):
        """Return the actual delivered quantity for a given lot from outgoing done moves."""
        self.ensure_one()
        if not lot:
            return 0
        move_lines = self.get_delivered_move_lines().filtered(lambda sml: sml.lot_id == lot)
        return sum(move_lines.mapped('quantity'))

    @api.onchange('delivered_move_line_ids')
    def _onchange_delivered_move_line_ids(self):
        for rec in self:
            if rec.delivered_move_line_ids:
                rec.ok_qty = sum(rec.delivered_move_line_ids.mapped('quantity'))
            else:
                rec.ok_qty = 0

    @api.onchange('sale_line_id')
    def _onchange_sale_line_id(self):
        if self.sale_line_id:
            delivered_lots = self.sale_line_id.move_ids.move_line_ids.filtered(
                lambda sml: sml.state == 'done' and sml.picking_code == 'outgoing' and sml.lot_id
            ).mapped('lot_id')
            self.lot_ids_domain = str([('id', 'in', delivered_lots.ids)])
        else:
            self.lot_ids_domain = str([('id', 'in', [])])

                # def get_number_of_box(self):
    #     """Assuming complete lot will be delivered to customer at once"""
    #     self.ensure_one()
    #     number_of_box = 0
    #     for lot_id in self.lot_ids:
    #         outgoing_moves = self.env['stock.move.line'].search([
    #             ('product_id', '=', self.product_id.id),
    #             ('state', '=', 'done'),
    #             ('picking_code', '=', 'outgoing'),
    #             ('lot_id','=',lot_id.id)
    #         ])
    #         number_of_box += len(outgoing_moves.mapped('result_package_id'))
    #     return number_of_box
        
    def get_res_config_info(self):
        document_no = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.document_no')
        effective_date = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.effective_date')
        revision_no = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.revision_no')
        revised_on = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.revised_on')
        approved_by = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.approved_by_emp')
        prepared_by = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.prepared_by_emp')
        return {
            'document_no': document_no,
            'effective_date': fields.Date.from_string(effective_date),
            'revision_no': revision_no,
            'revised_on': fields.Date.from_string(revised_on),
            'approved_by': self.env['hr.employee'].browse(int(approved_by)).name,
            'prepared_by': self.env['hr.employee'].browse(int(prepared_by)).name
        }

    @api.depends('quantity')
    def get_sample_size_value(self):
        for rec in self:
            if rec.quantity:
                sampling_scheme = self.env['sample.scheme'].search(
                    [('sample_from', '<=', rec.quantity),
                     ('sample_to', '>=', rec.quantity)])
                rec.sample_size = sampling_scheme.sample_size


    def action_report_coa_form(self):
        self.ensure_one()
        document_no = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.document_no')
        effective_date = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.effective_date')
        revision_no = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.revision_no')
        revised_on = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.revised_on')
        approved_by = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.approved_by_emp')
        prepared_by = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.prepared_by_emp')
        if not document_no:
            raise ValidationError('Please enter Document No')
        elif not effective_date:
            raise ValidationError('Please enter Effective Date')
        elif not revision_no:
            raise ValidationError('Please enter Revision No')
        elif not revised_on:
            raise ValidationError('Please enter Revised On')
        elif not approved_by:
            raise ValidationError('Please enter Approved By')
        elif not prepared_by:
            raise ValidationError('Please enter Prepared By')

        return self.env.ref('ks_aupl_custom.action_report_aupl_coa_inspection_invoice_report').report_action(self)

    def get_quality_inspection_visual_data(self):
        quality_data = self.env['quality.inspection'].search([('customer_id', '=', self.partner_id.id),
                                                              ('product_template_id', '=',
                                                               self.product_id.product_tmpl_id.id)], limit=1)

        quality_ins_list = [{
            'type_of_defect': 'visual',
            'defect_types': 'critical',
            'value_of_visual': quality_data.critical_val
        }, {
            'type_of_defect': 'visual',
            'defect_types': 'major',
            'value_of_visual': quality_data.major_val
        }, {
            'type_of_defect': 'visual',
            'defect_types': 'minor',
            'value_of_visual': quality_data.minor_val
        }]
        return quality_ins_list

    def get_quality_inspection_rt_data(self):
        quality_data_rt = self.env['quality.inspection'].search([('customer_id', '=', self.partner_id.id),
                                                                 ('product_template_id', '=',
                                                                  self.product_id.product_tmpl_id.id)], limit=1)
        quality_rt = []
        for rec in quality_data_rt.rt_line:
            quality_rt.append({
                'type_of_defect': 'reliability_test',
                'defect_types': rec.test_name.name,
                'value_of_rt': rec.expected.name
            })
        return quality_rt

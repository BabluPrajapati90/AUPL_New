# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError

class StockMove(models.Model):
    _inherit = 'stock.move'

    sample_size = fields.Integer(string='Sample Size')
    scrap_quantity = fields.Float(string="Scrap Quantity", copy=False)
    customer_item_code = fields.Char(string="SFG Item Code",inverse='_set_customer_item_code', store=True)
    customer_hsn = fields.Char(string="SFG HSN Code", inverse='_set_customer_hsn', store=True)
    customer_price = fields.Float(string="SFG Cost",digits='Product Price', inverse='_set_customer_price',store=True)
    customer_product_name = fields.Char('C. Product Name',inverse='_set_customer_product_name',store=True)

    no_of_box = fields.Integer('No. of Box', copy=False)
    box_count = fields.Float('Pcs/Box',digits=(16,3), compute='_compute_count_per_box', store=True)
    ok_qty = fields.Integer('Ok Qty.')
    reject_qty = fields.Integer('Reject Qty.')
    ok_boxes = fields.Integer('Ok Boxes')
    reject_boxes = fields.Integer('Reject Box')
    # store_to_id = fields.Many2one('stock.location', 'Store To', domain="[('usage', '!=', 'view')]", check_company=True, required=True, compute="_compute_store_to_id", store=True, readonly=False, precompute=True)
    description = fields.Text('Description')
    is_variance = fields.Boolean('Is Variance',compute="_compute_variance", store=True)
    variance = fields.Float('Variance',compute="_compute_variance",store=True)
    cost = fields.Monetary(
        string='Cost',
        compute='move_get_unit_cost',
        groups="ks_aupl_custom.group_costing"
    )
    # Override base monetary field to allow 3 decimal precision for e-Waybill unit price
    ewaybill_price_unit = fields.Float(
        compute='_compute_l10n_in_ewaybill_price_unit',
        inverse='_inverse_ewaybill_price_unit',
        digits=(16, 3),
        store=True,
        readonly=False,
    )
    is_ewaybill_price_unit_manual = fields.Boolean(
        string='Ewaybill Price Manually Edited',
        default=False,
        store=True,
    )
    ewaybill_hsn_code = fields.Char(
        string='E-Waybill HSN',
        compute='_compute_ewaybill_hsn_code',
        inverse='_inverse_ewaybill_hsn_code',
        store=True,
        readonly=False,
    )
    is_ewaybill_hsn_code_manual = fields.Boolean(
        string='Ewaybill HSN Manually Edited',
        default=False,
        store=True,
    )
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id', readonly=True)
    customer_id = fields.Many2one(related='picking_id.partner_id', store=True)
    customer_challan = fields.Char(related='picking_id.in_challan_number', store=True)
    picking_code =  fields.Selection(store=True)

    picking_origin = fields.Char(
        string="Picking Origin",
        related='picking_id.origin',
        depends=['picking_id.origin'],
        store=True,  # Important for group by
        readonly=True
    )
    product_qty_in_inventory_uom = fields.Float(
        string='Actual Qty',
        compute='_compute_qty_in_inventory_uom',
        store=True,
        digits='Product Unit of Measure',
    )
    product_demand_in_inventory_uom = fields.Float(
        string='Std. Qty',
        compute='_compute_qty_in_inventory_uom',
        store=True,
    )

    @api.depends('product_uom_qty', 'quantity', 'product_uom', 'product_id.uom_id')
    def _compute_qty_in_inventory_uom(self):
        for move in self:
            if move.product_id and move.product_uom:
                move.product_demand_in_inventory_uom = move.product_uom._compute_quantity(
                    move.product_uom_qty, move.product_id.uom_id
                )
                move.product_qty_in_inventory_uom = move.product_uom._compute_quantity(
                    move.quantity, move.product_id.uom_id
                )
            else:
                move.product_demand_in_inventory_uom = 0.0
                move.product_qty_in_inventory_uom = 0.0

    def _inverse_ewaybill_price_unit(self):
        # Mark price as manually edited when user changes it from the e-Waybill form.
        # Skip when a programmatic assignment sets the value (e.g. on e-Waybill creation).
        if self.env.context.get('ewaybill_price_no_manual'):
            return
        for move in self:
            move.is_ewaybill_price_unit_manual = True

    @api.depends('l10n_in_ewaybill_id')
    def _compute_l10n_in_ewaybill_price_unit(self):
        # Skip lines where user has manually edited the price
        manual_moves = self.filtered(lambda m: m.is_ewaybill_price_unit_manual)
        super(StockMove, self - manual_moves)._compute_l10n_in_ewaybill_price_unit()

    def action_refresh_ewaybill_price_unit(self):
        # Refresh e-Waybill unit price from the linked sale order line.
        # This resets any manual price edit.
        for move in self:
            if move.sale_line_id:
                move.is_ewaybill_price_unit_manual = False
                move.with_context(ewaybill_price_no_manual=True).ewaybill_price_unit = move.sale_line_id.customer_price_unit
        return True

    def _inverse_ewaybill_hsn_code(self):
        # Mark HSN as manually edited when user changes it from the e-Waybill form
        for move in self:
            move.is_ewaybill_hsn_code_manual = True

    @api.depends('product_id.l10n_in_hsn_code')
    def _compute_ewaybill_hsn_code(self):
        # Skip lines where user has manually edited the HSN
        manual_moves = self.filtered(lambda m: m.is_ewaybill_hsn_code_manual)
        for move in self - manual_moves:
            move.ewaybill_hsn_code = move.product_id.l10n_in_hsn_code or ''

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._check_inventory_adjustment_permission()
        return records

    def write(self, vals):
        # Set HSM code, internal reference and price to the product when it's set on the line
        # customer_item_code = vals.get('customer_item_code')
        customer_hsn = vals.get('customer_hsn')
        # customer_price = vals.get('customer_price')
        product_tmpl_id = self.product_tmpl_id
        # if customer_item_code:
        #     product_tmpl_id.default_code = customer_item_code
        if customer_hsn:
            product_tmpl_id.l10n_in_hsn_code = customer_hsn
        # if customer_price:
            # product_tmpl_id.standard_price = customer_price
        res = super().write(vals)
        if any(field in vals for field in ('location_id', 'location_dest_id', 'state')):
            self._check_inventory_adjustment_permission()
        return res

    def _check_inventory_adjustment_permission(self):
        """Only members of the Inventory Adjustment User group may create or
        confirm stock moves involving a non-scrap inventory adjustment location.
        """
        if self.env.su:
            return
        if self.env.user.has_group('ks_aupl_custom.group_inventory_adjustment_user'):
            return
        for move in self:
            for location in (move.location_id, move.location_dest_id):
                if location and location.usage == 'inventory' and not location.scrap_location:
                    raise UserError(_(
                        "Only users with the 'Inventory Adjustment User' group can create or confirm stock moves "
                        "involving the inventory adjustment location '%s'.",
                        location.display_name
                    ))

    @api.depends('quantity')
    def move_get_unit_cost(self):
        for rec in self:
            if rec.quantity and rec.product_id:
                rec.cost = rec.quantity * rec.product_id.uom_id._compute_price(rec.product_id.standard_price, rec.product_uom)
            else:
                rec.cost = 0

    @api.depends('state')
    def _compute_variance(self):
        for rec in self:
            if rec.state == 'done':
                rec.is_variance = rec.product_uom_qty != rec.quantity
                rec.variance = rec.product_uom_qty - rec.quantity
            else:
                rec.is_variance = False
                rec.variance = 0.0

    # @api.depends('location_dest_id','picking_id.location_dest_id')
    # def _compute_store_to_id(self):
    #     for line in self:
    #         if line.location_dest_id:
    #             line.store_to_id = line.location_dest_id or line.picking_id.location_dest_id

    @api.depends('no_of_box')
    def _compute_count_per_box(self):
        for move in self:
            if move.no_of_box != 0:
                move.box_count = round(move.product_uom_qty / move.no_of_box, 3)
            else:
                move.box_count = None

    # @api.depends('sale_line_id.customer_item_code')
    # def _get_customer_item_code(self):
    #     for rec in self.sudo():
    #         if rec.sale_line_id:
    #             rec.customer_item_code = rec.sale_line_id.customer_item_code
    #         else:
    #             rec.customer_item_code = ''
    #
    # @api.depends('sale_line_id.hsn_code')
    # def _get_customer_hsn(self):
    #     for rec in self.sudo():
    #         if rec.sale_line_id:
    #             rec.customer_hsn = rec.sale_line_id.hsn_code
    #         else:
    #             rec.customer_hsn = ''
    #
    # @api.depends('sale_line_id.customer_price_unit')
    # def _get_customer_price(self):
    #     for rec in self.sudo():
    #         if rec.sale_line_id:
    #             rec.customer_price = rec.sale_line_id.customer_price_unit
    #         else:
    #             rec.customer_price = 0.0

    @api.depends('customer_item_code')
    def _set_customer_item_code(self):
        for rec in self.sudo():
            if rec.sale_line_id and rec.picking_code == 'incoming':
                rec.sale_line_id.customer_item_code = rec.customer_item_code

    @api.depends('customer_hsn')
    def _set_customer_hsn(self):
        for rec in self.sudo():
            if rec.sale_line_id and rec.picking_code == 'incoming':
                rec.sale_line_id.hsn_code = rec.customer_hsn

    @api.depends('customer_price')
    def _set_customer_price(self):
        for rec in self.sudo():
            if rec.sale_line_id and rec.picking_code == 'incoming':
                rec.sale_line_id.customer_price_unit = rec.customer_price

    @api.depends('customer_product_name')
    def _set_customer_product_name(self):
        for rec in self.sudo():
            if rec.sale_line_id and rec.picking_code == 'incoming':
                rec.sale_line_id.customer_product_name = rec.customer_product_name


    def action_report_coa_form(self):
        report_action = self.env.ref('ks_aupl_custom.action_report_aupl_coa_inspection_report').report_action(
            docids=None, data={'docs': self.move_line_ids.ids})
        return report_action

    # @api.model
    # def compute_sample_size(self):
    #     if not self.sample_size:
    #         raise ValidationError(_('Please enter sample size in move line'))


# class StockMove(models.Model):
#     _inherit = 'stock.move'
#
#     def create(self, vals_list):
#         res = super().create(vals_list)
#         for line in res:
#             if line.picking_id and line.picking_id.is_quality_location:
#                 existing_report = line.picking_id.inspection_report_ids.filtered(lambda r: r.product_id == line.product_id)
#                 if existing_report:
#                     existing_report.write({
#                         'quantity': line.quantity,
#                         'original_qty': line.product_uom_qty,
#                     })
#                 else:
#                     inspection_line = [(0, 0, {
#                         'product_id': line.product_id.id,
#                         'quantity': line.product_uom_qty,
#                         'material_type': line.product_id.material_type,
#                         'quality_status': 'acceptable',
#                         'original_qty': line.product_uom_qty,
#                     })]
#                     line.picking_id.inspection_report_ids = inspection_line
#         return res

    def action_view_onhand_quantity(self):
        # Open the list view of stock.quant with the product_id filter
        action = self.env.ref('stock.dashboard_open_quants').read()[0]
        # Set the domain to filter by product_id
        action['domain'] = [('product_id', '=', self.product_id.id)]
        action['context'] = {'search_default_internal_loc': 1,
                             'create':False, 'edit': False, 'delete':False,
                             'sample':False,
                             'js_class':False,
                             'decoration-muted':True,
                             'search_default_in_stock':1,
                             'no_at_date':1
                             }
        action['target'] = 'new'
        return action

class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    # location_dest_id = fields.Many2one('stock.location', 'To', domain="[('usage', '!=', 'view')]", check_company=True, required=True, compute="_compute_location_id", store=True, readonly=False, precompute=True)

    no_of_box = fields.Integer('No. of Box', copy=False)
    box_count = fields.Float('Pcs/Box', digits=(16,3), compute='_compute_count_per_box', store=True)

    @api.depends('picking_id', 'picking_id.sale_id', 'lot_id', 'quantity', 'product_uom_id')
    def _compute_display_name(self):
        custom_lines = self.filtered(lambda l: self.env.context.get('custom_move_line_display'))
        super(StockMoveLine, self - custom_lines)._compute_display_name()
        for line in custom_lines:
            parts = []
            so_name = line.picking_id.sale_id.name or line.picking_id.name or ''
            if so_name:
                parts.append(so_name)
            if line.lot_id:
                parts.append(line.lot_id.name)
            qty = line.quantity
            uom = line.product_uom_id.name or ''
            parts.append(f"{qty:g} {uom}".strip())
            line.display_name = ' - '.join(filter(None, parts)) or super(StockMoveLine, line)._compute_display_name()[0]

    @api.depends('no_of_box','quantity')
    def _compute_count_per_box(self):
        for move in self:
            if move.no_of_box != 0:
                move.box_count = round(move.quantity / move.no_of_box,3)
            else:
                move.box_count = None

    # @api.depends('move_id', 'move_id.location_id', 'move_id.location_dest_id', 'move_id.store_to_id')
    # def _compute_location_id(self):
    #     for line in self:
    #         if not line.location_id:
    #             line.location_id = line.move_id.location_id or line.picking_id.location_id
    #         if not line.location_dest_id or line.location_dest_id and line.move_id.store_to_id:
    #             line.location_dest_id = line.move_id.store_to_id or line.move_id.location_dest_id or line.picking_id.location_dest_id

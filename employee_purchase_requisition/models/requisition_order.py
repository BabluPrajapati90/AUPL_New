# -*- coding: utf-8 -*-


from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class RequisitionProducts(models.Model):
    _name = 'requisition.order'
    _description = 'Requisition order'

    requisition_product_id = fields.Many2one(
        comodel_name='employee.purchase.requisition',
        help='Requisition product.')
    state = fields.Selection(
        string='State',
        related='requisition_product_id.state')
    requisition_type = fields.Selection(
        string='Transfer Type',
        selection=[('purchase_order', 'Purchase Order'),
                   ('internal_transfer', 'Internal Transfer'), ],
        help='Type of requisition', required=True, default='internal_transfer')
    product_id = fields.Many2one(
        comodel_name='product.product', required=True,
        help='Product')
    description = fields.Text(
        string="Description",
        compute='_compute_name',
        store=True, readonly=False,
        precompute=True, help='Product description')
    quantity = fields.Float(
        string='Quantity', digits=('Product Unit of Measure') ,help='Product quantity')
    product_uom_category_id = fields.Many2one('uom.category',related='product_id.uom_id.category_id')
    uom = fields.Many2one( 'uom.uom',
                           string='UoM', help='Product unit of measure')
    partner_id = fields.Many2one(
        comodel_name='res.partner', string='Vendor',
        help='Vendor for the requisition', readonly=False,
        domain=[('supplier_rank', '>=', 1)])
    vendor_domain = fields.Char('Vendor domain', compute='_compute_vendor_domain')
    src_domain = fields.Char('Src location domain' , compute='_compute_src_location_domain')
    stock_quant_id = fields.Many2one('stock.quant')
    source_location_id = fields.Many2one(related="stock_quant_id.location_id",string="Source",store=True)
    number_of_boxes = fields.Integer(string="No. of Boxes", compute="_compute_no_of_box",store=True)
    qty_per_box = fields.Integer(string="Quantity Per Box", compute="_compute_count_per_box") 
    requisition_type_id = fields.Many2one('requisition.type',related="requisition_product_id.requisition_type")
    fg_transfer = fields.Boolean(related="requisition_type_id.fg_transfer")
    is_mtn = fields.Boolean(compute='_compute_is_mtn', store=True)
    is_picking_created = fields.Boolean(default=False)
    demand_qty = fields.Float(
        string='Demand Qty', digits=('Product Unit of Measure') ,help='Demand Qty')
    product_domain = fields.Char(compute="_compute_product_domain_requisition")
    remark = fields.Char('Remarks')

    @api.depends('requisition_product_id.requisition_type.code')
    def _compute_is_mtn(self):
        for rec in self:
            code = rec.requisition_product_id.requisition_type.code or ''
            rec.is_mtn = 'MTN' in code

    @api.depends('requisition_product_id.requisition_type')
    def _compute_product_domain_requisition(self):
        for rec in self:
            if rec.requisition_product_id.fixture_transfer:
                rec.product_domain = "[('aupl_product_type', 'in', ['fixture'])]"
            else:
                rec.product_domain = "[]"

    @api.constrains('demand_qty')
    def update_quantity(self):
        for line in self:
            if line.demand_qty and line.requisition_product_id.state == 'new' and not line.requisition_product_id.fg_transfer:
                line.quantity = line.demand_qty



    # def write(self, vals):
    #     if 'demand_qty' in vals and self.requisition_product_id.state == 'new':
    #         vals['quantity'] = vals['demand_qty']
    #     return super().write(vals)
    #
    #
    # def create(self, vals_list):
    #     res =  super().create(vals_list)
    #     for line in res:
    #         if line.demand_qty and line.requisition_product_id.state == 'new':
    #             line.quantity = line.demand_qty
    #     return res

    # @api.onchange('demand_qty')
    # def on_change_quantity(self):
    #     for rec in self:
    #         if rec.demand_qty:
    #             rec.quantity = rec.demand_qty

    @api.depends('qty_per_box')
    def _compute_no_of_box(self):
        for move in self:
            if move.qty_per_box != 0:
                move.number_of_boxes = move.quantity / move.qty_per_box
            else:
                move.qty_per_box = None

    @api.depends('number_of_boxes')
    def _compute_count_per_box(self):
        for move in self:
            if move.number_of_boxes != 0:
                move.qty_per_box = move.quantity / move.number_of_boxes
            else:
                move.qty_per_box = None

    @api.onchange('requisition_type')
    def _onchage_requisition_type(self):
        for rec in self:
            if rec.requisition_product_id and rec.requisition_product_id.requisition_type.fg_transfer and rec.requisition_type == 'purchase_order':
                raise UserError('Can not create PO for Finished Goods')


        # else:
        #     self.source_location_id=False

    @api.depends('product_id')
    def _compute_src_location_domain(self):
        for rec in self:
            stock_quants = self.env['stock.quant'].search(
                [('product_id', '=', rec.product_id.id),
                 ("location_id.usage", "=", "internal"),
                 ("location_id","child_of",rec.requisition_product_id.source_location_id.id),
                 ('quantity', '>', 0.0)
                 ])
            
            if stock_quants:
                location_ids = [quant.location_id.id for quant in stock_quants]
                rec.src_domain = str([('id', 'in', stock_quants.ids)])
            else:
                rec.src_domain = str([('id', 'in', [])])


    @api.onchange('product_id')
    def _compute_source_location(self):
        for rec in self:
            if rec.requisition_product_id and rec.requisition_product_id.source_location_id:
                rec.source_location_id = rec.requisition_product_id.source_location_id.id
            else:
                rec.source_location_id = False
            rec.stock_quant_id = False

    @api.onchange('stock_quant_id')
    def _onchange_stock_quant_id(self):
        if self.stock_quant_id and self.requisition_type == 'internal_transfer' and self.is_mtn:
            self.quantity = self.stock_quant_id.available_quantity

    def make_split(self):
        default = {
            'quantity': self.demand_qty - self.quantity,
            'demand_qty': self.demand_qty - self.quantity,
            'requisition_type': 'purchase_order'
        }
        self.demand_qty = self.quantity
        self.copy(default=default)

    def create_one_transfer(self):
        self.ensure_one()
        order = self.requisition_product_id
        picking_values = {
            'location_id': order.source_location_id.id,
            'location_dest_id': order.destination_location_id.id,
            'picking_type_id': order.source_location_id.warehouse_id.int_type_id.id,
            'requisition_order_id': order.id,
            'origin': order.mo_id.name if order.mo_id else '',
            'move_ids_without_package': [(0,0,{
                'name': self.product_id.name,
                'product_id': self.product_id.id,
                'product_uom': self.uom.id,
                'product_uom_qty': self.quantity,  # Total quantity
                'location_id': order.source_location_id.id,
                'location_dest_id': order.destination_location_id.id,
            })]
        }
        self.env['stock.picking'].create(picking_values)
        self.is_picking_created = True

    def create(self,vals):
        res = super().create(vals)
        for rec in res:
            if rec.state not in ['new','waiting_store_approval'] :
                raise ValidationError('You can add product in new state only')
        return res

    def unlink(self):
        for rec in self:
            if rec.state not in ['new','waiting_store_approval'] :
                raise ValidationError('You can remove product in new state only')
        res = super().unlink()
        return res

    @api.depends('product_id')
    def _compute_name(self):
        """Compute product description"""
        for option in self:
            if not option.product_id:
                continue
            product_lang = option.product_id.with_context(
                lang=self.requisition_product_id.request_by_user.lang)
            option.description = product_lang.get_product_multiline_description_sale()
            option.uom = option.product_id.uom_id.id

    @api.depends('requisition_type','product_id')
    def _compute_vendor_domain(self):
        """Fetching product vendors"""
        for rec in self:
            if rec.requisition_type == 'purchase_order':
                vendors_list = [data.partner_id.id for data in rec.product_id.seller_ids]
                rec.vendor_domain = str([('id', 'in', vendors_list)])

                min_price = float('inf')  # Use infinity to ensure we can find the lowest price
                vendor = False

                for ven in rec.product_id.seller_ids:
                    if ven.price < min_price:  # Find the vendor with the lowest price
                        vendor = ven.partner_id.id  # Assign the partner's ID
                        min_price = ven.price  # Update the minimum price

                if vendor:
                    rec.partner_id = vendor  # Set the vendor's partner as the default vendor
            else:
                rec.vendor_domain = []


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

    def action_print_packaging_labels(self):
        if self.number_of_boxes != 0:
            return self.env.ref('employee_purchase_requisition.action_print_packaging_labels_aupl_req')._get_action_dict()
        else:
            raise ValidationError(_("Please enter number of boxes!"))
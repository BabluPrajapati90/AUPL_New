from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError, AccessError
from datetime import datetime, date, timedelta

class ProductVariant(models.Model):
    _inherit = "product.product"

    total_onhand_qty = fields.Float(string='Total Onhand Qty.', compute='_compute_total_onhand_qty', store=True) 
    reserved_onhand_qty = fields.Float(string='Resreved Onhand Qty.', compute='_compute_total_onhand_qty', store=True) 

    @api.depends('stock_quant_ids', 'stock_quant_ids.inventory_quantity_auto_apply', 'stock_quant_ids.reserved_quantity')
    def _compute_total_onhand_qty(self):
        location_id = self.env['stock.location'].search([('name', '=', 'Stock')])
        for rec in self:
            # stock_quant_ids = self.env['stock.quant'].search([('product_id', '=', rec.id),('location_id', '=', location_id.id)])
            stock_quant_ids = rec.stock_quant_ids.search([('product_id', '=', rec.id),('location_id', '=', location_id.id)])
            total_onhand_qty = 0
            reserved_onhand_qty = 0
            if stock_quant_ids:
                total_onhand_qty = sum(stock_quant_ids.mapped('inventory_quantity_auto_apply'))
                reserved_onhand_qty = sum(stock_quant_ids.mapped('reserved_quantity'))
            rec.total_onhand_qty = total_onhand_qty
            rec.reserved_onhand_qty = reserved_onhand_qty

class StockQuant(models.Model):
    _inherit = "stock.quant"

    updated_adjustment_qty = fields.Float(string='Adjustment Qty.') 

    # def write(self, vals):
    #     for rec in self:
    #         updated_adjustment_qty = 0
    #         inventory_quantity_auto_apply_old = rec.inventory_quantity_auto_apply
    #         res = super().write(vals)
    #         if 'inventory_quantity_auto_apply' in vals:
    #             inventory_quantity_auto_apply_new = rec.inventory_quantity_auto_apply
    #             updated_adjustment_qty = inventory_quantity_auto_apply_new - inventory_quantity_auto_apply_old
    #             rec.updated_adjustment_qty = updated_adjustment_qty
    #         return res

    # @api.model
    # def create(self, vals):
    #     res = super().create(vals)
    #     res.updated_adjustment_qty = res.inventory_quantity_auto_apply
    #     return res

    def action_apply_inventory(self):
        if not self.env.user.has_group('aupl_manufacturing_flow.group_inventory_adjustment_manager_new'):
            raise AccessError(_(
                "You are not authorized to validate Inventory Adjustments."
            ))

        res = super().action_apply_inventory()
        template = self.env.ref(
            'aupl_manufacturing_flow.mail_template_inventory_adjustment',
            raise_if_not_found=False
        )
        if template:
            for quant in self:
                template.send_mail(
                    quant.id,
                    force_send=True
                )
        return res

class StockPickingType(models.Model):
    _inherit = 'stock.picking.type'

    source_comp_loc_id = fields.Many2one('stock.location', string='Source Component Location')
    receive_stock_diff_loc_id = fields.Many2one('stock.location', string='Stock Receive Diff Location')
    mr_request_seq_id = fields.Many2one('ir.sequence', string='MR Request Sequence')
    mr_relase_seq_id = fields.Many2one('ir.sequence', string='MR Release Sequence')
    mr_return_seq_id = fields.Many2one('ir.sequence', string='MR Return Sequence')
    reject_return_to_customer = fields.Boolean(string='Reject Return To Customer')

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    #=== FIELDS ===#
    # production_delivery_id = fields.Many2one('mrp.production.delivery',string='Production_delivery')
    material_return_id = fields.Many2one('mrp.material.return',string='Material Returns')
    material_requisition_id = fields.Many2one('mrp.material.requisition',string='Material Requisition')

    # def button_validate(self):
    #     #############################################################
    #     # This will insure that all related production record process
    #     #############################################################
    #     res = super(StockPicking, self).button_validate()
    #     if res != True:
    #         return res

    #     for picking in self:
    #         if picking.material_requisition_id:
    #             picking.material_requisition_id._action_done()
    #             for line in picking.move_line_ids:
    #                 stock_quant = self.env['stock.quant'].sudo().search([('lot_id','=',line.lot_id.id),('location_id','=',line.location_dest_id.id)])
    #                 if stock_quant:
    #                     stock_quant.sudo().write({
    #                         'reserved_quantity': line.qty_done,
    #                     })
    #         # elif picking.material_return_id:
    #         #     picking.material_return_id._action_post_transfer_update()

    #     return res

class StockMove(models.Model):
    _inherit = 'stock.move'

    material_return_id = fields.Many2one('mrp.material.return', string='Return Requests', copy=False)
    material_requisition_id = fields.Many2one('mrp.material.requisition', string='Requisitions Requests', copy=False)
    mo_required = fields.Float(string='MO Required Qty.', copy=False)
    issued_qty = fields.Float(string='MR Issued Qty.', copy=False)
    return_qty = fields.Float(string='Returned Qty.', copy=False)
    excess_warning = fields.Char(string='Excess Qty Wr.', compute='_compute_excess_qty_wr', store=True)
    bom_consume_qty = fields.Float(string='BOM Cons. Qty.', help="Based on BOM Consume Quantity", digits='Product Unit of Measure', compute='_compute_bom_consume_qty', store=True)
    act_consume_qty = fields.Float(string='Act. Cons. Qty.', help="Actual Consume Quantity", digits='Product Unit of Measure', compute='_compute_consume_qty', store=True)
    consume_qty = fields.Float(string='Shift Cons. Qty.', help="Based on Shift Consume Quantity", digits='Product Unit of Measure', compute='_compute_consume_qty', store=True)
    shift_consume_ids = fields.One2many('shift.component.consume', 'move_id')
    box_ids = fields.One2many('no.boxes', 'move_id', string='Boxes')
    avl_on_pd_flor = fields.Float(string='Avl. On Floor', compute='_compute_avl_pd_flow')
    req_avl_on_pd_flor = fields.Float(string='Avl. On Floor')

    demand_in_kg = fields.Float(string='Demand(KG)', compute='_compute_total_demand_in_kg', digits='Product Unit of Measure', store=True)
    grade_line_ids = fields.One2many('quality.grade.mark.line', 'move_id', string='Lines')
    release_id = fields.Many2one('mrp.release.production', string='Release Id')
    receive = fields.Boolean(copy=False)
    
    @api.depends('product_uom_qty')
    def _compute_total_demand_in_kg(self):
        for line in self:
            demand_in_kg = 0
            if line.product_uom.name == 'g':
                demand_in_kg = line.product_uom_qty / 1000
            elif line.product_uom.name == 'kg':
                demand_in_kg = line.product_uom_qty
            line.demand_in_kg = demand_in_kg

    @api.onchange('grade_line_ids', 'grade_line_ids.quantity')
    def _constrains_check_qc_grade_qty(self):
        for line in self:
            if line.grade_line_ids and sum(line.grade_line_ids.mapped('quantity')) > line.quantity:
                raise UserError('You are entering excess quality grade quantity.')

    @api.depends('raw_material_production_id', 'raw_material_production_id.production_flor')
    def _compute_avl_pd_flow(self):
        for line in self:
            # location_ids = self.env['stock.location'].search([('name', 'ilike', 'Floor')])
            location_ids = []
            if line.raw_material_production_id.production_flor == 'IM':
                location_ids = self.env['stock.location'].search([('company_id', '=', line.raw_material_production_id.company_id.id),('name', '=', 'IM-PD Floor')]).ids
                # if not location_ids:
                #     raise UserError('[IM-PD Floor] location not found.')
            elif line.raw_material_production_id.production_flor == 'OM':
                location_ids = self.env['stock.location'].search([('company_id', '=', line.raw_material_production_id.company_id.id),('name', '=', 'OM-PD Floor')]).ids
                # if not location_ids:
                #     raise UserError('[OM-PD Floor] location not found.')
            elif line.raw_material_production_id.production_flor == 'UV-1':
                location_ids = self.env['stock.location'].search([('company_id', '=', line.raw_material_production_id.company_id.id),('name', '=', 'UV-1-PD Floor')]).ids
                # if not location_ids:
                #     raise UserError('[UV-1-PD Floor] location not found.')
            elif line.raw_material_production_id.production_flor == 'UV-2':
                location_ids = self.env['stock.location'].search([('company_id', '=', line.raw_material_production_id.company_id.id),('name', '=', 'UV-2-PD Floor')]).ids
                # if not location_ids:
                #     raise UserError('[UV-2-PD Floor] location not found.')
            else:
                location_ids = self.env['stock.location'].search([('company_id', '=', line.raw_material_production_id.company_id.id),('name', '=', 'PD Floor')]).ids
                # if not location_ids:
                #     raise UserError('Please create Location for [PD Floor].')

            # location_id = self.env['stock.location'].search([('name', '=', 'Floor')])
            check_stock = self.env['stock.quant'].search([('product_id', '=', line.product_id.id),('location_id', 'in', location_ids)])
            avl_on_pd_flor = 0
            if check_stock:
                avl_on_pd_flor = sum(check_stock.mapped('available_quantity'))
            line.avl_on_pd_flor = avl_on_pd_flor

    @api.depends('raw_material_production_id', 'raw_material_production_id.custom_qty_produced', 'product_uom_qty')
    def _compute_bom_consume_qty(self):
        for line in self:
            bom_consume_qty = 0
            if line.product_uom_qty > 0 and line.raw_material_production_id.custom_qty_produced > 0:
                per_unit_req = line.product_uom_qty / line.raw_material_production_id.product_qty
                bom_consume_qty = per_unit_req * line.raw_material_production_id.custom_qty_produced
            line.bom_consume_qty = bom_consume_qty

    @api.depends('shift_consume_ids', 'shift_consume_ids.consume_qty', 'shift_consume_ids.shift_id.state', 'return_qty', 'return_qty')
    def _compute_consume_qty(self):
        for line in self:
            consume_qty = 0
            if line.shift_consume_ids.filtered(lambda l: l.shift_id.state != 'draft'):
                consume_qty = sum(line.shift_consume_ids.filtered(lambda l: l.shift_id.state != 'draft').mapped('consume_qty'))
            line.consume_qty = consume_qty
            line.act_consume_qty = line.issued_qty - line.return_qty

    @api.depends('product_uom_qty', 'quantity', 'mo_required', 'issued_qty')
    def _compute_excess_qty_wr(self):
        for line in self:
            excess_warning = False
            if line.mo_required < (line.issued_qty + line.product_uom_qty):
                excess_warning = '⚠️ Warning: Excess Quantity!'
            line.excess_warning = excess_warning

    def action_show_boxes_detail(self):
        self.ensure_one()
        box_id = self.box_ids
        vals = {
                    'move_id': self.id,
                    'product_id': self.product_id.id,
                    'fg_qty': self.quantity,
                }
        if not box_id:
            box_id = self.env['no.boxes'].create(vals)
            line_vals = self.env['no.boxes.line'].create({
                'product_id' : self.product_id.id,
                'box_id' : box_id.id,
                'qty' : self.quantity,
            })
        else:
            box_id.write(vals)
        if box_id:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Boxes',
                'view_mode': 'form',
                'res_model': 'no.boxes',
                'res_id':box_id.id,
                'context': {'create': False},
                'target': 'new'
            }

    def action_show_detail_cus(self):
        self.ensure_one()
        view_id = self.env.ref('stock.view_stock_move_operations').id
        return {
            'type': 'ir.actions.act_window',
            'name': 'Moves',
            'res_model': 'stock.move',
            'view_mode': 'form',
            'views': [(view_id, 'form')],
            'res_id': self.id,
            'context': {'create': False},
            'target': 'new',
        }

    def action_mr_print_packaging_labels(self):
        return self.env.ref('aupl_manufacturing_flow.action_print_mr_packaging_labels')._get_action_dict()

    def action_transfer_by_products_stock(self, reject=False):
        self.receive = True
        for rec in self:
            # line_ids = self.move_byproduct_ids.filtered(lambda l: l.quantity > 0)
            # if not line_ids or not self.move_byproduct_ids:
            #     return
            picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.release_id.mo_id.company_id.id),('name','=','Production Material Transfer')])
            location_id = picking_type_id.default_location_src_id.id
            dest_loc_id = self.release_id.mo_id.picking_type_id.default_location_src_id.id

            picking_id = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type_id.id,
                'location_id': location_id,
                'location_dest_id': dest_loc_id,
                'move_type': 'direct',
                'user_id': self.env.uid,
                'company_id': self.release_id.mo_id.company_id.id,
                'origin': self.release_id.mo_id.name + ' Transfer By-Products',
            })
            for line in self:
                move_id = self.env['stock.move'].sudo().create({
                    'name': self.release_id.mo_id.name + ' Transfer By-Products',
                    'company_id': self.release_id.mo_id.company_id.id,
                    'date': datetime.now(),
                    'picking_type_id': picking_type_id.id,
                    'location_id': location_id,
                    'location_dest_id': dest_loc_id,
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.quantity,
                    'product_uom': line.product_uom.id,
                    'picking_id': picking_id.id,
                })
                for mv_line in line.move_line_ids:
                    move_line_id = self.env['stock.move.line'].sudo().create({
                        'company_id': self.release_id.mo_id.company_id.id,
                        'date': datetime.now(),
                        'picking_type_id': picking_type_id,
                        'location_id': location_id,
                        'location_dest_id': dest_loc_id,
                        'product_id': line.product_id.id,
                        'quantity': mv_line.quantity,
                        'lot_id': mv_line.lot_id.id,
                        'product_uom_id': mv_line.product_uom_id.id,
                        'picking_id': picking_id.id,
                        'move_id': move_id.id,
                    })
            self.release_id.picking_ids = [(4, picking_id.id)]
            picking_id.action_confirm()
            picking_id.button_validate()

        move_byproduct_ids = self.release_id.move_byproduct_ids.filtered(lambda l: l.quantity != 0)
        rec_move_byproduct_ids = move_byproduct_ids.mapped('receive')

        lines = self.release_id.line_ids
        received_lines = lines.filtered(lambda l: l.receive)
        if len(lines) == len(received_lines) and len(move_byproduct_ids) == len(rec_move_byproduct_ids):
            self.release_id.state = 'received'

class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    box_ids = fields.One2many('no.boxes', 'move_line_id', string='Boxes')
    material_requisition_id = fields.Many2one('mrp.material.requisition', string='Requisitions Requests', related="move_id.material_requisition_id", store=True)

    def action_show_boxes_detail(self):
        self.ensure_one()
        box_id = self.box_ids
        vals = {
                    'move_line_id': self.id,
                    'product_id': self.product_id.id,
                    'fg_qty': self.quantity,
                }
        if not box_id:
            box_id = self.env['no.boxes'].create(vals)
            line_vals = self.env['no.boxes.line'].create({
                'product_id' : self.product_id.id,
                'box_id' : box_id.id,
                'qty' : self.quantity,
            })
        else:
            box_id.write(vals)
        if box_id:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Boxes',
                'view_mode': 'form',
                'res_model': 'no.boxes',
                'res_id':box_id.id,
                'context': {'create': False},
                'target': 'new'
            }

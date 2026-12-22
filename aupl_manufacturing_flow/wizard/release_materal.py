from odoo import models, fields, api
from datetime import datetime
from odoo.exceptions import ValidationError, UserError

class MRPReleaseStock(models.TransientModel):
    _name = 'mrp.release.production'
    _description = 'Configuration Under inprogress release stock'

    #=== FIELDS ===#
    mo_id = fields.Many2one('mrp.production',string="Manufacturing Order")
    pending_release_qty = fields.Float(string='Pending Release Qty', digits='MRP Decimal')
    release_qty = fields.Float(string='Total Release Qty', digits='MRP Decimal', compute='_compute_total_release_qty', store=True)
    total_fg = fields.Float(string='Total FG Qty', digits='MRP Decimal', compute='_compute_total_release_qty', store=True)
    total_scrap = fields.Float(string='Total Scrap Qty', digits='MRP Decimal', compute='_compute_total_release_qty', store=True)
    line_ids = fields.One2many('mrp.release.production.line', 'record_id', string='Lines')

    @api.depends('line_ids', 'line_ids.scrap_qty', 'line_ids.fg_qty')
    def _compute_total_release_qty(self):
        for line in self:
            line.release_qty = sum(line.line_ids.mapped('total_release'))
            line.total_fg = sum(line.line_ids.mapped('fg_qty'))
            line.total_scrap = sum(line.line_ids.mapped('scrap_qty'))

    def action_release(self):
        #####################################################
        # This will create Production Delivery Record
        #####################################################
        # pending_requisitions_ids = self.mo_id.material_requisition_ids.filtered(lambda l: l.state in ['awaiting_material_issue', 'draft'])
        # if self.pending_release_qty == self.release_qty and pending_requisitions_ids:
        #     raise UserError('Please close all requisitions before process this order.')

        if self.release_qty == 0:
            raise ValidationError('Please enter release Quantity.')

        if self.pending_release_qty < self.release_qty:
            raise ValidationError('You are releasing more than the pending quantity.')

        self.mo_id.custom_qty_released += self.release_qty
        
        # self.mo_id.create_production_delivery(is_partialy_delivery=True, demand_qty=self.mo_id.product_qty, qty_producing=self.release_qty)
        
        if self.mo_id.custom_qty_released == self.mo_id.product_qty:
            # if self.mo_id.product_qty == self.pending_release_qty:
            #     self.mo_id.is_pd_complete = True
            # else:
            #     self.mo_id.is_release = False
            #     self.mo_id.is_pd_release_req = True
            move_id = self.mo_id.move_finished_ids.filtered(lambda l: l.state not in ['done', 'cancel'] and l.product_id.id == self.mo_id.product_id.id)
            move_id.product_uom_qty = self.release_qty
            move_id.quantity = self.release_qty
            return self.mo_id.button_mark_done()
        else:
            self.action_release_stock()

        self.action_transfer_stock()

    def action_release_stock(self):
        # --------------------------
        # This will post stock entry
        # --------------------------
        for production_delivery in self:
            # picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',production_delivery.mo_id.company_id.id),('name','=','Post-Production -> Stock'),('warehouse_id','=',production_delivery.mo_id.warehouse_id.id)])
            # default_location_src_id = self.env['stock.location'].search([('company_id','=',production_delivery.mo_id.company_id.id),('usage','=','production')])
            # location_dest_id = picking_type_id.default_location_src_id
            # if not picking_type_id:
            #     raise ValidationError("Operation type not found.\n" + 'Post-Production -> Stock')
            
            # If Delivery is Under Inprogress
            move_id = production_delivery.mo_id.move_finished_ids.filtered(lambda l: l.state not in ['done', 'cancel'] and l.product_id.id == production_delivery.mo_id.product_id.id)
            
            if move_id:
                move_id.picked = True
                if move_id.move_line_ids:
                    move_id.move_line_ids.write({'lot_id': production_delivery.mo_id.lot_producing_id.id, 
                        'quantity': production_delivery.release_qty
                    })
                else:
                    move_line_id = self.env['stock.move.line'].sudo().create({
                        'company_id': production_delivery.mo_id.company_id.id,
                        'date': datetime.now(),
                        'picking_type_id': move_id.picking_type_id.id,
                        'location_id': move_id.location_id.id,
                        'location_dest_id': move_id.location_dest_id.id,
                        'product_id': move_id.product_id.id,
                        'quantity': production_delivery.release_qty,
                        'lot_id': production_delivery.mo_id.lot_producing_id.id,
                        'product_uom_id': move_id.product_uom.id,
                        # 'picking_id': picking_id.id,
                        'move_id': move_id.id,
                    })
                # move_id.quantity = production_delivery.release_qty
                # move_id.lot_ids = [(4, production_delivery.mo_id.lot_producing_id.id)]

                move_id._action_done()

                per_unit = 0
                mo_qty = production_delivery.mo_id.product_qty
                for line in production_delivery.mo_id.move_raw_ids:
                    per_qty = line.product_uom_qty / mo_qty
                    per_unit += per_qty * line.product_id.standard_price

                value = per_unit * production_delivery.release_qty

                if production_delivery.mo_id.product_id.standard_price == 0:
                    production_delivery.mo_id.product_id.standard_price = per_unit

                for layer in move_id.stock_valuation_layer_ids:
                    if not layer.account_move_id:
                        layer.write({
                            'unit_cost': per_unit,
                            'value': value,
                            'remaining_qty': production_delivery.release_qty,
                            'remaining_value': value,
                        })
                        layer._validate_accounting_entries()
                        layer._validate_analytic_accounting_entries()

                        valuation_ids = self.env['stock.valuation.layer'].search([('product_id', '=', production_delivery.mo_id.product_id.id)])
                        total_qty = sum(valuation_ids.mapped('quantity'))
                        total_value = sum(valuation_ids.mapped('value'))

                        production_delivery.mo_id.product_id.standard_price = per_unit

    def action_transfer_stock(self, reject=False):
        # recoverable_location = self.env['stock.location'].search([('company_id', '=', self.company_id.id),('name', '=', 'Recoverable Scrap'),('warehouse_id','=',self.mo_id.picking_type_id.warehouse_id.id)])
        # if not recoverable_location:
        #     raise UserError("'Recoverable Scrap' location not found.")
        # rejected_location = self.env['stock.location'].search([('company_id', '=', self.company_id.id),('name', '=', 'Rejected'),('warehouse_id','=',self.mo_id.picking_type_id.warehouse_id.id)])
        # if not rejected_location:
        #     raise UserError("'Rejected' location not found.")
        
        not_release_line = self.line_ids.filtered(lambda l:l.fg_qty > 0 or l.scrap_qty > 0)
        if not not_release_line:
            raise ValidationError('Please enter release Quantity.')

        picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.mo_id.company_id.id),('name','=','Production Material Transfer')])
        if not picking_type_id:
            raise UserError('Please create picking type for [Production Material Transfer].')
        location_id = self.mo_id.location_dest_id.id
        dest_loc_id = picking_type_id.default_location_dest_id.id
        if not reject:
            dest_loc_id = self.line_ids.fg_dest_location_id[0].id


        picking_id = self.env['stock.picking'].sudo().create({
            'picking_type_id': picking_type_id.id,
            'location_id': location_id,
            'location_dest_id': dest_loc_id,
            'move_type': 'direct',
            'user_id': self.env.uid,
            'company_id': self.mo_id.company_id.id,
            'origin': self.mo_id.name + ' Transfer',
        })
        # For Accepted Quantity
        for line in self.line_ids.filtered(lambda l:l.fg_qty > 0):
            move_id = self.env['stock.move'].sudo().create({
                'name': self.mo_id.name + ' Transfer',
                'company_id': self.mo_id.company_id.id,
                'date': datetime.now(),
                'picking_type_id': picking_type_id.id,
                'location_id': location_id,
                'location_dest_id': line.fg_dest_location_id.id,
                'product_id': line.product_id.id,
                'product_uom_qty': line.fg_qty,
                # 'quantity': line.fg_qty,
                'product_uom': self.mo_id.product_uom_id.id,
                'picking_id': picking_id.id,
            })
            move_line_id = self.env['stock.move.line'].sudo().create({
                'company_id': self.mo_id.company_id.id,
                'date': datetime.now(),
                'picking_type_id': picking_type_id,
                'location_id': location_id,
                'location_dest_id': line.fg_dest_location_id.id,
                'product_id': line.product_id.id,
                'quantity': line.fg_qty,
                'lot_id': self.mo_id.lot_producing_id.id,
                'product_uom_id': self.mo_id.product_uom_id.id,
                'picking_id': picking_id.id,
                'move_id': move_id.id,
            })

        # For Rejected Quantity
        for line in self.line_ids.filtered(lambda l:l.scrap_qty > 0):
            move_id = self.env['stock.move'].sudo().create({
                'name': self.mo_id.name + ' Transfer',
                'company_id': self.mo_id.company_id.id,
                'date': datetime.now(),
                'picking_type_id': picking_type_id.id,
                'location_id': location_id,
                'location_dest_id': picking_type_id.default_location_dest_id.id,
                'product_id': line.product_id.id,
                'product_uom_qty': line.scrap_qty,
                # 'quantity': line.scrap_qty,
                'product_uom': self.mo_id.product_uom_id.id,
                'picking_id': picking_id.id,
            })
            move_line_id = self.env['stock.move.line'].sudo().create({
                'company_id': self.mo_id.company_id.id,
                'date': datetime.now(),
                'picking_type_id': picking_type_id,
                'location_id': location_id,
                'location_dest_id': picking_type_id.default_location_dest_id.id,
                'product_id': line.product_id.id,
                'quantity': line.scrap_qty,
                'lot_id': self.mo_id.lot_producing_id.id,
                'product_uom_id': self.mo_id.product_uom_id.id,
                'picking_id': picking_id.id,
                'move_id': move_id.id,
            })

        for line in self.line_ids:
            line.shift_id.rejection_qty += line.scrap_qty
            line.shift_id.good_production_qty += line.fg_qty
            line.shift_id.total_released_qty += (line.fg_qty + line.scrap_qty)

        picking_id.action_confirm()
        picking_id.button_validate()

class MRPReleaseStockLine(models.TransientModel):
    _name = 'mrp.release.production.line'

    record_id = fields.Many2one('mrp.release.production', string='Record')
    mrp_id = fields.Many2one('mrp.production', string='Production')
    shift_id = fields.Many2one('delnex.shift', string='Shift')
    product_id = fields.Many2one('product.product', string='Product')
    fg_dest_location_id = fields.Many2one('stock.location', string='FG Destination Location', domain="[('usage', '=', 'internal')]")
    total_shift_qty = fields.Float(string='Total Shift Qty.', digits='MRP Decimal')
    already_released_qty = fields.Float(string='Already Released Qty.', digits='MRP Decimal')
    pending_released_qty = fields.Float(string='Pending For Releasing', compute='_compute_pending', store=True, digits='MRP Decimal')
    scrap_qty = fields.Float(string='Scrap Qty.', digits='MRP Decimal')
    fg_qty = fields.Float(string='FG Qty.', digits='MRP Decimal')
    total_release = fields.Float(string='Total Qty.', compute='_compute_totals', store=True, digits='MRP Decimal')

    @api.depends('scrap_qty','fg_qty')
    def _compute_totals(self):
        for line in self:
            if (line.scrap_qty + line.fg_qty) > line.pending_released_qty:
                raise ValidationError('Excess quantity release not allowed.')
            line.total_release = line.scrap_qty + line.fg_qty

    @api.depends('total_shift_qty','already_released_qty')
    def _compute_pending(self):
        for line in self:
            line.pending_released_qty = line.total_shift_qty - line.already_released_qty

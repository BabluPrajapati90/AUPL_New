from odoo import models, fields, api
from datetime import datetime
from odoo.exceptions import ValidationError, UserError

class MRPExtraRequisitionRequest(models.TransientModel):
    _name = 'mrp.extra.requisition'
    _description = 'Configuration for extra Material Requisition Wizard'

    #=== FIELDS ===#
    mo_id = fields.Many2one('mrp.production',string="Manufacturing Order")
    extra_requsition_lines = fields.One2many('mrp.extra.requisition.line','request_id',string="Request Lines")
    extra_requisition_reason = fields.Html(string="Extra Requisition Reason")
    pick_from = fields.Selection([('Store', 'Store'),('PD Floor', 'PD Floor')], string='Pick From')
    
    def action_create_reqisition(self, direct=False):
        #####################################################
        # This will create extra Material requisition Request
        #####################################################
        requested_qty = self.extra_requsition_lines.filtered(lambda l: l.request_qty > 0)
        if not requested_qty:
            raise ValidationError('Please enter Quantity for Extra Material Requisition.')
        
        # flor_location_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'PD Floor')])
        # if not flor_location_id and self.pick_from == 'PD Floor':
        #     raise UserError('Please create Location for [PD Floor].')

        if not self.extra_requisition_reason:
            raise ValidationError('Please enter reason for Extra Material Requisition.')

        requisition_request = self.env['mrp.material.requisition'].create({
            'manufacturing_order': self.mo_id.id,
            'company_id': self.mo_id.company_id.id,
            'extra_requisition_reason': self.extra_requisition_reason,
            'is_extra_requisition': True,
            'pick_from': self.pick_from,
        })

        picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.mo_id.company_id.id),('name','=','Material Requisition')])
        if not picking_type_id:
            raise UserError('Please create picking type for [Material Requisition]')
        
        location_id = picking_type_id.default_location_src_id.id
        if self.pick_from == 'PD Floor':
            pd_flor = self.mo_id.production_flor
            if pd_flor == 'IM':
                location_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'IM-PD Floor')]).id
                if not location_id:
                    raise UserError('[IM-PD Floor] location not found.')
            elif pd_flor == 'OM':
                location_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'OM-PD Floor')]).id
                if not location_id:
                    raise UserError('[OM-PD Floor] location not found.')
            elif pd_flor == 'UV-1':
                location_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'UV-1-PD Floor')]).id
                if not location_id:
                    raise UserError('[UV-1-PD Floor] location not found.')
            elif pd_flor == 'UV-2':
                location_id = self.env['stock.location'].search([('company_id', '=', self.mo_id.company_id.id),('name', '=', 'UV-2-PD Floor')]).id
                if not location_id:
                    raise UserError('[UV-2-PD Floor] location not found.')
            else:
                location_id = self.env['stock.location'].search([('company_id', '=', rec.manufacturing_order.company_id.id),('name', '=', 'PD Floor')])
                if not location_id and rec.pick_from == 'PD Floor':
                    raise UserError('Please create Location for [PD Floor].')
            
            # location_id = flor_location_id.id
        
        picking_id = self.env['stock.picking'].sudo().create({
            'picking_type_id': picking_type_id.id,
            'location_id': location_id,
            'location_dest_id': picking_type_id.default_location_dest_id.id,
            'move_type': 'direct',
            'user_id': self.env.uid,
            'company_id': self.mo_id.company_id.id,
            'origin': self.mo_id.name,
            'material_requisition_id': requisition_request.id,
        })
        for line in self.extra_requsition_lines.filtered(lambda l: l.request_qty):
            released_qty = self.mo_id.material_requisition_ids.mapped('picking_ids').filtered(lambda l: l.state == 'done').mapped('move_ids').filtered(lambda l: l.product_id.id == line.product_id.id)
            picking_vals = {
                'picking_id': picking_id.id,
                'material_requisition_id': requisition_request.id,
                'product_id': line.product_id.id,
                'mo_required': line.mo_line_id.product_uom_qty,
                'issued_qty': sum(released_qty.mapped('quantity')),
                'product_uom_qty': line.request_qty,
                # 'quantity': line.request_qty,
                'location_id': location_id,
                'location_dest_id': picking_type_id.default_location_dest_id.id,
                'name':self.mo_id.name,
                'reference':self.mo_id.name,
                'company_id':self.mo_id.company_id.id,
                # 'picked':True,
                'product_uom': line.uom_id.id,
                'req_avl_on_pd_flor': line.mo_line_id.avl_on_pd_flor,
            }
            move_id = self.env['stock.move'].create(picking_vals)
        self.mo_id.write({
                'material_requisition_ids': [(4,requisition_request.id)],
                'user_id': self.env.uid,
            })
        requisition_request.action_submit()

        return {
            'name': 'Material Requisition',
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.material.requisition',
            'res_id': requisition_request.id,
            'view_mode': 'form',
            'views': [
                (self.env.ref(
                    'aupl_manufacturing_flow.view_material_requisition_form'
                ).id, 'form')
            ],
            # 'target': 'new',
            'context': self.env.context,
        }
        # return requisition_request

class MRPExtraRequisitionRequestLine(models.TransientModel):
    _name = 'mrp.extra.requisition.line'
    _description = 'Configuration for extra Material Requisition Lines'

    #=== FIELDS ===#
    mo_id = fields.Many2one(related='request_id.mo_id')
    mo_line_id = fields.Many2one('stock.move', string='MO Required')
    request_id = fields.Many2one('mrp.extra.requisition',string="Request")
    extra_requisition_reason = fields.Html(string="Extra Requisition Reason")
    product_id = fields.Many2one('product.product',string="Product")
    mo_qty = fields.Float(string="Should Consume Qty", default=0, digits='MRP Decimal')
    issued_qty = fields.Float(string="Issued Qty", default=0, digits='MRP Decimal')
    request_qty = fields.Float(string="Request Quantity", default=0, digits='MRP Decimal')
    uom_id = fields.Many2one('uom.uom', string="UOM")
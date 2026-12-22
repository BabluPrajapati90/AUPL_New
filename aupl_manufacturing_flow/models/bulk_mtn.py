from odoo import models, fields,api, _
from odoo.exceptions import UserError

class BulkMaterialTransferNote(models.Model):
    _name = "bulk.material.transfer.note"
    _description = "Bulk Material Transfer Note"
    _order = "id DESC"

    name = fields.Char(string="Reference", required=True, index=True, readonly=True, tracking=3, copy=False, default='New')
    transfer_date = fields.Datetime(string="Transfer Date")
    transfer_by = fields.Many2one('res.users', string="Transfer By")
    received_date = fields.Datetime(string="Received Date")
    received_by = fields.Many2one('res.users', string="Received By")
    # source = fields.Char(string="Source")
    dest_location_id = fields.Many2one('stock.location', string="Destination Location")
    picking_id = fields.Many2one('stock.picking', string="Picking", copy=False)
    line_ids = fields.One2many('bulk.material.transfer.note.line', 'mtn_id')
    company_id = fields.Many2one('res.company', string="Company", default=lambda self: self.env.company.id)
    state = fields.Selection([
                            ('draft', 'Draft'),
                            ('intransit', 'In-transit'),
                            ('received', 'Received'),
                            ], string='Status', default='draft', tracking=3, index=True, copy=False)

    def open_transfer(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Transfer',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.picking_id.id,
            'target': 'current',
        }


    def action_received(self):
        for rec in self:
            rec.state = 'received'
            rec.received_date = fields.Datetime.now()
            rec.received_by = self.env.uid
            rec.picking_id.button_validate()

    def action_intransit(self):
        for rec in self:
            rec.state = 'intransit'
            rec.transfer_date = fields.Datetime.now()
            rec.transfer_by = self.env.uid
            for line in rec.line_ids:
                line.shift_id.total_released_qty += line.total_transfer
                line.shift_id.good_production_qty += line.to_be_transferred
                line.shift_id.rejection_qty += line.to_be_scraped
            self._action_create_transfer()

    def _action_create_transfer(self):
        accepted_qty_lines = self.line_ids.filtered(lambda l:l.to_be_transferred > 0)
        scrap_qty_lines = self.line_ids.filtered(lambda l:l.to_be_scraped > 0)
        if not accepted_qty_lines and not scrap_qty_lines:
            raise UserError(_('You are not entering FG/Scrap qty.'))
        
        picking_type_id = self.env['stock.picking.type'].sudo().search([('company_id','=',self.company_id.id),('name','=','Bulk MTN Transfer')])
        if not picking_type_id:
            raise UserError('Please create picking type for Bulk MTN Transfer')
        
        location_id = self.line_ids[0].source_location_id.id
        location_dest_id = self.line_ids[0].dest_location_id.id
        picking_id = self.env['stock.picking'].sudo().create({
            'picking_type_id': picking_type_id.id,
            'location_id': location_id,
            'location_dest_id': location_dest_id,
            'move_type': 'direct',
            'user_id': self.env.uid,
            'company_id': self.company_id.id,
            'origin': self.name,
        })
        for line in accepted_qty_lines:
            move_id = self.env['stock.move'].sudo().create({
                'name': self.name,
                'company_id': self.company_id.id,
                'date': fields.Datetime.now(),
                'picking_type_id': picking_type_id.id,
                'location_id': line.source_location_id.id,
                'location_dest_id': line.dest_location_id.id,
                'product_id': line.product_id.id,
                'product_uom_qty': line.to_be_transferred,
                # 'quantity': line.accepted_qty,
                'product_uom': line.product_id.uom_id.id,
                'picking_id': picking_id.id,
            })

            move_line_id = self.env['stock.move.line'].sudo().create({
                'company_id': self.company_id.id,
                'date': fields.Datetime.now(),
                'picking_type_id': picking_type_id,
                'location_id': line.source_location_id.id,
                'location_dest_id': line.dest_location_id.id,
                'product_id': line.product_id.id,
                'quantity': line.to_be_transferred,
                'lot_id': line.lot_id.id,
                'product_uom_id': line.product_id.uom_id.id,
                'picking_id': picking_id.id,
                'move_id': move_id.id,
            })
        for line in scrap_qty_lines:
            dest_location_id = self.env['stock.location'].search([('name', '=', 'Scrap'),('usage', '=', 'inventory')])
            move_id = self.env['stock.move'].sudo().create({
                'name': self.name,
                'company_id': self.company_id.id,
                'date': fields.Datetime.now(),
                'picking_type_id': picking_type_id.id,
                'location_id': line.source_location_id.id,
                'location_dest_id': dest_location_id.id,
                'product_id': line.product_id.id,
                'product_uom_qty': line.to_be_scraped,
                # 'quantity': line.accepted_qty,
                'product_uom': line.product_id.uom_id.id,
                'picking_id': picking_id.id,
            })

            move_line_id = self.env['stock.move.line'].sudo().create({
                'company_id': self.company_id.id,
                'date': fields.Datetime.now(),
                'picking_type_id': picking_type_id,
                'location_id': line.source_location_id.id,
                'location_dest_id': dest_location_id.id,
                'product_id': line.product_id.id,
                'quantity': line.to_be_scraped,
                'lot_id': line.lot_id.id,
                'product_uom_id': line.product_id.uom_id.id,
                'picking_id': picking_id.id,
                'move_id': move_id.id,
            })
        
        picking_id.action_confirm()
        self.picking_id = picking_id.id
    

    def unlink(self):
        for rec in self:
            if rec.state not in ['draft']:
                raise UserError(
                    'Sorry, This record delete only in draft state')
        return super().unlink()

    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
           no = str(self.env['ir.sequence'].next_by_code('bulk.mtn.seq'))
           vals['name'] = no
        return super().create(vals)

class BulkMaterialTransferNoteLine(models.Model):
    _name = "bulk.material.transfer.note.line"
    _description = "Bulk Material Transfer Note Line"

    mtn_id = fields.Many2one('bulk.material.transfer.note', string='MTN Id')
    shift_id = fields.Many2one('delnex.shift', string='Shift')
    production_id = fields.Many2one('mrp.production', string='MO Number', compute='_compute_set_shift_values', store=True)
    product_id = fields.Many2one('product.product', string="Product", compute='_compute_set_shift_values', store=True)
    lot_id = fields.Many2one('stock.lot', string="Lot/Batch No", compute='_compute_set_shift_values', store=True)
    produced_qty = fields.Float(string="Produced Qty", compute='_compute_set_shift_values', store=True)
    already_transferred = fields.Float(string="Already Transferred", compute='_compute_set_shift_values', store=True)
    available_for_transfer = fields.Float(string="Available for Transfer", compute='_compute_set_shift_values', store=True)
    to_be_transferred = fields.Float(string="To be FG Transferred")
    to_be_scraped = fields.Float(string="To be Scraped")
    finished_good = fields.Char(string="Finished Good")
    total_transfer = fields.Float(string="Total Transfer", compute='_compute_total_transfered', store=True)
    label = fields.Char(string="Print Label", default='Print Label')
    source_location_id = fields.Many2one('stock.location', string="Source Location", compute='_compute_set_shift_values', store=True)
    dest_location_id = fields.Many2one('stock.location', string="Destination Location")

    @api.depends('shift_id', 'to_be_transferred', 'to_be_scraped', 'finished_good')
    def _compute_set_shift_values(self):
        for rec in self:
            rec.production_id = rec.shift_id.production_id.id
            rec.product_id = rec.shift_id.product_item_id.id
            rec.lot_id = rec.shift_id.lot_id.id
            rec.produced_qty = rec.shift_id.total_production_qty
            rec.already_transferred = rec.shift_id.total_released_qty
            rec.available_for_transfer = rec.produced_qty - rec.already_transferred
            rec.source_location_id = rec.shift_id.production_id.location_dest_id.id

    @api.depends('to_be_transferred', 'to_be_scraped', 'finished_good')
    def _compute_total_transfered(self):
        for rec in self:
            rec.total_transfer = rec.to_be_transferred + rec.to_be_scraped + rec.finished_good

    @api.constrains('to_be_transferred', 'to_be_scraped', 'finished_good')
    def _constraint_check_qty(self):
        for rec in self:
            print('\n\n====XX===')
            if rec.available_for_transfer < rec.total_transfer:
                raise UserError('You are entering more qty to the Available transfer quantity.')
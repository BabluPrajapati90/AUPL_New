# -*- coding: utf-8 -*-
from odoo import api, fields, models, _

from odoo.tools import float_is_zero
from odoo.exceptions import UserError

class StockScrap(models.Model):
    _inherit = 'stock.scrap'

    available_quantity = fields.Float(string='Available Quantity', compute='_compute_available_quantity', store=False)
    scrap_qty = fields.Float(tracking=True)
    scrap_reason_id = fields.Many2one('scrap.remark','Reason')
    total_produced = fields.Float("Total Produced", compute='compute_total_produced')
    ok_qty = fields.Float('Ok Qty')
    untraced_qty = fields.Float('Untraced')
    fields_visible = fields.Boolean('Control Visibility')

    @api.onchange('product_id')
    def reset_lot(self):
        for rec in self:
            if rec.product_id and rec.product_id.id == rec.production_id.product_id.id:
                rec.lot_id = rec.production_id.lot_producing_id.id
                rec.fields_visible = True
            else:
                rec.fields_visible = False
                rec.lot_id = None
                    

    @api.depends('product_id', 'production_id')
    def compute_total_produced(self):
        for rec in self:
           if rec.product_id and rec.production_id:
                if self.production_id.state == 'done' and rec.product_id.id == rec.production_id.product_id.id:
                    rec.total_produced = rec.production_id.ok_produced_fg
                else:
                    rec.total_produced = 0.0
           else:
               rec.total_produced = 0.0

    @api.onchange('total_produced','ok_qty','scrap_qty')
    def onchange_scrap_qty(self):
        for rec in self:
            if rec.product_id:
                if rec.total_produced:
                    if rec.total_produced or rec.ok_qty or rec.scrap_qty:
                        rec.untraced_qty = rec.total_produced - (rec.ok_qty + rec.scrap_qty)
                    if (rec.ok_qty + rec.scrap_qty) > rec.total_produced and rec.production_id:
                        raise UserError(_('Please enter correct value Ok Qty or Not ok Qty'))


    @api.depends('product_id', 'location_id')
    def _compute_available_quantity(self):
        for scrap in self:
            if scrap.product_id and scrap.location_id:
                quants = self.env['stock.quant'].search([
                    ('product_id', '=', scrap.product_id.id),
                    ('location_id', '=', scrap.location_id.id),
                ])
                scrap.available_quantity = sum(quants.mapped('quantity'))
            else:
                scrap.available_quantity = 0.0

    @api.onchange('product_id', 'location_id')
    def onchange_product_or_location(self):
        self._compute_available_quantity()

    def do_scrap(self):
        res = super(StockScrap, self).do_scrap()
        for scrap in self:
            if scrap.scrap_location_id.id != self.env.ref('ks_aupl_custom.stock_location_untraced').id:
                scrap.name = self.env['ir.sequence'].next_by_code('stock.scrap') or _('New')
            else:
                scrap.name = self.env['ir.sequence'].next_by_code('stock.scrap.untraced') or _('New')
        return res

    def action_validate(self):
        res = super(StockScrap, self).action_validate()
        if self.workorder_id:
            self.workorder_id.update_scrap_info(self.product_id, self.scrap_qty)
        if self.untraced_qty:
            scrap = self.env['stock.scrap'].create({
                'product_id': self.product_id.id,
                'location_id': self.location_id.id,
                'scrap_location_id': self.env.ref('ks_aupl_custom.stock_location_untraced').id,
                'lot_id': self.lot_id.id if self.lot_id else None,
                'scrap_qty': self.untraced_qty,
                'production_id': self.production_id.id,
                'scrap_reason_id': self.env.ref('ks_aupl_custom.scrap_remark_untraced').id,
                'owner_id':self.owner_id.id if self.owner_id else None,
            })
            scrap.do_scrap()
        self.production_id._compute_scrap_sfg()
        # self.production_id.lot_producing_id._compute_ok_produced_qty()
        return res


class ScrapRemark(models.Model):
    _name = 'scrap.remark'
    _description = 'Remark for Scrap'


    name = fields.Char('Name')
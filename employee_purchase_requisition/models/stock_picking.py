# -*- coding: utf-8 -*-

from odoo import fields, models


class Picking(models.Model):
    """Class to add new field in stock picking"""

    _inherit = 'stock.picking'

    requisition_order_id = fields.Many2one(
        'employee.purchase.requisition',
        string='Requisition Order', copy=False,
        help='Requisition order sequence', ondelete='set null')
    requisition_type_id = fields.Many2one('requisition.type', related='requisition_order_id.requisition_type')
    fg_transfer = fields.Boolean(related='requisition_type_id.fg_transfer')
    requisition_order_count = fields.Integer(compute='compute_requisition_count')

    def compute_requisition_count(self):
        for rec in self:
            if rec.group_id and rec.group_id.name.startswith('P'):
                po_id = self.env['purchase.order'].search([('name', '=', rec.group_id.name)], limit=1)
                rec.requisition_order_count = len(po_id.requisition_order_ids) if po_id else 0
            else:
                rec.requisition_order_count = 0
    # hide_create_pkg_btn = fields.Boolean('Hide Create Package Btn',compute='_compute_hide_package_btn')
    #
    # @api.depends('move_line_ids')
    # def _compute_hide_package_btn(self):
    #     for rec in self:
    #         packages = rec.move_line_ids.mapped('result_package_id')
    #         package_count = len(packages)
    #         total_num_of_box = sum(rec.move_ids_without_package.mapped('no_of_box'))
    #         if rec.picking_type_code == 'incoming':
    #             rec.hide_create_pkg_btn = package_count == total_num_of_box
    #         elif rec.picking_type_code == 'internal':
    #             rec.hide_create_pkg_btn = (package_count == total_num_of_box and rec.fg_transfer) or not rec.fg_transfer
    #         else:
    #             rec.hide_create_pkg_btn = True


    # def button_validate(self):
    #     for picking in self:
    #         if not picking.hide_create_pkg_btn :
    #             raise UserError("You haven't created packages for this picking")
    #     return super().button_validate()

    def action_view_requisitions(self):
        action = self.env.ref('employee_purchase_requisition.employee_purchase_requisition_action')._get_action_dict()
        action['view_type'] = 'tree'
        if self.group_id and self.group_id.name.startswith('P'):
            po_id = self.env['purchase.order'].search([('name', '=', self.group_id.name)], limit=1)
        action['domain'] = [('id','in',po_id.requisition_order_ids.ids)] if po_id else [('id','in',[])]
        return action

class StockMove(models.Model):
    _inherit = 'stock.move'

    requisition_order_id = fields.Many2one(
        related='picking_id.requisition_order_id',
        store=True,
        readonly=True
    )


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    requisition_order_id = fields.Many2one(
        related='move_id.requisition_order_id',
        store=True,
        readonly=True
    )
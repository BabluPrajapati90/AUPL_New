# -*- coding: utf-8 -*-
from odoo import fields, models


class MrpProduction(models.Model):
    """ Manufacturing Orders """
    _inherit = 'mrp.production'

    material_requisition_count = fields.Integer(compute='_compute_material_requisition_count',
                                                string='Material Requisitions')

    def _compute_material_requisition_count(self):
        for production in self:
            production.material_requisition_count = self.env['employee.purchase.requisition'].search_count(
                [('mo_id', '=', production.name)])

    def action_view_material_requisitions(self):
        self.ensure_one()
        return {
            'name': 'Material Requisitions',
            'type': 'ir.actions.act_window',
            'view_mode': 'tree,form',
            'res_model': 'employee.purchase.requisition',
            'domain': [('mo_id', '=', self.name)],
            'context': {'default_mo_id': self.name},
        }

    def action_material_requisition(self):
        self.ensure_one()
        if self.state in ['done','cancel']:
            qty = self.lot_producing_id.ok_produced_qty if self.lot_producing_id else self.qty_producing
            requisition_lines = [{'product_id': self.product_id.id,
                                'uom': self.product_uom_id.id,
                                'quantity': qty,
                                'demand_qty': qty,
                                'source_location_id': self.location_dest_id.id
                                }]
            if self.move_byproduct_ids:
                for by_prod in self.move_byproduct_ids.filtered(lambda bp: bp.quantity > 0):
                    qty = by_prod.product_uom._compute_quantity(by_prod.quantity, by_prod.product_id.uom_id)
                    requisition_lines.append({
                        'product_id': by_prod.product_id.id,
                        'quantity': qty,
                        'demand_qty': qty,
                        'uom': by_prod.product_id.uom_id.id,
                    })

            req_domain = [('fg_transfer', '=', True)]

            # material transfer from finished product location to warehouse store
            # default_destination_location_id = warehouse_id.lot_stock_id.id
        else:
            qty = self.product_qty
            requisition_lines = [{
                'product_id': comp.product_id.id,
                'quantity': comp.product_uom._compute_quantity(
                    (comp.product_uom_qty - comp.quantity), comp.product_id.uom_id,),
                'demand_qty': comp.product_uom._compute_quantity(
                    (comp.product_uom_qty - comp.quantity), comp.product_id.uom_id),
                'uom': comp.product_id.uom_id.id
            } for comp in self.move_raw_ids if comp.product_uom_qty - comp.quantity > 0]
            req_domain = [('fg_transfer', '=', False)]

            # material required at component location

        # warehouse_id = self.picking_type_id.warehouse_id
        # req_domain.append(('warehouse_id', '=', warehouse_id.id))
        picking_type_id = self.picking_type_id
        req_domain.append(('picking_type_id', '=', picking_type_id.id))

        # Removed the new creation of requisition_order_id
        # Reverted back to the original context-based approach
        return {
            'name': 'Create Material Requisition',
            'type': 'ir.actions.act_window',
            'res_model': 'employee.purchase.requisition',
            'view_mode': 'form',
            'res_id': None,
            'context': {
                'default_request_by_user': self.env.uid,
                'default_mo_id': self.id,
                'default_product_id': self.product_id.id,
                'default_product_qty': qty,
                'default_requisition_order_ids': requisition_lines,
                'default_req_domain': req_domain,
                # 'default_destination_location_id': default_destination_location_id,
                # 'default_source_location_id': self.location_dest_id.id,
            },
            'view_type': 'form',
        }


        # mo_order = self.env['employee.purchase.requisition'].search([('mo_id', '=', self.id)], limit=1)
        # employee_id = self.env['hr.employee'].search([('name', '=', self.env.user.name)], limit=1)
        #
        # if not mo_order or mo_order:
        #     # Create material requisition
        #     mo_order = self.env['employee.purchase.requisition'].create({
        #         'default_employee_id': employee_id.id,
        #         'default_user_id': self.env.user.id,
        #         'default_mo_id': self.id,
        #         'default_product_id': self.product_id.id,
        #         'default_product_qty': self.product_qty,
        #     })
        #
        #     # Create requisition lines for each component
        #     requisition_lines = [{
        #         'product_id': comp.product_id.id,
        #         'description': comp.product_id.product_tmpl_id.name,
        #         'quantity': comp.quantity,
        #         'requisition_product_id': mo_order.id,
        #     } for comp in self.move_raw_ids]
        #
        #     self.env['requisition.order'].create(requisition_lines)
        #
        # return {
        #     'name': _('Employee Purchase Requisition'),
        #     'res_model': 'employee.purchase.requisition',
        #     'view_type': 'form',
        #     'view_mode': 'form',
        #     'type': 'ir.actions.act_window',
        #     'domain': [('id', '=', mo_order.id)],
        # }


    # def action_material_return(self):
    #     mo_order = self.env['employee.purchase.requisition'].search([('mo_id', '=', self.id)], limit=1)
    #     employee_id = self.env['hr.employee'].search([('name', '=', self.env.user.name)], limit=1)
    #
    #     if not mo_order:
    #         # Create material requisition
    #         mo_order = self.env['employee.purchase.requisition'].create({
    #             'employee_id': employee_id.id,
    #             'user_id': self.env.user.id,
    #             'mo_id': self.id,
    #             'product_id': self.product_id.id,
    #             'product_qty': self.product_qty,
    #         })
    #
    #         # Create requisition lines for each component
    #         requisition_lines = [{
    #             'product_id': comp.product_id.id,
    #             'description': comp.product_id.product_tmpl_id.name,
    #             'quantity': comp.quantity,
    #             'requisition_product_id': mo_order.id,
    #         } for comp in self.move_raw_ids]
    #
    #         self.env['requisition.order'].create(requisition_lines)
    #
    #     return {
    #         'name': _('Employee Purchase Return'),
    #         'res_model': 'employee.purchase.requisition',
    #         'view_type': 'form',
    #         'view_mode': 'tree,form',
    #         'type': 'ir.actions.act_window',
    #         'domain': [('id', '=', mo_order.id)],
    #     }

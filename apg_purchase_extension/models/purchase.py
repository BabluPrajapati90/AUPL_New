from odoo import api, models, fields


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def button_confirm(self):
        res = super().button_confirm()

        for po in self:
            # PO se generated pickings
            pickings = po.picking_ids.filtered(
                lambda p: p.state not in ('cancel', 'done')
            )

            # GRN Incoming picking identify karo
            grn_picking = pickings.filtered(
                lambda p: (
                    p.picking_type_id.code == 'incoming'
                    and p.location_dest_id.name == 'Incoming'
                )
            )[:1]

            if not grn_picking:
                continue

            # GRN reference
            grn_name = grn_picking.name

            # Har stock move ke liye lot create/assign
            for move in grn_picking.move_ids.filtered(
                lambda m: m.product_id.tracking in ('lot', 'serial')
            ):
                product = move.product_id

                # Existing lot check
                lot = self.env['stock.lot'].search([
                    ('name', '=', grn_name),
                    ('product_id', '=', product.id),
                    ('company_id', '=', grn_picking.company_id.id),
                ], limit=1)

                if not lot:
                    lot = self.env['stock.lot'].create({
                        'name': grn_name,
                        'product_id': product.id,
                        'company_id': grn_picking.company_id.id,
                    })

                # Existing move lines
                move_lines = move.move_line_ids

                if move_lines:
                    for move_line in move_lines:
                        move_line.lot_id = lot.id
        return res



class PurchaseRequisition(models.Model):
    """Class for adding fields and functions for purchase requisition model."""
    _inherit = 'employee.purchase.requisition'
    

    department_id = fields.Many2one('hr.department', string="Department")
    

    @api.onchange('request_by_user')
    def request_by_user_onchange(self):
        for rec in self:
            rec.department_id = False

            if rec.request_by_user:
                employee = self.env['hr.employee'].search(
                    [('user_id', '=', rec.request_by_user.id)],
                    limit=1
                )
                rec.department_id = employee.department_id
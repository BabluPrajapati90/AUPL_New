from odoo import models, fields
from odoo.exceptions import ValidationError


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    # def button_start(self, bypass=False):
    #     for wo in self:
    #         waiting_requisition_ids = self.env['employee.purchase.requisition'].search(
    #             [('state', '=', 'waiting_store_approval'),
    #              ('destination_location_id', '=', wo.production_id.location_src_id.id),
    #              ('requisition_deadline','<=',fields.Date.today())
    #             ])
    #         if waiting_requisition_ids and wo.production_id.reservation_state != 'assigned' and wo.production_id.components_availability_state != 'available':
    #             requisition_names = ", ".join(req.name for req in waiting_requisition_ids)
    #             raise ValidationError(f"Cannot start work order. The following requisitions are pending store approval: {requisition_names}\n\nPlease ask store department to complete these pending requisitions before starting this work order.")
    #     return super(MrpWorkorder, self).button_start(bypass)

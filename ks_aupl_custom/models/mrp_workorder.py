from odoo import models, fields, _
from odoo.exceptions import ValidationError, UserError


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    remarks = fields.Text(string="Remarks", copy=False)
    check_sheet = fields.Text(string="Check Sheet", copy=False)
    scrap_product_id = fields.Many2one('product.product', string="Scrapped Product")
    scrap_quantity = fields.Float(string="Scrapped Quantity", digits='Product Unit of Measure')
    mo_target_qty = fields.Integer(related='production_id.target_qty', depends=['production_id'])
    mo_service_color = fields.Many2one(related='production_id.service_color', depends=['production_id'])
    is_included = fields.Boolean(string="Include in Efficiency Computation", related='workcenter_id.is_included')

    def update_check_sheet(self, check_sheet):
        self.ensure_one()
        self.write({'check_sheet': check_sheet})

    def update_remarks(self, remarks):
        self.ensure_one()
        self.write({'remarks': remarks})

    def update_scrap_info(self, product_id, quantity):
        self.ensure_one()
        if self.scrap_product_id == product_id:
            # If the same product is scrapped again, update the quantity
            self.scrap_quantity += quantity
        else:
            # If it's a different product, replace the existing scrap info
            self.scrap_product_id = product_id
            self.scrap_quantity = quantity

    def button_start(self, bypass=False):
        for wo in self:
            mo_id = wo.production_id
            # if wo.production_id.components_availability_state != 'available':
            #     raise UserError(_('You cannot start the order because the required quantity is not available. Please fulfill the stock by creating MRN'))
            # if not wo.production_id.is_all_component_available:
            #     raise UserError(
            #         _('You cannot start the order because the required quantity is not available. Please fulfill the stock by creating MRN'))

            """Added this to reserve complete quantity by unreserving all components and reserving quantity by starting WO"""
            # commenting it because I made uom compute qty rounding method from HALF-UP to UP
            # if not mo_id.is_unreserved_called and mo_id.state == 'confirmed' and  mo_id.components_availability_state == 'available':
            #     mo_id.do_unreserve()
            #     mo_id.is_unreserved_called = True

            if mo_id.product_id.tracking == 'lot' and not mo_id.lot_producing_id:
                raise ValidationError(_("Please create shift first"))

            # if wo.production_id.lot_producing_id and (not wo.production_id.lot_producing_id.shift_type or not wo.production_id.lot_producing_id.operator_ids or not wo.production_id.lot_producing_id.supervisor_ids or not wo.production_id.lot_producing_id.quality_checker_ids):
            #     raise ValidationError(_("Please select Shift type, Operators, Supervisor and Quality Checker"))

        return super(MrpWorkorder,self).button_start(bypass)

    def _load_direct_employees(self):
        self.ensure_one()
        start = self.production_id.date_start
        date_start = start.replace(hour=0, minute=0, second=0)
        date_end = date_start.replace(hour=23, minute=59, second=59)

        shift_type = self.production_id.lot_producing_id.shift_type

        direct_attendance = self.env['hr.attendance'].sudo().search([
            ('check_in', '>=', date_start),
            ('check_in', '<=', date_end),
            ('shift', '=', shift_type)
        ])
        config = self.env['operation.department.weight'].search([
            ('operation_type_id', '=', self.production_id.picking_type_id.id)
        ], limit=1)
        direct_employees = direct_attendance.filtered(
            lambda att: att.employee_id.department_id.id in config.direct_dept_ids.ids
        ).mapped('employee_id')
        loss_reason = self.env.ref('mrp.block_reason7')
        self.env['mrp.workcenter.productivity'].create([
            {'employee_id': emp.id,
             'workorder_id': self.id,
             'loss_id': loss_reason.id
             } for emp in direct_employees])

    def load_employees(self):
        for rec in self:
            rec._load_direct_employees()

    
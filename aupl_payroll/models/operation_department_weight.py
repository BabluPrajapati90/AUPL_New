from odoo import models,fields

class OperationDepartmentWeight(models.Model):
    _name = 'operation.department.weight'
    _description = 'Operation-wise Department Involvement'

    operation_type_id = fields.Many2one('stock.picking.type', string="Operation Type", required=True,domain="[('code','=','mrp_operation')]")
    direct_dept_ids = fields.Many2many(
        'hr.department',
        'operation_weight_direct_rel',  # Custom relation table name
        'operation_weight_id',  # Column for this model
        'department_id',  # Column for hr.department
        string="Direct Departments"
    )

    indirect_dept_ids = fields.Many2many(
        'hr.department',
        'operation_weight_indirect_rel',  # Another custom relation table
        'operation_weight_id',
        'department_id',
        string="Indirect Departments"
    )

    indirect_weight_percent = fields.Float(string="Indirect Dept Weight (%)")

    _sql_constraints = [
        ('unique_operation_type', 'unique(operation_type_id)', 'Operation Type must be unique!')
    ]

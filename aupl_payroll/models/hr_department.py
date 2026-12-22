from odoo import models,fields

class HrDepartment(models.Model):
    _inherit = 'hr.department'

    is_indirect = fields.Boolean('Is Indirect Dept')
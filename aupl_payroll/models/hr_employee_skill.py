from odoo import models, fields

class HrEmployeeSkill(models.Model):
    _inherit = 'hr.employee.skill'

    skill_date = fields.Date(string="Skill Acquired Date")

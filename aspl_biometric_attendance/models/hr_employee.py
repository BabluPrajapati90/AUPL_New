# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import fields, models, api
from odoo.exceptions import ValidationError


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    biometric_no = fields.Char("Biometric Code", size=10, tracking=True)

    @api.constrains('biometric_no')
    def _check_biometric_no_unique(self):
        for employee in self.filtered(lambda e: e.biometric_no):
            domain = [
                ('biometric_no', '=', employee.biometric_no),
                ('id', '!=', employee.id)
            ]
            if self.search_count(domain):
                raise ValidationError(
                    'The Biometric Code %s already exists for another employee!' % employee.biometric_no)

class HrEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    biometric_no = fields.Char(related="employee_id.biometric_no", store=True)

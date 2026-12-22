from odoo import models, fields


class HrEmployeePublic(models.Model):
    _inherit = 'hr.employee.public'

    contractor_id = fields.Many2one(related='employee_id.contractor_id', string='Contractor')
    employee_code = fields.Char(related='employee_id.employee_code', string='Employee Code')
    employee_father_name = fields.Char(related='employee_id.employee_father_name', string="Father's Name")
    allow_advance = fields.Boolean(related='employee_id.allow_advance', string='Allow Advance')
    disbursal_type = fields.Selection(related='employee_id.disbursal_type', string="Preferred Advance Type")
    biometric_user_id = fields.Char(related='employee_id.biometric_user_id', string='Biometric User ID')
    aupl_employee_type = fields.Selection(related='employee_id.aupl_employee_type', string="Employee Type")
    aadhar_no = fields.Char(related='employee_id.aadhar_no', string='Aadhar No')
    doj = fields.Date(related='employee_id.doj', string='Date of Joining')
    relieving_date = fields.Date(related='employee_id.relieving_date', string='Date of Relieving')
    confirmation_date = fields.Date(related='employee_id.confirmation_date', string='Confirmation Date')
    epf_no = fields.Char(related='employee_id.epf_no',string='EPF no.')
    test_score = fields.Float(related='employee_id.test_score', groups='hr.group_hr_user')
    # esic_reg_date = fields.Date(related='employee_id.esic_reg_date', groups='hr.group_hr_user')
    hourly_rate = fields.Float(related='employee_id.hourly_rate',groups='hr.group_hr_user')

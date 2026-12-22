from odoo import api, models, fields


class EmployeeTrainingSchedule(models.TransientModel):
    _name = 'employee.training.schedule'
    _description = 'Employee Training Schedule Wizard'

    course_id = fields.Many2one('slide.channel', string="Training Program")
    department_id = fields.Many2one('hr.department', string="Department")
    date_from = fields.Datetime()
    date_to = fields.Datetime()
    employee_ids = fields.Many2many('hr.employee', string="Employee")
    internal_notes = fields.Text(string="Internal Notes")
    department_domain = fields.Char(compute="_compute_department_domain")

    # Send email to respective partners of the selected employees
    def action_channel_enroll(self):
        template = self.env.ref('aupl_employee_training.mail_template_slide_channel_enroll_with_url',
                                raise_if_not_found=False)
        recipient_wizard = self.course_id._action_channel_open_invite_wizard(template, enroll_mode=True)
        partners = self.env['res.partner'].search([('employee_ids', 'in', self.employee_ids.ids)])
        wizard = self.env[recipient_wizard['res_model']].create({
            'partner_ids': [(6, 0, partners.ids)],
            'channel_id': self.course_id.id,
            'template_id': template.id,
            'send_email': True
        })
        context_data = {'date_from': self.date_from, 'date_to': self.date_to, 'department_id': self.department_id.id}
        wizard.with_context(context_data).action_invite()

    # To set dynamic domain over employee_ids as per the selected department_id
    @api.onchange('department_id')
    def _compute_department_domain(self):
        if self.department_id:
            self.department_domain = f"[('department_id', '=', {self.department_id.id})]"
        else:
            self.department_domain = "[]"

    # To fetch default value in training Program
    @api.model
    def default_get(self, fields):
        res = super(EmployeeTrainingSchedule, self).default_get(fields)
        course_id = self.env.context.get('active_id')
        if course_id:
            res.update({'course_id': course_id})
        return res

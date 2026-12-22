from odoo import api, fields, models, _, Command
import re
from datetime import date,datetime
from markupsafe import Markup


class Applicant(models.Model):
    _inherit = "hr.applicant"
    
    letter_of_intent = fields.Html('Letter of intent',compute='_compute_letter_of_letent',store=True,
                                   groups='aupl_payroll.show_employee_document')

    @api.depends('partner_name','salary_proposed')
    def _compute_letter_of_letent(self):
        loi_template = self.env.ref('aupl_payroll.employee_letter_of_intent')
        rendered_html = loi_template._render_field('body_html', [self.id])[self.id]
        self.letter_of_intent = rendered_html

    def refresh_compute(self):
        self._compute_letter_of_letent()

    def print_letter(self):
        self.message_post(body="Letter of Intent downloaded.")
        return self.env.ref('aupl_payroll.action_report_aupl_letter_of_intent_print').report_action(self)



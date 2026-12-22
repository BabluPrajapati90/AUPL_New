from odoo import api, fields, models, _, Command
import re
from datetime import date,datetime
from markupsafe import Markup


class FetchmailServerInherit(models.Model):
    _inherit = 'fetchmail.server'

    # mail_from = fields.Char(string='From')
    # mail_to = fields.Char(string='To')


class Applicant(models.Model):
    _inherit = "hr.applicant"

    @api.model_create_multi
    def create(self, vals_list):
        context = self.env.context

        if 'fetchmail_cron_running' in context:
            for vals in vals_list:
                if vals.get('name') and 'Naukri.com' in vals.get('name'):
                    email_from = vals['email_from'].split('<')[1].replace('>', '') if vals.get('email_from') else ''

                    incoming_mail_server = self.env['fetchmail.server'].search(
                        [('object_id', '=', 'Applicant')], limit=1
                    )

                    if incoming_mail_server:
                        if vals.get('email_from'):
                            email_pattern = r'([a-zA-Z0-9._%+-]+)\.gmail@([a-zA-Z0-9.-]+)'
                            match = re.match(email_pattern, email_from)

                            if match:
                                local_part = match.group(1)
                                corrected_email = f"{local_part}@gmail.com"
                                print(f"Corrected email: {corrected_email}")
                                vals['email_from'] = corrected_email
                            else:
                                if "@" in email_from:
                                    local_part, domain = email_from.rsplit('@', 1)
                                    if domain.lower() != 'gmail.com':
                                        corrected_email = f"{local_part}@gmail.com"
                                        print(f"Corrected email: {corrected_email}")
                                        vals['email_from'] = corrected_email
                                else:
                                    print(f"Corrected email: {email_from}@gmail.com")
                                    vals['email_from'] = f"{email_from}@gmail.com"
                        # pattern = r"on behalf of (\w+)"
                        # match = re.search(pattern, vals.get('partner_name', ''))
                        # if match:
                        #     vals['partner_name'] = match.group(1)
                        if vals.get('name'):
                            subject = vals.get('name')
                            vals['name'] = subject
                            vals['description'] = subject
                            search_utm_source = self.env['utm.source'].search([('name', '=', 'Naukri')])
                            if search_utm_source:
                                vals['source_id'] = search_utm_source.id
                            applied_job = vals.get('name').split('-')[2].split(',')[0].upper()
                            search_applied_id = self.env['hr.job'].search([('name', '=', applied_job)])
                            if search_applied_id:
                                vals['job_id'] = search_applied_id.id
                else:
                    vals_list.pop(vals)
            return super().create(vals_list)
        else:
            return super().create(vals_list)
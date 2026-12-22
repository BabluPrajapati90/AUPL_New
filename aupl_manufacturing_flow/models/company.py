from odoo import models, fields, api, _
from datetime import datetime, date, timedelta

class Company(models.Model):
    _inherit = "res.company"

    delay_mail_sent_days = fields.Integer(string='Mail Sent Delay Days')
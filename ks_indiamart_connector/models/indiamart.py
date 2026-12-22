import json
import logging
import requests
from odoo import fields, models, api, _
from datetime import datetime
import pytz
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

class Indiamart(models.Model):
    _name = 'indiamart.indiamart'
    _description = 'Indiamart'

    name = fields.Char(string='App Name', required=True)
    client_key = fields.Char(string='Client Key', required=True)
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.user.company_id.id)
    is_date_interval = fields.Boolean(string='Fetch Lead Between 2 Date')
    start_date = fields.Datetime(string='Start Date')
    end_date = fields.Datetime(string='End Date')
    last_call = fields.Datetime(string='Last API call Date')
    source_id = fields.Many2one('utm.source', string="Source")

    _sql_constraints = [
        ('instance_uniq', 'unique (client_key, company_id)',
         'The instance with same hostname and secret key exists already !')
    ]

    def write(self, vals):
        res = super(Indiamart, self).write(vals)
        if 'start_date' in vals or 'end_date' in vals:
            if (self.end_date - self.start_date).days > 7:
                raise ValidationError(_('You can Fetch Maximum 7 days lead at a time'))
            else:
                pass
        return res

    @api.model_create_multi
    def create(self, vals):
        res = super(Indiamart, self).create(vals)
        if res.start_date and res.end_date:
            if (res.end_date - res.start_date).days > 7:
                raise ValidationError(_('You can Fetch Maximum 7 days lead at a time'))
            else:
                pass
        return res

    def get_import_data_xeroapi(self, url, status=''):
        self.last_call = datetime.now()
        self._cr.commit()
        try:
            response = requests.request("GET", url, )
            if response.status_code == 200:
                res = json.loads(response.text)
                if res['CODE'] != 200:
                    if self.env.context.get('from_cron'):
                        _logger.info( res['MESSAGE'])
                        return False
                    raise ValidationError(_(res['MESSAGE']))
                return res
        except Exception as e:
            raise ValidationError(_('Error fetching data: %s', e))
    
    def _create_records(self, data):
        for lead in data:
            country_id = self.env['res.country'].search([('code', '=', lead.get('SENDER_COUNTRY_ISO'))], limit=1)
            state_id = self.env['res.country.state'].search([('name', '=', lead.get('SENDER_STATE'))], limit=1)
            name = lead.get('QUERY_PRODUCT_NAME') if lead.get('QUERY_PRODUCT_NAME') else lead.get('SENDER_NAME')
            existing_lead = self.env['crm.lead'].search([('unique_query_id', '=', lead.get('UNIQUE_QUERY_ID'))])
            print("existing    >>>>>>>>>>>", existing_lead)
            if not existing_lead:
                self.env['crm.lead'].create({
                    'name': name,
                    'contact_name': lead.get('SENDER_NAME'),
                    'unique_query_id': lead.get('UNIQUE_QUERY_ID'),
                    'phone': lead.get('SENDER_MOBILE'),
                    'email_from': lead.get('SENDER_EMAIL'),
                    'mobile': lead.get('SENDER_MOBILE_ALT'),
                    'partner_name': lead.get('SENDER_COMPANY'),
                    'street': lead.get('SENDER_ADDRESS'),
                    'city': lead.get('SENDER_CITY'),
                    'state_id': state_id.id if state_id else None,
                    'country_id': country_id.id if country_id else None,
                    'description': lead.get('QUERY_MESSAGE'),
                    'source_id': self.source_id.id if self.source_id else self.env.ref(
                        'india_mart_utm_source_search_engine').id,
                    'type': 'lead',
                })
                print("create lead")
                self._cr.commit()

    def indiamart_get_lead(self):
        if self.env.context.get('manual_fetch') and self.is_date_interval and self.start_date != False and self.end_date != False:
            user = self.env['res.users'].browse(self.env.uid)
            tz = pytz.timezone(user.tz if user.tz else 'UTC')
            startdate = pytz.utc.localize(self.start_date).astimezone(tz).strftime('%d-%m-%Y %H:%M:%S')
            enddate = pytz.utc.localize(self.end_date).astimezone(tz).strftime('%d-%m-%Y %H:%M:%S')
            url = "https://mapi.indiamart.com/wservce/crm/crmListing/v2/?glusr_crm_key={}&start_time={}&end_time={}".format(
                self.client_key, startdate, enddate)
            res = self.get_import_data_xeroapi(url)
            if res['RESPONSE']:
                self._create_records(res['RESPONSE'])
        elif self.env.context.get('manual_fetch'):
            url = "https://mapi.indiamart.com/wservce/crm/crmListing/v2/?glusr_crm_key={}".format(self.client_key)
            res = self.get_import_data_xeroapi(url)
            if res['RESPONSE']:
                self._create_records(res['RESPONSE'])
        else:
            if self.env.context.get('from_cron'):
                instance_ids = self.env['indiamart.indiamart'].search([])
                for instance in instance_ids:
                    client_key = instance.client_key
                    url = "https://mapi.indiamart.com/wservce/crm/crmListing/v2/?glusr_crm_key={}".format(client_key)
                    res = instance.get_import_data_xeroapi(url)
                    if res and res['RESPONSE']:
                        instance._create_records(res['RESPONSE'])



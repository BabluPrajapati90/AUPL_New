import requests
from odoo import api, fields, models, _
from datetime import timedelta


class CRMLead(models.Model):
    _inherit = "crm.lead"

    def wbLeadTradeindia(self, start_dt="", end_dt=""):
        """Get leads from of trade india"""
        today_date = fields.Datetime.today().strftime('%Y-%m-%d')
        start_dt = start_dt or today_date
        end_dt = end_dt or today_date
        trade_records = self.env['wb.trade.india'].search([])
        state_obj = self.env['res.country.state']
        country_obj = self.env['res.country']
        total_records = 0
        msg = ""
        for record in trade_records:
            tr_url = f"{record.url}?userid={record.user_id}&profile_id={record.profile_id}&key={record.key}&from_date={start_dt}&to_date={end_dt}"
            # print('url-> ', tr_url)
            response = requests.request("GET", url=tr_url)

            try:
                json_data = response.json()
                if type(json_data) != type([]):
                    raise
            except Exception as e:
                msg += f"\n {response.text}"
                json_data = []
            all_lead = self.env["crm.lead"].with_context(active_test=False).search([])
            for lead in json_data:
                total_records += 1
                lead_record = all_lead.filtered(lambda x: x.wb_id == lead.get('rfi_id'))
                state_obj = state_obj.search([('name', '=', lead.get('sender_state'))])
                country_id = country_obj.search([('name', '=', lead.get('sender_country'))])
                if not lead_record:
                    lead = all_lead.create({
                            'wb_id': lead.get('rfi_id'),
                            'wb_sender_uid': lead.get('sender_uid'),
                            'wb_generated': lead.get('generated'),
                            'name': lead.get('subject') or "",
                            'contact_name': lead.get('sender_name') or False,
                            'partner_name': lead.get('sender_co') or False,
                            'email_from': lead.get('sender_email') or False,
                            'mobile':lead.get('sender_mobile') or False,
                            'street': lead.get('address') or False,
                            'wb_fax': lead.get('fax_number') or False,
                            'wb_inquiry_type': lead.get('inquiry_type') or False,
                            'wb_member_since': lead.get('member_since') or False,
                            'city': lead.get('sender_city') or False,
                            'state_id': state_obj.id or False,
                            'country_id':country_id.id or False,
                            'wb_product': lead.get('product_id') or False,
                            'wb_product_id':lead.get('product_name') or False,
                            'wb_product_src': lead.get('product_source') or False,
                            'wb_qty': lead.get('quantity') or False,
                            'description':lead.get('message') or False,
                            'wb_order_value_min':lead.get('order_value_min') or False,
                            'wb_pref_supp_location': lead.get('pref_supp_location') or False,
                            'wb_email':lead.get('sender_other_emails') or False,
                            'wb_mobile':lead.get('sender_other_mobiles') or False,
                            'phone': lead.get('landline_number') or False,
                            'source_id': record.source_id.id or False,
                            'company_id': record.company_id.id or False,
                            'type': 'lead'
                        })
        return {"message": msg, "records": total_records}

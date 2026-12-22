from odoo import api, fields, models, _


class WBTradeIndia(models.Model):
    _name = "wb.trade.india"
    _description = "Trade India Integration Profile"

    name = fields.Char(string="Name", required=True, copy=False)
    url = fields.Char("URL", default="https://www.tradeindia.com/utils/my_inquiry.html")
    user_id = fields.Char(string="User ID")
    profile_id = fields.Char(string="Profile ID")
    key = fields.Char(string="Key")
    source_id = fields.Many2one('utm.source', string="Source")
    company_id = fields.Many2one('res.company', string="Company")

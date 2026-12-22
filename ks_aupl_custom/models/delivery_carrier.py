from odoo import api, models, fields
from odoo.exceptions import ValidationError


class DeliveryCarrier(models.Model):

    _name = 'carrier.delivery'
    _description = "Delivery Carriers"

    name = fields.Char(string="Carrier Name")

    @api.model
    def create(self, vals):
        res = super(DeliveryCarrier, self).create(vals)
        res.name = res.name.capitalize()
        return res

    @api.constrains('name')
    def _check_name(self):
        for rec in self:
            carrier_ids = self.search([('id', '!=', rec.id)])
            if carrier_ids:
                carrier_names = carrier_ids.mapped('name')
                if rec.name in carrier_names:
                    raise ValidationError("Delivery Carriers must be unique")
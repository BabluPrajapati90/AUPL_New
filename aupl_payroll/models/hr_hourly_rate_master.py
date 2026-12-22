from odoo import models, fields, api
from odoo.exceptions import ValidationError


class HrHourlyRateMaster(models.Model):
    _name = 'hr.hourly.rate.master'
    _description = 'HR Hourly Rate Master'
    _order = 'name'

    name = fields.Selection([
        ('packing', 'Packing'),
        ('loading_unloading', 'Loading and Unloading'),
    ], string='Type', required=True)
    hourly_rate = fields.Float('Hourly Rate', digits=(16, 2), required=True)
    date_from = fields.Date('Effective From', required=True)
    date_to = fields.Date('Effective To')
    active = fields.Boolean('Active', default=True)

    @api.constrains('name', 'date_from', 'date_to', 'active')
    def _check_overlapping_dates(self):
        for record in self:
            if not record.active or not record.date_from:
                continue
            domain = [
                ('id', '!=', record.id),
                ('name', '=', record.name),
                ('active', '=', True),
            ]
            if record.date_to:
                domain.append(('date_from', '<=', record.date_to))
            domain.append('|')
            domain.append(('date_to', '>=', record.date_from))
            domain.append(('date_to', '=', False))
            overlapping = self.search(domain, limit=1)
            if overlapping:
                raise ValidationError(
                    "An active Hourly Rate Master record for '%s' already exists with an overlapping effective period."
                    % dict(self._fields['name'].selection).get(record.name)
                )

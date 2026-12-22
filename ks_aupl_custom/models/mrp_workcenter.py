from odoo import api, models, fields


class MrpWorkcenter(models.Model):
    _inherit = "mrp.workcenter"

    state = fields.Selection([
        ('active', 'Active'),
        ('hold', 'Hold'),
    ], string='Status', default="active")
    available_hours = fields.Float(string="Available Hours", help="in Hours", default=12.0)
    is_included = fields.Boolean(string="Include in Efficiency Computation")

class MrpWorkcenterProductivity(models.Model):
    _inherit = "mrp.workcenter.productivity"

    duration_hour = fields.Float(compute="compute_duration_hour",store=True)

    @api.depends('duration')
    def compute_duration_hour(self):
        for rec in self:
            rec.duration_hour = rec.duration / 60 if rec.duration else 0.0
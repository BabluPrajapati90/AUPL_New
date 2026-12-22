from odoo import api, fields, models, _, tools

class MrpRoutingWorkcenter(models.Model):
    _inherit = 'mrp.routing.workcenter'

    process_id = fields.Many2one('mrp.process','Process')
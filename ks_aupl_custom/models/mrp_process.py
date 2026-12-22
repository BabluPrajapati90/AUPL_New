from odoo import api, fields, models, _

class MrpProcess(models.Model):
    _name = "mrp.process"
    _description = "MRP Process"

    name = fields.Char("Name")
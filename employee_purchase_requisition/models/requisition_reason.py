from odoo import fields, models


class RequisitionReason(models.Model):
    _name = 'requisition.reason'
    _description = 'Requisition Reason'

    name = fields.Char('Name')
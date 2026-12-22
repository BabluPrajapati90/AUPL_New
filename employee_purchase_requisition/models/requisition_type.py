from odoo import fields, models, api


class RequisitionType(models.Model):
    _name = 'requisition.type'
    _rec_name = 'requisition_type_name'
    _description = 'Requisition Type'

    requisition_type_name = fields.Char(string='Requisition Type')
    code = fields.Char(string='Sequence Code')
    default_location_src_id = fields.Many2one(
        'stock.location', 'Default Source Location')
    default_location_dest_id = fields.Many2one(
        'stock.location', 'Default Destination Location')
    responsible_user_id = fields.Many2one(
        'res.users', 'Default Responsible User',)
    fg_transfer = fields.Boolean('FG transfer')
    warehouse_id = fields.Many2one('stock.warehouse','Warehouse')
    fixture_transfer = fields.Boolean('Fixture Transfer')
    active = fields.Boolean(default=True)
    do_quality = fields.Boolean('Do Quality')
    picking_type_id = fields.Many2one('stock.picking.type', string='Transfer Type')

    @api.onchange("picking_type_id")
    def _onchage_warehouse(self):
        self.warehouse_id = self.picking_type_id.warehouse_id.id
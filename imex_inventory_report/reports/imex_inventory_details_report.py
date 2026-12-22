
from odoo import api, fields, models, tools


class ImexInventoryDetailsReport(models.Model):
    _name = "imex.inventory.details.report"
    _description = "Imex Inventory Details Report"
    _auto = False

    date = fields.Datetime(readonly=True)
    product_id = fields.Many2one(comodel_name="product.product", readonly=True)
    product_qty = fields.Float(readonly=True)
    product_uom = fields.Many2one(comodel_name="uom.uom", readonly=True)
    product_category = fields.Many2one(
        comodel_name="product.category", readonly=True)
    unit_cost = fields.Float(readonly=True)
    reference = fields.Char(readonly=True)
    partner_id = fields.Many2one(comodel_name="res.partner", readonly=True)
    origin = fields.Char(readonly=True)
    location_id = fields.Many2one(comodel_name="stock.location", readonly=True)
    location_dest_id = fields.Many2one(
        comodel_name="stock.location", readonly=True)
    initial = fields.Float(readonly=True)
    initial_amount = fields.Float(readonly=True)
    product_in = fields.Float(readonly=True)
    product_out = fields.Float(readonly=True)
    picking_id = fields.Many2one(comodel_name="stock.picking", readonly=True)

    @api.depends('reference','picking_id.origin')
    def _compute_display_name(self):
        for rec in self:
            name = rec.reference
            if rec.picking_id.origin:
                name = "{} ({})".format(name, rec.picking_id.origin)
            rec.display_name = f"{name}"

    def _get_locations(self, location_id, is_groupby_location, warehouse_id=None, exclude_scrap_reject=False):
        domain = [("usage", "=", "internal")]
        if exclude_scrap_reject:
            location_model = self.env["stock.location"]
            if "scrap_location" in location_model._fields:
                domain.append(("scrap_location", "=", False))
            if "is_rejection_location" in location_model._fields:
                domain.append(("is_rejection_location", "=", False))
        if location_id:
            domain.append(("id", "child_of", location_id.ids))
            locations = tuple(self.env["stock.location"].search(domain).ids)
            if not locations:
                locations = tuple(location_id.ids)
        elif warehouse_id:
            domain.append(("id", "child_of", warehouse_id.view_location_id.id))
            locations = tuple(self.env["stock.location"].search(domain).ids)
            if not locations:
                locations = (-1,)
        else:
            locations = tuple(self.env["stock.location"].search(domain).ids)
            if not locations:
                locations = (-1,)
        return locations

    def init_results(self, filter_fields):
        date_from = filter_fields.date_from or "1900-01-01"
        date_to = filter_fields.date_to or fields.Date.context_today(self)
        is_groupby_location = filter_fields.is_groupby_location

        locations = self._get_locations(
            filter_fields.location_id, is_groupby_location, filter_fields.warehouse_id, filter_fields.exclude_scrap_reject)
        product_ids = tuple(filter_fields.product_ids.ids)

        # Build dynamic from/to warehouse move filters
        from_warehouse_locations = None
        to_warehouse_locations = None
        if hasattr(filter_fields, 'from_warehouse_id') and filter_fields.from_warehouse_id:
            from_warehouse_locations = tuple(self.env["stock.location"].search([
                ("id", "child_of", filter_fields.from_warehouse_id.view_location_id.id)
            ]).ids) or (-1,)
        if hasattr(filter_fields, 'to_warehouse_id') and filter_fields.to_warehouse_id:
            to_warehouse_locations = tuple(self.env["stock.location"].search([
                ("id", "child_of", filter_fields.to_warehouse_id.view_location_id.id)
            ]).ids) or (-1,)

        from_cond = ""
        to_cond = ""
        extra_params = []
        if from_warehouse_locations:
            from_cond = "and move.location_id in %s"
            extra_params.append(from_warehouse_locations)
        if to_warehouse_locations:
            to_cond = "and move.location_dest_id in %s"
            extra_params.append(to_warehouse_locations)
        extra_tuple = tuple(extra_params)

        query_ = """
            SELECT row_number() OVER () AS id,* FROM(
                SELECT 
                    (SUM(CASE WHEN move.location_dest_id IN %s
                        THEN move.product_qty_in_inventory_uom ELSE 0 END)
                    -
                    SUM(CASE WHEN move.location_id IN %s
                        THEN move.product_qty_in_inventory_uom ELSE 0 END)) AS initial,
                    (SUM(CASE WHEN move.location_dest_id IN %s
                        THEN move.product_qty_in_inventory_uom*svl.unit_cost ELSE 0 END)
                    -
                    SUM(CASE WHEN move.location_id IN %s
                        THEN move.product_qty_in_inventory_uom*svl.unit_cost ELSE 0 END)) AS initial_amount,
                    null AS date, 
                    null AS product_id, 
                    null AS product_qty, 
                    null AS product_uom, 
                    null AS product_category,
                    null AS unit_cost, 
                    null AS reference, 
                    null AS partner_id, 
                    null AS origin, 
                    null AS location_id, 
                    null AS location_dest_id,
                    null AS product_in, 
                    null AS product_out, 
                    null AS picking_id
                FROM stock_move move
                    LEFT JOIN stock_valuation_layer svl on move.id = svl.stock_move_id
                WHERE 
                    (move.location_id in %s or move.location_dest_id in %s)
                    {from_cond}
                    {to_cond}
                    and move.state = 'done'
                    and move.product_id in %s
                    and CAST(move.date AS date) < %s 
                UNION ALL
                SELECT
                    null as initial, null as initial_amount,
                    move.date, 
                    move.product_id, 
                    move.product_qty_in_inventory_uom as product_qty,
                    template.uom_id as product_uom, 
                    template.categ_id as product_category,
                    svl.unit_cost,
                    move.reference, 
                    move.partner_id, 
                    move.origin,                
                    move.location_id, 
                    move.location_dest_id,
                    case when move.location_dest_id in %s
                        then move.product_qty_in_inventory_uom end as product_in,
                    case when move.location_id in %s
                        then move.product_qty_in_inventory_uom end as product_out,
                    move.picking_id
                FROM stock_move move
                    LEFT JOIN stock_valuation_layer svl on move.id = svl.stock_move_id
                    LEFT JOIN product_product product on move.product_id = product.id
                        LEFT JOIN product_template template on product.product_tmpl_id = template.id
                WHERE 
                    (move.location_id in %s or move.location_dest_id in %s)
                    {from_cond}
                    {to_cond}
                    and move.state = 'done'
                    and move.product_id in %s
                    and CAST(move.date AS date) >= %s 
                    and CAST(move.date AS date) <= %s) AS a          
            ORDER BY a.date, a.reference
            """.format(from_cond=from_cond, to_cond=to_cond)
        params = (locations,
                  locations,
                  locations,
                  locations,
                  locations,
                  locations,
                  *extra_tuple,
                  product_ids,
                  date_from,
                  locations,
                  locations,
                  locations,
                  locations,
                  *extra_tuple,
                  product_ids,
                  date_from,
                  date_to)

        tools.drop_view_if_exists(self._cr, self._table)
        res = self._cr.execute(
            """CREATE VIEW {} as ({})""".format(self._table, query_), params)
        self.env.invalidate_all()
        return res

    def view_report_details(self, filters):
        report = self.env["imex.inventory.report.wizard"].create(filters)        
        #init details view
        self.env["imex.inventory.details.report"].init_results(report)
        #search all details view records
        details = self.env["imex.inventory.details.report"].search([],order='date')
        data = {
            'product_default_code': report.product_ids.default_code,
            'product_name': report.product_ids.display_name,
            'standard_price': report.product_ids.standard_price or 0,
            'date_from': report.date_from or None,
            'date_to': report.date_to or fields.Date.context_today(self),
            'warehouse': report.warehouse_id.name or None,
            'from_warehouse': report.from_warehouse_id.name or None,
            'to_warehouse': report.to_warehouse_id.name or None,
            'location': report.location_id.complete_name or None,
            'category': report.product_ids.categ_id.complete_name or None,
            'detail_ids': details.ids,
        }
        return self.env.ref('imex_inventory_report.action_imex_inventory_details_report_html').with_context(active_model="imex.inventory.details.report").report_action(details.ids,data=data)

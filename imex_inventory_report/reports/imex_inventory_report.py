
from odoo import api, fields, models, tools
from odoo.tools.safe_eval import safe_eval


class ImexInventoryReport(models.Model):
    _name = "imex.inventory.report"
    _description = "Imex Inventory Report"
    _auto = False

    product_id = fields.Many2one(comodel_name="product.product", readonly=True)
    product_uom = fields.Many2one(comodel_name="uom.uom", readonly=True)
    product_category = fields.Many2one(
        comodel_name="product.category", readonly=True)
    location = fields.Many2one(comodel_name="stock.location", readonly=True)
    initial = fields.Float(readonly=True)
    initial_amount = fields.Float(readonly=True)
    product_in = fields.Float(readonly=True)
    product_in_amount = fields.Float(readonly=True)
    product_out = fields.Float(readonly=True)
    product_out_amount = fields.Float(readonly=True)
    balance = fields.Float(readonly=True)
    amount = fields.Float(readonly=True)
    standard_price = fields.Float(readonly=True)

    # TODO: need a field to help these cases more clearly
    # case 1: location set
    #       => count internal transfer and group by location
    #    1.1: group_location = True
    #       => select all child_of location
    #    1.2: group_location = False
    #       => select only location_id
    # case 2: location not set
    #       => select all internal locations
    #    2.1: group_location = True
    #       => count internal transfer and group by location
    #    2.2: group_location = False
    #       => not count internal transfer and neither group by location
    def _get_locations(self, location_id, is_groupby_location, warehouse_id=None, exclude_scrap_reject=False):
        count_internal_transfer = True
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
            if not is_groupby_location:
                count_internal_transfer = False
        else:
            locations = tuple(self.env["stock.location"].search(domain).ids)
            if not locations:
                locations = (-1,)
            if not is_groupby_location:
                count_internal_transfer = False
        return locations, count_internal_transfer

    # if leave category blank then select all categories
    # else select all child of category
    def _get_product_category_ids(self, product_category_ids):
        if (product_category_ids):
            product_category_ids = tuple(self.env['product.category'].search(
                [('id', 'child_of', product_category_ids.ids)]).ids)
        else:
            product_category_ids = tuple(
                self.env["product.category"].search([]).ids)
            if not product_category_ids:
                product_category_ids = (-1,)
        return product_category_ids

    # if leave product blank and category blank then select all products
    # else if product blank and not category then select all products child of category
    def _get_product_ids(self, product_ids, product_category_ids):
        if (product_ids):
            product_ids = tuple(product_ids.ids)
        elif (product_category_ids):
            product_ids = tuple(self.env['product.product'].search(
                [('categ_id', 'child_of', product_category_ids.ids)]).ids)
            if not product_ids:
                product_ids = (-1,)
        else:
            product_ids = tuple(self.env["product.product"].search(
                [("active", "=", True)]).ids)
            if not product_ids:
                product_ids = (-1,)
        return product_ids

    # not groupby location: does not care about internal transfer qty
    def _get_internal_picking_type(self, is_groupby_location):
        internal_picking_type = None
        if (not is_groupby_location):
            internal_picking_type = tuple(
                self.env["stock.picking.type"].search([("code", "=", "internal")]).ids)
            if not internal_picking_type:
                internal_picking_type = (-1,)
        return internal_picking_type

    def init_results(self, filters):
        date_from = filters.date_from or "1900-01-01"
        date_to = filters.date_to or fields.Date.context_today(self)
        is_groupby_location = filters.is_groupby_location

        locations, count_internal_transfer = self._get_locations(
            filters.location_id, is_groupby_location, filters.warehouse_id, filters.exclude_scrap_reject)
        product_category_ids = self._get_product_category_ids(
            filters.product_category_ids)
        product_ids = self._get_product_ids(
            filters.product_ids, filters.product_category_ids)
        internal_picking_type = self._get_internal_picking_type(
            is_groupby_location)

        # Build dynamic from/to warehouse move filters
        from_warehouse_locations = None
        to_warehouse_locations = None
        if hasattr(filters, 'from_warehouse_id') and filters.from_warehouse_id:
            from_warehouse_locations = tuple(self.env["stock.location"].search([
                ("id", "child_of", filters.from_warehouse_id.view_location_id.id)
            ]).ids) or (-1,)
        if hasattr(filters, 'to_warehouse_id') and filters.to_warehouse_id:
            to_warehouse_locations = tuple(self.env["stock.location"].search([
                ("id", "child_of", filters.to_warehouse_id.view_location_id.id)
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

        # Only exclude internal picking types when no warehouse/location filter is applied.
        # When a warehouse/location is selected, the location-based IN/OUT logic
        # correctly handles internal transfers without needing this exclusion.
        has_location_filter = bool(
            filters.location_id or filters.warehouse_id
            or filters.from_warehouse_id or filters.to_warehouse_id
        )
        internal_transfer_cond = ""
        if not has_location_filter:
            internal_transfer_cond = "and (move.picking_type_id not in %s or move.picking_type_id is null)"
            extra_params.append(internal_picking_type)
        extra_tuple = tuple(extra_params)

        if count_internal_transfer:
            query_ = """
                SELECT 
                    a.id, a.product_id, a.product_uom, a.location, a.product_category,
                    a.standard_price,
                    a.initial,
                    (a.initial * a.standard_price) as initial_amount,
                    a.product_in,
                    (a.product_in * a.standard_price) as product_in_amount,
                    a.product_out,
                    (a.product_out * a.standard_price) as product_out_amount,
                    (a.initial + a.product_in - a.product_out) as balance,
                    ((a.initial + a.product_in - a.product_out) * a.standard_price) as amount
                FROM(
                    SELECT row_number() over () as id,
                        move_group_location.product_id, 
                        move_group_location.product_uom, 
                        move_group_location.location,
                        move_group_location.product_category,
                        MAX(move_group_location.standard_price) as standard_price,
                        (sum(CASE WHEN 
                                CAST(move_group_location.date AS date) < %s 
                                and move_group_location.location = move_group_location.location_dest_id
                            THEN move_group_location.product_qty_in_inventory_uom 
                            ELSE 0 END)
                        -
                        sum(CASE WHEN 
                                CAST(move_group_location.date AS date) < %s 
                                and move_group_location.location = move_group_location.location_id
                            THEN move_group_location.product_qty_in_inventory_uom 
                            ELSE 0 END)) as initial,
                        sum(CASE WHEN 
                                CAST(move_group_location.date AS date) >= %s 
                                and move_group_location.location = move_group_location.location_dest_id
                            THEN move_group_location.product_qty_in_inventory_uom 
                            ELSE 0 END) as product_in,
                        sum(CASE WHEN 
                                CAST(move_group_location.date AS date) >= %s 
                                and move_group_location.location = move_group_location.location_id
                            THEN move_group_location.product_qty_in_inventory_uom 
                            ELSE 0 END) as product_out
                    FROM(
                        SELECT 
                            move.date, move.product_id, 
                            template.uom_id as product_uom,
                            COALESCE(parent_src.id, move.location_id) as location, 
                            COALESCE(parent_src.id, move.location_id) as location_id, 
                            move.location_dest_id,                        
                            template.categ_id as product_category,
                            move.product_qty_in_inventory_uom,
                            COALESCE(ip_std.value_float, 0) as standard_price
                        FROM stock_move move
                            LEFT JOIN stock_location location_src 
                                on move.location_id = location_src.id
                            LEFT JOIN stock_location parent_src 
                                ON parent_src.id = location_src.location_id AND parent_src.usage = 'internal'
                            LEFT JOIN product_product product 
                                on move.product_id = product.id
                                LEFT JOIN product_template template 
                                    on product.product_tmpl_id = template.id
                            LEFT JOIN ir_property ip_std 
                                ON ip_std.res_id = 'product.product,' || product.id
                                AND ip_std.name = 'standard_price'
                                AND ip_std.company_id = %s
                        WHERE 
                            move.location_id in %s
                            {from_cond}
                            {to_cond}
                            and move.state = 'done'
                            and move.product_id in %s
                            and template.categ_id in %s
                            and CAST(move.date AS date) <= %s
                            and location_src.usage = 'internal'
                        UNION ALL
                        SELECT 
                            move.date, move.product_id, 
                            template.uom_id as product_uom,
                            COALESCE(parent_dest.id, move.location_dest_id) as location, 
                            move.location_id, 
                            COALESCE(parent_dest.id, move.location_dest_id) as location_dest_id,
                            template.categ_id as product_category,
                            move.product_qty_in_inventory_uom,
                            COALESCE(ip_std.value_float, 0) as standard_price
                        FROM stock_move move
                            LEFT JOIN stock_location location_dest 
                                on move.location_dest_id = location_dest.id
                            LEFT JOIN stock_location parent_dest 
                                ON parent_dest.id = location_dest.location_id AND parent_dest.usage = 'internal'
                            LEFT JOIN product_product product 
                                on move.product_id = product.id
                                LEFT JOIN product_template template 
                                    on product.product_tmpl_id = template.id
                            LEFT JOIN ir_property ip_std 
                                ON ip_std.res_id = 'product.product,' || product.id
                                AND ip_std.name = 'standard_price'
                                AND ip_std.company_id = %s
                        WHERE 
                            move.location_dest_id in %s
                            {from_cond}
                            {to_cond}
                            and move.state = 'done'
                            and move.product_id in %s
                            and template.categ_id in %s
                            and CAST(move.date AS date) <= %s
                            and location_dest.usage = 'internal'
                        ) as move_group_location
                    GROUP BY 
                        move_group_location.product_id,
                        move_group_location.product_uom,
                        move_group_location.location,
                        move_group_location.product_category
                    ORDER BY 
                        move_group_location.product_id,
                        move_group_location.location,
                        move_group_location.product_category
                    ) as a
                WHERE ABS(a.initial) + ABS(a.product_in) + ABS(a.product_out) > 0.00001
            """.format(from_cond=from_cond, to_cond=to_cond)
            params = (date_from,
                      date_from,
                      date_from,
                      date_from,
                      self.env.company.id,
                      locations,
                      *extra_tuple,
                      product_ids,
                      product_category_ids,
                      date_to,
                      self.env.company.id,
                      locations,
                      *extra_tuple,
                      product_ids,
                      product_category_ids,
                      date_to)
        else:
            query_ = """ 
                SELECT 
                    a.id, a.product_id, a.product_uom, a.location, a.product_category,
                    a.standard_price,
                    a.initial,
                    (a.initial * a.standard_price) as initial_amount,
                    a.product_in,
                    (a.product_in * a.standard_price) as product_in_amount,
                    a.product_out,
                    (a.product_out * a.standard_price) as product_out_amount,
                    (a.initial + a.product_in - a.product_out) as balance,
                    ((a.initial + a.product_in - a.product_out) * a.standard_price) as amount
                FROM(
                    SELECT row_number() over () as id,
                        move.product_id, template.uom_id as product_uom,
                        null as location,
                        template.categ_id as product_category,
                        COALESCE(MAX(ip_std.value_float), 0) as standard_price,
                        (sum(CASE WHEN 
                                CAST(move.date AS date) < %s 
                                and location_dest.id in %s
                            THEN move.product_qty_in_inventory_uom 
                            ELSE 0 END)
                        -
                        sum(CASE WHEN 
                                CAST(move.date AS date) < %s  
                                and location.id in %s
                            THEN move.product_qty_in_inventory_uom 
                            ELSE 0 END)) as initial,
                        sum(CASE WHEN 
                                CAST(move.date AS date) >= %s  
                                and location_dest.id in %s
                            THEN move.product_qty_in_inventory_uom 
                            ELSE 0 END) as product_in,
                        sum(CASE WHEN 
                                CAST(move.date AS date) >= %s  
                                and location.id in %s
                            THEN move.product_qty_in_inventory_uom 
                            ELSE 0 END) as product_out
                    FROM stock_move move
                        LEFT JOIN stock_location location 
                            on move.location_id = location.id
                        LEFT JOIN stock_location location_dest 
                            on move.location_dest_id = location_dest.id
                        LEFT JOIN product_product product 
                            on move.product_id = product.id
                            LEFT JOIN product_template template 
                                on product.product_tmpl_id = template.id
                        LEFT JOIN ir_property ip_std 
                            ON ip_std.res_id = 'product.product,' || product.id
                            AND ip_std.name = 'standard_price'
                            AND ip_std.company_id = %s
                    WHERE 
                        (move.location_id in %s or move.location_dest_id in %s)
                        {from_cond}
                        {to_cond}
                        {internal_transfer_cond}
                        and move.state = 'done'
                        and move.product_id in %s
                        and template.categ_id in %s
                        and CAST(move.date AS date) <= %s
                    GROUP BY 
                        move.product_id,
                        template.uom_id,
                        template.categ_id     
                    ORDER BY move.product_id
                    ) as a
                WHERE ABS(a.initial) + ABS(a.product_in) + ABS(a.product_out) > 0.00001
                """.format(from_cond=from_cond, to_cond=to_cond, internal_transfer_cond=internal_transfer_cond)
            params = (date_from,
                      locations,
                      date_from,
                      locations,
                      date_from,
                      locations,
                      date_from,
                      locations,
                      self.env.company.id,
                      locations,
                      locations,
                      *extra_tuple,
                      product_ids,
                      product_category_ids,
                      date_to)
        tools.drop_view_if_exists(self._cr, self._table)
        res = self._cr.execute(
            """CREATE VIEW {} as ({})""".format(self._table, query_), params)
        self.env.invalidate_all()
        return res

    @api.model
    def refresh_report(self, filters):
        """Rebuild the SQL view with new filter values and refresh dashboard."""
        vals = {
            "date_from": filters.get("date_from") or "1900-01-01",
            "date_to": filters.get("date_to") or fields.Date.context_today(self),
            "warehouse_id": filters.get("warehouse_id") or False,
            "from_warehouse_id": filters.get("from_warehouse_id") or False,
            "to_warehouse_id": filters.get("to_warehouse_id") or False,
            "location_id": filters.get("location_id") or False,
            "exclude_scrap_reject": filters.get("exclude_scrap_reject", False),
            "is_groupby_location": filters.get("is_groupby_location", True),
        }
        wizard = self.env["imex.inventory.report.wizard"].create(vals)
        return self.init_results(wizard)

    def report_details(self):
        # Make a copy so we don't mutate the shared context dict in-place.
        filters = dict(self._context.get("filters") or {})
        filters["product_ids"] = [(6, 0, self.product_id.ids)]
        # If this report line has a specific location, drill down to the exact
        # location (not its children) so the user sees only the moves that
        # generated this specific line.
        if self.location:
            filters["location_id"] = self.location.id
            # Derive warehouse from the location for display in detail header.
            if self.location.warehouse_id:
                filters["warehouse_id"] = self.location.warehouse_id.id
            else:
                filters["warehouse_id"] = False
            filters["is_groupby_location"] = False
        return self.env["imex.inventory.details.report"].view_report_details(filters)

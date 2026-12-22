# -*- coding: utf-8 -*-

from odoo import api, fields, models, tools


class ReportRequisitionManHour(models.Model):
    _name = "report.requisition.man.hour"
    _description = "Requisition Man Hour Report"
    _auto = False
    _order = "effective_date desc, requisition_name"

    requisition_id = fields.Many2one(
        comodel_name="employee.purchase.requisition",
        string="Requisition",
        readonly=True,
    )
    effective_date = fields.Date(string="Effective Date", readonly=True)
    requisition_name = fields.Char(string="Requisition Order", readonly=True)
    rate_name = fields.Char(string="Rate Name", readonly=True)
    hours = fields.Float(string="Hours", readonly=True, digits=(16, 2))
    hourly_rate = fields.Float(string="Hourly Rate", readonly=True, digits=(16, 2))
    total = fields.Float(string="Total", readonly=True, digits=(16, 2))
    mo_id = fields.Many2one(
        comodel_name="mrp.production",
        string="Manufacturing Order",
        readonly=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Customer",
        readonly=True,
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Product",
        readonly=True,
    )
    product_name = fields.Char(string="Product Name", readonly=True)
    product_moved_qty = fields.Float(
        string="Product Moved Quantity", readonly=True, digits=(16, 2)
    )
    cost_per_quantity = fields.Float(
        string="Cost Per Quantity", readonly=True, digits=(16, 4)
    )
    is_high_cost = fields.Boolean(
        string="High Cost",
        compute="_compute_is_high_cost",
        search="_search_is_high_cost",
        readonly=True,
    )

    @api.depends("cost_per_quantity")
    def _compute_is_high_cost(self):
        threshold = float(
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("man_hour_report.high_cost_threshold", "0.10")
        )
        for rec in self:
            rec.is_high_cost = (rec.cost_per_quantity or 0.0) > threshold

    def _search_is_high_cost(self, operator, value):
        threshold = float(
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("man_hour_report.high_cost_threshold", "0.10")
        )
        if operator == "=":
            if value:
                return [("cost_per_quantity", ">", threshold)]
            else:
                return [("cost_per_quantity", "<=", threshold)]
        elif operator == "!=":
            if value:
                return [("cost_per_quantity", "<=", threshold)]
            else:
                return [("cost_per_quantity", ">", threshold)]
        return [("cost_per_quantity", ">", threshold)]

    def init(self):
        tools.drop_view_if_exists(self._cr, self._table)
        self._cr.execute(
            f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                WITH move_qty AS (
                    SELECT
                        sm.requisition_order_id,
                        sm.product_id,
                        COALESCE(SUM(sm.quantity), 0) AS qty_done
                    FROM stock_move sm
                    JOIN stock_picking sp ON sp.id = sm.picking_id
                    WHERE sp.state = 'done'
                    GROUP BY sm.requisition_order_id, sm.product_id
                )
                SELECT
                    row_number() OVER () AS id,
                    combined.requisition_id,
                    combined.mo_id,
                    combined.partner_id,
                    combined.effective_date,
                    combined.requisition_name,
                    combined.rate_name,
                    combined.hours,
                    combined.hourly_rate,
                    combined.total,
                    combined.product_id,
                    combined.product_name,
                    combined.product_moved_qty,
                    combined.cost_per_quantity
                FROM (
                    SELECT
                        epr.id AS requisition_id,
                        epr.mo_id,
                        epr.partner_id,
                        CAST(epr.requisition_date AS date) AS effective_date,
                        epr.name AS requisition_name,
                        'Packing' AS rate_name,
                        epr.packing_man_hours AS hours,
                        COALESCE(hrm.hourly_rate, 0) AS hourly_rate,
                        epr.packing_man_hours * COALESCE(hrm.hourly_rate, 0) AS total,
                        epr.product_id,
                        COALESCE(pt.name->>'en_US', pt.name::text) AS product_name,
                        COALESCE(mq.qty_done, 0) AS product_moved_qty,
                        CASE
                            WHEN COALESCE(mq.qty_done, 0) > 0
                            THEN (epr.packing_man_hours * COALESCE(hrm.hourly_rate, 0))
                                / mq.qty_done
                            ELSE 0
                        END AS cost_per_quantity
                    FROM employee_purchase_requisition epr
                    LEFT JOIN product_product pp ON pp.id = epr.product_id
                    LEFT JOIN product_template pt ON pt.id = pp.product_tmpl_id
                    LEFT JOIN move_qty mq
                        ON mq.requisition_order_id = epr.id
                        AND mq.product_id = epr.product_id
                    LEFT JOIN hr_hourly_rate_master hrm
                        ON hrm.name = 'packing'
                        AND hrm.active = true
                        AND CAST(epr.requisition_date AS date) >= hrm.date_from
                        AND (
                            CAST(epr.requisition_date AS date) <= hrm.date_to
                            OR hrm.date_to IS NULL
                        )
                    WHERE epr.packing_man_hours > 0

                    UNION ALL

                    SELECT
                        epr.id AS requisition_id,
                        epr.mo_id,
                        epr.partner_id,
                        CAST(epr.requisition_date AS date) AS effective_date,
                        epr.name AS requisition_name,
                        'Loading and Unloading' AS rate_name,
                        epr.loading_unloading_man_hours AS hours,
                        COALESCE(hrm.hourly_rate, 0) AS hourly_rate,
                        epr.loading_unloading_man_hours * COALESCE(hrm.hourly_rate, 0) AS total,
                        epr.product_id,
                        COALESCE(pt.name->>'en_US', pt.name::text) AS product_name,
                        COALESCE(mq.qty_done, 0) AS product_moved_qty,
                        CASE
                            WHEN COALESCE(mq.qty_done, 0) > 0
                            THEN (epr.loading_unloading_man_hours * COALESCE(hrm.hourly_rate, 0))
                                / mq.qty_done
                            ELSE 0
                        END AS cost_per_quantity
                    FROM employee_purchase_requisition epr
                    LEFT JOIN product_product pp ON pp.id = epr.product_id
                    LEFT JOIN product_template pt ON pt.id = pp.product_tmpl_id
                    LEFT JOIN move_qty mq
                        ON mq.requisition_order_id = epr.id
                        AND mq.product_id = epr.product_id
                    LEFT JOIN hr_hourly_rate_master hrm
                        ON hrm.name = 'loading_unloading'
                        AND hrm.active = true
                        AND CAST(epr.requisition_date AS date) >= hrm.date_from
                        AND (
                            CAST(epr.requisition_date AS date) <= hrm.date_to
                            OR hrm.date_to IS NULL
                        )
                    WHERE epr.loading_unloading_man_hours > 0
                ) combined
            )
            """
        )

from odoo import models, _


class StockLot(models.Model):

    _inherit = 'stock.lot'

    def get_lot_data(self):
        self._cr.execute("""
                WITH product_cte AS (
                SELECT DISTINCT
                    mrp.product_id
                FROM mrp_production mrp
                WHERE mrp.date_start::date = CURRENT_DATE
            ),
            lot_ranking AS (
                SELECT
                    lot.id AS lot_id,
                    lot.product_id,
                    ROW_NUMBER() OVER (PARTITION BY lot.product_id ORDER BY lot.create_date DESC) AS rn
                FROM stock_lot lot
                JOIN mrp_production mrp
                    ON lot.mo_id = mrp.id
                JOIN product_cte p
                    ON lot.product_id = p.product_id
                WHERE mrp.state = 'done'
            )
            SELECT
                lot_ranking.lot_id
            FROM lot_ranking
            WHERE lot_ranking.rn <= 3
            ORDER BY lot_ranking.product_id, lot_ranking.rn
            """)
        query_result = self._cr.fetchall()
        return query_result

    def display_rejection_rate_records(self):
        lot_ids = self.get_lot_data()
        if lot_ids:
            ids = [id[0] for id in lot_ids]
            return {
                'type': 'ir.actions.act_window',
                'name': _('Rejection Rate'),
                'res_model': 'stock.lot',
                'views': [[False, 'list'], [False, 'form']],
                'domain': [('id', 'in', ids)],
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'type': 'danger',
                    'message': _(
                        """There are no scheduled production orders for today OR no data found for today's scheduled Production Orders"""),
                }
            }

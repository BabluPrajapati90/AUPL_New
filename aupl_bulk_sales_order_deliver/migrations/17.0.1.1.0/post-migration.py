from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The breakup used to hold one row per stock move with several lots. Split it per lot."""
    cr.execute("""
        ALTER TABLE bulk_sale_delivery_detail
        DROP CONSTRAINT IF EXISTS bulk_sale_delivery_detail_move_unique
    """)
    env = api.Environment(cr, SUPERUSER_ID, {})
    Delivery = env['bulk.sale.delivery']
    Detail = env['bulk.sale.delivery.detail']
    for detail in Detail.search([]):
        if detail.product_id.tracking == 'none' or not detail.delivered_qty:
            continue
        if detail.delivery_id.delivery_state in ('draft', 'cancel') or detail.move_id.state == 'done':
            values = {
                'line_id': detail.line_id.id,
                'move_id': detail.move_id.id,
                'order_qty': detail.order_qty,
                'pending_qty': detail.pending_qty,
            }
            Detail.create([{**values, **vals} for vals in Delivery._prepare_lot_vals_list(detail.move_id)])
            detail.unlink()

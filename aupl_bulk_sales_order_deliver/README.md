# Bulk Sales Order Deliver

Deliver several sales orders of one customer in one step, then invoice them.
Menus: **Sales > Orders > Bulk Sales Order Deliver** and **Inventory > Operations > Bulk Sales Order Deliver**.

## Setup

1. Update the apps list and install `aupl_bulk_sales_order_deliver`.
2. Give users the *Bulk Sales Order Deliver* role in their settings: *User* or *Manager*.
   Creating invoices also requires a Sales or Billing role.

## How it works

- Only confirmed orders with a pending outgoing transfer can be selected.
- Products are merged across orders. Open a product row to see its breakup: one row per sales order and lot, each
  with its own *Delivered Qty*. Use *Add a line* to deliver one more lot of an order.
- The rows start with the lots and quantities reserved on the transfers. *Delivered Qty* is the quantity delivered by
  this document. All the lots of an order together cannot exceed its pending quantity.
- **Refresh** checks the availability on the transfers, like the standard button, and fills the rows again with the
  reserved lots and quantities. Quantities typed before are replaced.
- **Deliver** validates the existing transfers with the standard process. The remainder goes to a backorder,
  unless the operation type is set to never create one.
- When a transfer already has the same quantity and lots, it is not touched, so its packages and boxes are kept.
- **Create Invoice** invoices only the products delivered with this document, per sales order and product, with the
  delivered quantity. Products with a delivered quantity of 0 are left out, and so are services, packing charges and
  advance payments: invoice those from the sales order. Quantities already invoiced are not invoiced again.
- The document is *Done* when all its invoices are posted, and moves back if they are reset, cancelled or deleted.

## Test scenarios

Automated: `odoo-bin -d <test db> -u aupl_bulk_sales_order_deliver --test-tags /aupl_bulk_sales_order_deliver --stop-after-init`

To check by hand on a staging database with `ks_aupl_custom`:

| # | Scenario | Expected |
|---|---|---|
| 1 | Select a customer with pending, delivered and draft orders | Only the pending orders are offered |
| 2 | Select two orders with a common product | One product row with the summed quantities, two rows in its breakup |
| 3 | Deliver everything | Transfers done, ST/OUT numbers assigned, delivery emails sent |
| 4 | Reduce a quantity, then deliver | Backorder with the remainder, order can be selected again |
| 5 | Add a second lot to an order, set a quantity on each lot, then deliver | Transfer has the same quantity per lot |
| 6 | Deliver more than the stock | Message listing the shortages, nothing is delivered |
| 7 | Job work order without SFG item code, HSN or cost, create the invoice | Message asking to process the GRN first |
| 8 | Create one invoice for all orders, then one per order | Lots and delivered move lines filled, Delivery Order filled when there is a single transfer |
| 9 | Print the e-invoice and COA | Delivered lots are printed |
| 10 | Post the invoice, then reset it to draft | Document goes to Done, then back to Invoice Created |
| 11 | Receive stock for an unavailable order, then click Refresh | Lots and quantities are filled automatically |
| 12 | Deliver one product of an order and set the other to 0, then create the invoice | Only the delivered product, with the delivered quantity |

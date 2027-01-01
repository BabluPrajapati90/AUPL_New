# Sales FEFO Delivery Check

Sales orders of a product are delivered in the order of their **Dispatch Schedule Date** (`do_schedule_date` on the
sales order line). A validation error stops a delivery when an order with an earlier date is still pending.

## Rule

- Product and date are compared across all the customers of the company. Equal dates can go in any order.
- An earlier order blocks as long as part of it is pending on a delivery, even when it has no stock yet.
- Lines without a Dispatch Schedule Date are not checked and do not block other orders.
- The check runs on **Validate** of a transfer and on **Deliver** of *Bulk Sales Order Deliver*. Orders delivered
  together are checked together: an earlier order delivered in full by the same action does not block.
- A transfer made with *Merge Picking Orders* counts with the dates of all its orders. It waits until all of them are
  due, and holds back later orders from its earliest date.
- Receipts, returns, internal transfers and deliveries without a sales order are not checked.

## Job Work orders

- An order of type *Job Work* can only be delivered once all the transfers of its GRN are validated for the delivered
  order line: receipt, quality check and stock. Warehouses with fewer receipt steps only need the steps they have.
- A part of the material is enough, as long as that part went through all the transfers. Material in the input,
  quality, hold, rejection or *Return to Customer* location does not count.
- It runs at the same moments as the FEFO check. Merged transfers and transfers created by hand with the sales order as
  Source Document are found too. Delivered goods that the customer returned do not count as a GRN.
- The group below does not skip this check.

## Group

*Allow delivery out of FEFO order* (user form, technical settings): its members skip the FEFO check. Nobody is in it after
the installation, administrators included.

## Before go-live

Old deliveries that were never validated or cancelled block the newer orders of the same product. Complete or cancel
them first.

## Tests

`odoo-bin -d <test db> -u aupl_sales_fefo --test-tags /aupl_sales_fefo --stop-after-init`

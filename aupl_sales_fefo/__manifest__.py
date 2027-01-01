{
    'name': 'Sales FEFO Delivery Check',
    'version': '17.0.1.2.0',
    'category': 'Inventory/Delivery',
    'summary': 'Deliver sales orders of a product in the order of their Dispatch Schedule Date',
    'description': 'Stops a sales delivery when an order with an earlier Dispatch Schedule Date '
                   'for the same product is still waiting to be delivered, '
                   'or when the GRN of a Job Work order is not completed.',
    'author': 'Apagen Solutions Pvt. Ltd.',
    'license': 'LGPL-3',
    'depends': [
        'ks_aupl_custom',  # do_schedule_date, job_type, linked_sfg_id
        'aupl_bulk_sales_order_deliver',
    ],
    'data': [
        'security/security.xml',
    ],
    'installable': True,
    'application': False,
}

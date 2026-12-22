{
    'name': 'Bulk Sales Order Deliver',
    'version': '17.0.1.2.1',
    'category': 'Sales/Sales',
    'summary': 'Deliver and invoice several sales orders of one customer in one step',
    'description': 'Select the pending sales orders of a customer, deliver them together and create the invoices.',
    'author': 'Apagen Solutions Pvt. Ltd.',
    'license': 'LGPL-3',
    'depends': ['sale_management', 'sale_stock'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'views/bulk_sale_delivery_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'aupl_bulk_sales_order_deliver/static/src/scss/bulk_sale_delivery.scss',
        ],
    },
    'images': ['static/description/banner.png'],
    'installable': True,
    'application': False,
}

{
    'name': 'AUPL Stock Custom Sequence',
    'version': '17.0',
    'summary': 'Ensures strictly sequential Delivery Order numbers on validation.',
    'category': 'Warehouse',
    'author': 'AUPL',
    'depends': ['stock'],
    'data': [
        'views/stock_picking_view.xml',
    ],
    'installable': True,
    'application': False,
}

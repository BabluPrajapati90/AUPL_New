# -*- coding: utf-8 -*-
{
    'name': 'APG Purchase Extension',
    'version': '17.0.1.0.0',
    'category': 'Purchase',
    'summary': 'Purchase customizations',
    'description': '''
        APG Purchase Extension
        ============================
    ''',
    'author': 'Apagen Solution Pvt. Ltd',
    'website': 'https://www.apagen.com',
    'license': 'LGPL-3',
    'depends': ['purchase', 'employee_purchase_requisition'],
    'data': [
        'views/product_view.xml',
    ],
    'installable': True,
    'application': False,
}
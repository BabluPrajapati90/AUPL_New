# -*- encoding: utf-8 -*-
{
    'name': 'Accounts Report Menu',
    'description': 'Accounts Report Menu For Purchase Users',
    'version': '17.0',
    "sequence": 1,
    'category': 'Custom',
    'author': 'Apagen Solution Pvt. Ltd',
    'website': 'https://www.apagen.com',
    'depends': ['account_reports', 'account', 'purchase'],
    'data': [
        # 'security/ir.model.access.csv',
        'views/accounts_menu.xml',
    ],
    'installable': True,
    'application': True,

    "license": "OPL-1",
}

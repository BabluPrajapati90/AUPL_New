# -*- encoding: utf-8 -*-
{
    'name': 'Delnex Integration',
    'description': 'Delnex Integration',
    'version': '17.0',
    "sequence": 1,
    'category': 'Custom',
    'author': 'Apagen Solution Pvt. Ltd',
    'website': 'https://www.apagen.com',
    'depends': ['mrp'],
    'data': [
        'security/ir.model.access.csv',
        'views/shift_views.xml',
    ],
    'installable': True,
    'application': True,

    "license": "OPL-1",
}

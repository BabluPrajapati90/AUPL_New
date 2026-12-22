# -*- coding: utf-8 -*-

{
    'name': 'Inventory Adjustments Update (Hi-Tech)',
    'summary': 'Inventory Adjustments Update',
    "version": "1.0",
    'website': 'https://www.apagen.com',
    'author': 'Apagen Solutions Pvt. Ltd.',
    'depends': ['stock'],
    'data':[
        'security/ir.model.access.csv',
        'wizard/inventory_adjustments_update_wizard_view.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
    'license': 'LGPL-3',
}

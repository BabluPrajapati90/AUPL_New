# -*- coding: utf-8 -*-
{
    'name': 'MO Lot Split by Quality',
    'version': '1.0.0',
    'category': 'Manufacturing',
    'summary': 'Split finished production lot into multiple lots based on quality grades after MO is done',
    'description': """
        This module allows splitting a finished production lot into multiple lots
        based on quality inspection results (e.g., Fully OK, Oil Mark, Other Mark)
        after the Manufacturing Order is marked as done.

        Typical Flow:
        1. Complete MO (e.g., 50,000 pcs produced, 2,000 scrapped)
        2. Inspect remaining 48,000 pcs and grade them
        3. Run "Split Production Lot" wizard to create separate lots per grade
        4. Transfer split lots to store via standard internal transfer (MTN)
    """,
    'depends': ['mrp', 'stock', 'ks_aupl_custom'],
    'data': [
        'security/ir.model.access.csv',
        'views/wizard_views.xml',
        'views/mrp_production_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}

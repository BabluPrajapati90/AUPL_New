# -*- encoding: utf-8 -*-
##############################################################################
#
# Ksolves India Ltd.
# Copyright (C) 2020 (https://www.ksolves.com)
#
##############################################################################

{
    'name': 'KS Employee Asset Allocation',
    'description': 'KS Employee Asset Allocation',
    'version': '17.0',
    "sequence": 1,
    'author': 'Ksolves India Ltd',
    'website': 'https://www.ksolves.com',
    'category': 'Human Resource',
    'depends': ['hr', 'account_asset'],
    'data': [
        'security/ir.model.access.csv',

        'views/hr_employee_view.xml',
        'views/account_asset.xml',

        'wizard/returned_wizard_view.xml',
    ],

    'installable': True,
    'application': False,
    'auto_install': False,
    "license": "OPL-1",
}

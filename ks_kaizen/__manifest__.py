# -*- encoding: utf-8 -*-
##############################################################################
#
# Ksolves India Ltd.
# Copyright (C) 2020 (https://www.ksolves.com)
#
##############################################################################

{
    'name': 'Employee Kaizen',
    'version': '17.0',
    "sequence": 1,
    'author': 'Ksolves India Ltd',
    'website': 'https://www.ksolves.com',
    'category': 'Human Resources',
    'summary': 'Manage Kaizen Suggestions',
    'description': 'Module to manage Kaizen suggestions with approvals and benefits.',
    'depends': ['base', 'hr', 'web'],
    'data': [

        'security/security.xml',
        'views/kaizen_views.xml',
        'views/kaizen_category_views.xml',
        'views/kaizen_criteria_view.xml',
        'data/kaizen_sequence_data.xml',
        'data/kaizen_email_template.xml',
        'data/kaizen_category_data.xml',
        'data/kaizen_criteria_data.xml',
        'wizard/kaizen_cancel_wizard_view.xml',

    ],
    'assets': {
        'web.assets_backend': [
            'ks_kaizen/static/src/xml/many2many_checkboxes_inherit.xml',
        ]
    },
    'installable': True,
    'application': True,
    "license": "OPL-1",
}

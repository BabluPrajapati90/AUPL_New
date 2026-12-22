# -*- encoding: utf-8 -*-
##############################################################################
#
# Ksolves India Ltd.
# Copyright (C) 2020 (https://www.ksolves.com)
#
##############################################################################

{
    'name': 'Employee Discipline',
    'description': 'Employee Discipline',
    'version': '17.0',
    "sequence": 1,
    'author': 'Ksolves India Ltd',
    'website': 'https://www.ksolves.com',
    'category': 'Human Resources',
    'summary': 'Manage Employee Discipline',
    'depends': ['base', 'hr', 'mail'],
    'data': [
        'data/discipline_type_data.xml',
        'views/discipline_views.xml',
        'views/discipline_type_views.xml',
        'security/security.xml',
    ],
    'installable': True,
    'application': True,

    "license": "OPL-1",
}

# -*- encoding: utf-8 -*-
##############################################################################
#
# Ksolves India Pvt Ltd.
# Copyright (C) 2020 (https://www.ksolves.com)
#
##############################################################################
{
    'name': 'KS Shift Planning Notification',
    "version": "17.2.3",
    "author": "Ksolves India Ltd",
    "website": "https://www.ksolves.com",
    "sequence": 1,
    'depends': ['sale', 'base', 'planning', 'hr','aupl_payroll'],
    'description': """
        shift planning customization for AUPL
    """,
    'data': [
        'data/ir_cron.xml',
        'data/mail_template.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
    "images": [
        'aupl/ks_shift_planning_notification/static/src/img/logo_lg.png',
    ],
}


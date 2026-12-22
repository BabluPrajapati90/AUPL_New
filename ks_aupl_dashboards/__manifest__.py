# -*- encoding: utf-8 -*-
##############################################################################
#
# Ksolves India Ltd.
# Copyright (C) 2020 (https://www.ksolves.com)
#
##############################################################################
{
    'name': 'KS AUPL Dashboards',
    "version": "17.2.7",
    "author": "Ksolves India Ltd",
    "website": "https://www.ksolves.com",
    "sequence": 1,
    'depends': ['base', 'ks_aupl_custom', 'ks_dashboard_ninja'],
    'description': """
        AUPL Dashboard Views
    """,
    'data': [
        'views/mrp_production.xml',
        'views/stock_lot.xml',
        'views/sale_order_line.xml',
        'views/mrp_calendar_view.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
    'assets': {
        'web.assets_backend': [
            'ks_aupl_dashboards/static/src/js/components/date_filter/date_filter_patch.js',
        ],
    },
    "images": [
        'static/src/img/aupl_black.png',
        'static/src/img/initiatedBy.png',
        'static/src/img/AuthorizedBy.png',
        'static/src/img/purpose.png',
        'static/src/img/ReceiverDetails.png',
        'static/src/img/SecurityGuard.png',
        'static/src/img/DispatchThrough.png',
        'static/src/img/header_bg.jpg',
        'static/src/img/footer_border_bg.jpg',
        'static/src/img/header_logo.jpg',
        'static/src/img/main_bg.jpg',
    ],
}

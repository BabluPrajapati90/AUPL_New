# -*- encoding: utf-8 -*-
##############################################################################
#
# Ksolves India Pvt Ltd.
# Copyright (C) 2020 (https://www.ksolves.com)
#
##############################################################################


{
    'name': 'KS AUPL Employee Training',
    "version": "17.1.1",
    "author": "Ksolves India Ltd",
    "website": "https://www.ksolves.com",
    "sequence": 1,
    'depends': ['base', 'website_slides', 'hr'],
    'description': """
    AUPL Employee Training 
    """,
    'data': [
        'security/ir.model.access.csv',
        'data/join_course_mail_template.xml',
        'data/slide_slide_partner_server_action.xml',
        'data/training_name.xml',

        'views/slide_channel.xml',
        'views/slide_channel_partner.xml',
        'views/hr_employee_view.xml',
        'views/slide_slide_partner.xml',
        'views/training_session_views.xml',

        'wizards/employee_training_schedule.xml',


    ],
    'assets': {
            'web.assets_backend': [
                'aupl_employee_training/static/src/components/training_dashboard.scss',
                'aupl_employee_training/static/src/components/training_calender.xml',
                'aupl_employee_training/static/src/components/training_calender.js',

            ],
        },
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
}

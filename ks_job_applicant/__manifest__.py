# -*- encoding: utf-8 -*-
##############################################################################
#
# Ksolves India Ltd.
# Copyright (C) 2020 (https://www.ksolves.com)
#
##############################################################################
{
    'name': 'KS Job Applicant',
    'version': '17.2.0',
    "author": "Ksolves India Ltd",
    "website": "https://www.ksolves.com",
    "sequence": 1,
    'depends': ['base','mail','hr_recruitment'],
    'description': """
        Customization for Job Applicant
    """,
    'data': [
            # 'views/job_applicant_receiver_views.xml',

    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
    'auto_install': False,
    'external_dependencies': {
        'python': ['PyPDF2']
    },
}

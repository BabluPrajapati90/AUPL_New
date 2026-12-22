# -*- coding: utf-8 -*-
{
    'name': 'KS Employee Bonus',
    'description': """
    Calculate Bonus for Employee based on payslip attendance
    """,
    'author': 'Ksolves India Ltd.',
    "sequence": 1,
    'license': 'OPL-1',
    'maintainer': 'Ksolves India Ltd.',
    'category': 'Human Resources',
    'version': '17.1',
    'depends': ['base', 'hr', 'hr_payroll', 'hr_work_entry_contract_enterprise', 'mail', 'aupl_payroll'],
    'data': [
        'security/security.xml',
        'data/ir_sequence.xml',

        'views/employee_bonus_views.xml',
        'views/employee_bonus_line_views.xml',
        'views/menu_items.xml',
    ],
}

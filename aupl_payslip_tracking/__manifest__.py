{
    'name': 'AUPL Payslip Tracking',
    'version': '17.0',
    'summary': 'Tracks creation and download logs for payslips with unique numbers.',
    'category': 'Human Resources',
    'author': 'AUPL',
    'depends': ['hr_payroll', 'aupl_payroll'],
    'data': [
        'security/ir.model.access.csv',
        'views/hr_payslip_view.xml',
        'report/payslip_report_template.xml',
    ],
    'installable': True,
    'application': False,
}

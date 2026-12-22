{
    'name': 'CRM Integration',
    'version': '17.0.0.0',
    'category': 'CRM',
    "sequence": 1,
    "author": "Ksolves India Ltd",
    "website": "https://www.ksolves.com",
    'description': """Common CRM Information, India Mart integration, Trade India Integration, Odoo Integration""",
    'summary': 'Common CRM Information, common data for india mart, trade india integration',
    'license': 'OPL-1',
    'depends': ['base', 'crm'],
    'data': [
        'security/ir.model.access.csv',
        'views/crm_lead.xml',
        'views/res_config_settings_views.xml',
        'wizard/wb_generic_msg_wizard.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,

}

{
    'name': 'Trade India Integration (TradeIndia)',
    'version': '17.0.0.0',
    'category': 'CRM/Integration',
    'license': 'OPL-1',
    "sequence": 1,
    "author": "Ksolves India Ltd",
    "website": "https://www.ksolves.com",
    'description': """TradeIndia Integration, Trade India Integration tradeindia trade india trade 
                      india lead generate lead integration multi company sync""",
    'summary': """TradeIndia Integration, Trade India Integration tradeindia trade india trade 
                      india lead generate lead integration multi company sync""",
    'depends': ['crm', 'ks_crm_integration'],
    'data': [
        'security/security_group.xml',
        'security/ir.model.access.csv',
        'data/data.xml',
        'wizard/wb_ti_wizard_views.xml',
        'views/wb_menu.xml',
        'views/wb_trade_india.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
    'price': 10,
    'currency': 'USD',

}

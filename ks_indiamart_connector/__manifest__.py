# -*- coding: utf-8 -*-

{
    "name": "Odoo Indiamart Connector",
    "version": "17.0",
    "category": "crm",
    "sequence": 1,
    "summary": "Sync Leads from indiamart to odoo.",
    "description": """
        Sync Lead related data from indiamart to odoo.
    """,
    "author": "Ksolves India Ltd",
    "website": "https://www.ksolves.com",
    "depends": ["crm"],
    "data": [
        "data/cron.xml",
        "security/ir.model.access.csv",
        "views/indiamart.xml",
        "views/crm.xml",
    ],

    "license": "OPL-1",
    "price": 30.00,
    "currency": "USD",
    "application": True,
    "installable": True,
    "auto_install": False,
}

# -*- encoding: utf-8 -*-
##############################################################################
#
# Ksolves India Ltd.
# Copyright (C) 2020 (https://www.ksolves.com)
#
##############################################################################

{
    'name': 'Ksolves Due Invoice Warnings',
    'description': 'Module for displaying warning message on every new quotation based on due invoices',
    'version': '17.1.0',
    "sequence": 1,
    'author': 'Ksolves India Ltd',
    'website': 'https://www.ksolves.com',
    'depends': ['sale'],
    'data': [
        'views/sale_order.xml'
    ],
    'license': 'OPL-1',

}

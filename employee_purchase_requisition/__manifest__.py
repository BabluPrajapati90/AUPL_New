# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2024-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Ashok PK (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
{
    'name': 'Purchase Requisition',
    'version': '17.0.1.0.0',
    'category': 'Purchases',
    'summary': 'Manage material requisition of employees and user',
    'description': """Create the material requisition request and there are 
    multi-level approvals for requests from the department head and requisition 
    manager. Department head has the option to choose vendors for each material. 
    Also we can generate the PDF report for each material requisition""",
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    "sequence": 1,
    'maintainer': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'depends': ['base', 'hr', 'stock', 'purchase', 'ks_aupl_custom', 'sale', 'aupl_payroll'],
    'data': [
        'security/employee_purchase_requisition_groups.xml',
        'security/employee_purchase_requisition_security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/config_parameter.xml',
        'data/requisition_type.xml',
        'data/mail_template.xml',
        'views/employee_purchase_requisition_views.xml',
        'views/requisition_order_views.xml',
        'views/employee_purchase_requisition_menu.xml',
        'views/hr_employee_views.xml',
        'views/hr_department_views.xml',
        'views/purchase_order_views.xml',
        'views/stock_picking_views.xml',
        'views/requisition_type.xml',
        'views/requisition_reason.xml',
        'views/mrp_production.xml',
        'views/res_config_settings.xml',
        'views/employee_purchase_requisition_actions.xml',
        'report/employee_purchase_requisition_templates.xml',
        'report/employee_purchase_requisition_report.xml',
        'report/product_label_report.xml',
        'views/report_requisition_man_hour_views.xml',
        'wizard/requisition_rejection_reason_wiz.xml',
    ],
    'images': ['static/description/banner.png'],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': True,
}

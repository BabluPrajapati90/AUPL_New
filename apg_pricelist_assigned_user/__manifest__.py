{
    'name': 'Pricelist Assigned User Security',
    'version': '17.0.1.0.0',
    'category': 'Sales',
    'description': '''
        Pricelist Assigned User Security
        ============================
    ''', 
    'author': 'Apagen Solution Pvt. Ltd',
    'website': 'https://www.apagen.com',
    'summary': 'Assign pricelists to users and restrict salesperson visibility',
    'license': 'LGPL-3',
    'depends': ['product', 'sale_management'],
    'data': [
        'security/product_pricelist_security.xml',
        'views/product_pricelist_views.xml',
    ],
    # 'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
}

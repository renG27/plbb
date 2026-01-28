{
    'name': 'Custom Import & PLB System (H2H Ready)',
    'version': '16.0.1.0.0',
    'category': 'Operations',
    'summary': 'Sistem Import, PLB, dan Integrasi CEISA 4.0 (Full Custom)',
    'description': """
        Sistem Manajemen Import & PLB Custom.
        
        Fitur Utama:
        1. Job Order Management (BC 2.0, 1.6, 2.8, 3.3, P3BET)
        2. Master Data Custom (Partner, Barang, Pelabuhan, Referensi)
        3. Integrasi H2H Ceisa (3 Mode: Demo, Dev, Prod)
        4. Manajemen Logistik PLB (Gate In/Out, Traceability)
        5. Finance (Billing Otomatis, Biaya Operasional)
        
        Dependencies: Base, Mail (Chatter).
    """,
    'author': 'Internal Developer',
    'depends': ['base', 'mail'],
    'data': [
        'security/groups.xml',
        'security/ir.model.access.csv',
        'data/import_dashboard_data.xml',
        'data/ir_sequence_data.xml',
        'views/import_dashboard_views.xml',
        'views/res_config_settings_view.xml',
        'views/import_master_view.xml',
        'views/import_job_view.xml',
        'views/import_logistics_view.xml',
        'views/import_finance_view.xml',
        'wizards/import_kurs_manual_wizard_views.xml',
        'views/import_kurs_views.xml',
        'views/menu_items.xml',
        'reports/report_pib.xml',
    ],

    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
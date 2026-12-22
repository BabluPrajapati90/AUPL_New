def migrate(cr, version):
    # security.xml was originally loaded with noupdate=1, freezing the old
    # access rights in existing databases. Clear the flag before the data
    # files load so the new Bonus Manager ACLs are applied.
    cr.execute("UPDATE ir_model_data SET noupdate=false WHERE module='ks_employee_bonus'")

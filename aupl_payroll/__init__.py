from . import models
from . import wizards
from . import controllers

def remove_work_location_records(env):
    env.cr.execute("""
        DELETE FROM hr_work_location
        WHERE id IN (
        SELECT res_id FROM ir_model_data
        WHERE module = 'hr' AND name IN ('home_work_location', 'home_work_office', 'home_work_other')
    )
    """)

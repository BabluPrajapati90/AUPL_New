from . import models

# Monkey patching ks_dashboard_ninja to add fiscal year support
from odoo.addons.ks_dashboard_ninja.common_lib import ks_date_filter_selections
from datetime import datetime, timedelta
import pytz
from dateutil.relativedelta import relativedelta

def ks_get_date_range_from_fiscal(date_state, timezone, type, self):
    ks_date_data = {}
    date = datetime.now(pytz.timezone(timezone))

    # Get fiscal year start month from company
    fiscal_month = 3  # Default to March end (so April start)
    if self and self.env:
        fiscal_month = self.env.company.fiscalyear_last_month or 12

    start_month = (int(fiscal_month) % 12) + 1

    current_year = date.year
    if date.month < start_month:
        start_year = current_year - 1
    else:
        start_year = current_year

    if date_state == "previous":
        start_year -= 1
    elif date_state == "next":
        start_year += 1

    start_date = datetime(start_year, start_month, 1)
    end_date = start_date + relativedelta(years=1) - timedelta(seconds=1)

    if type == 'date':
        ks_date_data["selected_start_date"] = datetime.strptime(start_date.strftime("%Y-%m-%d"), '%Y-%m-%d')
        ks_date_data["selected_end_date"] = datetime.strptime(end_date.strftime("%Y-%m-%d"), '%Y-%m-%d')
    else:
        ks_date_data["selected_start_date"] = ks_date_filter_selections.ks_convert_into_utc(start_date, timezone)
        ks_date_data["selected_end_date"] = ks_date_filter_selections.ks_convert_into_utc(end_date, timezone)
    return ks_date_data

ks_date_filter_selections.ks_get_date_range_from_fiscal = ks_get_date_range_from_fiscal
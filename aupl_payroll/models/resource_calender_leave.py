from datetime import timedelta

import pytz

from odoo import models, fields, api


class ResourceCalendarLeaves(models.Model):
    _inherit = 'resource.calendar.leaves'


    def _get_ot_lines_in_scope(self):
        """OT calculation lines whose date falls inside these public holidays.

        Used to refresh the stored is_holiday flag (and, through field
        dependencies, attendance_count and ot_hours) when a public holiday
        is added, moved or removed after the OT lines were computed.
        """
        OtLines = self.env['salary.ot.calculation']
        ot_lines = OtLines
        tz = pytz.timezone(self.env.user.tz or 'Asia/Kolkata')
        for leave in self.filtered(lambda l: not l.resource_id and l.date_from and l.date_to):
            start = fields.Datetime.from_string(leave.date_from).astimezone(tz).date()
            end = fields.Datetime.from_string(leave.date_to).astimezone(tz).date()
            ot_lines |= OtLines.search([('date', '>=', start), ('date', '<=', end)])
        return ot_lines

    @api.model
    def get_public_holidays(self, from_date=None, to_date=None):
        """
        Return a list of public holiday dates.
        - If from_date and to_date are provided, return holidays within that range.
        - Uses the current user's timezone dynamically.
        """
        domain = [('resource_id', '=', False)]

        if from_date:
            domain.append(('date_to', '>=', from_date))
        if to_date:
            domain.append(('date_from', '<=', to_date))

        holidays = self.search(domain)

        # Get current user's timezone
        tz = self.env.user.tz or 'Asia/Kolkata'
        timezone = pytz.timezone(tz)

        holiday_dates = set()

        for holiday in holidays:
            # Convert datetime to user's timezone, then get date
            start_date = fields.Datetime.from_string(holiday.date_from).astimezone(timezone).date()
            end_date = fields.Datetime.from_string(holiday.date_to).astimezone(timezone).date()

            current_day = start_date
            while current_day <= end_date:
                if (not from_date or current_day >= from_date) and (not to_date or current_day <= to_date):
                    holiday_dates.add(current_day)
                current_day += timedelta(days=1)

        return sorted(holiday_dates)

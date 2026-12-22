from datetime import timedelta
import pytz
from math import modf
from odoo import fields, models, api


class PlanningTemplate(models.Model):
    _inherit = 'planning.slot.template'
    _rec_names_search = ['role_id','short_code']

    short_code = fields.Char('Short Code')
    is_night_slot = fields.Boolean('Is Night')

    @api.depends('start_time', 'duration')
    def _compute_name(self):
        super()._compute_name()
        for rec in self:
            if rec.short_code:
                rec.name = rec.short_code + ' - ' + rec.name


class PlanningSlot(models.Model):
    _inherit = 'planning.slot'

    short_code = fields.Char(related='template_id.short_code', string='Short Code', store=True)
    update_shit_till = fields.Date('Update Shift Till')
    weekly_off = fields.Selection([
        ('0', 'Monday'),
        ('1', 'Tuesday'),
        ('2', 'Wednesday'),
        ('3', 'Thursday'),
        ('4', 'Friday'),
        ('5', 'Saturday'),
        ('6', 'Sunday'),('-1', 'None')
        ],string="Weekly off",compute='_compute_weekly_off', store=True)
    biometric_no = fields.Char(related="employee_id.biometric_no")

    @api.depends('employee_id','employee_id.contract_id')
    def _compute_weekly_off(self):
        for rec in self:
            if rec.employee_id and rec.employee_id.contract_id:
                week_off = rec.employee_id.contract_id.get_week_off_for_date()
                rec.weekly_off = week_off.get('weekly_off')
            else:
                rec.weekly_off = '-1'

    @api.depends('role_id', 'employee_id')
    def _compute_template_autocomplete_ids(self):
        domain = self._get_domain_template_slots()
        templates = self.env['planning.slot.template'].search(domain, order='start_time')
        self.template_autocomplete_ids = templates + self.template_id

    def write(self, vals):
        flag = False
        for rec in self:
            if ((vals.get('update_shit_till') or rec.update_shit_till) and vals.get('template_id')
                    and not self._context.get('stop_recursion')):
                slots = self.search([('start_datetime', '>', rec.start_datetime),
                                     ('start_datetime', '<=', vals.get('update_shit_till')),
                                     ('resource_id', '=', rec.resource_id.id)])
                if slots and vals.get('template_id'):
                    flag = True
                    slots.template_id = vals.get('template_id')
                    slots.publication_warning = False

        res = super().write(vals)
        if ot_line_id := self._context.get('ot_line_id'):
            # assuming only one slot is created
            self.env['salary.ot.calculation'].browse(ot_line_id).compute_planning_slot()
        if flag:
            self.with_context(stop_recursion=True).write({
                'update_shit_till': None,
                'publication_warning': False,
            })
        return res

    # overriding method with old enterprise code because end date was not properly calculated
    @api.model
    def _calculate_start_end_dates(self,
                                   start_datetime,
                                   end_datetime,
                                   resource_id,
                                   template_id,
                                   previous_template_id,
                                   template_reset):
        """
        Calculate the start and end dates for a given planning slot based on various parameters.

        Returns: A tuple containing the calculated start and end datetime values in UTC without timezone.
        """

        def convert_datetime_timezone(dt, tz):
            return dt and pytz.utc.localize(dt).astimezone(tz)

        resource = resource_id or self.env.user.employee_id.resource_id
        company = self.company_id or self.env.company
        employee = resource_id.employee_id if resource_id.resource_type == 'user' else False
        user_tz = pytz.timezone(self.env.user.tz
                                or employee and employee.tz
                                or resource_id.tz
                                or self._context.get('tz')
                                or self.env.user.company_id.resource_calendar_id.tz
                                or 'UTC')

        if start_datetime and end_datetime and not template_id:
            # Transform the current column's start/end_datetime to the user's timezone from UTC
            current_start = convert_datetime_timezone(start_datetime, user_tz)
            current_end = convert_datetime_timezone(end_datetime, user_tz)
            # Look at the work intervals to examine whether the current start/end_datetimes are inside working hours
            calendar_id = resource.calendar_id or company.resource_calendar_id
            work_interval = calendar_id._work_intervals_batch(current_start, current_end)[False]
            intervals = [(date_start, date_stop) for date_start, date_stop, attendance in work_interval]
            if not intervals:
                # If we are outside working hours, we do not edit the start/end_datetime
                # Return the start/end times back at UTC and remove the tzinfo from the object
                return (current_start.astimezone(pytz.utc).replace(tzinfo=None),
                        current_end.astimezone(pytz.utc).replace(tzinfo=None))

        # start_datetime and end_datetime are from 00:00 to 23:59 in user timezone
        # Converted in UTC, it gives an offset for any other timezone, _convert_datetime_timezone removes the offset
        start = convert_datetime_timezone(start_datetime, user_tz) if start_datetime else user_tz.localize(
            self._default_start_datetime())
        end = convert_datetime_timezone(end_datetime, user_tz) if end_datetime else user_tz.localize(
            self._default_end_datetime())

        # Get start and end in resource timezone so that it begins/ends at the same hour of the day as it would be in the user timezone
        # This is needed because _adjust_to_calendar takes start as datetime for the start of the day and end as end time for the end of the day
        # This can lead to different results depending on the timezone difference between the current user and the resource.
        # Example:
        # The user is in Europe/Brussels timezone (CET, UTC+1)
        # The resource is Asia/Krasnoyarsk timezone (IST, UTC+7)
        # The resource has two shifts during the day:
        #       - Morning shift: 8 to 12
        #       - Afternoon shift: 13 to 17
        # When the user selects a day to plan a shift for the resource, he expects to have the shift scheduled according to the resource's calendar given a search range between 00:00 and 23:59
        # The datetime received from the frontend is in the user's timezone meaning that the search interval will be between 23:00 and 22:59 in UTC
        # If the datetime is not adjusted to the resource's calendar beforehand, _adjust_to_calendar and _get_closest_work_time will shift the time to the resource's timezone.
        # The datetime given to _get_closest_work_time will be 6 AM once shifted in the resource's timezone. This will properly find the start of the morning shift at 8AM
        # For the afternoon shift, _get_closest_work_time will search the end of the shift that is close to 6AM the day after.
        # The closest shift found based on the end datetime will be the morning shift meaning that the work_interval_end will be the end of the morning shift the following day.
        if resource:
            work_interval_start, work_interval_end = \
            resource._adjust_to_calendar(start.replace(tzinfo=pytz.timezone(resource.tz)),
                                         end.replace(tzinfo=pytz.timezone(resource.tz)), compute_leaves=False)[resource]
            start, end = (work_interval_start or start, work_interval_end or end)

        if not previous_template_id and not template_reset:
            start = start.astimezone(pytz.utc).replace(tzinfo=None)
            end = end.astimezone(pytz.utc).replace(tzinfo=None)

        if template_id and start_datetime:
            h = int(template_id.start_time)
            m = round(modf(template_id.start_time)[0] * 60.0)
            start = pytz.utc.localize(start_datetime).astimezone(pytz.timezone(resource.tz) if
                                                                 resource else user_tz)
            start = start.replace(hour=int(h), minute=int(m))
            start = start.astimezone(pytz.utc).replace(tzinfo=None)

            h, m = divmod(template_id.duration, 1)
            delta = timedelta(hours=int(h), minutes=int(round(m * 60)))
            end = start + delta

        # Need to remove the tzinfo in start and end as without these it leads to a traceback
        # when the start time is empty
        start = start.astimezone(pytz.utc).replace(tzinfo=None) if start.tzinfo else start
        end = end.astimezone(pytz.utc).replace(tzinfo=None) if end.tzinfo else end
        return (start, end)

    def create(self, vals_list):
        res = super().create(vals_list)
        # when slot is create its ot line planning should also be updated
        if ot_line_id := self._context.get('ot_line_id'):
            # assuming only one slot is created
            self.env['salary.ot.calculation'].browse(ot_line_id).compute_planning_slot()
            res.state = 'published'
            res.publication_warning = False
        return res
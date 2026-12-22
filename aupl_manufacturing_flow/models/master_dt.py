from odoo import api, fields, models
from odoo.exceptions import ValidationError

class Shift(models.Model):
    _name = 'shift.shift'
    _description = 'Shift'
    _order = 'start_time, name'

    name = fields.Char(string='Shift Name', required=True,)
    active = fields.Boolean(string='Active', default=True, tracking=3)
    code = fields.Char(string='Shift Code', required=True,)
    start_time = fields.Float(string='Start Time', required=True, help='Shift start time in 24-hour format.',)
    end_time = fields.Float(string='End Time', required=True, help='Shift end time in 24-hour format.',)
    duration = fields.Float(string='Duration', compute='_compute_duration', store=True, readonly=True,)
    department_id = fields.Many2one('hr.department', string='Department', required=True,)

    @api.depends('start_time', 'end_time')
    def _compute_duration(self):
        for record in self:
            if record.start_time and record.end_time:
                duration = record.end_time - record.start_time

                # Night shift
                if duration < 0:
                    duration += 24

                record.duration = duration
            else:
                record.duration = 0

    @api.constrains('start_time', 'end_time')
    def _check_time(self):
        for record in self:
            if not (0 <= record.start_time < 24):
                raise ValidationError(
                    'Start Time must be between 00:00 and 23:59.'
                )

            if not (0 <= record.end_time < 24):
                raise ValidationError(
                    'End Time must be between 00:00 and 23:59.'
                )

            if record.start_time == record.end_time:
                raise ValidationError(
                    'Start Time and End Time cannot be the same.'
                )

    _sql_constraints = [
        (
            'shift_code_department_unique',
            'unique(code, department_id)',
            'Shift Code must be unique per department.'
        ),
    ]

    @api.depends('name', 'code', 'start_time', 'end_time')
    def _compute_display_name(self):
        for line in self:
            def format_time(value):
                hours = int(value)
                minutes = int(round((value - hours) * 60))
                return f"{hours:02d}:{minutes:02d}"

            if line.code:
                line.display_name = (
                    f"{line.name} "
                    f"({format_time(line.start_time)} - "
                    f"{format_time(line.end_time)})"
                    f" {(line.code)}"
                )
            else:
                line.display_name = ''
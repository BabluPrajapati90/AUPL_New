from odoo import api, models, fields, _


class SlideChannel(models.Model):

    _inherit = 'slide.channel'

    channel_tag_group_id = fields.Many2one('slide.channel.tag.group', string="Course Group")

    def open_employee_training_schedule_wizard(self):
        return {
            'name': _('Employee Training Schedule'),
            'view_mode': 'form',
            'res_model': 'employee.training.schedule',
            'views': [[self.env.ref('aupl_employee_training.view_employee_training_schedule_form').id, 'form']],
            'type': 'ir.actions.act_window',
            'target': 'new',
        }
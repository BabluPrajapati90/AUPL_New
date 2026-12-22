from odoo import api, models, fields


class SlideChannelPartner(models.Model):
    _inherit = 'slide.channel.partner'

    date_from = fields.Datetime(string="Time Period From")
    date_to = fields.Datetime(string="Time Period To")
    department_id = fields.Many2one('hr.department', string="Department")
    is_joined = fields.Boolean(string="Joined")

    # To create custom values in the attendees tree view from smart button
    @api.model
    def create(self, vals):
        res = super(SlideChannelPartner, self).create(vals)
        # To create values of date_to, date_from and department_id from the add employee schedule wizard
        context = self.env.context
        if context.get('date_from') and context.get('date_to'):
            date_from = context['date_from']
            date_to = context['date_to']
            if date_from:
                res.date_from = date_from
                res.date_to = date_to
            if context.get('department_id'):
                res.department_id = context.get('department_id')
        # To create values of attendees and their respective courses in the slide.slide.partner model
        content_slides = self.env['slide.slide'].search([('channel_id', '=', res.channel_id.id)])
        self.env['slide.slide.partner'].create([{
            'slide_id': content_slide.id,
            'channel_id': content_slide.channel_id.id,
            'partner_id': res.partner_id.id,
            'slide_channel_partner_id': res.id
        } for content_slide in content_slides])
        return res

    def join_course(self):
        if self.member_status == 'invited':
            self.member_status = 'joined'
            self.is_joined = True

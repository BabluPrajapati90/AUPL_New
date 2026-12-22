from odoo import api, models, fields
from odoo.exceptions import ValidationError


class SlideSlidePartner(models.Model):
    _inherit = 'slide.slide.partner'

    slide_channel_partner_id = fields.Many2one('slide.channel.partner', string="Attendee ID")
    content_type = fields.Selection(related="slide_id.slide_category", store=True)

    # Method called in server action to mark the slide_slide_partner records as completed
    def mark_as_completed(self):
        if self.filtered(lambda x: x.slide_channel_partner_id.member_status not in ['joined', 'ongoing']):
            raise ValidationError("Progress can only be updated for joined courses")
        self.write({'completed': True})

    # Method called in server action to mark certification in records as completed
    def mark_certification_completed(self):
        if self.filtered(lambda x: x.slide_channel_partner_id.member_status not in ['joined', 'ongoing']):
            raise ValidationError("Certification can only be updated for joined courses")
        self.survey_scoring_success = True

    # Overriding the write method to update the create_date of slide_slide_partner record
    def write(self, vals):
        res = super(SlideSlidePartner, self).write(vals)
        if self and vals.get('completed'):
            for rec in self:
                if rec.slide_channel_partner_id.member_status == 'invited':
                    rec.slide_channel_partner_id.member_status = 'joined'
                self.env.cr.execute(
                    """UPDATE slide_slide_partner SET create_date = '%s' WHERE id='%s'""" % (
                        fields.Datetime.now(), rec.id))
        return res

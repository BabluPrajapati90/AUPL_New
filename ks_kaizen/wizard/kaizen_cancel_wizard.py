from odoo import models, fields


class KaizenRejectWizard(models.TransientModel):
    _name = 'kaizen.reject.wizard'
    _description = 'Reject Kaizen Record Wizard'

    reason = fields.Char(string='Rejection Reason', required=True)

    def action_confirm_reject(self):
        # Get the active record context
        active_id = self.env.context.get('active_id')
        kaizen_record = self.env['kaizen.record'].browse(active_id)

        if kaizen_record:
            kaizen_record.reject_reason = self.reason
            # Log the rejection reason in chatter
            kaizen_record.message_post(body=f"Record rejected. Reason: {self.reason}")
            kaizen_record.state = 'rejected'  # Change the state to 'rejected'

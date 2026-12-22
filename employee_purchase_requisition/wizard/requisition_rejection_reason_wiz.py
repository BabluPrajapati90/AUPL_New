from odoo import models, fields, api
from odoo.exceptions import UserError

class RejectionReasonWizard(models.TransientModel):
    _name = 'rejection.reason.wizard'
    _description = 'Wizard to capture rejection reason'

    rejection_reason = fields.Text('Rejection Reason', required=True)

    def action_reject(self):
        """Update the requisition with the rejection reason and cancel the request."""
        active_id = self.env.context.get('active_id')
        requisition = self.env['employee.purchase.requisition'].browse(active_id)

        if requisition:
            # Update the requisition with the rejection reason
            requisition.write({
                'state': 'cancelled',
                'rejected_user_id': self.env.uid,
                'reject_date': fields.Date.today(),
                # 'rejection_reason': self.rejection_reason  # Assuming you have a field for rejection reason
            })
            # Send rejection email to the requestor
            requestor_email = requisition.request_by_user.email
            if requestor_email:
                reject_template_id = self.env.ref(
                    'employee_purchase_requisition.email_template_notify_requestor_rejection')
                if reject_template_id:
                    reject_template_id.with_context({
                        'requisition_name': requisition.name,
                        'requestor_name': requisition.request_by_user.name,
                        'rejection_reason': self.rejection_reason,
                    }).send_mail(requisition.id, force_send=True)

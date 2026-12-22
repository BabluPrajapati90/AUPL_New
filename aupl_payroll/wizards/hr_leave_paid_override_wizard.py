# -*- coding: utf-8 -*-
from markupsafe import Markup

from odoo import models, fields, api, _


class HrLeavePaidOverrideWizard(models.TransientModel):
    _name = 'hr.leave.paid.override.wizard'
    _description = 'Override Time Off Type'

    leave_ids = fields.Many2many('hr.leave', string='Leaves', required=True)
    holiday_status_id = fields.Many2one(
        'hr.leave.type',
        string='Time Off Type',
        required=True,
    )

    @api.model
    def default_get(self, fields_list):
        res = super(HrLeavePaidOverrideWizard, self).default_get(fields_list)
        active_ids = self.env.context.get('active_ids')
        if active_ids:
            res['leave_ids'] = [(6, 0, active_ids)]
        return res

    def _force_validate_leave(self, leave):
        """Re-validate a leave after its time off type was changed."""
        if leave.state == 'validate':
            return
        if leave.state == 'draft':
            leave.action_confirm()
        validation_type = leave.holiday_status_id.leave_validation_type
        if validation_type in ('hr', 'manager'):
            leave.action_approve()
        elif validation_type == 'both':
            leave.action_approve()
            leave.action_validate()
        elif validation_type == 'no_validation':
            leave.action_validate()

    def action_apply(self):
        self.ensure_one()
        if not self.leave_ids:
            return {'type': 'ir.actions.act_window_close'}

        new_type = self.holiday_status_id
        user = self.env.user

        for leave in self.leave_ids:
            old_type = leave.holiday_status_id
            leave.holiday_status_id = new_type
            self._force_validate_leave(leave)

            message = Markup(
                "<b>Time off updated</b><br/>"
                "Time Off Type changed from <b>%s</b> to <b>%s</b>.<br/>"
                "Updated by <b>%s</b>."
            ) % (
                old_type.name or _('Unknown'),
                new_type.name or _('Unknown'),
                user.name,
            )
            leave.message_post(body=message)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("Time off type updated for %s leave(s).") % len(self.leave_ids),
                'next': {'type': 'ir.actions.act_window_close'},
            }
        }

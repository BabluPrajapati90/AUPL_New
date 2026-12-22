# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models, fields, api, exceptions, _


class HolidaysType(models.Model):
    _inherit = "hr.leave.type"

    auto_entry = fields.Boolean('Auto Entry',help="If the auto_entry field is set to true, it will use to create auto entry leave.")
    is_paid = fields.Boolean('Is Paid', default=False,
                            help="If checked, leaves of this type are treated as paid working days. "
                                 "They are added to working days and are excluded from weekly-off penalty logic.")

class HrLeave(models.Model):
    _inherit = "hr.leave"

    is_unplanned_leave = fields.Boolean('Unplanned', help="Leave record created by Cron job, i.e. unplanned leaves")
    is_paid = fields.Boolean('Is Paid', related='holiday_status_id.is_paid',
                             help="Paid flag of the time off type - paid leaves are treated as working days in payroll.")

    def _get_partial_day_fraction(self):
        """Per-day fraction for a single-date partial leave (half day or
        custom hours). Full-day and multi-day leaves return 1.0.
        Note: number_of_days is unreliable for 'day'-unit leave types - Odoo
        ceils it to 1 even for half-day requests - so use the request flags."""
        self.ensure_one()
        span_days = (self.request_date_to - self.request_date_from).days + 1
        if span_days != 1:
            return 1.0
        if self.request_unit_half:
            return 0.5
        if self.request_unit_hours:
            # 'hour'-unit leave types keep number_of_days fractional
            return self.number_of_days
        return 1.0

    def action_compute_in_current_payslip(self):
        """Mark deferred leaves as computed in the current payslip."""
        leaves = self.filtered(lambda l: l.payslip_state == 'blocked')
        if not leaves:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'type': 'warning',
                    'message': _("No selected time off is deferred to the next payslip."),
                    'next': {'type': 'ir.actions.act_window_close'},
                },
            }
        leaves.write({'payslip_state': 'done'})
        for leave in leaves:
            leave.message_post(
                body=_("Payslip state changed to <b>Computed in current payslip</b> by %s.") % self.env.user.name)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'message': _("%s time off(s) marked to compute in the current payslip.") % len(leaves),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def action_open_paid_override_wizard(self):
        """Open the time-off-type override wizard for this leave."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Override Time Off Type'),
            'res_model': 'hr.leave.paid.override.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_leave_ids': [(6, 0, self.ids)],
            },
        }

    # This is to skip payslip computation as we are now using ot calulation
    def _recompute_payslips(self):
        if self.env.context.get('salary_simulation'):
            return None
        return super()._recompute_payslips()

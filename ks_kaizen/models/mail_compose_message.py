# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import models


class MailComposeMessage(models.TransientModel):
    _inherit = 'mail.compose.message'

    def _action_send_mail(self, auto_commit=False):
        if self.model == 'kaizen.record':
            self.env['kaizen.record'].browse(self._context.get('active_id')).state = 'payment'
        return super(MailComposeMessage, self)._action_send_mail(auto_commit=auto_commit)

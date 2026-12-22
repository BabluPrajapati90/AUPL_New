# -*- coding: utf-8 -*-
from odoo import models


class PartnerLedgerCustomHandler(models.AbstractModel):
    _inherit = 'account.partner.ledger.report.handler'

    def _custom_options_initializer(self, report, options, previous_options=None):
        super()._custom_options_initializer(report, options, previous_options=previous_options)
        if self._aupl_restrict_to_own_customers():
            options['forced_domain'] = options.get('forced_domain', []) + [
                ('partner_id.commercial_partner_id.user_id', '=', self.env.user.id)
            ]

    def _aupl_restrict_to_own_customers(self):
        """Salespeople (without a full accounting group) only see the ledger lines
        of the customers they are responsible for. Accountants keep full
        access to the report.
        """
        user = self.env.user
        if user.has_group('account.group_account_user') or user.has_group('account.group_account_manager'):
            return False
        return user.has_group('sales_team.group_sale_salesman')


class AgedReceivableCustomHandler(models.AbstractModel):
    _inherit = 'account.aged.receivable.report.handler'

    def _custom_options_initializer(self, report, options, previous_options=None):
        super()._custom_options_initializer(report, options, previous_options=previous_options)
        partner_ledger_handler = self.env['account.partner.ledger.report.handler']
        if partner_ledger_handler._aupl_restrict_to_own_customers():
            options['forced_domain'] = options.get('forced_domain', []) + [
                ('partner_id.commercial_partner_id.user_id', '=', self.env.user.id)
            ]

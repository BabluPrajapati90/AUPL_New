from odoo import _, api, fields, models
from odoo.exceptions import UserError


class GymFeePayment(models.TransientModel):
    _name = 'gym.fee.payment'
    _description = 'Collect Gym Fee'

    membership_id = fields.Many2one('gym.membership', required=True, readonly=True)
    member_id = fields.Many2one(related='membership_id.member_id')
    company_id = fields.Many2one(related='membership_id.company_id')
    currency_id = fields.Many2one(related='membership_id.currency_id')
    amount_due = fields.Monetary(related='membership_id.amount_due')
    amount = fields.Monetary(
        compute='_compute_amount', store=True, readonly=False, precompute=True, required=True)
    payment_date = fields.Date(required=True, default=fields.Date.context_today)
    journal_id = fields.Many2one(
        'account.journal', string='Payment Method', compute='_compute_journal_id', store=True, readonly=False,
        precompute=True, required=True, domain="[('type', 'in', ('cash', 'bank')), ('company_id', 'parent_of', company_id)]")

    @api.depends('membership_id')
    def _compute_amount(self):
        for payment in self:
            payment.amount = payment.membership_id.amount_due

    @api.depends('membership_id')
    def _compute_journal_id(self):
        Journal = self.env['account.journal']
        for payment in self:
            journals = Journal.search([
                *Journal._check_company_domain(payment.company_id),
                ('type', 'in', ('cash', 'bank')),
            ])
            payment.journal_id = (journals.filtered(lambda j: j.type == 'cash') or journals)[:1]

    def action_pay(self):
        self.ensure_one()
        membership = self.membership_id
        membership.check_access_rights('write')
        membership.check_access_rule('write')
        invoice = membership.invoice_id.sudo()
        if membership.state != 'confirmed' or invoice.state != 'posted':
            raise UserError(_('Confirm the membership before you collect the fee.'))
        if self.currency_id.compare_amounts(self.amount, 0) <= 0:
            raise UserError(_('The amount must be more than zero.'))
        if self.currency_id.compare_amounts(self.amount, membership.amount_due) > 0:
            raise UserError(_('The amount is more than the amount due.'))
        if self.journal_id.type not in ('cash', 'bank'):
            raise UserError(_('Choose a cash or bank payment method.'))
        # Front desk staff have no accounting rights, so the payment is registered for them.
        self.env['account.payment.register'].sudo().with_company(membership.company_id).with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({
            'amount': self.amount,
            'currency_id': self.currency_id.id,
            'payment_date': self.payment_date,
            'journal_id': self.journal_id.id,
        })._create_payments()
        membership._message_log(body=_(
            'Fee collected: %(amount)s by %(journal)s.',
            amount=self.currency_id.format(self.amount), journal=self.journal_id.name))
        return {'type': 'ir.actions.act_window_close'}

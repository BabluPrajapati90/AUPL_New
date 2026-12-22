from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command


class GymMembership(models.Model):
    _name = 'gym.membership'
    _description = 'Gym Membership'
    _inherit = ['mail.thread']
    _order = 'date_start desc, id desc'

    name = fields.Char(string='Number', readonly=True, copy=False, default=lambda self: _('New'))
    member_id = fields.Many2one('gym.member', required=True, index=True, ondelete='restrict')
    # The branch is kept when the member moves later, so the income stays with the branch that earned it.
    branch_id = fields.Many2one(
        'gym.branch', compute='_compute_branch_id', store=True, precompute=True, index=True, ondelete='restrict')
    company_id = fields.Many2one(related='branch_id.company_id', store=True, precompute=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    plan_id = fields.Many2one(
        'gym.plan', compute='_compute_plan_id', store=True, readonly=False, precompute=True,
        required=True, ondelete='restrict')
    date_start = fields.Date(
        compute='_compute_date_start', store=True, readonly=False, precompute=True, required=True, tracking=True)
    date_end = fields.Date(compute='_compute_date_end', store=True, precompute=True, tracking=True)
    anchor_day = fields.Integer(
        compute='_compute_date_end', store=True, precompute=True,
        help='Day of the month on which the periods renew. It keeps a member who joined on the 31st '
             'on the last day of each month instead of moving to the 28th after February.')
    fee = fields.Monetary(compute='_compute_fee', store=True, readonly=False, precompute=True, tracking=True)
    admission_fee = fields.Monetary(
        compute='_compute_admission_fee', store=True, readonly=False, precompute=True)
    amount_total = fields.Monetary(string='Total', compute='_compute_amount_total', store=True)
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False, ondelete='restrict')
    amount_due = fields.Monetary(compute='_compute_payment', store=True)
    amount_paid = fields.Monetary(compute='_compute_payment', store=True)
    payment_state = fields.Selection(
        [('not_paid', 'Not Paid'), ('partial', 'Partially Paid'), ('paid', 'Paid'), ('cancelled', 'Cancelled')],
        compute='_compute_payment', store=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('confirmed', 'Confirmed'), ('cancelled', 'Cancelled')],
        default='draft', required=True, copy=False, tracking=True)

    _sql_constraints = [
        ('fee_positive', 'CHECK(fee >= 0 AND admission_fee >= 0)', 'Fees cannot be negative.'),
    ]

    def _filter_effective(self):
        """ Memberships that count: confirmed and with an invoice that was not cancelled or refunded. """
        return self.filtered(lambda m: m.state == 'confirmed' and m.payment_state != 'cancelled')

    @api.depends('member_id')
    def _compute_branch_id(self):
        for membership in self:
            membership.branch_id = membership.member_id.branch_id

    @api.depends('member_id')
    def _compute_plan_id(self):
        for membership in self:
            membership.plan_id = membership.member_id.plan_id or membership.plan_id

    @api.depends('member_id')
    def _compute_date_start(self):
        for membership in self:
            member = membership.member_id
            membership.date_start = member._get_renewal_date() if member else membership.date_start

    @api.depends('member_id', 'plan_id')
    def _compute_fee(self):
        for membership in self:
            member, plan = membership.member_id, membership.plan_id
            membership.fee = member.fee if plan and plan == member.plan_id else plan.fee

    @api.depends('member_id', 'plan_id')
    def _compute_admission_fee(self):
        for membership in self:
            member = membership.member_id
            is_first = not (member.membership_ids - membership._origin)._filter_effective()
            membership.admission_fee = membership.plan_id.admission_fee if is_first else 0

    @api.depends('date_start', 'plan_id', 'member_id')
    def _compute_date_end(self):
        for membership in self:
            start, plan = membership.date_start, membership.plan_id
            if not start or not plan:
                membership.date_end = False
                membership.anchor_day = 0
                continue
            previous = membership.member_id.membership_ids._filter_effective().filtered(
                lambda m: m.date_end == start - timedelta(days=1) and m.plan_id.interval_type != 'day')[:1]
            anchor = max(previous.anchor_day, start.day)
            if plan.interval_type == 'day':
                next_start = start + timedelta(days=plan.interval_number)
            else:
                next_start = start + relativedelta(
                    **{plan.interval_type + 's': plan.interval_number}, day=anchor)
            membership.anchor_day = anchor
            membership.date_end = next_start - timedelta(days=1)

    @api.depends('fee', 'admission_fee', 'plan_id')
    def _compute_amount_total(self):
        for membership in self:
            total = 0
            for amount in (membership.fee, membership.admission_fee):
                if amount:
                    total += membership.plan_id.tax_ids.compute_all(
                        amount, currency=membership.currency_id)['total_included']
            membership.amount_total = total

    @api.depends(
        'state', 'amount_total', 'invoice_id.state', 'invoice_id.payment_state', 'invoice_id.amount_residual',
        'invoice_id.amount_total')
    def _compute_payment(self):
        for membership in self:
            invoice = membership.invoice_id
            total = invoice.amount_total if invoice else membership.amount_total
            due = total
            if membership.state == 'draft':
                state = 'not_paid'
            elif membership.state == 'cancelled' or invoice.state == 'cancel' or invoice.payment_state == 'reversed':
                state, due, total = 'cancelled', 0, 0
            elif invoice.state == 'posted':
                due = invoice.amount_residual
                if membership.currency_id.is_zero(due):
                    state = 'paid'
                else:
                    state = 'partial' if membership.currency_id.compare_amounts(due, total) < 0 else 'not_paid'
            else:
                state = 'not_paid' if total else 'paid'
            membership.payment_state = state
            membership.amount_due = due
            membership.amount_paid = total - due

    @api.constrains('plan_id', 'branch_id')
    def _check_plan_branch(self):
        for membership in self:
            if membership.state == 'draft' and not membership.plan_id._is_available_at(membership.branch_id):
                raise ValidationError(_(
                    'Plan %(plan)s is not offered at branch %(branch)s.',
                    plan=membership.plan_id.name, branch=membership.branch_id.name))

    @api.constrains('state', 'date_start', 'date_end', 'member_id')
    def _check_overlap(self):
        for membership in self._filter_effective():
            overlap = (membership.member_id.membership_ids - membership)._filter_effective().filtered(
                lambda m: m.date_start <= membership.date_end and m.date_end >= membership.date_start)
            if overlap:
                raise ValidationError(_(
                    '%(member)s already has membership %(number)s from %(start)s to %(end)s.',
                    member=membership.member_id.name, number=overlap[0].name,
                    start=overlap[0].date_start, end=overlap[0].date_end))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_confirmed(self):
        if any(membership.state == 'confirmed' for membership in self):
            raise UserError(_('Cancel the membership before you delete it.'))

    def action_confirm(self):
        self.check_access_rights('write')
        self.check_access_rule('write')
        for membership in self:
            if membership.state != 'draft':
                raise UserError(_('Only a draft membership can be confirmed.'))
            membership.name = self.env['ir.sequence'].sudo().next_by_code('gym.membership')
            if membership.amount_total:
                membership.invoice_id = membership._create_invoice()
            membership.state = 'confirmed'
            # The next renewal proposes the plan and the fee agreed here.
            member = membership.member_id
            if member.plan_id != membership.plan_id or member.fee != membership.fee:
                member.write({'plan_id': membership.plan_id.id, 'fee': membership.fee})

    def _prepare_invoice_vals(self):
        self.ensure_one()
        plan = self.plan_id
        lines = [(_('%(plan)s, %(start)s to %(end)s', plan=plan.name, start=self.date_start, end=self.date_end),
                  self.fee)]
        if self.admission_fee:
            lines.append((_('Admission fee'), self.admission_fee))
        today = fields.Date.context_today(self)
        return {
            'move_type': 'out_invoice',
            'partner_id': self.member_id.partner_id.id,
            'company_id': self.company_id.id,
            'currency_id': self.currency_id.id,
            'invoice_date': today,
            'invoice_payment_term_id': False,
            'invoice_date_due': max(today, self.date_start),
            'invoice_origin': self.name,
            'invoice_line_ids': [Command.create({
                'product_id': plan.product_id.id,
                'name': name,
                'quantity': 1,
                'price_unit': amount,
                'tax_ids': [Command.set(plan.tax_ids.ids)],
            }) for name, amount in lines],
        }

    def _create_invoice(self):
        """ Front desk staff have no accounting rights, so the invoice is created for them. """
        self.ensure_one()
        invoice = self.env['account.move'].sudo().with_company(self.company_id).create(self._prepare_invoice_vals())
        invoice.action_post()
        return invoice.id

    def action_collect_fee(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Collect Fee'),
            'res_model': 'gym.fee.payment',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_membership_id': self.id},
        }

    def action_cancel(self):
        if not self.env.user.has_group('aupl_gym_management.group_gym_manager'):
            raise UserError(_('Only a gym manager can cancel a membership.'))
        for membership in self:
            invoice = membership.invoice_id.sudo()
            if invoice and membership.payment_state != 'cancelled':
                if membership.amount_paid:
                    raise UserError(_(
                        'A fee was already collected for %s. Refund the invoice with a credit note first.',
                        membership.name))
                if invoice.state == 'posted':
                    invoice.button_draft()
                invoice.button_cancel()
            membership.state = 'cancelled'

    def action_view_invoice(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.invoice_id.id,
        }

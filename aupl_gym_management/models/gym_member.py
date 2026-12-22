from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.osv import expression


class GymMember(models.Model):
    _name = 'gym.member'
    _description = 'Gym Member'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _inherits = {'res.partner': 'partner_id'}
    _order = 'next_payment_date, id'

    partner_id = fields.Many2one('res.partner', string='Related Contact', required=True, ondelete='restrict', index=True)
    active = fields.Boolean(default=True, tracking=True)
    member_no = fields.Char(string='Member No.', readonly=True, copy=False, index=True)
    branch_id = fields.Many2one(
        'gym.branch', required=True, index=True, tracking=True, ondelete='restrict',
        default=lambda self: self._default_branch_id())
    company_id = fields.Many2one(related='branch_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    trainer_id = fields.Many2one('res.users', string='Trainer')
    joining_date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    gender = fields.Selection([('male', 'Male'), ('female', 'Female'), ('other', 'Other')])
    birth_date = fields.Date(string='Date of Birth')
    age = fields.Integer(compute='_compute_age')
    emergency_contact = fields.Char()
    emergency_phone = fields.Char()
    medical_note = fields.Text(string='Health Notes')

    # Weight
    height = fields.Float(string='Height (cm)', digits=(5, 1))
    joining_weight = fields.Float(string='Weight at Joining (kg)', digits=(5, 2))
    target_weight = fields.Float(string='Target Weight (kg)', digits=(5, 2))
    weight_ids = fields.One2many('gym.member.weight', 'member_id', string='Weight History')
    weight = fields.Float(
        string='Current Weight (kg)', digits=(5, 2), compute='_compute_weight', store=True, group_operator='avg')
    weight_change = fields.Float(
        string='Change Since Joining (kg)', digits=(5, 2), compute='_compute_weight', store=True,
        group_operator='avg')
    bmi = fields.Float(string='BMI', digits=(4, 1), compute='_compute_bmi')

    # Fee
    plan_id = fields.Many2one('gym.plan', string='Plan', tracking=True, ondelete='restrict')
    fee = fields.Monetary(
        compute='_compute_fee', store=True, readonly=False, tracking=True,
        help='Fee of one period for this member. It comes from the plan and can be changed.')
    membership_ids = fields.One2many('gym.membership', 'member_id', string='Memberships')
    membership_count = fields.Integer(compute='_compute_membership_count')
    paid_until = fields.Date(compute='_compute_payment', store=True, help='Last day of the paid periods.')
    next_payment_date = fields.Date(compute='_compute_payment', store=True, index=True)
    amount_due = fields.Monetary(
        string='Unpaid Invoices', compute='_compute_payment', store=True,
        help='Billed and not paid yet. The fee of the next period is added when the membership is renewed.')
    payment_status = fields.Selection(
        [('paid', 'Paid'), ('due', 'Due'), ('overdue', 'Overdue')],
        compute='_compute_payment_status', search='_search_payment_status')
    last_reminder_for = fields.Date(copy=False, readonly=True)
    transfer_ids = fields.One2many('gym.branch.transfer', 'member_id', string='Branch Transfers')

    _sql_constraints = [
        ('partner_uniq', 'unique(partner_id)', 'This contact is already a gym member.'),
        ('member_no_uniq', 'unique(member_no)', 'The member number must be unique.'),
        ('measures_positive', 'CHECK(joining_weight >= 0 AND target_weight >= 0 AND height >= 0)',
         'Weight and height cannot be negative.'),
        ('fee_positive', 'CHECK(fee >= 0)', 'The fee cannot be negative.'),
    ]

    @api.model
    def _default_branch_id(self):
        Branch = self.env['gym.branch']
        domain = [('company_id', 'in', self.env.companies.ids)]
        own_branch = Branch.search(expression.AND([domain, [('user_ids', 'in', self.env.uid)]]), limit=1)
        if own_branch:
            return own_branch
        branches = Branch.search(domain, limit=2)
        return branches if len(branches) == 1 else Branch

    @api.depends('name', 'member_no')
    def _compute_display_name(self):
        for member in self:
            member.display_name = f'[{member.member_no}] {member.name}' if member.member_no else member.name

    @api.model
    def _name_search(self, name, domain=None, operator='ilike', limit=None, order=None):
        if name and operator in ('ilike', 'like', '=', '=ilike', '=like'):
            domain = expression.AND([domain or [], [
                '|', '|', '|', ('name', operator, name), ('member_no', operator, name),
                ('phone', operator, name), ('mobile', operator, name)]])
            return self._search(domain, limit=limit, order=order)
        return super()._name_search(name, domain, operator, limit, order)

    @api.depends('birth_date')
    def _compute_age(self):
        today = fields.Date.context_today(self)
        for member in self:
            member.age = relativedelta(today, member.birth_date).years if member.birth_date else 0

    @api.depends('joining_weight', 'weight_ids.weight', 'weight_ids.date')
    def _compute_weight(self):
        for member in self:
            # A row that is still being typed has no real id, so it is taken as the newest of its day.
            latest = member.weight_ids.filtered('date').sorted(
                key=lambda log: (log.date, log._origin.id or float('inf')))[-1:]
            member.weight = latest.weight or member.joining_weight
            member.weight_change = (
                member.weight - member.joining_weight if member.weight and member.joining_weight else 0)

    @api.depends('weight', 'height')
    def _compute_bmi(self):
        for member in self:
            member.bmi = member.weight / (member.height / 100) ** 2 if member.height else 0

    @api.depends('plan_id')
    def _compute_fee(self):
        for member in self:
            member.fee = member.plan_id.fee

    @api.depends('membership_ids')
    def _compute_membership_count(self):
        for member in self:
            member.membership_count = len(member.membership_ids)

    @api.depends(
        'joining_date', 'membership_ids.state', 'membership_ids.date_start', 'membership_ids.date_end',
        'membership_ids.payment_state', 'membership_ids.amount_due')
    def _compute_payment(self):
        for member in self:
            memberships = member.membership_ids._filter_effective()
            unpaid = memberships.filtered(lambda m: m.payment_state != 'paid')
            paid = memberships - unpaid
            member.paid_until = max(paid.mapped('date_end'), default=False)
            member.amount_due = sum(unpaid.mapped('amount_due'))
            if unpaid:
                member.next_payment_date = min(unpaid.mapped('date_start'))
            elif paid:
                member.next_payment_date = member.paid_until + timedelta(days=1)
            else:
                member.next_payment_date = member.joining_date

    @api.depends('next_payment_date', 'branch_id.reminder_days')
    @api.depends_context('tz')
    def _compute_payment_status(self):
        today = fields.Date.context_today(self)
        for member in self:
            next_date = member.next_payment_date
            if not next_date:
                member.payment_status = False
            elif next_date < today:
                member.payment_status = 'overdue'
            elif next_date <= today + timedelta(days=member.branch_id.reminder_days):
                member.payment_status = 'due'
            else:
                member.payment_status = 'paid'

    @api.model
    def _search_payment_status(self, operator, value):
        if operator not in ('=', '!=', 'in', 'not in'):
            raise UserError(_('This filter is not supported for the payment status.'))
        values = set(value) if isinstance(value, (list, tuple)) else {value}
        today = fields.Date.context_today(self)
        domains = [[('next_payment_date', '<', today)]] if 'overdue' in values else []
        branches = self.env['gym.branch'].sudo().with_context(active_test=False).search([])
        for days, group in branches.grouped('reminder_days').items():
            limit = today + timedelta(days=days)
            in_group = ('branch_id', 'in', group.ids)
            if 'due' in values:
                domains.append([in_group, ('next_payment_date', '>=', today), ('next_payment_date', '<=', limit)])
            if 'paid' in values:
                domains.append([in_group, ('next_payment_date', '>', limit)])
        domain = expression.OR(domains) if domains else expression.FALSE_DOMAIN
        if operator in ('!=', 'not in'):
            return [('id', 'not in', self.with_context(active_test=False)._search(domain))]
        return domain

    @api.constrains('plan_id', 'branch_id')
    def _check_plan_branch(self):
        for member in self:
            if member.plan_id and not member.plan_id._is_available_at(member.branch_id):
                raise ValidationError(_(
                    'Plan %(plan)s is not offered at branch %(branch)s.',
                    plan=member.plan_id.name, branch=member.branch_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        members = super().create(vals_list)
        for member in members:
            sequence = self.env['ir.sequence'].sudo().next_by_code('gym.member')
            member.member_no = f'{member.branch_id.code}/{sequence}'
        return members

    def write(self, vals):
        if 'branch_id' in vals and not self.env.su and not self.env.user.has_group(
                'aupl_gym_management.group_gym_manager'):
            if any(member.branch_id.id != vals['branch_id'] for member in self):
                raise UserError(_('Request a branch transfer to move a member to another branch.'))
        return super().write(vals)

    def _get_renewal_date(self):
        """ First day of the next period: right after the last one, or today after a long absence. """
        self.ensure_one()
        last_end = max(self.membership_ids._filter_effective().mapped('date_end'), default=False)
        if not last_end:
            return self.joining_date
        today = fields.Date.context_today(self)
        next_start = last_end + timedelta(days=1)
        if next_start + timedelta(days=self.branch_id.grace_days) < today:
            return today
        return next_start

    def action_renew(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('New Membership'),
            'res_model': 'gym.membership',
            'view_mode': 'form',
            'context': {'default_member_id': self.id},
        }

    def action_collect_fee(self):
        self.ensure_one()
        unpaid = self.membership_ids._filter_effective().filtered(lambda m: m.payment_state != 'paid')
        if not unpaid:
            raise UserError(_('There is no unpaid membership for this member.'))
        return unpaid.sorted('date_start')[0].action_collect_fee()

    def action_view_memberships(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('aupl_gym_management.gym_membership_action')
        action['domain'] = [('member_id', '=', self.id)]
        action['context'] = {'default_member_id': self.id}
        return action

    def action_request_transfer(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Branch Transfer'),
            'res_model': 'gym.branch.transfer',
            'view_mode': 'form',
            'context': {'default_member_id': self.id},
        }

    @api.model
    def _cron_send_payment_reminder(self):
        """ Send one email per payment date, only for the branches that asked for it. """
        template = self.env.ref('aupl_gym_management.mail_template_payment_reminder')
        members = self.search([
            ('branch_id.send_reminder', '=', True),
            ('payment_status', 'in', ['due', 'overdue']),
            ('email', '!=', False),
        ]).filtered(lambda m: m.last_reminder_for != m.next_payment_date)
        for member in members:
            template.send_mail(member.id)
            member.last_reminder_for = member.next_payment_date

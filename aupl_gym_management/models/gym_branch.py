from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class GymBranch(models.Model):
    _name = 'gym.branch'
    _description = 'Gym Branch'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(required=True, help='Short code used at the start of the member number.')
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    manager_id = fields.Many2one('res.users', string='Branch Manager', tracking=True)
    user_ids = fields.Many2many(
        'res.users', 'gym_branch_user_rel', 'branch_id', 'user_id', string='Staff',
        help='Gym users see only the members of the branches where they are listed here.')
    phone = fields.Char()
    email = fields.Char()
    address = fields.Text()
    reminder_days = fields.Integer(
        default=7, help='A payment is shown as due this many days before the next payment date.')
    grace_days = fields.Integer(
        default=7,
        help='A member who renews within this many days continues from the end of the last period. '
             'After that, the new period starts on the day of renewal.')
    send_reminder = fields.Boolean(
        string='Email Payment Reminders',
        help='Send one email to the member when the payment becomes due.')

    member_ids = fields.One2many('gym.member', 'branch_id', string='Members')
    member_count = fields.Integer(compute='_compute_member_stats')
    due_soon_count = fields.Integer(string='Due Soon', compute='_compute_member_stats')
    overdue_count = fields.Integer(string='Overdue', compute='_compute_member_stats')
    amount_due = fields.Monetary(string='Unpaid Invoices', compute='_compute_member_stats')

    _sql_constraints = [
        ('code_company_uniq', 'unique(code, company_id)', 'The branch code must be unique.'),
        ('days_positive', 'CHECK(reminder_days >= 0 AND grace_days >= 0)',
         'Reminder days and grace days cannot be negative.'),
    ]

    @api.depends('member_ids.next_payment_date', 'member_ids.amount_due', 'member_ids.active', 'reminder_days')
    def _compute_member_stats(self):
        Member = self.env['gym.member']
        today = fields.Date.context_today(self)
        totals = {
            branch: (count, due) for branch, count, due in Member._read_group(
                [('branch_id', 'in', self.ids)], ['branch_id'], ['__count', 'amount_due:sum'])}
        overdue = dict(Member._read_group(
            [('branch_id', 'in', self.ids), ('next_payment_date', '<', today)], ['branch_id'], ['__count']))
        due_soon = dict(Member._read_group(
            [('branch_id', 'in', self.ids), ('payment_status', '=', 'due')], ['branch_id'], ['__count']))
        for branch in self:
            branch.member_count, branch.amount_due = totals.get(branch, (0, 0))
            branch.overdue_count = overdue.get(branch, 0)
            branch.due_soon_count = due_soon.get(branch, 0)

    def write(self, vals):
        if 'company_id' in vals:
            for branch in self.with_context(active_test=False):
                if branch.company_id.id != vals['company_id'] and branch.member_ids:
                    raise ValidationError(_('You cannot change the company of branch %s because it has members.', branch.name))
        return super().write(vals)

    def action_view_members(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('aupl_gym_management.gym_member_action')
        action['domain'] = [('branch_id', '=', self.id)]
        context = {'default_branch_id': self.id}
        if self.env.context.get('gym_filter'):
            context['search_default_' + self.env.context['gym_filter']] = 1
        action['context'] = context
        return action

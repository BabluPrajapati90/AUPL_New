from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class GymBranchTransfer(models.Model):
    _name = 'gym.branch.transfer'
    _description = 'Gym Branch Transfer'
    _inherit = ['mail.thread']
    _order = 'id desc'
    _rec_name = 'member_id'

    member_id = fields.Many2one('gym.member', required=True, ondelete='cascade', index=True)
    from_branch_id = fields.Many2one(
        'gym.branch', string='From Branch', compute='_compute_from_branch_id', store=True, precompute=True)
    company_id = fields.Many2one(related='from_branch_id.company_id', store=True, precompute=True)
    to_branch_id = fields.Many2one(
        'gym.branch', string='To Branch', required=True,
        domain="[('id', '!=', from_branch_id), ('company_id', '=', company_id)]")
    reason = fields.Text()
    state = fields.Selection(
        [('requested', 'Waiting Approval'), ('done', 'Transferred'), ('refused', 'Refused')],
        default='requested', required=True, copy=False, tracking=True)
    request_uid = fields.Many2one(
        'res.users', string='Requested By', default=lambda self: self.env.user, readonly=True)
    approve_uid = fields.Many2one('res.users', string='Handled By', readonly=True, copy=False)
    transfer_date = fields.Date(readonly=True, copy=False)

    @api.depends('member_id')
    def _compute_from_branch_id(self):
        for transfer in self:
            transfer.from_branch_id = transfer.member_id.branch_id

    @api.constrains('from_branch_id', 'to_branch_id')
    def _check_branches(self):
        for transfer in self:
            if transfer.from_branch_id == transfer.to_branch_id:
                raise ValidationError(_('Choose a different branch for the transfer.'))
            if transfer.from_branch_id.company_id != transfer.to_branch_id.company_id:
                raise ValidationError(_('A member can only move between branches of the same company.'))

    @api.constrains('member_id', 'state')
    def _check_single_request(self):
        for transfer in self.filtered(lambda t: t.state == 'requested'):
            if self.search_count([('member_id', '=', transfer.member_id.id), ('state', '=', 'requested')]) > 1:
                raise ValidationError(_('%s already has a transfer waiting for approval.', transfer.member_id.name))

    def _check_can_handle(self):
        if not self.env.user.has_group('aupl_gym_management.group_gym_manager'):
            raise UserError(_('Only a gym manager can approve or refuse a transfer.'))
        if any(transfer.state != 'requested' for transfer in self):
            raise UserError(_('This transfer was already handled.'))

    def action_approve(self):
        self._check_can_handle()
        for transfer in self:
            member = transfer.member_id
            if member.branch_id != transfer.from_branch_id:
                raise UserError(_('%s is no longer at the branch of this request.', member.name))
            vals = {'branch_id': transfer.to_branch_id.id}
            if member.plan_id and not member.plan_id._is_available_at(transfer.to_branch_id):
                vals['plan_id'] = False
                transfer._message_log(body=_(
                    'Plan %s is not offered at the new branch. Choose a new plan at the next renewal.',
                    member.plan_id.name))
            member.write(vals)
            # A renewal that is not billed yet belongs to the new branch.
            drafts = member.membership_ids.filtered(lambda m: m.state == 'draft')
            drafts.filtered(lambda m: not m.plan_id._is_available_at(transfer.to_branch_id)).unlink()
            drafts.exists().write({'branch_id': transfer.to_branch_id.id})
            transfer.write({
                'state': 'done',
                'approve_uid': self.env.uid,
                'transfer_date': fields.Date.context_today(self),
            })

    def action_refuse(self):
        self._check_can_handle()
        self.write({'state': 'refused', 'approve_uid': self.env.uid})

# -*- coding: utf-8 -*-
from pkg_resources import require

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class KaizenCategory(models.Model):
    _name = 'kaizen.category'
    _description = 'Kaizen Category'
    name = fields.Char('Name', required=True)
    color = fields.Integer(string='Color Index', help='Color index for the tag', default=0)

class KaizenCriteria(models.Model):
    _name = 'kaizen.criteria'
    _description = 'Kaizen Criteria'

    name = fields.Char('Name', required=True)
    reward = fields.Monetary(string='Reward', currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', string='Currency', required=True, default=lambda self: self.env.company.currency_id.id)
    default_reward = fields.Boolean('Default Reward')


class Kaizen(models.Model):
    _name = 'kaizen.record'
    _description = 'Kaizen Record'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', readonly=True, index=True, copy=False)
    kaizen_originated_by = fields.Many2one('hr.employee', string='Originated By', required=True)
    job_id = fields.Many2one(related='kaizen_originated_by.job_id', string='Job Position', store=True)
    department_id = fields.Many2one(related='kaizen_originated_by.department_id', string='Department', store=True)
    date = fields.Date(string='Date', default=fields.Date.today)
    kaizen_category = fields.Many2many('kaizen.category', string='Kaizen Category',required=True)
    kaizen_criteria = fields.Many2one('kaizen.criteria', string='Kaizen Criteria')

    kaizen = fields.Html(string='Kaizen Description', required=True)
    benefit = fields.Html(string='Benefit')
    solution = fields.Html(string='Solution')
    is_verified = fields.Boolean('Is Verified', default=False, copy=False)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submit', 'Submitted'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('cancel', 'Cancelled'),
        ('implemented', 'Implemented'),
        ('verified', 'Verified'),
        ('payment', 'Payment'),
        ('done', 'Done'),
    ], default='draft', string='Status', tracking=True)

    reject_reason = fields.Char(string='Rejection Reason')

    def create(self, vals):
        # Auto-generate name using a specific sequence
        if 'name' not in vals or not vals['name']:
            # Customize this logic to fit your naming convention
            sequence_code = self.env['ir.sequence'].next_by_code('kaizen.record') or 'New'
            vals['name'] = sequence_code

        record = super(Kaizen, self).create(vals)
        return record

    def action_submit(self):
        for record in self:
            if record.state != 'draft':
                raise UserError("You can only submit a record in draft state.")
            record.state = 'submit'

    def action_approve(self):
        for record in self:
            if not record.kaizen_criteria:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'type': 'danger',
                        'message': _("Please set kaizen criteria"),
                    }
                }


            if record.state != 'submit':
                raise UserError("You can only approve a submitted record.")
            record.state = 'approved'


    def action_implement(self):
        for record in self:
            # if record.state != 'approved':
            #     raise UserError("You can only implement an approved record.")
            record.state = 'implemented'

    def action_verify(self):
        for record in self:
            # if record.state != 'implemented':
            #     raise UserError("You can only verify an implemented record.")
            record.state = 'verified'
            record.is_verified = True


    def action_open_payment_wizard(self):
        self.ensure_one()
        # if self.state != 'verified':
        #     raise UserError("You can only generate payment advice for a verified record.")
        c_record = self.env['kaizen.criteria'].search([('default_reward','=',True)])
        reward_amt = c_record.reward if  self.state != 'verified' else self.kaizen_criteria.reward

        template = self.env.ref('ks_kaizen.kaizen_payment_email_template', False)
        compose_form = self.env.ref('mail.email_compose_message_wizard_form', False)
        ctx = dict(
            default_model="kaizen.record",
            default_res_ids=self.ids,
            default_template_id=template.id,
            default_composition_mode='comment',
            default_email_layout_xmlid='mail.mail_notification_light',
            reward_amt=reward_amt
        )
        return {
            'name': _('Compose Email'),
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'mail.compose.message',
            'views': [(compose_form.id, 'form')],
            'view_id': compose_form.id,
            'target': 'new',
            'context': ctx,
        }

    def action_cancel(self):
        self.ensure_one()
        if self.state in ['approved', 'implemented', 'verified']:
            raise UserError("You cannot cancel an approved, implemented, or verified record.")
        self.state = 'cancel'

    def action_done(self):
        self.ensure_one()
        self.state = 'done'

    def action_reject(self):
        self.ensure_one()
        # Open the wizard for rejection reason
        if not self.kaizen_criteria:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'type': 'danger',
                    'message': _("Please set kaizen criteria"),
                }
            }

        return {
            'name': 'Reject Kaizen Record',
            'view_type': 'form',
            'view_mode': 'form',
            'res_model': 'kaizen.reject.wizard',
            'type': 'ir.actions.act_window',
            'target': 'new',
            'context': {
                'active_id': self.id,
            }
        }
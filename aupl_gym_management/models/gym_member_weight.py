from odoo import fields, models


class GymMemberWeight(models.Model):
    _name = 'gym.member.weight'
    _description = 'Gym Member Weight'
    _order = 'date desc, id desc'

    member_id = fields.Many2one('gym.member', required=True, ondelete='cascade', index=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    weight = fields.Float(string='Weight (kg)', digits=(5, 2), required=True, group_operator='avg')
    note = fields.Char()

    _sql_constraints = [
        ('weight_positive', 'CHECK(weight > 0)', 'The weight must be more than zero.'),
    ]

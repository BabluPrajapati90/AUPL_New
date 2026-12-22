from odoo import fields, models


class GymPlan(models.Model):
    _name = 'gym.plan'
    _description = 'Gym Membership Plan'
    _order = 'sequence, name'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    branch_ids = fields.Many2many(
        'gym.branch', string='Branches', domain="[('company_id', '=', company_id)]",
        help='Leave empty to offer the plan at all branches.')
    interval_number = fields.Integer(string='Duration', required=True, default=1)
    interval_type = fields.Selection(
        [('day', 'Days'), ('month', 'Months'), ('year', 'Years')], required=True, default='month')
    fee = fields.Monetary(required=True)
    admission_fee = fields.Monetary(help='Charged once, with the first membership of a member.')
    product_id = fields.Many2one(
        'product.product', string='Invoice Product', required=True, domain="[('type', '=', 'service')]",
        default=lambda self: self.env.ref('aupl_gym_management.product_gym_membership', raise_if_not_found=False))
    tax_ids = fields.Many2many(
        'account.tax', string='Taxes',
        domain="[('type_tax_use', '=', 'sale'), ('company_id', 'parent_of', company_id)]",
        help='Leave empty to invoice the fee without tax.')
    note = fields.Text()

    _sql_constraints = [
        ('interval_positive', 'CHECK(interval_number > 0)', 'The duration must be at least 1.'),
        ('fee_positive', 'CHECK(fee >= 0 AND admission_fee >= 0)', 'Fees cannot be negative.'),
    ]

    def _is_available_at(self, branch):
        self.ensure_one()
        return self.company_id == branch.company_id and (not self.branch_ids or branch in self.branch_ids)

from odoo import models, fields, api


class BonusDisbursalLine(models.Model):
    _name = 'bonus.disbursal.line'
    _description = 'Bonus Disbursal Line'

    disbursal_id = fields.Many2one('bonus.disbursal', string='Bonus Disbursal Reference')
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)

    bonus_amt = fields.Float('Bonus')
    adjustment = fields.Float(default=0)
    final_bonus_amt = fields.Float('Final Bonus', compute="_compute_final_bonus_amt")
    bonus_repayment_date = fields.Date(string='Bonus Repayment Date')
    state = fields.Selection(related='disbursal_id.state')
    group_by_emp_domain = fields.Char(default='[]')
    no_bonus_line = fields.Integer('No of Bonus Line', readonly=True)
    is_paid = fields.Boolean('Is Paid', readonly=True)

    @api.depends('adjustment')
    def _compute_final_bonus_amt(self):
        for rec in self:
            rec.final_bonus_amt = rec.bonus_amt + rec.adjustment


    def action_view_employee_bonus_line(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Bonus Lines',
            'res_model': 'employee.bonus.line',
            'domain': self.group_by_emp_domain,
            'view_mode': 'tree',
            'target': 'current',
        }
import ast

from odoo import models, fields, api
from odoo.exceptions import UserError


class EmployeeBonusLine(models.Model):
    _name = 'employee.bonus.line'
    _description = 'Employee Bonus Line'

    bonus_id = fields.Many2one('employee.bonus', string='Bonus Reference', ondelete='cascade')
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)

    bonus_amt = fields.Float('Bonus Amt')
    multiplier = fields.Float(default=1.0)
    gift_amt = fields.Float('Gift Amount', default=0.0)
    final_bonus = fields.Float(compute='_compute_final_bonus', store=True)
    roundoff_bonus_amt = fields.Float('Round-off Bonus', compute='_compute_final_bonus', store=True,
                                      help="Final bonus rounded to the nearest 50. Used in the bank sheets.")
    bonus_repayment_date = fields.Date(string='Bonus Repayment Date', related='bonus_id.bonus_repayment_date',
                                       store=True)
    state = fields.Selection(related='bonus_id.state')
    is_paid = fields.Boolean('Is Paid', readonly=True)
    salary_type = fields.Selection(related='employee_id.contract_id.salary_type')
    group_by_emp_domain = fields.Char(default='[]')
    structure_id = fields.Many2one(related='bonus_id.structure_id', store=True)

    @api.depends('multiplier', 'gift_amt', 'bonus_amt')
    def _compute_final_bonus(self):
        for line in self:
            line.final_bonus = line.bonus_amt * line.multiplier + line.gift_amt
            line.roundoff_bonus_amt = 50 * int((line.final_bonus + 25) / 50) if line.final_bonus else 0.0

    def action_view_employee_bonus_line(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Bonus Sub Lines',
            'res_model': 'employee.bonus.sub.line',
            'domain': self.group_by_emp_domain,
            'view_mode': 'tree',
            'target': 'new',
        }

    def action_mark_paid(self):
        for line in self:
            if line.is_paid:
                continue
            if line.state != 'confirmed':
                raise UserError("Only lines of a confirmed bonus record can be marked as paid.")
            line.is_paid = True
            sub_lines = self.env['employee.bonus.sub.line'].search(
                ast.literal_eval(line.group_by_emp_domain or '[]'))
            sub_lines.is_paid = True
            line.bonus_id.message_post(body="%s marked as paid." % line.employee_id.name)
            line.bonus_id._check_all_paid()


class EmployeeBonusSubLine(models.Model):
    _name = 'employee.bonus.sub.line'
    _description = 'Employee Bonus Sub Line'

    bonus_id = fields.Many2one('employee.bonus', string='Bonus Reference', ondelete='cascade')
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    attendance = fields.Float('Attendance')
    bonus_amt = fields.Float('Bonus Amt')
    bonus_repayment_date = fields.Date(string='Bonus Repayment Date', related='bonus_id.bonus_repayment_date')
    state = fields.Selection(related='bonus_id.state')
    is_paid = fields.Boolean('Is Paid', readonly=True)
    salary_type = fields.Selection(related='employee_id.contract_id.salary_type')
    payslip_id = fields.Many2one('hr.payslip', 'Payslip Ref.')
    monthly_salary = fields.Float('Monthly Salary')

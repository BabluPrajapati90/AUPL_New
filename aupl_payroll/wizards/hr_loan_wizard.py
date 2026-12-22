from odoo import api, models, fields
from datetime import datetime
from dateutil.relativedelta import relativedelta
from odoo.exceptions import ValidationError


class HrLoanWizard(models.TransientModel):
    _name = 'hr.loan.wizard'
    _description = 'Hr Loan Wizard'

    def _get_default_date(self):
        today = datetime.today()
        next_month = today + relativedelta(months=1)
        return next_month.replace(day=5)

    employee_ids = fields.Many2many('hr.employee', string="Employees")
    amount = fields.Float(string="Loan Amount")
    number_of_installments = fields.Integer(string="No Of Installments", default=1, help="Number of installments")
    payment_start_date = fields.Date(string="Payment Start Date", default=_get_default_date)
    disbursal_type = fields.Selection([('sal_adv_cash', 'Salary Advance Cash'), ('sal_adv_bank', 'Salary Advance Bank')])

    def generate_loans(self, approve=False):
        for rec in self.employee_ids:
            if rec:
                loan_rec = self.env['hr.loan'].create({
                    'employee_id': rec.id,
                    'payment_date': self.payment_start_date,
                    'installment': self.number_of_installments,
                    'loan_amount': self.amount,
                    'disbursal_type': self.disbursal_type
                })
                if approve:
                    loan_rec.action_compute_installment()
                    loan_rec.action_submit()
                    loan_rec.action_approve()

    def generate_draft_loans(self):
        if not self.amount:
            raise ValidationError("Amount must be greater than 0")
        self.generate_loans()

    def generate_and_approve(self):
        if not self.amount:
            raise ValidationError("Amount must be greater than 0")
        self.generate_loans(approve=True)

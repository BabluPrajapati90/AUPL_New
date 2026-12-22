from dateutil.relativedelta import relativedelta

from odoo import models, fields, api
from odoo.exceptions import UserError


class SecurityRepayment(models.Model):
    _name = 'security.repayment'
    _description = 'Security Repayment'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, index=True, default='New')
    repayment_date = fields.Date(string='Repayment Date', required=True)
    date_from = fields.Date(string='Date From', required=True, help="Please select whole year date range")
    date_to = fields.Date(string='Date To', required=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('paid', 'Paid'),
        ('cancel', 'Cancelled')
    ], string='Status', default='draft', tracking=True)
    cumulative_line_ids = fields.One2many('cumulative.security.line', 'repayment_id', string='Cumulative Security Line ids')
    security_line_ids = fields.One2many('security.repayment.line', 'repayment_id', string='Security Line ids')

    total_security_amount = fields.Float(compute='_compute_total_amount', string='Total Security Amount', store=True)
    total_cumulative_amount = fields.Float(compute='_compute_total_amount', string='Total Cumulative Amount', store=True)

    balance_amount = fields.Float(string="Balance Amount", store=True,
                                  compute='_compute_total_amount')
    total_paid_amount = fields.Float(string="Total Paid Amount", store=True,
                                     compute='_compute_total_amount')
    structure_id = fields.Many2one('hr.payroll.structure', 'Salary Structure', required=True)
    bank_id = fields.Many2one(
        'res.partner.bank',
        domain=lambda self: [('id', 'in', self._get_allowed_banks())]
    )
    @api.model
    def _get_allowed_banks(self):
        # Get the current company
        company = self.env.company
        # Get the partner associated with the current company
        partner_banks = company.partner_id.bank_ids
        # Return a list of bank IDs
        return partner_banks.ids if partner_banks else []

    @api.onchange('date_from')
    def _onchange_date_from(self):
        if self.date_from:
            next_year = self.date_from + relativedelta(months=12)
            last_day_of_month = next_year.replace(day=1) - relativedelta(days=1)
            self.date_to = last_day_of_month

    @api.depends('security_line_ids.security_amt','cumulative_line_ids.security_amt')
    def _compute_total_amount(self):
        for record in self:
            record.total_security_amount = sum(line.security_amt for line in record.security_line_ids)
            record.total_cumulative_amount = sum(line.security_amt for line in record.cumulative_line_ids)
            record.total_paid_amount = sum(
                line.security_amt if line.is_paid else 0.0 for line in record.cumulative_line_ids
            )
            record.balance_amount = record.total_cumulative_amount - record.total_paid_amount

    def action_confirm(self):
        self.name = self.env['ir.sequence'].next_by_code('security.repayment')
        self.state = 'confirmed'

    def action_cancel(self):
        self.state = 'cancel'

    def load_employees(self):
        self.security_line_ids.unlink()
        self.cumulative_line_ids.unlink()

        # consider only payslip in waiting done and paid, but I doubt waiting.
        payslips = self.env['hr.payslip'].search([
            ('date_from', '>=', self.date_from),
            ('date_to', '<=', self.date_to),
            ('struct_id', '=', self.structure_id.id),
            ('state', 'not in', ['draft','cancel'])
        ])
        payslips_with_security = payslips.filtered(lambda slip: slip.contract_id.security)
        payslip_array = list()
        employee_mapping = {}
        for payslip in payslips_with_security:
            security_amount = payslip.contract_id.security
            payslip_array.append((0, 0, {
                'employee_id': payslip.employee_id.id,
                'repayment_id': self.id,
                'payslip_id': payslip.id,
                'repayment_date': self.repayment_date,
                'security_amt': security_amount
            }))
            if payslip.employee_id.id not in employee_mapping:
                employee_mapping[payslip.employee_id.id] = {
                    'security_amt': security_amount,
                    'employee_id': payslip.employee_id.id,
                }
            else:
                employee_mapping[payslip.employee_id.id]['security_amt'] += security_amount
        if payslip_array:
            self.write({'security_line_ids': payslip_array})
        if employee_mapping:
            for emp_id, values in employee_mapping.items():
                self.cumulative_line_ids.create({
                    'repayment_id': self.id,
                    'employee_id': emp_id,
                    'security_amt': values['security_amt'],
                    'repayment_date': self.repayment_date,
                })
        return True

    def action_mark_as_paid(self):
        """Reset to Draft bonus record."""
        for record in self:
            if record.state == 'paid':
                raise UserError("The bonus record is already in Paid state.")
            record.state = 'paid'
            record.cumulative_line_ids.is_paid = True

    def generate_advice_excel(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/security_repayment/download?repayment_ids={self.ids}',
            'target': 'new',
        }

    def generate_yes_bank_excel(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/yes_bank_security_repayment/download?repayment_ids={self.ids}',
            'target': 'new',
        }

    def action_print_advance_sheet(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/no_bank_security_repayment/download?repayment_ids={self.ids}',
            'target': 'new',
        }


class CumulativeSecurityLine(models.Model):
    _name = 'cumulative.security.line'
    _description = 'Cumulative Security Line'

    repayment_id = fields.Many2one('security.repayment', string='Repayment Reference', required=True,
                                   ondelete='cascade')
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    security_amt = fields.Float(string='Security Refund Amount')
    repayment_date = fields.Date(string='Security Refund Date', related='repayment_id.repayment_date', store=True)
    state = fields.Selection(related='repayment_id.state', store=True)
    is_paid = fields.Boolean('Paid', readonly=True)

class SecurityRepaymentLine(models.Model):
    _name = 'security.repayment.line'
    _description = 'Security Repayment Line'

    repayment_id = fields.Many2one('security.repayment', string='Repayment Reference', required=True,
                                   ondelete='cascade')
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True)
    payslip_id = fields.Many2one('hr.payslip', string='Payslip Ref.', required=True)
    payslip_state = fields.Selection(related="payslip_id.state", string='Payslip Status')
    security_amt = fields.Float(string='Security Refund Amount')
    repayment_date = fields.Date(string='Security Refund Date', related='repayment_id.repayment_date', store=True)
    state = fields.Selection(related='repayment_id.state' ,store=True)
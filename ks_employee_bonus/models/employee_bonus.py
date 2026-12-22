from datetime import date

from markupsafe import Markup

from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
from odoo.osv import expression


class EmployeeBonus(models.Model):
    _name = 'employee.bonus'
    _description = 'Employee Bonus'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    @api.model
    def _default_from_date(self):
        today = date.today()
        year = today.year if today.month >= 11 else today.year - 1
        return date(year, 11, 1)

    @api.model
    def _default_to_date(self):
        return date(self._default_from_date().year + 1, 10, 31)

    @api.model
    def _default_bank(self):
        banks = self.env.company.partner_id.bank_ids
        return banks[:1].id if banks else False

    name = fields.Char(default='New', required=True)
    from_date = fields.Date(required=True, default=_default_from_date, tracking=True)
    to_date = fields.Date(required=True, default=_default_to_date, tracking=True)
    create_date = fields.Date(default=fields.Datetime.now, readonly=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('paid', 'Paid'),
        ('cancel', 'Cancelled')
    ], default='draft', tracking=True)
    employee_list = fields.One2many('employee.bonus.line', 'bonus_id', string='Employee List')
    total_final_bonus = fields.Float(compute='_compute_total_final_bonus', string='Total Final Bonus', store=True)
    number_of_employees = fields.Integer(compute='_compute_number_of_employees', string='Number of Employees',
                                         store=True)
    bonus_repayment_date = fields.Date(string='Bonus Repayment Date', tracking=True)
    employee_type = fields.Selection([('staff', 'Staff'), ('labour', 'Labour')], string="Employee Type",
                                     tracking=True)
    sub_bonus_line = fields.One2many('employee.bonus.sub.line', 'bonus_id', 'Sub Bonus Line')
    structure_id = fields.Many2one('hr.payroll.structure', 'Salary Structure', tracking=True)
    include_archived_employee = fields.Boolean('Include Archived Employees', default=False, tracking=True,
                                               help="Include payslips of archived employees in the computation.")
    employee_tag_ids = fields.Many2many('hr.employee.category', string='Employee Tags', tracking=True,
                                        help="Compute bonus only for employees having these tags.")
    bank_id = fields.Many2one('res.partner.bank', string='Company Bank', default=_default_bank,
                              domain=lambda self: [('id', 'in', self.env.company.partner_id.bank_ids.ids)],
                              help="Company bank account used to decide the transaction type in the HDFC sheet.")
    expected_employee_count = fields.Integer('Employees in Filter', readonly=True, default=0,
                                             help="Live count of employees matching the current filters. "
                                                  "Updated on filter change while the record is in draft.")
    duplicate_filter_warning = fields.Char(compute='_compute_existing_records')
    existing_records_info = fields.Html(compute='_compute_existing_records')

    @api.onchange('from_date', 'to_date', 'structure_id', 'employee_type', 'employee_tag_ids',
                  'include_archived_employee')
    def _onchange_filters_employee_count(self):
        for record in self:
            if record.state != 'draft' or not record.from_date or not record.to_date \
                    or record.from_date > record.to_date:
                record.expected_employee_count = 0
                continue
            payslips = self.env['hr.payslip'].search(record._get_payslip_domain())
            record.expected_employee_count = len(payslips.mapped('employee_id'))

    @api.depends('from_date', 'to_date', 'structure_id', 'employee_type', 'employee_tag_ids',
                 'include_archived_employee')
    def _compute_existing_records(self):
        for record in self:
            record.duplicate_filter_warning = False
            record.existing_records_info = False
            if not record.from_date or not record.to_date:
                continue
            others = self.search([
                ('id', '!=', record._origin.id or 0),
                ('from_date', '=', record.from_date),
                ('to_date', '=', record.to_date),
                ('state', '!=', 'cancel'),
            ])
            if not others:
                continue
            bullets = []
            for other in others:
                filters = ['Structure: %s' % (other.structure_id.name or 'All'),
                           'Type: %s' % (other.employee_type or 'All'),
                           'Tags: %s' % (', '.join(other.employee_tag_ids.mapped('name')) or 'All'),
                           'Archived: %s' % ('Included' if other.include_archived_employee else 'Excluded')]
                bullets.append(Markup('<li><strong>%s</strong> (%s) — %s</li>') % (
                    other.name, other.state, ', '.join(filters)))
                if other.structure_id == record.structure_id \
                        and other.employee_type == record.employee_type \
                        and set(other.employee_tag_ids.ids) == set(record.employee_tag_ids.ids) \
                        and other.include_archived_employee == record.include_archived_employee:
                    record.duplicate_filter_warning = (
                        'A bonus record (%s) with the same period and identical filters already exists.'
                        % other.name)
            record.existing_records_info = Markup(
                '<span>Existing bonus records for this period:</span><ul>%s</ul>') % Markup().join(bullets)

    @api.constrains('from_date', 'to_date')
    def _check_dates(self):
        for record in self:
            if record.from_date > record.to_date:
                raise ValidationError("From date must be before To date.")

    @api.depends('employee_list.final_bonus')
    def _compute_total_final_bonus(self):
        for record in self:
            record.total_final_bonus = sum(line.final_bonus for line in record.employee_list)

    @api.depends('employee_list')
    def _compute_number_of_employees(self):
        for record in self:
            record.number_of_employees = len(record.employee_list)

    def unlink(self):
        for record in self:
            if record.state not in ('draft', 'cancel'):
                raise UserError(
                    "Only draft or cancelled bonus records can be deleted. "
                    "Cancel the record first.")
        return super().unlink()

    def _get_payslip_domain(self):
        domain = [('date_from', '>=', self.from_date),
                  ('date_to', '<=', self.to_date),
                  ('state', 'in', ['done', 'paid'])]
        if self.structure_id:
            domain = expression.AND([
                domain,
                [('struct_id', '=', self.structure_id.id)],
            ])
        if self.employee_type:
            domain = expression.AND([
                domain,
                [('employee_id.aupl_employee_type', '=', self.employee_type)],
            ])
        if self.employee_tag_ids:
            domain = expression.AND([
                domain,
                [('employee_id.category_ids', 'in', self.employee_tag_ids.ids)],
            ])
        if not self.include_archived_employee:
            domain = expression.AND([
                domain,
                [('employee_id.active', '=', True)],
            ])
        return domain

    def action_compute(self):
        """Compute the bonus record."""
        self.ensure_one()

        # Clear existing bonus lines before recalculating
        self.employee_list.unlink()
        self.sub_bonus_line.unlink()
        payslips = self.env['hr.payslip'].search(self._get_payslip_domain())
        if not payslips:
            raise ValidationError('No Payslip found between period %s to %s' % (
                self.from_date.strftime("%d/%m/%Y"), self.to_date.strftime("%d/%m/%Y")))

        sub_bonus_line = []
        for payslip in payslips:
            contract = payslip.contract_id
            salary_type = contract.salary_type
            attendance = payslip.adjusted_days or payslip.total_days or 0

            # Basic salary from the payslip itself (historically correct even
            # when the contract rate changed mid-period): gross minus overtime
            gross = sum(payslip.line_ids.filtered(lambda slip: slip.code == 'GROSS').mapped('amount'))
            overtime = sum(payslip.line_ids.filtered(lambda slip: slip.code == 'OVRTM').mapped('amount'))
            base_salary = gross - overtime
            # For CTC contracts the bonus is already deducted on the payslip (BONUS rule,
            # stored as a negative deduction); otherwise compute it from the basic salary.
            if salary_type == 'ctc':
                bonus_amt = abs(sum(payslip.line_ids.filtered(lambda slip: slip.code == 'BONUS').mapped('amount')))
            else:
                bonus_amt = round(base_salary * 0.0417)
            # Prepare the values for the bonus line
            vals = {
                'bonus_id': self.id,
                'employee_id': payslip.employee_id.id,
                'attendance': attendance,
                'bonus_amt': bonus_amt,
                'payslip_id': payslip.id,
                'monthly_salary': base_salary
            }
            sub_bonus_line.append((0, 0, vals))

        # Create bonus lines in one go for better performance
        if sub_bonus_line:
            self.write({'sub_bonus_line': sub_bonus_line})

        bonus_line = []
        employee_bonus_mapping = {}
        for line in self.sub_bonus_line:
            if line.employee_id.id not in employee_bonus_mapping:
                employee_bonus_mapping[line.employee_id.id] = {
                    'bonus_amt': line.bonus_amt,
                    'employee_id': line.employee_id.id,
                    'line_ids': [line.id]
                }
            else:
                employee_bonus_mapping[line.employee_id.id]['bonus_amt'] += line.bonus_amt
                employee_bonus_mapping[line.employee_id.id]['line_ids'].append(line.id)

            # Create merged bonus lines
        for emp_id, values in employee_bonus_mapping.items():
            vals = {
                'bonus_id': self.id,
                'employee_id': emp_id,
                'bonus_amt': values['bonus_amt'],
                'group_by_emp_domain': f"""[('id','in',{values['line_ids']})]""",
            }
            bonus_line.append((0, 0, vals))
        if bonus_line:
            self.write({'employee_list': bonus_line})

        self.message_post(body="Bonus recomputed: %s employees, total final bonus %s." % (
            self.number_of_employees, self.total_final_bonus))
        return True

    def action_confirm(self):
        """Confirm the bonus record."""
        for record in self:
            if record.state == 'confirmed':
                raise UserError("The bonus record is already confirmed.")

            record.name = self.env['ir.sequence'].next_by_code('employee.bonus.seq')
            record.state = 'confirmed'

    def action_cancel(self):
        """Cancel the bonus record."""
        for record in self:
            if record.state == 'cancel':
                raise UserError("The bonus record is already in Cancelled state.")
            record.state = 'cancel'
            record.employee_list.is_paid = False
            record.sub_bonus_line.is_paid = False

    def action_reset(self):
        """Reset to Draft bonus record."""
        for record in self:
            if record.state == 'draft':
                raise UserError("The bonus record is already in Draft state.")
            record.state = 'draft'

    def action_mark_all_paid(self):
        """Mark every employee line as paid and move the record to Paid."""
        for record in self:
            if record.state != 'confirmed':
                raise UserError("Only a confirmed bonus record can be marked as paid.")
            record.employee_list.is_paid = True
            record.sub_bonus_line.is_paid = True
            record.state = 'paid'
            record.message_post(body="All employees marked as paid.")

    def _check_all_paid(self):
        """Move the record to Paid once every employee line is paid."""
        for record in self:
            if record.state == 'confirmed' and record.employee_list \
                    and all(line.is_paid for line in record.employee_list):
                record.state = 'paid'
                record.message_post(body="All employees marked as paid.")

    def action_view_cumulative_lines(self):
        """Open all cumulative bonus lines of this record (supports export/import)."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Cumulative Bonus Lines',
            'res_model': 'employee.bonus.line',
            'domain': [('bonus_id', '=', self.id)],
            'view_mode': 'tree',
            'target': 'current',
        }

    def generate_hdfc_excel(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/bonus_hdfc_excel/download?bonus_ids={self.ids}',
            'target': 'new',
        }

    def generate_yes_bank_excel(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/bonus_yes_bank_excel/download?bonus_ids={self.ids}',
            'target': 'new',
        }

    def generate_monthly_report(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/bonus_monthly_report/download?bonus_ids={self.ids}',
            'target': 'new',
        }

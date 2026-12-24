import ast

from odoo import models, fields, api
from odoo.exceptions import UserError



class BonusDisbursal(models.Model):
    _name = 'bonus.disbursal'
    _description = 'Bonus Disbursal'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(default='New', required=True)
    bonus_repayment_date = fields.Date(string='Bonus Repayment Date', required=True)
    bonus_line_ids = fields.One2many('bonus.disbursal.line', 'disbursal_id', string='Bonus Lines')
    total_amount = fields.Float(compute='_compute_total_amount', string='Total Amount', store=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('cancel', 'Cancelled'),
        ('paid','Paid')
    ], default='draft', tracking=True)
    move_ids = fields.One2many('account.move', 'disbursal_id')
    account_move_count = fields.Integer(string='Account Move Count', compute='_compute_account_move_count')
    is_journal_created = fields.Boolean(default=False)
    bank_id = fields.Many2one(
        'res.partner.bank',
        string='Bank',
        domain=lambda self: [('id', 'in', self._get_allowed_banks())]
    )
    structure_id = fields.Many2one('hr.payroll.structure', 'Salary Structure', required=True)


    @api.model
    def _get_allowed_banks(self):
        # Get the current company
        company = self.env.company
        # Get the partner associated with the current company
        partner_banks = company.partner_id.bank_ids
        # Return a list of bank IDs
        return partner_banks.ids if partner_banks else []

    @api.depends('move_ids')
    def _compute_account_move_count(self):
        for record in self:
            record.account_move_count = len(record.move_ids)

    @api.depends('bonus_line_ids.final_bonus_amt')
    def _compute_total_amount(self):
        for record in self:
            record.total_amount = sum(line.final_bonus_amt for line in record.bonus_line_ids)

    def action_compute_bonus_lines(self):
        self.bonus_line_ids.unlink()  # Clear existing lines
        bonus_lines = self.env['employee.bonus.line'].search([
            ('bonus_repayment_date', '!=', False),  # Ensure repayment date is set
            ('is_paid', '=', False),
            ('structure_id','=',self.structure_id.id)
        ])

        employee_bonus_mapping = {}
        filtered_lines = bonus_lines.filtered(
                lambda l: l.bonus_repayment_date.month == self.bonus_repayment_date.month and l.bonus_repayment_date.year == self.bonus_repayment_date.year)
        if not filtered_lines:
            raise UserError("No unpaid bonus line found for selected month.")

        for line in filtered_lines:
            # Check if the month and year match the repayment date

            if line.employee_id.id not in employee_bonus_mapping:
                employee_bonus_mapping[line.employee_id.id] = {
                    'final_bonus': line.final_bonus,
                    'employee_id': line.employee_id.id,
                    'line_ids': [line.id]
                }
            else:
                employee_bonus_mapping[line.employee_id.id]['final_bonus'] += line.final_bonus
                employee_bonus_mapping[line.employee_id.id]['line_ids'].append(line.id)

        # Create merged bonus lines
        for emp_id, values in employee_bonus_mapping.items():
            self.bonus_line_ids.create({
                'disbursal_id': self.id,
                'employee_id': emp_id,
                'bonus_amt': values['final_bonus'],
                'bonus_repayment_date': self.bonus_repayment_date,
                'group_by_emp_domain': f"""[('id','in',{values['line_ids']})]""",
                'no_bonus_line': len(values['line_ids'])
            })

        return True


    def action_confirm(self):
        """Confirm the bonus record."""
        for record in self:
            if record.state == 'confirmed':
                raise UserError("The bonus record is already confirmed.")

            record.name = self.env['ir.sequence'].next_by_code('bonus.disbursal')
            record.state = 'confirmed'

    def action_cancel(self):
        """Cancel the bonus record."""
        for record in self:
            if record.state == 'cancel':
                raise UserError("The bonus record is already in Cancelled state.")
            record.state = 'cancel'
            for move_id in self.move_ids.filtered(lambda move: move.state in ['draft','posted']):
                move_id.button_cancel()

    def action_reset(self):
        """Reset to Draft bonus record."""
        for record in self:
            if record.state == 'draft':
                raise UserError("The bonus record is already in Draft state.")
            record.state = 'draft'
            record.is_journal_created = False
    
    def action_mark_as_paid(self):
        """Reset to Draft bonus record."""
        for record in self:
            if record.state == 'paid':
                raise UserError("The bonus record is already in Paid state.")
            record.state = 'paid'
            # record.bonus_line_ids.is_paid = True
            bonus_line_obj = self.env['employee.bonus.line']
            bonus_sub_line_obj = self.env['employee.bonus.sub.line']
            for line in record.bonus_line_ids:
                line.is_paid = True
                for bonus_line in bonus_line_obj.search(ast.literal_eval(line.group_by_emp_domain)):
                    bonus_line.is_paid = True
                    bonus_sub_line_obj.search(ast.literal_eval(bonus_line.group_by_emp_domain)).is_paid = True



    def action_open_journal_entry(self):
        moves = self.env['account.move'].search([('disbursal_id', '=', self.id)])
        action = {
            'name': 'Account Moves',
            'view_type': 'form',
            'view_mode': 'form',
            'res_model': 'account.move',
            'res_id': moves.ids[0] if len(moves.ids) == 1 else False,
            'type': 'ir.actions.act_window',
        }
        if len(moves.ids) > 1:
            action['view_mode'] = 'tree,form'
            action['view_mode'] = 'tree'
            action['domain'] = [('id', 'in', moves.ids)]

        return action

    def action_create_expense_entry(self):
        # Ensure at least one record is being processed
        self.ensure_one()

        # Get the default values from configuration
        journal = self.env['ir.config_parameter'].sudo().get_param('ks_employee_bonus.bonus_journal_id')
        expense_account = self.env['ir.config_parameter'].sudo().get_param('ks_employee_bonus.bonus_expense_id')
        bonus_partner_id = self.env['ir.config_parameter'].sudo().get_param('ks_employee_bonus.bonus_partner_id')
        payable_account = self.env['res.partner'].browse(int(bonus_partner_id)).property_account_payable_id

        if not journal or not expense_account:
            raise UserError(
                "Please configure the Default Bonus Journal and Default Bonus Expense Account in settings.")

        # Create the journal entry
        journal_entry = self.env['account.move'].create({
            'journal_id': int(journal),  # Convert to int
            'date': fields.Date.today(),
            'ref': 'Bonus Payment - ' + self.name ,
            'disbursal_id' : self.id,
        })
        bonus_disbursal_line = []
        line_sum = 0
        for line in self.bonus_line_ids:
            line_sum += line.final_bonus_amt

        if line_sum:
            bonus_disbursal_line.append((0, 0, {
                'name': 'Bonus Payment - ' + self.name ,
                'account_id': int(expense_account),
                'debit': line_sum,
                'credit': 0.0,
                'move_id': journal_entry.id
            }))
            bonus_disbursal_line.append((0, 0, {
                'name': 'Bonus - Balance' ,
                'partner_id': int(bonus_partner_id),
                'account_id': payable_account.id,
                'debit': 0.0,  # Assuming you have an `amount` field
                'credit': line_sum,
                'move_id': journal_entry.id
            }))
            journal_entry.write({'line_ids': bonus_disbursal_line})

        self.is_journal_created = True


    def generate_advice_excel(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/bonus_excel/download?bonus_disbursal_ids={self.ids}',
            'target': 'new',
        }

    def generate_yes_bank_excel(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/yes_bank_excel_bonus/download?bonus_disbursal_ids={self.ids}',
            'target': 'new',
        }

    def action_print_advance_sheet(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/advance_sheet_bonus/download?bonus_disbursal_ids={self.ids}',
            'target': 'new',
        }
        

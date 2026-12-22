from collections import defaultdict
from email.policy import default

import pytz
from markupsafe import Markup

from odoo import api, models, fields, _

from datetime import datetime, date, time, timedelta
from dateutil.relativedelta import relativedelta
from odoo.exceptions import UserError

from odoo.tools import format_date
from odoo.osv import expression


class HrPayslipEmployees(models.TransientModel):
    _inherit = 'hr.payslip.employees'

    department_ids = fields.Many2many('hr.department', string="Departments")
    structure_type_id = fields.Many2one('hr.payroll.structure.type', string='Salary Structure Type')
    structure_id_domain = fields.Char(default='[]')
    category_ids = fields.Many2many( 'hr.employee.category', string='Tags')
    aupl_employee_type = fields.Selection([('staff', 'Staff'), ('labour', 'Labour')], string="Aupl Employee Type")
    salary_mode = fields.Selection([('bank', 'Bank'),('cash', 'Cash')],'Salary Mode')
    employee_count = fields.Integer('Employee Count', compute="compute_employee_count")
    warning_msg = fields.Html(compute="_compute_employee_ids", store=True)

    @api.depends('employee_ids')
    def compute_employee_count(self):
        for rec in self:
            rec.employee_count = len(rec.employee_ids)

    def _get_available_contracts_domain(self):
        if self.env.user.user_has_groups('aupl_payroll.show_payroll_details'):
            return [('contract_ids.state', 'in', ('open', 'close')), ('company_id', '=', self.env.company.id)]
        else:
            return [('contract_ids.state', 'in', ('open', 'close')), ('company_id', '=', self.env.company.id),
                    ('aupl_employee_type', '=', 'labour')]

    @api.depends('department_ids','structure_type_id','category_ids','aupl_employee_type','salary_mode')
    def _compute_employee_ids(self):
        for wizard in self:
            domain = wizard._get_available_contracts_domain()
            if wizard.department_ids:
                domain = expression.AND([
                    domain,
                    [('department_id', 'child_of', wizard.department_ids.ids)]
                ])
            if wizard.structure_type_id:
                wizard.structure_id_domain = f"[('type_id','=',{wizard.structure_type_id.id})]"
                domain = expression.AND([
                    domain,
                    [('contract_ids.structure_type_id', '=', wizard.structure_type_id.id)]
                ])
                if wizard.structure_type_id.struct_ids:
                    wizard.structure_id = wizard.structure_type_id.struct_ids[0]
            if wizard.category_ids:
                domain = expression.AND([
                    domain,
                    [('category_ids', 'in', wizard.category_ids.ids)]
                ])
            if wizard.aupl_employee_type:
                domain = expression.AND([
                    domain,
                    [('aupl_employee_type', '=', wizard.aupl_employee_type)]
                ])
            if wizard.salary_mode:
                domain = expression.AND([
                    domain,
                    [('contract_id.salary_mode', '=', wizard.salary_mode)]
                ])
            wizard.employee_ids = self.env['hr.employee'].search(domain)

            payslip_run = self.env['hr.payslip.run'].browse(self.env.context.get('active_id'))
            existing_payslip_employees = self.env['hr.payslip'].search([
                ('date_from', '<=', payslip_run.date_end),
                ('date_to', '>=', payslip_run.date_start),
                ('employee_id', 'in', wizard.employee_ids.ids),
                ('state', '!=', 'cancel')
            ]).mapped('employee_id')
            emp_ids = wizard.employee_ids._origin - existing_payslip_employees
            if wizard.employee_ids._origin :

                wizard.employee_ids = emp_ids
                warning_msg = Markup(f"<h6>Following employees already have payslip in between {payslip_run.date_start.strftime('%d/%m/%Y')} - {payslip_run.date_end.strftime('%d/%m/%Y')}</h6><ul><li>")
                warning_msg += Markup("</li><li>".join(emp.display_name for emp in existing_payslip_employees))
                warning_msg += Markup("</li></ul>")
                wizard.warning_msg = warning_msg
            else:

                wizard.warning_msg = ''

    def compute_sheet(self):
        self.ensure_one()
        if not self.env.context.get('active_id'):
            from_date = fields.Date.to_date(self.env.context.get('default_date_start'))
            end_date = fields.Date.to_date(self.env.context.get('default_date_end'))
            today = fields.date.today()
            first_day = today + relativedelta(day=1)
            last_day = today + relativedelta(day=31)
            if from_date == first_day and end_date == last_day:
                batch_name = from_date.strftime('%B %Y')
            else:
                batch_name = _('From %s to %s', format_date(self.env, from_date), format_date(self.env, end_date))
            payslip_run = self.env['hr.payslip.run'].create({
                'name': batch_name,
                'date_start': from_date,
                'date_end': end_date,
            })
        else:
            payslip_run = self.env['hr.payslip.run'].browse(self.env.context.get('active_id'))
            payslip_run.department_ids = [(6, 0, self.department_ids.ids)]
        wrn_msg = self.warning_msg
        employees = self.with_context(active_test=False).employee_ids
        if not employees:
            raise UserError(_("You must select employee(s) to generate payslip(s)."))

        # Prevent a payslip_run from having multiple payslips for the same employee
        employees -= payslip_run.slip_ids.employee_id
        success_result = {
            'type': 'ir.actions.act_window',
            'res_model': 'hr.payslip.run',
            'views': [[False, 'form']],
            'res_id': payslip_run.id,
        }
        if not employees:
            return success_result

        payslips = self.env['hr.payslip']
        Payslip = self.env['hr.payslip']

        contracts = employees._get_contracts(
            payslip_run.date_start, payslip_run.date_end, states=['open', 'close']
        ).filtered(lambda c: c.active)
        contracts.generate_work_entries(payslip_run.date_start, payslip_run.date_end)
        work_entries = self.env['hr.work.entry'].search([
            ('date_start', '<=', payslip_run.date_end + relativedelta(days=1)),
            ('date_stop', '>=', payslip_run.date_start + relativedelta(days=-1)),
            ('employee_id', 'in', employees.ids),
        ])
        for slip in payslip_run.slip_ids:
            slip_tz = pytz.timezone(slip.contract_id.resource_calendar_id.tz)
            utc = pytz.timezone('UTC')
            date_from = slip_tz.localize(datetime.combine(slip.date_from, time.min)).astimezone(utc).replace(
                tzinfo=None)
            date_to = slip_tz.localize(datetime.combine(slip.date_to, time.max)).astimezone(utc).replace(tzinfo=None)
            payslip_work_entries = work_entries.filtered_domain([
                ('contract_id', '=', slip.contract_id.id),
                ('date_stop', '<=', date_to),
                ('date_start', '>=', date_from),
            ])
            payslip_work_entries._check_undefined_slots(slip.date_from, slip.date_to)

        # commented these lines of code because warning not required while generate payslip
        # Inherited the model and override this method, then commented out the lines.
        # if (self.structure_id.type_id.default_struct_id == self.structure_id):
        #     work_entries = work_entries.filtered(lambda work_entry: work_entry.state != 'validated')
        #     if work_entries._check_if_error():
        #         work_entries_by_contract = defaultdict(lambda: self.env['hr.work.entry'])
        #
        #         for work_entry in work_entries.filtered(lambda w: w.state == 'conflict'):
        #             work_entries_by_contract[work_entry.contract_id] |= work_entry
        #
        #         for contract, work_entries in work_entries_by_contract.items():
        #             conflicts = work_entries._to_intervals()
        #             time_intervals_str = "\n - ".join(
        #                 ['', *["%s -> %s (%s)" % (s[0], s[1], s[2].employee_id.name) for s in conflicts._items]])
        #         return {
        #             'type': 'ir.actions.client',
        #             'tag': 'display_notification',
        #             'params': {
        #                 'title': _('Some work entries could not be validated.'),
        #                 'message': _('Time intervals to look for:%s', time_intervals_str),
        #                 'sticky': False,
        #             }
        #         }
        all_ot_lines = self.env['salary.ot.calculation'].search([('date','>=',payslip_run.date_start),('date','<=',payslip_run.date_end)])
        employee_workdays = defaultdict(float)
        for line in all_ot_lines:
            employee_workdays[line.employee_id.id] += line.attendance_count
        emp_with_no_ot_line = []
        default_values = Payslip.default_get(Payslip.fields_get())
        payslips_vals = []
        for contract in self._filter_contracts(contracts):
            values = dict(default_values, **{
                'name': _('New Payslip'),
                'employee_id': contract.employee_id.id,
                'payslip_run_id': payslip_run.id,
                'date_from': payslip_run.date_start,
                'date_to': payslip_run.date_end,
                'contract_id': contract.id,
                'struct_id': self.structure_id.id or contract.structure_type_id.default_struct_id.id,
            })
            working_days = employee_workdays.get(contract.employee_id.id, False)
            if not working_days:
                emp_with_no_ot_line.append(contract.employee_id)
            payslips_vals.append(values)
        payslips = Payslip.with_context(tracking_disable=True).create(payslips_vals)
        payslips._compute_name()
        payslips.compute_sheet()
        payslip_run.state = 'verify'

        if emp_with_no_ot_line:
            msg = "<h5 class='text text-warning'>Payslips have been created with zero working days for the following employees:</h5><ol>"
            msg += "</li>".join("<li>" + employee.display_name for employee in emp_with_no_ot_line)
            msg += "</ol>"
            payslip_run.message_post(body=Markup(msg))
        if wrn_msg:
            payslip_run.message_post(body=wrn_msg)
        return success_result


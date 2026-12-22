from odoo import fields, models, tools
from psycopg2 import sql


class HrPayrollReport(models.Model):
    _inherit = 'hr.payroll.report'

    aupl_employee_type = fields.Selection([
        ('staff', 'Staff'),
        ('labour', 'Labour'),
    ], string='Aupl Employee Type', readonly=True)

    def _select(self, additional_rules):
        select_str = super()._select(additional_rules)
        select_str += """,
                e.aupl_employee_type as aupl_employee_type"""
        return select_str

    def _group_by(self, additional_rules):
        group_by_str = super()._group_by(additional_rules)
        group_by_str += """,
                e.aupl_employee_type"""
        return group_by_str

    def init(self):
        # Need to fully rebuild the view so call the inherited init logic
        additional_rules = self.env['hr.salary.rule'].sudo().search([('appears_on_payroll_report', '=', True)])
        query = """
        %s
        %s
        %s""" % (self._select(additional_rules), self._from(additional_rules), self._group_by(additional_rules))
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            sql.SQL("CREATE or REPLACE VIEW {} as ({})").format(
                sql.Identifier(self._table),
                sql.SQL(query)))

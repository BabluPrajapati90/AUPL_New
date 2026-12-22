# -*- coding: utf-8 -*-

from odoo import models, fields, api
from datetime import datetime


class DisciplineType(models.Model):
    _name = 'discipline.type'
    _description = 'Discipline Type'

    name = fields.Char('Name', required=True)
    code = fields.Char('Code', required=True)
    hide_com_benefit = fields.Boolean('Hide Benefits', default=True)
    hide_com_loss = fields.Boolean('Hide Loss', default=True)
    hide_action_taken = fields.Boolean('Hide Action Taken', default=True)


class Discipline(models.Model):
    _name = 'discipline.record'
    _description = 'Discipline Record'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    document_type_id = fields.Many2one('discipline.type', string='Document Type', required=True,tracking=True)
    name = fields.Char(string='Discipline Record', readonly=True, copy=False, default=lambda x: 'New')
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True, tracking=True)
    by_emp_id = fields.Many2one('hr.employee', string='Reported By', required=True, tracking=True)
    detail = fields.Html(string='Details')
    benefit_to_company = fields.Html(string='Benefits to Company')
    loss_to_company = fields.Html(string='Loss to Company')
    action_taken = fields.Html(string='Action Taken')
    date = fields.Date(string='Date', default=fields.Date.today)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirm', 'Confirmed'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
        ('cancel', 'Cancelled'),
    ], default='draft', string='Status', tracking=True)
    department_id = fields.Many2one(related='employee_id.department_id', string='Department', store=True)
    job_position_id = fields.Many2one(related='employee_id.job_id', string='Job Position', store=True)
    hide_com_benefit = fields.Boolean(related='document_type_id.hide_com_benefit')
    hide_com_loss = fields.Boolean(related='document_type_id.hide_com_loss')
    hide_action_taken = fields.Boolean(related='document_type_id.hide_action_taken')

    @api.model
    def _generate_name(self):
        if self.document_type_id:
            code = self.document_type_id.code
            year = self.date.year
            sequence = self._get_sequence_number(year)
            return f"{code}/{year}/{str(sequence).zfill(3)}"
        return "New"

    def _get_sequence_number(self,year):
        # Fetch the maximum existing sequence number for the same document type and year
        self.ensure_one()
        domain = [
            ('document_type_id', '=', self.document_type_id.id),('name','!=',False),('name','!=','New'),
            ('date', '>=', datetime.now().replace(year=year, month=1, day=1, hour=0, minute=0, second=0)),
            ('date', '<=', datetime.now().replace(year=year,month=12, day=31, hour=23, minute=59, second=59)),
        ]
        last_record = self.search(domain, order='id desc', limit=1)
        if last_record:
            return int(last_record.name.split('/')[-1]) + 1  # Increment the sequence
        return 1  # Start from 1 if no record found

    def action_done(self):
        for record in self:
            if record.state == 'in_progress':
                record.state = 'done'
                record.name = self._generate_name()

    def action_cancel(self):
        for record in self:
            record.state = 'cancel'

    def action_confirm(self):
        for record in self:
            record.state = 'confirm'

    def action_in_progress(self):
        for record in self:
            record.state = 'in_progress'

    def action_reopen(self):
        for record in self:
            record.state = 'draft'

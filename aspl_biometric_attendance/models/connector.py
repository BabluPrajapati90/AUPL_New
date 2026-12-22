# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
import pymysql
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class Connector(models.Model):
    _name = 'connector.sqlserver'
    _description = 'SQL Server connector class for fetch attendance from the device'
    _rec_name = 'name'

    @api.onchange('db_name', 'db_ip', 'db_user', 'password', 'db_port')
    def on_info(self):
        self.state = 'new'

    name = fields.Char(string='Name', required=True)
    db_name = fields.Char(string='Database', required=True)
    db_ip = fields.Char(string='Server', required=True)
    db_user = fields.Char(string='User', required=True)
    password = fields.Char(string='Password', required=True)
    db_port = fields.Char(string='Database port', required=True)
    state = fields.Selection([('new', 'New'), ('active', 'Active'), ('deactive', 'De Active')], default='new')
    auto_gen_attendance = fields.Boolean("Automatic Attendance Generation")
    start_date = fields.Date('Start Date of Month')
    night_time = fields.Float(string="Night Shift Till",default="12.0", required=True, help="Enter time in HH:MM (in 24 Hrs Format)")
    day_time = fields.Float(string="Day Shift Till",default="0.0", required=True, help="Enter time in HH:MM (in 24 Hrs Format)")
    punch_interval = fields.Integer(string="Repeat Punch Interval (in sec)", default="60", required=True, help="Enter time in Sec format")

    employee_ids = fields.Many2many('hr.employee',string='Employees',help="Import attendance for selected employees ")

    @api.model
    def get_hours_minutes(self,time):
        # Convert float to hours and minutes
        total_minutes = int(time * 60)
        hours = total_minutes // 60
        minutes = total_minutes % 60
        return [hours,minutes]


    def connect(self):
        for rec in self:
            server = rec.db_ip
            try:
                conn = pymysql.connect(
                    host=server, user=rec.db_user, password=rec.password, database=rec.db_name, port=int(rec.db_port))
                rec.write({'state': 'active'})
            except ValueError as e:
                raise ValidationError(_('Connection error: ' + e))
            conn.close()

    def active(self):
        self.write({'state': 'active'})

    def deactive(self):
        self.write({'state': 'deactive'})

    def disconnect(self, conn):
        conn.close()

    def getNewCursor(self, conn):
        return conn.cursor()

    def selectView(self, cursor, view_name):
        cursor.execute('SELECT * FROM ' + view_name)
        return cursor

    def import_monthly(self):
        if self.start_date:
            self.env['attendance.log'].with_context(manual=True).generate_attendance(start_month=self.start_date)

    def get_device_info(self):
        self.env['bio.device.info'].get_device_info()

    def cron_generate_attendance(self):
        self.env['attendance.log'].generate_attendance()
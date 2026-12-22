# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
from email.policy import default

import pymysql

from odoo import fields, models,api, _
from odoo.exceptions import ValidationError



class AttendanceLog(models.Model):
    _name = "bio.device.info"
    _description = "Biometric Device master"
    _rec_name = 'device_name'

    device_id = fields.Integer(string="DeviceId")
    device_name = fields.Char(string="DevicesName")
    serial_no = fields.Char(string='SerialNumber')
    time_zone = fields.Char(string='TimeZone')
    device_location = fields.Char(string='DeviceLocation')
    direction = fields.Char(string="DeviceDirection")
    last_ping = fields.Datetime(string="LastPing")
    is_night = fields.Boolean('Night', compute='_compute_is_night')
    active = fields.Boolean('Active', default=True)


    @api.depends('device_name')
    def _compute_is_night(self):
        for rec in self:
            rec.is_night = "NIGHT".lower() in rec.device_name.lower()


    def get_device_info(self):
        connector_ids = self.env['connector.sqlserver'].search([('db_name', '=', 'epushserver')])
        for connector in connector_ids:
            try:
                conn = pymysql.connect(host=connector.db_ip, user=connector.db_user,
                                       password=connector.password, database=connector.db_name,
                                       port=int(connector.db_port))

                sql = "SELECT DeviceId,DeviceFName,SerialNumber,DeviceLocation,DeviceDirection,TimeZone,LastPing from Devices;"

                if conn:
                    cursor = conn.cursor()
                    cursor.execute(sql)

                    device_list = list()
                    for row in cursor.fetchall():
                        device_id = self.search([('serial_no', '=', row[2])])
                        if device_id and row[6]:
                            device_id.write({'last_ping': row[6]})
                        else:
                            model_data = {
                                'device_id': row[0],
                                'device_name': row[1],
                                'serial_no': row[2],
                                'device_location': row[3],
                                'direction': row[4],
                                'time_zone': row[5],
                                'last_ping': row[6] if row[6] else False,
                            }
                            device_list.append(model_data)
                    if device_list:
                        self.create(device_list)
                conn.close()
            except ValueError as e:
                raise ValidationError(_('Connection error: ' + e))

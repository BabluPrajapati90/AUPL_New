# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
import datetime
import logging

import pymysql
import pytz
from dateutil.relativedelta import relativedelta
from odoo import fields, models, _, api
from odoo.exceptions import ValidationError
_logger = logging.getLogger(__name__)

class AttendanceLog(models.Model):
    _name = "attendance.log"
    _description = "Attendance of Biometric Machine aspl"
    _order = "log_date desc"
    _rec_name = 'name'

    name = fields.Char('Name', compute="compute_name")
    device_log_id = fields.Integer(string="DeviceLogId")
    user_id = fields.Many2one('res.users', string='User')
    employee = fields.Many2one('hr.employee', string='Employee')
    log_date = fields.Datetime(string="LogDate")
    direction = fields.Char(string="Direction")
    device_id = fields.Many2one('bio.device.info', 'Device')
    is_night_device = fields.Boolean('Is Night Device', related='device_id.is_night', store=True)
    device_idd = fields.Integer(string="Device ID", related='device_id.device_id')

    @api.depends('employee', 'log_date')
    def compute_name(self):
        for rec in self:
            admin_user_id = self.env['res.users'].browse(2)  # Adjust the user reference if necessary
            user_tz = admin_user_id.partner_id.tz if admin_user_id else 'Asia/Kolkata'  # Fallback to 'Asia/Kolkata' if no timezone set
            if rec.employee and rec.log_date:
                # Ensure user_tz is a valid pytz timezone object
                local_timezone = pytz.timezone(user_tz)

                # Check if rec.log_date is naive (i.e., has no timezone info)
                if rec.log_date.tzinfo is None:
                    # If naive, localize it to UTC before conversion
                    utc_dt = pytz.utc.localize(rec.log_date)  # Assuming rec.log_date is in UTC
                else:
                    # If already aware, use it directly
                    utc_dt = rec.log_date

                # Convert the UTC datetime to the user's local timezone
                local_time = utc_dt.astimezone(local_timezone)
                rec.name = rec.employee.name + '-' + local_time.strftime('%Y-%m-%d %H:%M')
            else:
                rec.name = str(rec.id)



    def generate_attendance(self, start_month=None):
        # Search for active connectors only once
        connector_ids = self.env['connector.sqlserver'].search([('auto_gen_attendance', '=', True)])

        for connector in connector_ids:
            try:
                # Using context manager to ensure connection is closed
                with pymysql.connect(host=connector.db_ip, user=connector.db_user,
                                     password=connector.password, database=connector.db_name,
                                     port=int(connector.db_port)) as conn:

                    # Calculate start and end date once
                    start_date = (datetime.datetime.today() - relativedelta(months=1)).strftime("%Y-%m-%d")
                    end_date = datetime.datetime.today().strftime("%Y-%m-%d")

                    # Construct table names
                    t1 = f"DeviceLogs_{(datetime.datetime.today() - relativedelta(days=15)).month}_{(datetime.datetime.today() - relativedelta(months=1)).year}"
                    t2 = f"DeviceLogs_{datetime.datetime.today().month}_{datetime.datetime.today().year}"

                    # Define SQL query based on month
                    sql = f"""
                        SELECT DeviceLogId, UserId, LogDate, DeviceId 
                        FROM {t1} 
                        WHERE CAST(LogDate AS DATE) BETWEEN '{start_date}' AND '{end_date}' 
                        UNION 
                        SELECT DeviceLogId, UserId, LogDate, DeviceId 
                        FROM {t2} 
                        WHERE CAST(LogDate AS DATE) BETWEEN '{start_date}' AND '{end_date}' 
                        ORDER BY UserId, LogDate;
                    """
                    # For manual month override
                    if start_month and self.env.context.get('manual'):
                        t1 = f"DeviceLogs_{start_month.month}_{start_month.year}"
                        sql = f"""
                            SELECT DeviceLogId, UserId, LogDate, DeviceId 
                            FROM {t1} 
                            ORDER BY UserId, LogDate;
                        """
                    if start_month and connector.employee_ids and self.env.context.get('manual'):
                        t1 = f"DeviceLogs_{start_month.month}_{start_month.year}"
                        emp_ids = ",".join(f"'{emp.biometric_no}'" for emp in connector.employee_ids)
                        sql = f"""
                            SELECT DeviceLogId, UserId, LogDate, DeviceId 
                            FROM {t1} WHERE UserID IN ({emp_ids}) 
                            ORDER BY UserId, LogDate;
                        """

                    # Fetch all logs at once to avoid querying inside the loop
                    cursor = conn.cursor()
                    cursor.execute(sql)
                    logs = cursor.fetchall()

                    admin_user_id = self.env['res.users'].browse(2)
                    user_tz = admin_user_id.partner_id.tz if admin_user_id else 'Asia/Kolkata'
                    
                    if logs:
                        dev_pool = self.env['bio.device.info'].search([])
                        if not dev_pool:
                            self.env['bio.device.info'].get_device_info()
                            dev_pool = self.env['bio.device.info'].search([])

                        devices = {dev.device_id: dev for dev in dev_pool}  # Dictionary for faster lookup
                        employees = {emp.biometric_no: emp for emp in
                                     self.env['hr.employee'].search([])}  # Dictionary for faster lookup
                        attendance_log_pool = self.env['attendance.log']
                        hr_attendance_pool = self.env['hr.attendance']
                        night_buffer = connector.get_hours_minutes(connector.night_time)
                        day_buffer = connector.get_hours_minutes(connector.day_time)

                        last_bio_data = None
                        attendance_mode = 'systray'

                        # Iterate over logs
                        for row in logs:
                            try:
                                device_log_id, user_id, log_date, device_id = row
                                hr_employee = employees.get(user_id)

                                if not hr_employee:
                                    continue  # Skip if no matching employee

                                # Convert log date to UTC
                                if log_date:
                                    local = pytz.timezone(user_tz or 'Asia/Kolkata')
                                    local_dt = local.localize(log_date, is_dst=None)
                                    log_date = local_dt.astimezone(pytz.utc).strftime("%Y-%m-%d %H:%M:%S")

                                # Check if this log already exists in attendance logs
                                existing_record = attendance_log_pool.search([
                                    ('device_log_id', '=', device_log_id),
                                    ('log_date', '=', log_date)
                                ])

                                if existing_record:
                                    continue  # Skip if already exists

                                device = devices.get(device_id)

                                model_data = {
                                    'device_log_id': device_log_id,
                                    'employee': hr_employee.id,
                                    'log_date': log_date,
                                    'device_id': device.id if device else False
                                }

                                # Create new attendance log
                                bio_data = attendance_log_pool.create(model_data)

                                # Check if this log is for the same employee and device as the previous one
                                # Skip if the punch interval is less than allowed

                                if last_bio_data and last_bio_data.employee.id == hr_employee.id and (bio_data.log_date - last_bio_data.log_date).total_seconds() < connector.punch_interval:
                                    # Not skipping subsequent punches from different device
                                    ''' encountered case while checking
                                        1. Same device multiple punch (due to habit of verifying) within 1 min 
                                        2. When Employee by mistake punch on another device and within 1 min (1253)
                                        3. When Employee do 2 shift, D D N N, these transition punches will get ignored if I  
        
                                        handled
                                        case 1: Ignore same device punches with in 5 min
                                        case 2: if device is not same compare device_log_id if its current +1 ignore it
                                        case 3: while shift change there should be difference of time in between
                                        
                                    '''

                                    is_device_same = last_bio_data.device_id.id == device.id
                                    if is_device_same:
                                        _logger.info(f'Skip habit log: {bio_data.employee.name} of {bio_data.log_date}')
                                        continue

                                # Update last bio data
                                last_bio_data = bio_data

                                if bio_data.device_id and bio_data.device_id.is_night:  # Assuming is_night is a boolean field

                                    last_attendance = hr_attendance_pool.search([
                                        ('employee_id', '=', hr_employee.id),
                                        ('check_out', '=', False),
                                    ], order='check_in desc', limit=1)

                                    if bio_data.log_date.time() < datetime.time(night_buffer[0], night_buffer[1]):
                                        # Before 12 PM: Mark checkout for last attendance
                                        if last_attendance:
                                            last_attendance.write({
                                                'check_out': bio_data.log_date,
                                                'check_out_device_id': bio_data.device_id.id,
                                                'check_out_device_log_id': bio_data.device_log_id,
                                                'comment': last_attendance.comment + " & Check-Out",
                                                'out_mode': attendance_mode
                                            })
                                        else:
                                            # if extra check in night shift
                                            att_vals = {
                                                'employee_id': hr_employee.id,
                                                'check_in': bio_data.log_date,
                                                'check_out': False,
                                                'comment': 'Check-in',
                                                'check_in_device_id': bio_data.device_id.id,
                                                'check_in_device_log_id': bio_data.device_log_id,
                                                'in_mode': attendance_mode
                                            }
                                            hr_attendance_pool.create(att_vals)

                                    else:
                                        # After 12 PM: Create new check-in
                                        if last_attendance:
                                            # set last attendance checkout as checkin if he missed checkout
                                            current_log = bio_data.log_date
                                            today_start = datetime.datetime(current_log.year, current_log.month,
                                                                            current_log.day, night_buffer[0],
                                                                            night_buffer[1], 0)
                                            if last_attendance.check_in < today_start:
                                                # if employee miss last day checkout
                                                last_attendance.write({
                                                    'check_out': last_attendance.check_in,
                                                    'check_out_device_id': False,
                                                    'comment': 'Check-out Not Found',
                                                    'has_error': True,
                                                    'out_mode': attendance_mode
                                                })
                                                att_vals = {
                                                    'employee_id': hr_employee.id,
                                                    'check_in': bio_data.log_date,
                                                    'check_out': False,
                                                    'comment': 'Check-in',
                                                    'check_in_device_id': bio_data.device_id.id,
                                                    'check_in_device_log_id': bio_data.device_log_id,
                                                    'in_mode': attendance_mode
                                                }
                                                hr_attendance_pool.create(att_vals)
                                            else:
                                                # if last open is found of same day
                                                last_attendance.write({
                                                    'check_out': bio_data.log_date,
                                                    'check_out_device_id': bio_data.device_id.id,
                                                    'check_out_device_log_id': bio_data.device_log_id,
                                                    'comment': last_attendance.comment + " & Check-Out",
                                                    'out_mode': attendance_mode
                                                })
                                        else:
                                            att_vals = {
                                                'employee_id': hr_employee.id,
                                                'check_in': bio_data.log_date,
                                                'check_out': False,
                                                'comment': 'Check-in',
                                                'check_in_device_id': bio_data.device_id.id,
                                                'check_in_device_log_id': bio_data.device_log_id,
                                                'in_mode': attendance_mode
                                            }
                                            hr_attendance_pool.create(att_vals)

                                else:  # Day shift logic
                                    # Check device type and handle attendance logic

                                    current_log = bio_data.log_date
                                    today_start = datetime.datetime(current_log.year, current_log.month,
                                                                    current_log.day, day_buffer[0], day_buffer[1], 0)

                                    # Fetch yesterday attendance records with no check out
                                    yesterday_attendance = hr_attendance_pool.search([
                                        ('employee_id', '=', hr_employee.id),
                                        ('check_in', '<', today_start),
                                        ('check_out', '=', False)
                                    ], order='check_in', limit=1)
                                    if yesterday_attendance:
                                        yesterday_attendance.write({
                                            'check_out': yesterday_attendance.check_in,
                                            'has_error': True,
                                            'comment': 'Attendance Not Found',
                                            'in_mode': attendance_mode
                                        })

                                    # Fetch today's attendance records
                                    today_attendance = hr_attendance_pool.search([
                                        ('employee_id', '=', hr_employee.id),
                                        ('check_in', '>', today_start), ('check_in', '<', current_log),
                                        ('check_out', '=', False)
                                    ], order='check_in')

                                    if len(today_attendance) == 0:
                                        # No attendance for today, treat as check-in
                                        att_vals = {
                                            'employee_id': hr_employee.id,
                                            'check_in': bio_data.log_date,
                                            'check_out': False,
                                            'comment': 'Check-in',
                                            'check_in_device_id': bio_data.device_id.id,
                                            'check_in_device_log_id': bio_data.device_log_id,
                                            'in_mode': attendance_mode
                                        }
                                        hr_attendance_pool.create(att_vals)

                                    elif len(today_attendance) == 1:
                                        # One check-in exists, treat this as check-out
                                        today_attendance[0].write({
                                            'check_out': bio_data.log_date,
                                            'check_out_device_id': bio_data.device_id.id,
                                            'comment': str(today_attendance[0].comment) + ' & Check-Out',
                                            'check_out_device_log_id': bio_data.device_log_id,
                                            'in_mode': attendance_mode
                                        })

                            except Exception as e:
                                self.env['attendance.log.error'].create({
                                    'employee_id': hr_employee.id if hr_employee else False,
                                    'log_datetime': log_date if log_date else fields.Datetime.now(),
                                    'error_message': str(e),
                                })
                                _logger.warning(f"Attendance Import Error for {user_id} on {log_date}: {e}")
                                continue

                            # Handle check-out logic (based on last check-in)
                            # last_attendance = hr_attendance_pool.search([
                            #     ('employee_id', '=', hr_employee.id),
                            #     ('check_out', '=', False),
                            # ], order='check_in desc', limit=1)
                            #
                            # if last_attendance:
                            #     if (bio_data.log_date - last_attendance.check_in).total_seconds() / 3600 > 16:
                            #         # Missing check-out for last attendance
                            #         last_attendance.write({
                            #             'check_out': last_attendance.check_in,
                            #             'comment': 'Check-out Not Found',
                            #             'has_error': True,
                            #             'out_mode': attendance_mode,
                            #             'check_out_log_id': last_attendance.check_in_log_id.id
                            #         })
                            #         # And create new check-in attendance
                            #         att_vals = {
                            #             'employee_id': hr_employee.id,
                            #             'check_in': bio_data.log_date,
                            #             'comment': 'Check-in',
                            #             'check_in_device_id': bio_data.device_id.id,
                            #             'check_in_device_log_id': bio_data.device_log_id,
                            #             'in_mode': attendance_mode,
                            #             'check_in_log_id': bio_data.id
                            #         }
                            #         hr_attendance_pool.create(att_vals)
                            #     else:
                            #         # Reconcile last attendance check-out
                            #         comment = last_attendance.comment + " & Check-Out" if last_attendance.comment else "Check-Out"
                            #         last_attendance.write({
                            #             'check_out': bio_data.log_date,
                            #             'check_out_device_id': bio_data.device_id.id,
                            #             'check_out_device_log_id': bio_data.device_log_id,
                            #             'comment': comment,
                            #             'out_mode': attendance_mode,
                            #             'check_out_log_id': bio_data.id
                            #         })
                            # else:
                            #     # Create check-in record if no check-out
                            #     att_vals = {
                            #         'employee_id': hr_employee.id,
                            #         'check_in': bio_data.log_date,
                            #         'comment': 'Check-in',
                            #         'check_in_device_id': bio_data.device_id.id,
                            #         'check_in_device_log_id': bio_data.device_log_id,
                            #         'in_mode': attendance_mode,
                            #         'check_in_log_id': bio_data.id
                            #     }
                            #     hr_attendance_pool.create(att_vals)

            except pymysql.MySQLError as e:
                # Log the error (you can use logging or any error tracking system)
                _logger.error(f"Error processing connector {connector.name}: {e}")
                if start_month and self.env.context.get('manual'):
                    raise ValidationError(f"Error processing connector {connector.name}: {e}")
                continue

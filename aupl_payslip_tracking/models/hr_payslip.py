import logging
import datetime
import random
import string
from odoo import models, fields, api, _
from odoo.tools import format_datetime
import pytz

_logger = logging.getLogger(__name__)

class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    download_log_ids = fields.One2many('hr.payslip.download.log', 'payslip_id', string='Download Logs')

    @api.model_create_multi
    def create(self, vals_list):
        records = super(HrPayslip, self).create(vals_list)
        for record in records:
            msg = _("Payslip created by %s on %s") % (record.create_uid.name, record.create_date)
            record.message_post(body=msg)
            _logger.info("PAYSLIP_TRACKING: %s (ID: %s)", msg, record.id)
        return records

    def _generate_download_log(self):
        """Generates a unique number, logs it, and returns the number."""
        self.ensure_one()
        # Unique number: PAY/YYYYMMDD/[RANDOM]
        suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
        local_timestamp = fields.Datetime.context_timestamp(self, fields.Datetime.now()).strftime('%Y%m%d%H%M%S')
        unique_number = f"PAY-{local_timestamp}-{suffix}"
        
        log = self.env['hr.payslip.download.log'].create({
            'payslip_id': self.id,
            'unique_number': unique_number,
        })
        
        # Localize time for chatter
        local_now = format_datetime(self.env, fields.Datetime.now(), tz='Asia/Kolkata', dt_format='yyyy-MM-dd HH:mm:ss')
        msg = _("Payslip downloaded/printed by %s on %s. Unique Number: %s") % (self.env.user.name, local_now, unique_number)
        self.message_post(body=msg)
        _logger.info("PAYSLIP_TRACKING: %s (Payslip ID: %s, Log ID: %s)", msg, self.id, log.id)
        
        return unique_number

from odoo import models, fields

class HrPayslipDownloadLog(models.Model):
    _name = 'hr.payslip.download.log'
    _description = 'Payslip Download Log'
    _order = 'download_date desc'

    payslip_id = fields.Many2one('hr.payslip', string='Payslip', required=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', string='Downloaded By', default=lambda self: self.env.user)
    download_date = fields.Datetime(string='Download Date', default=fields.Datetime.now)
    unique_number = fields.Char(string='Unique Number')

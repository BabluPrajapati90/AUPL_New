from odoo import http
from odoo.addons.web.controllers.main import content_disposition
from odoo.http import request


class AttendanceReportController(http.Controller):
    @http.route('/web/content/employee.attendance.report.wizard/<int:report_id>/xlsx_report/<string:filename>',
                type='http', auth='user')
    def download_xlsx_report(self, report_id, filename, **kw):
        report = request.env['employee.attendance.report.wizard'].browse(report_id)

        # Check if the user has access to this report
        report.check_access_rights('read')
        report.check_access_rule('read')

        # Get the Excel content
        xlsx_content = report.generate_xlsx_content()

        # Return the file
        return request.make_response(
            xlsx_content,
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', content_disposition(filename))
            ]
        )
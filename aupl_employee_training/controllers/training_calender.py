import io
import xlsxwriter
from datetime import datetime
from odoo import http
from odoo.http import request


class TrainingDashboardController(http.Controller):

    @http.route('/training/dashboard/data', type='json', auth='user')
    def get_dashboard_data(self, year=None):
        """API endpoint to get dashboard data"""
        training_model = request.env['training.session']
        return training_model.get_dashboard_data(year)

    @http.route('/training/dashboard/export_excel', type='http', auth='user')
    def export_dashboard_excel(self, year=None, **kwargs):
        try:
            # Get dashboard data
            TrainingModel = request.env['training.session']  # Replace with actual model
            dashboard_data = TrainingModel.get_dashboard_data(int(year) if year else None)

            # Generate Excel file
            output = io.BytesIO()
            workbook = xlsxwriter.Workbook(output)
            worksheet = workbook.add_worksheet('Training Dashboard')

            # Define formats
            header_format = workbook.add_format({
                'bold': True,
                'bg_color': '#343a40',
                'font_color': 'white',
                'align': 'center',
                'valign': 'vcenter',
                'border': 1
            })

            cell_format = workbook.add_format({
                'align': 'center',
                'valign': 'vcenter',
                'border': 1
            })

            total_format = workbook.add_format({
                'bold': True,
                'bg_color': '#d1ecf1',
                'align': 'center',
                'valign': 'vcenter',
                'border': 1
            })
            success_format = workbook.add_format({
                'align': 'center',
                'valign': 'vcenter',
                'border': 1,
                'bg_color': '#d4edda',  # Light green
                'font_color': '#155724'  # Dark green
            })

            warning_format = workbook.add_format({
                'align': 'center',
                'valign': 'vcenter',
                'border': 1,
                'bg_color': '#fff3cd',  # Light yellow
                'font_color': '#856404'  # Dark yellow
            })

            secondary_format = workbook.add_format({
                'align': 'center',
                'valign': 'vcenter',
                'border': 1,
                'bg_color': '#e2e3e5',  # Light gray
                'font_color': '#383d41'  # Dark gray
            })

            # Set column widths
            worksheet.set_column('A:A', 25)  # Training Name
            worksheet.set_column('B:B', 30)  # Trainers
            worksheet.set_column('C:C', 15)  # Department
            worksheet.set_column('D:O', 8)  # Month columns
            worksheet.set_column('P:P', 10)  # Total column

            headers = ['Training Name', 'Trainers'] + dashboard_data['months'] + ['Total']
            for col, header in enumerate(headers):
                worksheet.write(0, col, header, header_format)

            # Set column widths (remove department column)
            worksheet.set_column('A:A', 25)  # Training Name
            worksheet.set_column('B:B', 30)  # Trainers
            worksheet.set_column('C:N', 8)  # Month columns
            worksheet.set_column('O:O', 10)  # Total column

            # Write data rows (remove department write)
            row = 1
            for data_row in dashboard_data['data']:
                # Training name
                worksheet.write(row, 0, data_row['training_name'], cell_format)

                # Trainers
                worksheet.write(row, 1, data_row['trainers'], cell_format)

                # Month data (start from column 2 instead of 3)
                col = 2
                total_count = 0
                for month in dashboard_data['months']:
                    count = data_row['months'][month]['count']
                    color = data_row['months'][month]['color']

                    if count > 0:
                        # Choose format based on color
                        if color == 'success':
                            cell_format_to_use = success_format
                        elif color == 'warning':
                            cell_format_to_use = warning_format
                        else:
                            cell_format_to_use = secondary_format

                        worksheet.write(row, col, count, cell_format_to_use)
                    else:
                        worksheet.write(row, col, '', cell_format)

                    total_count += count
                    col += 1

                # Total column
                worksheet.write(row, col, total_count, total_format)
                row += 1

            # Update month-wise totals section (start from column 2)


            # Add summary row
            worksheet.write(row + 1, 0, 'SUMMARY', header_format)
            worksheet.write(row + 2, 0, f'Total Training Programs: {len(dashboard_data["data"])}', cell_format)

            # Calculate month-wise totals
            month_totals = {}
            grand_total = 0
            for month in dashboard_data['months']:
                month_total = sum(data_row['months'][month]['count'] for data_row in dashboard_data['data'])
                month_totals[month] = month_total
                grand_total += month_total

            worksheet.write(row + 3, 0, 'Month-wise Totals:', cell_format)
            col = 2
            for month in dashboard_data['months']:
                worksheet.write(row + 3, col, f'{month}: {month_totals[month]}', cell_format)
                col += 1

            worksheet.write(row + 4, 0, f'Grand Total Trainings: {grand_total}', total_format)

            # Add fiscal year info
            worksheet.write(row + 6, 0, f'Fiscal Year: {dashboard_data["year"]}-{dashboard_data["year"] + 1}',
                            header_format)
            worksheet.write(row + 7, 0, f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}', cell_format)

            workbook.close()
            output.seek(0)

            filename = f'training_dashboard_{dashboard_data["year"]}-{dashboard_data["year"] + 1}.xlsx'
            return request.make_response(
                output.read(),
                headers=[
                    ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                    ('Content-Disposition', f'attachment; filename="{filename}"')
                ]
            )

        except Exception as e:
            return request.make_response(
                f'Error generating Excel file: {str(e)}',
                status=500
            )
from odoo import models, fields, api
from datetime import datetime, date
from collections import defaultdict
from odoo.exceptions import UserError


class TrainingName(models.Model):
    _name = 'training.name'
    _rec_name = 'name'

    name = fields.Char('Name')

class TrainingSession(models.Model):
    _name = 'training.session'
    _description = 'Training Session'
    _order = 'date desc, id desc'
    _rec_name = 'name_display'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    date = fields.Date(string='Date', required=True, tracking=True)
    department_id = fields.Many2one('hr.department', string='Department')
    training_name = fields.Many2one('training.name',string='Topic Name', required=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirm', 'Confirm'),
        ('approved', 'Approved'),
        ('scheduled', 'Scheduled'),
        ('reschedule', 'Reschedule'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled')
    ], string='State', default='draft', required=True, tracking=True)

    trainer_ids = fields.Many2many('hr.employee',string="Trainers", required=True)
    name_display = fields.Char(string='Display Name', compute='_compute_name_display', store=True)
    approved_by = fields.Many2one('res.users','Approved By')
    prepared_by = fields.Many2one('res.users','Prepared By')
    trainee_ids = fields.One2many('trainee.line','training_session_id', required=True)

    @api.depends('training_name', 'date')
    def _compute_name_display(self):
        for rec in self:
            if rec.training_name and rec.date:
                rec.name_display = f"{rec.training_name.name} on {rec.date.strftime('%d-%m-%Y')}"
            else:
                rec.name_display = rec.training_name.name or 'Unnamed'

    def action_confirm(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError("Only records in Draft state can be confirmed.")
            rec.state = 'confirm'
            rec.prepared_by = self.env.uid

    def action_approve(self):
        for rec in self:
            if rec.state != 'confirm':
                raise UserError("Only confirmed records can be approved.")
            rec.state = 'approved'
            rec.approved_by = self.env.uid

    def action_schedule(self):
        for rec in self:
            if rec.state != 'approved':
                raise UserError("Only approved records can be scheduled.")
            rec.state = 'scheduled'
    
    def action_reschedule(self):
        for rec in self:
            rec.state = 'reschedule'

    def action_done(self):
        for rec in self:
            if rec.state not in ['scheduled','reschedule']:
                raise UserError("Only scheduled and reschedule records can be marked as done.")
            rec.state = 'done'
            training_name = self.training_name
            trainer_ids = self.trainer_ids.ids
            training_date = self.date
            vals = {'training_session_id': training_name.id,
                    'trainer_ids': [(6,0, trainer_ids)],
                    'training_date': training_date }
            for employee_id in self.trainee_ids.employee_id:
                employee_id.write({'training_details_ids': [(0,0,vals)]})
    def action_cancel(self):
        self.state = 'cancelled'


    @api.model
    def get_dashboard_data(self, year=None):
        """Get training calendar dashboard data"""
        if not year:
            year = datetime.now().year

        # Define fiscal year months (April to March)
        months = [
            ('04', 'Apr'), ('05', 'May'), ('06', 'Jun'), ('07', 'Jul'),
            ('08', 'Aug'), ('09', 'Sep'), ('10', 'Oct'), ('11', 'Nov'),
            ('12', 'Dec'), ('01', 'Jan'), ('02', 'Feb'), ('03', 'Mar')
        ]

        # Adjust year for fiscal year calculation
        start_date = date(year, 4, 1) if year > 2000 else date(year, 4, 1)
        end_date = date(year + 1, 3, 31)

        # Get all trainings in the fiscal year
        domain = [
            ('date', '>=', start_date),
            ('date', '<=', end_date)
        ]
        trainings = self.search(domain)

        # Group trainings by training_name only
        training_data = defaultdict(lambda: defaultdict(lambda: {'count': 0, 'states': [],'training_ids':[]}))
        training_info = {}

        for training in trainings:
            # Use training_name as the key (not including trainers)
            key = training.training_name.name

            # Store/update training info
            if key not in training_info:
                training_info[key] = {
                    'training_name': training.training_name.name,
                    'training_name_id': training.training_name.id,
                    'trainers': set(),
                    'department': training.department_id and training.department_id.name or 'N/A'
                }

            # Add trainers to the set (will automatically handle duplicates)
            trainer_names = training.trainer_ids.mapped('name')
            training_info[key]['trainers'].update(trainer_names or ['No Trainer'])

            # Count trainings per month and collect states
            training_month = training.date.strftime('%m')
            training_data[key][training_month]['count'] += 1
            training_data[key][training_month]['states'].append(training.state)
            training_data[key][training_month]['training_ids'].append(training.id)

        # Format data for frontend
        dashboard_data = []
        for key, info in training_info.items():
            row_data = {
                'training_name': info['training_name'],
                'training_name_id': info['training_name_id'],
                'trainers': ', '.join(sorted(info['trainers'])),
                'department': info['department'],
                'months': {}
            }

            for month_num, month_name in months:
                month_data = training_data[key].get(month_num, {'count': 0, 'states': [],'training_ids':[]})
                count = month_data['count']
                states = month_data['states']

                # Determine color based on states
                color_class = ''
                if count > 0:
                    if 'done' in states:
                        color_class = 'success'  # Green for done
                    elif 'scheduled' in states:
                        color_class = 'warning'  # Yellow for scheduled
                    else:
                        color_class = 'secondary'  # Default gray

                row_data['months'][month_name] = {
                    'count': count,
                    'color': color_class,
                    'training_ids': month_data.get('training_ids', [])
                }

            dashboard_data.append(row_data)

        return {
            'data': dashboard_data,
            'months': [month[1] for month in months],
            'year': year
        }

class TraineeLine(models.Model):
    _name = 'trainee.line'
    _description = 'Trainee Line'

    
    training_session_id = fields.Many2one('training.session')
    employee_id = fields.Many2one('hr.employee','Trainee')

class HrEmployee(models.Model):

    _inherit = 'hr.employee'

    training_details_ids = fields.One2many('training.details','employee_id','Training Details')
    
class TraineeLine(models.Model):
    _name = 'training.details'
    _description = 'Training Details'

    employee_id = fields.Many2one('hr.employee')
    training_session_id = fields.Many2one('training.name','Training Name')
    trainer_ids = fields.Many2many('hr.employee',string="Trainers")
    training_date = fields.Date(string='Date')


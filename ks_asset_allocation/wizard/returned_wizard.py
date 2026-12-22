# -*- coding: utf-8 -*-
from datetime import datetime

from markupsafe import Markup

from odoo import api, models, fields, _


class ReturnedWizard(models.TransientModel):
    _name = 'returned.wizard'
    _description = 'Returned Wizard'

    asset_id = fields.Many2one('account.asset', 'Asset')
    employee_id = fields.Many2one('hr.employee', string='Assigned Employee')
    allocation_date = fields.Date(string='Allocation Date')
    returned_date = fields.Date(string='Returned Date',default=datetime.today(), required=True)

    allocated_by = fields.Many2one('res.users', 'Allocated By')
    returned_by = fields.Many2one('res.users', 'Returned To', default=lambda self: self.env.user, required=True)

    def deallocate_asset(self):
        active_model = self.env.context.get('active_model')
        active_id = self.env.context.get('active_id')
        asset_line = self.env[active_model].browse(active_id)
        if asset_line:
            asset_line.write({
                'returned_date': self.returned_date,
                'returned_by': self.returned_by.id,
            })
            asset_line.asset_id.assigned_to = False

            # Post message in employee chatter
            asset_line.employee_id.message_post(
                body=Markup(_("Asset <b>%s</b> returned on <b>%s</b> to <b>%s</b>.") %
                     (asset_line.asset_id.name, asset_line.returned_date.strftime("%d/%m/%Y"), asset_line.returned_by.name))
            )

            # Post message in asset chatter
            asset_line.asset_id.message_post(
                body=Markup(_("Asset has been returned by <b>%s</b> on <b>%s</b> to <b>%s</b>.") %
                     (asset_line.employee_id.name, asset_line.returned_date.strftime("%d/%m/%Y"), asset_line.returned_by.name))
            )

# -*- coding: utf-8 -*-
from datetime import datetime

from markupsafe import Markup

from odoo import api, models, fields, _
from odoo.exceptions import ValidationError


class EmpAssetLine(models.Model):
    _name = 'emp.asset.line'
    _description = 'Employee Asset Line'

    asset_id = fields.Many2one('account.asset', 'Asset', required=True)
    employee_id = fields.Many2one('hr.employee', string='Assigned Employee', required=True)
    allocation_date = fields.Date(string='Allocation Date', default=datetime.today() )
    returned_date = fields.Date(string='Returned Date')

    allocated_by = fields.Many2one('res.users', 'Allocated By', default=lambda self: self.env.user)
    returned_by = fields.Many2one('res.users', 'Returned By')

    @api.model
    def create(self, vals):
        # Check if the asset is already allocated
        existing_allocation = self.search([('asset_id', '=', vals.get('asset_id')),
                                           ('returned_date', '=', False)])
        if existing_allocation:
            raise ValidationError(_('This asset is already assigned to an employee.'))

        res = super(EmpAssetLine, self).create(vals)
        res.asset_id.assigned_to = res.employee_id.id

        # Post message in employee chatter
        res.employee_id.message_post(
            body=Markup(_("Asset <b>%s</b> has been allocated on <b>%s</b> by <b>%s</b>.") %
                 (res.asset_id.name, res.allocation_date.strftime("%d/%m/%Y"), res.allocated_by.name))
        )

        # Post message in asset chatter
        res.asset_id.message_post(
            body=Markup(_("Asset has been allocated to <b>%s</b> on <b>%s</b> by <b>%s</b>.") %
                 (res.employee_id.name, res.allocation_date.strftime("%d/%m/%Y"), res.allocated_by.name))
        )

        return res
    
    def open_wizard(self):
        ctx = dict(
            default_asset_id= self.asset_id.id,
            default_employee_id=self.employee_id.id,
            default_allocation_date=self.allocation_date,
            default_allocated_by=self.allocated_by.id
        )
        return {
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'returned.wizard',
            'views': [(False, 'form')],
            'view_id': self.env.ref('ks_asset_allocation.ks_returned_wizard_view').id,
            'target': 'new',
            'context': ctx,
        }

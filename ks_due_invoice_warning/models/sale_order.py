from odoo import api, models, fields


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    due_invoice_amount = fields.Float(string="Due Amount", compute="_compute_due_invoice_amount")
    show_warning_danger = fields.Boolean(string="Show Boolean Danger", compute="_compute_due_invoice_amount")
    show_warning_success = fields.Boolean(string="Show Boolean Success", compute="_compute_due_invoice_amount")

    @api.onchange('partner_id')
    def _compute_due_invoice_amount(self):
        today = fields.Date.today()
        for rec in self:
            if rec.partner_id:
                due_invoices = rec.partner_id.invoice_ids.filtered(
                    lambda x: x.invoice_date_due < today and x.state != 'cancel' and x.payment_state in ['not_paid',
                                                                                                         'partial'])
                rec.due_invoice_amount = sum(due_invoices.mapped('amount_residual'))
                rec.show_warning_danger = bool(due_invoices)
                rec.show_warning_success = not due_invoices
            else:
                rec.due_invoice_amount = 0
                rec.show_warning_danger = False
                rec.show_warning_success = False

# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from datetime import timedelta

from odoo.exceptions import ValidationError
from odoo.http import request
from collections import defaultdict
from operator import itemgetter
import datetime

class PosSession(models.Model):
    _name = 'pos.session'

    # This model is created here to fix the error while generating GST reports
    # l10n_in_pos_session_ids this field was missing
    name = fields.Char()
    move_id = fields.Many2one('account.move')


class AccountMove(models.Model):
    _inherit = 'account.move'

    invoice_payment_term_id = fields.Many2one(
        comodel_name='account.payment.term',
        string='Payment Terms',
        compute='_compute_invoice_payment_term_id', store=True, readonly=False, precompute=True,
        inverse='_inverse_invoice_payment_term_id',
        check_company=True,
        tracking=True
    )
    purchase_order_count = fields.Integer(compute="_compute_origin_po_count", store=True)

    @api.depends('line_ids.purchase_line_id')
    def _compute_origin_po_count(self):
        for move in self:
            move.purchase_order_count = len(move.line_ids.purchase_line_id.order_id)

    @api.depends('invoice_line_ids.sale_line_ids.order_id')
    def _compute_sale_order_id(self):
        for rec in self:
            sale_id = rec.mapped('invoice_line_ids.sale_line_ids.order_id')
            if sale_id and len(sale_id) == 1:
                rec.sale_order_id = sale_id
            else:
                rec.sale_order_id = False

    sale_order_id = fields.Many2one('sale.order', string="Sale Order", readonly=True, index=True,
                                    compute='_compute_sale_order_id', store=True)

    @api.depends('sale_order_id', 'sale_order_id.job_type')
    def _compute_job_type(self):
        for record in self:
            sale_id = record.mapped('invoice_line_ids.sale_line_ids.order_id')
            job_type = set(sale_id.mapped('job_type'))
            if record.sale_order_id and not record.job_type:
                record.job_type = record.sale_order_id.job_type
            elif len(sale_id) >1 and len(job_type) == 1:
                job_type_list = list(job_type)
                record.job_type = job_type_list[0]
                
    @api.depends('sale_order_id', 'sale_order_id.job_order_pdf')
    def _compute_job_order_pdf(self):
        for record in self:
            if record.sale_order_id and not record.job_order_pdf:
                record.job_order_pdf = record.sale_order_id.job_order_pdf

    @api.depends('sale_order_id', 'sale_order_id.in_challan_number',
                 'sale_order_id.in_challan_pdf', 'sale_order_id.in_challan_pdf_name')
    def _compute_in_challan_info(self):
        for record in self:
            if record.sale_order_id and not record.in_challan_number:
                record.in_challan_number = record.sale_order_id.in_challan_number
            if record.sale_order_id and not record.in_challan_pdf:
                record.in_challan_pdf = record.sale_order_id.in_challan_pdf
            if record.sale_order_id and not record.in_challan_pdf_name:
                record.in_challan_pdf_name = record.sale_order_id.in_challan_pdf_name

    job_type = fields.Selection(
        [('job_work', 'Job Work'), ('self_prod', 'Self Production'), ('mould_mf', 'Mould Manufacturing')],
        string='Job Type',
        compute='_compute_job_type',
        readonly=False,
        store=True)

    job_order_pdf = fields.Binary(
        "Job Order/PO Upload",
        compute='_compute_job_order_pdf',
        readonly=False,
        store=True)

    pdf_name = fields.Char("PDF Name")

    in_challan_number = fields.Char(
        "Customer Challan Number",
        compute="_compute_in_challan_info",
        readonly=False,
        store=True)

    in_challan_pdf = fields.Binary(
        "Customer Challan",
        compute="_compute_in_challan_info",
        readonly=False,
        store=True)

    in_challan_pdf_name = fields.Char(
        "In Customer PDF Name",
        compute="_compute_in_challan_info",
        readonly=False,
        store=True)
    # carrier_id = fields.Many2one('delivery.carrier', string="Delivery Method", related="sale_order_id.carrier_id",
    #                              depends=['sale_order_id'],
    #                              help="Fill this field if you plan to invoice the shipping based on picking.")

    delivery_order_id = fields.Many2one('stock.picking', string='Delivery Order', readonly=True)
    delivery_challan = fields.Char(string='Delivery Challan')
    scrap_count = fields.Float(string='Scrapped Quantity', compute='_compute_scrap_count')
    journal_id_extra = fields.Char(string='Journal Id Extra', related='journal_id.name')
    l10n_in_reversed_entry_warning = fields.Char()
    carrier_id = fields.Many2one('carrier.delivery', string="Dispatched Through")
    l10n_in_pos_session_ids = fields.One2many("pos.session", "move_id", "POS Sessions")
    delivered_move_line_count = fields.Integer(string='Delivered Move Lines', compute='_compute_delivered_move_lines')

    @api.depends('invoice_line_ids.sale_line_id')
    def _compute_delivered_move_lines(self):
        for move in self:
            sale_lines = move.invoice_line_ids.mapped('sale_line_id')
            move_lines = sale_lines.move_ids.move_line_ids.filtered(
                lambda sml: sml.state == 'done' and sml.picking_code == 'outgoing'
            )
            move.delivered_move_line_count = len(move_lines)

    def action_view_delivered_move_lines(self):
        self.ensure_one()
        sale_lines = self.invoice_line_ids.mapped('sale_line_id')
        move_lines = sale_lines.move_ids.move_line_ids.filtered(
            lambda sml: sml.state == 'done' and sml.picking_code == 'outgoing'
        )
        return {
            'name': _('Delivered Move Lines'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.move.line',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', move_lines.ids)],
            'context': {'create': False, 'delete': False},
        }

    def action_print_aupl_e_invoice(self):
        return self.env.ref('ks_aupl_custom.action_report_aupl_e_invoice_report')._get_action_dict()

    def get_l10n_in_einvoice_json_safe(self):
        """Return the l10n_in EDI response JSON, or an empty dict if missing/invalid."""
        self.ensure_one()
        try:
            return self._get_l10n_in_edi_response_json() or {}
        except Exception:
            return {}
    
    @api.depends('invoice_line_ids.sale_line_ids', 'invoice_line_ids.sale_line_ids.order_id')
    def _compute_scrap_count(self):
        for invoice in self:
            scrap_count = 0
            for line in invoice.invoice_line_ids:
                sale_orders = line.sale_line_ids.mapped('order_id')
                for sale_order in sale_orders:
                    # Get related manufacturing orders
                    manufacturing_orders = self.env['mrp.production'].search([
                        ('origin', '=', sale_order.name),
                        ('product_id', '=', line.product_id.id)
                    ])

                    # Sum up scrap counts from all related manufacturing orders
                    scrap_count += sum(mo.scrap_count for mo in manufacturing_orders)

            invoice.scrap_count = scrap_count

    def action_view_scraps(self):
        self.ensure_one()
        manufacturing_orders = self.env['mrp.production'].search([
            ('origin', '=', self.sale_order_id.name),
        ])

        action = self.env["ir.actions.actions"]._for_xml_id("stock.action_stock_scrap")

        if len(manufacturing_orders) == 1:
            # If there's only one manufacturing order, use it directly
            action['domain'] = [('production_id', '=', manufacturing_orders.id)]
            action['context'] = dict(self._context, default_origin=manufacturing_orders.name)
        elif manufacturing_orders:
            # If there are multiple manufacturing orders, use their IDs in the domain
            action['domain'] = [('production_id', 'in', manufacturing_orders.ids)]
            action['context'] = dict(self._context, default_origin=self.sale_order_id.name)
        else:
            # If no manufacturing orders found, return an empty domain
            action['domain'] = [('production_id', '=', False)]
            action['context'] = dict(self._context, default_origin=self.sale_order_id.name)

        return action




    @api.model
    def get_views(self, views, options=None):
        res = super().get_views(views, options)
        if self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.hide_odoo_pdf'):
            for view in ['form', 'list']:
                if res['views'].get(view, {}) and res['views'].get(
                        view, {}).get('toolbar').get('print', []):
                    del res['views'].get(view, {}).get('toolbar').get('print', [])[0:2]
        return res

    def group_hsn_job_work(self, invoice_lines):
        hsn_map = {}
        for line in invoice_lines:
            hsn = line.hsn_code
            if not hsn:
                continue
            if line.hsn_code not in hsn_map:
                hsn_map[hsn] = {
                    'quantity': (line.quantity + line.rejected_qty),
                    'amount_untaxed': (line.quantity + line.rejected_qty) * line.customer_price_unit,
                    'uom': line.product_uom_id
                }
            else:
                hsn_map[hsn]['quantity'] += (line.quantity + line.rejected_qty)
                hsn_map[hsn]['amount_untaxed'] += (line.quantity + line.rejected_qty) * line.customer_price_unit
        item_list = list()
        for hsn_id, values in hsn_map.items():
            item_list.append({
                'l10n_in_hsn_code': hsn_id,
                'quantity': values['quantity'], 'uom': values['uom'],
                'rate': False, 'amount_untaxed': values['amount_untaxed'],
                'tax_amount_igst': False, 'tax_amount_cgst': False,
                'tax_amount_sgst': False, 'tax_amount_cess': False,
            })
        return item_list

    def action_invoice_sent(self):
        res = super().action_invoice_sent()
        email_temp = self.env.ref('ks_aupl_custom.ks_email_template_edi_invoice', raise_if_not_found=False)
        res['context']['default_mail_template_id'] = email_temp.id
        return res

    def action_post(self):
        for rec in self:
            if rec.job_type == 'job_work':
                for line in rec.invoice_line_ids.filtered(lambda l : l.service_product_id):
                    if not (line.customer_price_unit and line.hsn_code):
                        raise ValidationError('Please enter Customer unit rate and HSN code!')
        return super().action_post()

    # def action_post(self):
    #     res = super().action_post()
    #     if self.job_type == 'job_work':
    #         warehouse_id = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)],limit=1)
    #         scrap_location = self.env['stock.location'].search([('scrap_location', '=', True)], limit=1)
    #         product_pool = self.env['product.product']
    #         for invoice in self:
    #             vals = {
    #                 'picking_type_id': warehouse_id.out_type_id.id,
    #                 'partner_id': invoice.partner_id.id,
    #                 'origin': invoice.sale_order_id.name,
    #                 'location_id':  scrap_location.id,
    #                 'move_type': 'direct',
    #                 'location_dest_id': invoice.partner_shipping_id.property_stock_customer.id,
    #             }
    #             picking_id = self.env['stock.picking'].create(vals)
    #             lines = invoice.invoice_line_ids.filtered(lambda ln: ln.return_qty > 0 and ln.detailed_type == 'product')
    #             for line in lines:
    #                 sfg_product_name = line.product_id.name + " for " + line.service_product_id.name
    #                 sfg_product = product_pool.search([('name','=',sfg_product_name)], limit=1)
    #                 move_vals = {
    #                     'name': sfg_product.name,
    #                     'product_id': sfg_product.id,
    #                     'product_uom_qty': line.return_qty,
    #                     'product_uom': line.product_uom_id.id,
    #                     'picking_id': picking_id.id,
    #                     'location_id': scrap_location.id,
    #                     'location_dest_id': invoice.partner_shipping_id.property_stock_customer.id,
    #                 }
    #                 self.env['stock.move'].create(move_vals)
    #     return res

    def send_bill_reminder_emails(self):
        today = fields.Date.today()
        due_date = today + timedelta(days=7)
        bills_to_remind = self.search([
            ('move_type', '=', 'in_invoice'),
            ('invoice_date_due', '=', due_date),
            ('payment_state', '!=', 'paid'),
            ('state', 'not in', ['draft', 'cancel'])
        ])

        if bills_to_remind:
            partners_to_notify = self.env.company.accounting_email_partners
            if partners_to_notify:
                template = self.env.ref('ks_aupl_custom.email_template_bill_reminder')

                # Group bills by vendor
                bills_by_vendor = defaultdict(list)
                vendor_totals = defaultdict(float)
                for bill in bills_to_remind:
                    bills_by_vendor[bill.partner_id.name].append({
                        'vendor_name': bill.partner_id.name,
                        'bill_number': bill.name,
                        'amount': bill.amount_total,
                        'due_date': bill.invoice_date_due,
                    })
                    vendor_totals[bill.partner_id.name] += bill.amount_total

                # Sort vendors alphabetically and sort bills within each vendor
                sorted_bills = []
                for vendor in sorted(bills_by_vendor.keys()):
                    vendor_bills = sorted(bills_by_vendor[vendor], key=itemgetter('bill_number'))
                    sorted_bills.extend(vendor_bills)
                    # Add a summary row for the vendor
                    sorted_bills.append({
                        'vendor_name': vendor,
                        'bill_number': 'TOTAL',
                        'amount': vendor_totals[vendor],
                        'due_date': '',
                        'is_total': True
                    })

                for partner in partners_to_notify:
                    template.with_context(
                        partner_to_notify=partner,
                        bill_ids=bills_to_remind,
                        sorted_bills=sorted_bills,
                        email_to=self.env.user.email
                    ).send_mail(bills_to_remind[0].id, force_send=True)

    @api.model
    def run_send_bill_reminder_emails(self):
        self.send_bill_reminder_emails()

    def generate_yes_bank_excel_bills(self):
        bill_ids = self.ids

        account_bills = request.env['account.move'].search([('id', 'in', bill_ids)])
        invoices = account_bills.filtered(lambda m: m.move_type in ['out_invoice', 'out_refund'])

        # satisfy both conditions (paid and not draft/cancelled)
        paid_active_bills = account_bills.filtered(
            lambda bill: bill.payment_state == 'paid' and bill.state not in ['draft', 'cancel'])

        if invoices:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'PLease Check model',
                    'message': 'You Are Not Allowed To Print Yes Bank File For Customer Invoices.',
                    'sticky': False,
                    'type': 'warning',
                    'next': {
                        'type': 'ir.actions.act_window_close'
                    }
                }
            }
        else:
            if paid_active_bills:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'PLease Check Bills',
                        'message': 'Paid Bills And Draft, Cancelled States Are Not Ekigible For Generating Excell Bills.',
                        'sticky': False,
                        'type': 'warning',
                        'next': {
                            'type': 'ir.actions.act_window_close'
                        }
                    }
                }
            else:
                return {
                    'type': 'ir.actions.act_url',
                    'url': f'/yes_bank_excel_bills/download?bill_ids={bill_ids}',
                    'target': 'new',
                }

    def weekly_vendor_bill_email(self):
        current_date = fields.datetime.now().date()
        next_week_date = fields.datetime.now().date() + datetime.timedelta(days=7)
        journal_items = self.env['account.move.line'].search([
            ('date_maturity', '>', current_date),
            ('date_maturity', '<=', next_week_date),
            ("parent_state", "=", "posted"),
            ("debit", '=', 0)
        ])
        record_data = []
        total_amount_due = 0
        for line in journal_items:
            bill = line.move_id
            if bill.move_type == 'in_invoice' and bill.payment_state in ('in_payment', 'not_paid', 'partial'):
                record_data.append(
                    {
                        'number': bill.name,
                        'vendor': bill.partner_id.name,
                        'bill_date': bill.invoice_date,
                        'due_date': line.date_maturity,
                        'amount_due': line.credit,
                        'label': line.name,
                        'id': bill.id
                    }
                )
                total_amount_due += line.credit



        if len(record_data):
            param = self.env['ir.config_parameter'].sudo()
            purchase_manager_id = param.get_param('purchase_requisition_manager')
            purchase_manager_email = self.env['res.users'].search([('id', '=', purchase_manager_id)]).login

            context_data = {
                'email_to': purchase_manager_email,
                'record_data': record_data,
                'total_amount_due': total_amount_due,
                'current_date': current_date,
                'next_week_date': next_week_date
            }

            template_id = self.env.ref('ks_aupl_custom.ks_weekly_vendor_bill_mail_template')
            template_id.with_context(context_data).send_mail(self.id, force_send=True)



    def get_dispatch_details_lines(self):
        self.ensure_one()
        return self.line_ids.filtered(lambda l: l.product_id or l.display_type == 'line_note').sorted('sequence')

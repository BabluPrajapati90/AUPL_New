# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_is_zero
import ast
from datetime import datetime, date, timedelta

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    inspection_report_ids = fields.One2many('inspection.report', 'picking_id', string='Inspection Report Lines')
    job_type = fields.Selection(
        [('job_work', 'Job Work'), ('self_prod', 'Self Production'), ('mould_mf', 'Mould Manufacturing')],
        string='Job Type', compute='_compute_job_type', store=True)
    upload_e_way_bill = fields.Binary(
        "Upload E WayBill",
        copy=False
    )
    upload_e_way_bill_name = fields.Char(string="Upload E WayBill Name" )
    is_sale_order = fields.Boolean(compute='_compute_job_type', store=True)
    sale_order_id = fields.Many2one('sale.order',compute='_compute_job_type', store=True)
    in_challan_number = fields.Char("Customer Challan No", compute='_compute_in_challan', inverse='_set_in_challan', copy=False, store=True)
    in_challan_pdf = fields.Binary("Customer Challan",  compute='_compute_in_challan', inverse='_set_in_challan', copy=False, store=True)
    in_challan_pdf_name = fields.Char("In Customer PDF Name",  compute='_compute_in_challan', inverse='_set_in_challan', copy=False, store=True)

    is_quality_location = fields.Boolean(related='location_id.is_quality_location')
    is_hold_location = fields.Boolean(related='location_id.is_hold_location')
    is_rejection_location = fields.Boolean(related='location_dest_id.is_rejection_location')
    is_inspection_mail_send = fields.Boolean('Is Inspection Mail Send', copy=False)
    rel_partner_id = fields.Many2one('res.partner', compute='_compute_partner_id')
    # origin = fields.Char('Source Document', copy=False,
    #                      help="Reference of the document that generated this purchase order"
    #                           "request (e.g. a sales order)")
    is_out_jobwork = fields.Boolean('Out Job Work')
    return_count = fields.Integer(store=True)

    dest_loc_domain = fields.Char(string='Destination Location Domain',compute="compute_dest_loc_domain")
    is_inspection_complete = fields.Boolean('Is Inspection Filled', compute='_set_inspection_complete', copy=False, store=True)
    is_store_email_sent = fields.Boolean('Store Email Sent')
    po_document = fields.Char('PO Document')
    invoice_document = fields.Char('Invoice Document')
    upload_invoice_document = fields.Binary(
        "Upload Invoice Document",
        copy=False
    )
    upload_invoice_document_name = fields.Char(string="Invoice Document Name")
    challan_date = fields.Date('Challan Date')
    forced_accounting_date = fields.Date(
        string="Accounts Date",
        help="This date will be applied to stock moves and accounting entries on validation."
    )

    # New field for Mail
    is_job_order_grn = fields.Boolean(string='IS Job Order GRN')
    inprogress_dt = fields.Date(string='Inprogress Date')

    def cron_notify_long_running_grn(self):
        company_id = self.env.company
        limit_date = fields.Date.today() - timedelta(days=3)
        cmp_days = 3
        if company_id.delay_mail_sent_days > 0:
            cmp_days = company_id.delay_mail_sent_days
            limit_date = fields.Date.today() - timedelta(days=company_id.delay_mail_sent_days)

        mos = self.search([
            ('state', 'not in', ['cancel','done','draft']),
            ('inprogress_dt', '<=', limit_date),
            ('is_job_order_grn', '=', True),
            ('inprogress_dt', '!=', False),
        ])
        print('\n\n====mos',mos)
        if not mos:
            return

        group = self.env.ref(
            'ks_aupl_custom.group_grn_receiving_delay_notification',
            raise_if_not_found=False
        )

        print('====group',group)
        if not group:
            return

        emails = group.users.filtered(
            lambda u: u.email
        ).mapped('email')

        if not emails:
            return

        rows = ""

        for mo in mos:
            days = (fields.Date.today() - mo.inprogress_dt).days

            rows += f"""
            <tr>
                <td style="border:1px solid #000; padding-left: 4px;">{mo.name}</td>
                <td style="border:1px solid #000; padding-left: 4px;">{mo.origin}</td>
                <td style="border:1px solid #000; padding-left: 4px;">{mo.partner_id.display_name}</td>
                <td align="center" style="border:1px solid #000;">{mo.inprogress_dt.strftime('%d-%m-%Y')}</td>
                <td align="center" style="border:1px solid #000;">{days}</td>
            </tr>
            """

        body = f"""
        <p>Hello,</p>

        <p>
        Following GRN Orders are in <b>Pending Receiving</b> state for more than <b>{cmp_days} Days</b>.
        </p>

        <table style="border-collapse: collapse; width: 100%; border: 1px solid #000;">
            <thead>
                <tr style="background-color:#D9EAD3; text-align: center;">
                    <th style="border:1px solid #000;padding:8px;">GRN. Number</th>
                    <th style="border:1px solid #000;padding:8px;">SO Number</th>
                    <th style="border:1px solid #000;padding:8px;">Customer Name</th>
                    <th style="border:1px solid #000;padding:8px;">GRN Create Dt.</th>
                    <th style="border:1px solid #000;padding:8px;">Days Pending</th>
                </tr>
            </thead>
            <tbody>
                {rows}
            </tbody>
        </table>

        <br/>

        <p>
        <b>Total Receiving Pending GRN Orders:</b> {len(mos)}
        </p>

        <p>Thanks.</p>
        """

        self.env['mail.mail'].create({
            'subject': f'Receiving Pending GRN Orders ({len(mos)})',
            'body_html': body,
            'email_to': ','.join(emails),
        }).send()


    @api.depends('inspection_report_ids.quality_status','inspection_report_ids.nature_of_inspection','inspection_report_ids.qc_checker_name')
    def _set_inspection_complete(self):
        for rec in self:
            rec.is_inspection_complete = False
            for inspection_line in rec.inspection_report_ids:
                if not inspection_line.quality_status or not inspection_line.nature_of_inspection or not inspection_line.qc_checker_name:
                    rec.is_inspection_complete = False
                else:
                    rec.is_inspection_complete = True

    # for quality department only 3 locations are allowed to transfer.
    @api.onchange('location_dest_id')
    def compute_dest_loc_domain(self):
        for rec in self:
            # employee_rec = self.sudo().env['hr.employee'].search([('user_id', '=', self.env.uid)], limit=1)
            if self.env.user.has_group('ks_aupl_custom.quality_users_group'):
                rec.dest_loc_domain = f"""[('id','in',{
                self.env.ref('ks_aupl_custom.stock_location_hold_store_main').id,
                self.env.ref('ks_aupl_custom.stock_location_rej_main').id,
                rec.picking_type_id.warehouse_id.lot_stock_id.id
                })]"""
            else:
                rec.dest_loc_domain = "[]"

    @api.depends('origin')
    def _compute_partner_id(self):
        for rec in self:
            if rec.origin and rec.origin.startswith('P'):
                po_id = self.env['purchase.order'].search([('name', '=', rec.origin)], limit=1)
                rec.rel_partner_id = po_id.partner_id if po_id else False

            elif rec.origin and rec.origin.startswith('S'):
                so_id = self.env['sale.order'].search([('name', '=', rec.origin)], limit=1)
                rec.rel_partner_id = so_id.partner_id if so_id else False

            else:
                rec.rel_partner_id = False

    @api.depends('origin')
    def _compute_in_challan(self):
        sale = self.env['sale.order']
        for rec in self:
            if rec.picking_type_code != 'incoming':
                rec.in_challan_number = None
                rec.in_challan_pdf = None
                rec.in_challan_pdf_name = None
                continue
            so = sale.search([('name','=',rec.origin)], limit=1)
            if so:
                rec.in_challan_number = so.in_challan_number if so.in_challan_number else rec.in_challan_number
                rec.in_challan_pdf = so.in_challan_pdf if so.in_challan_pdf else rec.in_challan_pdf
                rec.in_challan_pdf_name = so.in_challan_pdf_name if so.in_challan_pdf_name else rec.in_challan_pdf_name


    def _set_in_challan(self):
        sale = self.env['sale.order']
        for rec in self:
            so = sale.search([('name', '=', rec.origin)], limit=1)
            if so:
                so.in_challan_number = rec.in_challan_number if rec.in_challan_number else so.in_challan_number
                so.in_challan_pdf = rec.in_challan_pdf if rec.in_challan_pdf else so.in_challan_pdf
                so.in_challan_pdf_name = rec.in_challan_pdf_name if rec.in_challan_pdf_name else so.in_challan_pdf_name
    #To Avoid Image restriction
    # @api.constrains('upload_e_way_bill')
    # def _check_upload_e_way_bill(self):
    #     for record in self:
    #         if record.job_type == 'job_work' and not record.upload_e_way_bill:
    #             raise models.ValidationError("E WayBill is mandatory for Job Work type.")

    @api.depends('origin')
    def _compute_job_type(self):
        for record in self:
            if record.origin:
                sale_order = self.env['sale.order'].search([('name', '=', record.origin)], limit=1)
                if sale_order:
                    record.job_type = sale_order.job_type
                    record.is_sale_order = True
                    record.sale_order_id = sale_order.id
                else:
                    record.job_type = False
                    record.is_sale_order = False
                    record.sale_order_id = False
            else:
                record.job_type = False
                record.is_sale_order = False
                record.sale_order_id = False

    # @api.depends('origin')
    # def _compute_is_sale_order(self):
    #     for record in self:
    #         record.is_sale_order = record.origin and record.origin.startswith('S')

    def populate_inspection_report(self):
        self.ensure_one()
        for move in self.move_ids_without_package:
            existing_report = self.inspection_report_ids.filtered(lambda r: r.product_id == move.product_id)
            if existing_report:
                existing_report.write({
                    'quantity': move.quantity,
                    'original_qty': move.product_uom_qty,
                })
            else:
                line = [(0,0,{
                    'product_id': move.product_id.id,
                    'quantity': move.quantity,
                    'material_type': move.product_id.material_type,
                    # 'quality_status': 'acceptable',
                    'original_qty': move.product_uom_qty,
                })]
                self.inspection_report_ids = line

    def _create_backorder(self):
        res = super()._create_backorder()
        # if QA created BO after inspection to move products to stock
        if res and self.env.context.get('skip_backorder') and (res.location_dest_id.is_rejection_location or res.location_dest_id.is_hold_location) and res.location_id.is_quality_location:
            res.location_dest_id = res.picking_type_id.default_location_dest_id.id
            res.populate_inspection_report()
        return res

    def action_confirm(self):
        # Call the original method and store the result
        res = super().action_confirm()

        for picking in self:
            # Process only incoming, sale orders with job work
            # if picking.picking_type_code == 'incoming' and picking.is_sale_order and picking.job_type == 'job_work':
            #     for line in picking.move_ids_without_package:
            #         # Validate customer-related fields
            #         if not line.customer_item_code:
            #             raise UserError(f"Please add customer item code for {line.product_id.name}")
            #         if not line.customer_hsn:
            #             raise UserError(f"Please add customer HSN code for {line.product_id.name}")
            #         if line.customer_price == 0.0:
            #             raise UserError(f"Customer price cannot be 0.0 for {line.product_id.name}")

            # If the picking is in a quality location, populate the inspection report
            if picking.is_quality_location:
                picking.populate_inspection_report()

        return res

    def write(self, vals):
        res = super(StockPicking, self).write(vals)
        for rec in self:
            if 'move_ids_without_package' in vals and rec.is_quality_location:
                rec.populate_inspection_report()
        return res

    # function is moved to SO this is not needed
    def send_email_to_customer(self):
        self.ensure_one()

        if self.is_inspection_mail_send:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Error',
                    'message': 'Mail was already sent.',
                    'type': 'danger',
                }
            }

        if not self.inspection_report_ids :
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Warning',
                    'message': 'Please fill Inspection Report to send email.',
                    'type': 'warning',
                }
            }

        line_without_inspection = self.inspection_report_ids.filtered(
            lambda ins_line: not ins_line.nature_of_inspection or not ins_line.qc_checker_name)
        if line_without_inspection:
            raise ValidationError('Please complete inspection report first.')

        template = self.env.ref('ks_aupl_custom.inspection_email_template')

        if template:
            # Prepare attachments
            attachments = []
            for report in self.inspection_report_ids:
                if report.photo_ids:  # Assuming photo_ids is the field for multiple images
                    for photo in report.photo_ids:
                        attachments.append((photo.name, photo.datas))

            email_to = self.rel_partner_id.email
            if not email_to:
                self.message_post(body=f'{self.rel_partner_id.name} does not have email configured.')
                # raise ValidationError(f'{self.rel_partner_id.name} does not have email configured.')
            purchase_manager_id = self.env['ir.config_parameter'].sudo().get_param(
                        'purchase_requisition_manager')
            purchase_manager_user_id = self.env['res.users'].search([('id', '=', int(purchase_manager_id))])
            email_cc = purchase_manager_user_id.email if purchase_manager_user_id else ''

            # Send email with attachments
            template.with_context(email_to=email_to, email_cc=email_cc).send_mail(self.id, force_send=True, email_values={'attachments': attachments})

            self.message_post(body="Confirmation Email Sent with Attachments")
            self.is_inspection_mail_send = True
            return {
                'type': 'ir.actions.client',
                'tag': 'soft_reload',
                'params': {
                    'next': {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': 'Success',
                            'message': 'Email sent successfully with attachments',
                            'type': 'success'
                        }
                    }
                }
            }
        else:
            self.is_inspection_mail_send = False
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Error',
                    'message': 'Email template not found',
                    'type': 'danger',
                }
            }

    @api.model
    def send_on_hold_notification(self, picking):
        # Get the Sale Order linked to the picking
        order = picking.sale_id
        hold_loc_id = self.env.ref('ks_aupl_custom.stock_location_hold_store_main').id
        if not order:
            order = self.env['sale.order'].search([('name','=',picking.origin)])
            if not order: #If SO not found then search in the PO
                order = self.env['purchase.order'].search([('name', '=', picking.origin)])
        if order:
            # Get the salesperson linked to the sale order
            salesperson = order.user_id
            product_names = ', '.join(ins_line.product_id.name for ins_line in
                                      picking.inspection_report_ids.filtered(lambda line: line.quantity>0))
            order.message_post(body=f"{self.env.user.name} has put {product_names} on hold/rej: {picking.name}")
            if salesperson:
                # Prepare the context to pass into the email template
                ctx = {
                    'salesperson_name': salesperson.name,
                    'email_to': salesperson.email,
                    'email_cc': '',  # You can add CC if needed
                    'object': picking,  # The picking object, which will be passed to the template
                    'hold_rej_location': 'on hold' if picking.location_dest_id.id == hold_loc_id else 'reject'
                }

                # Find the email template you want to use (in this case, inspection_email_template)
                email_template = self.env.ref(
                    'ks_aupl_custom.on_hold_notification')  # Use the correct XML ID of the template

                if email_template:
                    # Send the email using the template with the context
                    email_template.with_context(ctx).send_mail(picking.id, force_send=True)

    def button_validate(self):
        # if any(move.sample_size == 0 for move in self.move_ids) and self.picking_type_code == 'outgoing':
        #     raise ValidationError(_('Please enter Sample Size'))
        # if not self.inspection_report_ids and self.picking_type_code == 'incoming':
        #     raise ValidationError(
        #         _('You will not be able to process the incoming shipment without Inspection details filled.'))
        hold_loc_id = self.env.ref('ks_aupl_custom.stock_location_hold_store_main').id
        rej_loc_id = self.env.ref('ks_aupl_custom.stock_location_rej_main').id
        for picking in self:
            # Process only incoming, sale orders with job work because if we did not click on line odoo will not raise
            # validation for required field
            # employee_rec = self.env['hr.employee'].search([('user_id', '=', self.env.uid)], limit=1)
            if not picking.is_inspection_complete and picking.is_quality_location:
                raise ValidationError(_('Please complete inspection report before Validating this transfer.'))
            if self.env.user.has_group('ks_aupl_custom.quality_users_group'):
                if picking.location_dest_id.id not in [hold_loc_id,rej_loc_id]:
                    raise ValidationError(_('You are only allowed to validate transfers to the Hold or Rejection location. Please contact store user for the next step.'))
                elif not self.env.context.get('skip_backorder') and picking.location_dest_id.id in [hold_loc_id,rej_loc_id]:
                    self.send_on_hold_notification(picking)
            if picking.picking_type_code == 'incoming':
                for line in picking.move_ids_without_package:
                    # Validate customer-related fields
                    if picking.is_sale_order and picking.job_type == 'job_work':
                        if not line.customer_item_code:
                            raise UserError(f"Please add SFG item code for {line.product_id.name}")
                        if not line.customer_hsn:
                            raise UserError(f"Please add SFG HSN code for {line.product_id.name}")
                        if float_is_zero(line.customer_price, precision_digits=2):
                            raise UserError(f"SFG Cost cannot be 0.0 for {line.product_id.name}")
                    if any(not ml.no_of_box for ml in line.move_line_ids):
                        raise UserError(f"Please added Number of Boxes received for {line.product_id.name}")
                    # if not line.no_of_box:
                    #     raise UserError(f"Please add number of box for {line.product_id.name}")
                    # if not line.box_count:
                    #     raise UserError(f"Please add Pcs/Box for {line.product_id.name}")
            # commenting this for returning only rejection
            # if picking.picking_type_code == 'outgoing' and not picking.is_out_jobwork:
            #     search_account_team = self.env['crm.team'].search([('name', '=', 'Account Team')])
            #     for line in picking.move_ids_without_package:
            #         if line.quantity > 0 and line.ok_qty <=0:
            #             raise UserError(f"Please add OK Qty. for {line.product_id.name}")
            #         if line.quantity > 0 and line.ok_boxes <=0:
            #             raise UserError(f"Please add OK Boxes for {line.product_id.name}")

            if picking.picking_type_code == 'internal' and picking.is_quality_location:
                line_without_inspection = picking.inspection_report_ids.filtered(lambda ins_line: not ins_line.nature_of_inspection or not ins_line.qc_checker_name)
                if line_without_inspection and picking.location_dest_id.id in [hold_loc_id,rej_loc_id]:
                    raise ValidationError('Please complete inspection report first.')
                    # pass the Ok qty to MO for job work
                # if picking.sale_order_id and picking.job_type == 'job_work' and picking.location_dest_id.id not in [hold_loc_id,rej_loc_id]:
                #     mo_ids = picking.sudo().sale_order_id.mrp_production_ids
                #     if mo_ids:
                #         for line in picking.move_ids_without_package:
                #             mo_id = mo_ids.filtered(lambda mo: mo.product_id.id == line.sale_line_id.product_id.id)
                #             if mo_id:
                #                 for mo in mo_id:
                #                     mo.grn_qty += line.quantity

            if picking.picking_type_code == 'internal':
                requisition_id = self.requisition_order_id
                if not requisition_id.fg_transfer and not requisition_id.fixture_transfer:
                    email_to = requisition_id.request_by_user.partner_id.email
                    if email_to:
                        context_data = {
                                        'email_to': email_to,
                                        }
                        template_id = self.env.ref('ks_aupl_custom.internal_transfer_validate_mail_template')
                        template_id.with_context(context_data).send_mail(picking.id, force_send=True)

                if self.requisition_order_id.requisition_type.requisition_type_name in ['UV1 MTN', 'UV2 MTN']:
                    search_account_team = self.env['crm.team'].search([('name', '=', 'Account Team')])
                    email_to = search_account_team.user_id.work_email or search_account_team.user_id.login
                    if email_to:
                        context_data = {
                            'email_to': email_to,
                        }
                        template_id = self.env.ref('ks_aupl_custom.internal_transfer_validate_uv_mtn_mail_template')
                        template_id.with_context(context_data).send_mail(picking.id, force_send=True)

            if picking.picking_type_code == 'outgoing':
                search_account_team = self.env['crm.team'].search([('name', '=', 'Account Team')])
                if search_account_team:
                    email_to = search_account_team.user_id.work_email or search_account_team.user_id.login
                    if email_to:
                        context_data = {
                            'email_to': email_to,
                        }
                        template_id = self.env.ref('ks_aupl_custom.delivery_order_mail_template')
                        template_id.with_context(context_data).send_mail(picking.id, force_send=True)

        res = super().button_validate()

        for picking in self:
            if not picking.forced_accounting_date:
                continue

            forced_date = picking.forced_accounting_date

            # ------------------------------------------------
            # 1. Update stock.move.line date
            # ------------------------------------------------
            move_lines = picking.move_line_ids.filtered(
                lambda ml: ml.state == 'done'
            )

            move_lines.sudo().write({
                'date': forced_date,
            })

            # ------------------------------------------------
            # 2. Update accounting date via valuation layers
            # ------------------------------------------------
            valuation_layers = self.env['stock.valuation.layer'].sudo().search([
                ('stock_move_id', 'in', picking.move_ids.ids)
            ])

            account_moves = valuation_layers.mapped('account_move_id').filtered(
                lambda m: m.state == 'posted'
            )

            for move in account_moves:
                # Step 1: Unpost
                move.button_draft()

                # Step 2: Clear sequence + update date
                move.write({
                    'name': False,  # 🔑 THIS IS THE KEY
                    'date': forced_date,
                    'posted_before': False,
                })

                # Step 3: Repost → sequence regenerated correctly
                move.action_post()
        return res

    # def do_pass_check_quantity(self):
    #     self.ensure_one()
    #     quality_states = {
    #         'colour': {},
    #         'size': {},
    #         'tape test': {},
    #         'packing': {},
    #         'aql 0.0%': {},
    #         'aql 1.5%': {},
    #         'aql 4.0%': {},
    #     }
    #
    #     for rec in self.check_ids:
    #         title_part = rec.title.split('-')[1].strip().lower()
    #         product_id = rec.product_id.id
    #         if title_part not in quality_states:
    #             continue
    #         if product_id not in quality_states[title_part]:
    #             quality_states[title_part][product_id] = {
    #                 'state': None,
    #                 'note': None,
    #                 'user_id': None,
    #                 'sample_1': None,
    #                 'sample_2': None,
    #                 'sample_3': None,
    #                 'sample_4': None,
    #                 'sample_5': None,
    #                 'defect_count': 0,
    #                 'defect_percent': 0,
    #             }
    #
    #         quality_states[title_part][product_id]['state'] = rec.quality_state
    #         quality_states[title_part][product_id]['note'] = rec.additional_note
    #         quality_states[title_part][product_id]['user_id'] = rec.user_id.name
    #         quality_states[title_part][product_id]['sample_1'] = rec.sample_1
    #         quality_states[title_part][product_id]['sample_2'] = rec.sample_2
    #         quality_states[title_part][product_id]['sample_3'] = rec.sample_3
    #         quality_states[title_part][product_id]['sample_4'] = rec.sample_4
    #         quality_states[title_part][product_id]['sample_5'] = rec.sample_5
    #
    #         if title_part.startswith('aql'):
    #             quality_states[title_part][product_id]['defect_count'] += rec.defect_count
    #             quality_states[title_part][product_id][
    #                 'defect_percent'] = rec.defect_percent
    #
    #     return quality_states
    #
    # def coa_approved_by(self):
    #     for rec in self:
    #         if not rec.approved_by:
    #             rec.approved_by = self.env.user.id

    def action_l10n_in_ewaybill_create(self):
        res = super().action_l10n_in_ewaybill_create()
        if res and res['res_id']:
            # if self.picking_id.sale_id and self.picking_id.sale_id.job_type == 'job_work':
            ewaybill = self.env['l10n.in.ewaybill'].browse(res['res_id'])
            ewaybill.write({'distance':self.partner_id.delivery_distance})
            if ewaybill.picking_id.sale_id and ewaybill.picking_id.sale_id.job_type != 'job_work':
                return res

            for move_line in ewaybill.move_ids:
                if move_line.sale_line_id:
                    move_line.with_context(ewaybill_price_no_manual=True).ewaybill_price_unit = move_line.sale_line_id.customer_price_unit
                    move_line.ewaybill_hsn_code = move_line.sale_line_id.hsn_code or move_line.product_id.l10n_in_hsn_code
                    move_line.write({'ewaybill_tax_ids':[(6,0,[])]})
                # elif move_line.eway_price:
                #     move_line.with_context(ewaybill_price_no_manual=True).ewaybill_price_unit = move_line.eway_price
                #     move_line.ewaybill_hsn_code = move_line.product_id.l10n_in_hsn_code
                #     move_line.write({'ewaybill_tax_ids': [(6, 0, [])]})

        return res


    # Assuming one box contains only one product if need then set product package manually on line
    def action_create_package(self):
        self.ensure_one()
        package_pool = self.env['stock.quant.package']
        move_line_pool = self.env['stock.move.line']
        stock_package_level = self.env['stock.package_level']
        for move in self.move_ids_without_package:
            # if move already contains line then continue. but need to handle the case when some lines are already there
            if not move.no_of_box:
                raise UserError('To create package please add number of boxes on line')

            if move.move_line_ids and move.no_of_box:
                move.move_line_ids.unlink()

            if not move.move_line_ids and move.no_of_box:
                no_of_box = move.no_of_box
                box_count = move.box_count
                move_lines = []
                for _ in range(0,no_of_box):
                    package = package_pool.create({})
                    location_dest_id = self.location_dest_id._get_putaway_strategy(
                        product=move.product_id,
                        quantity=box_count,
                        package=package)
                    move_line = move_line_pool.create({
                        'move_id': move.id,
                        'picking_id': self.id,
                        'lot_name': self.name if move.product_id.tracking == 'lot' and self.picking_type_code == 'incoming' else '',
                        'company_id': self.company_id.id,
                        'location_id': self.location_id.id,
                        'location_dest_id': location_dest_id.id,
                        'product_id': move.product_id.id,
                        'quantity': box_count,
                        'lot_id': self.requisition_order_id.lot_number_id.id if self.fg_transfer else None,
                        'result_package_id': package.id
                    })
                    move_lines.append(move_line)
                # stock_package_level.create({
                #     'package_id': package.id,
                #     'picking_id': self.id,
                #     'location_id': False,
                #     'location_dest_id': move_line.location_dest_id.id,
                #     'move_line_ids': [(6, 0, move_line.ids)],
                #     'company_id': self.company_id.id,
                # })

    def action_print_package_label(self):
        return self.env.ref('ks_aupl_custom.action_report_picking_packages_aupl')._get_action_dict()

    def action_notify_store_person(self):
        email_to = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.store_person_email_to_ids')
        email_to_list = ast.literal_eval(email_to)
        if email_to_list:
            template_id = self.env.ref('ks_aupl_custom.notify_store_person_mail_template')
            email_list = []
            partner_name = []
            for rec in email_to_list:
                user_id = self.env['res.users'].browse(rec)
                email_list.append(user_id.partner_id.email)
                partner_name.append(user_id.partner_id.name)
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
            url = base_url + f"/web?db={self._cr.dbname}#id={self.id}&view_type=form&model={self._name}"
            context_data = {'email_to': ', '.join(rec for rec in email_list if rec),
                            'partner_name': ', '.join(rec for rec in partner_name if rec),
                            'move_ids': self.move_ids_without_package,
                            'url': url,
                            }
            template_id.with_context(context_data).send_mail(self.id, force_send=True)
            self.message_post(body=f"Email sent to {', '.join(rec for rec in email_list if rec)} for transfer Product to Store")
            self.is_store_email_sent = True

        else:
            raise ValidationError(
                _('Please add the name of the Store person. Settings --> General Settings --> Inventory --> Add Store User'))


class StockPickingType(models.Model):
    _inherit = 'stock.picking.type'

    default_scrap_location_id = fields.Many2one('stock.location', string="Default Scrap Location")
    default_reject_location_id = fields.Many2one('stock.location', string="Default Reject Location")
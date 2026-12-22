# -*- coding: utf-8 -*-

from datetime import datetime

from markupsafe import Markup

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError



class PurchaseRequisition(models.Model):
    """Class for adding fields and functions for purchase requisition model."""
    _name = 'employee.purchase.requisition'
    _description = 'Material Requisition'
    _inherit = "mail.thread", "mail.activity.mixin"

    name = fields.Char(
        string="Reference No", readonly=True, default=lambda x: 'New')
    request_by_user = fields.Many2one(
        comodel_name='res.users', string='Requested By',
        required=True, help='Select an User', default=lambda self: self.env.uid)
    # dept_id = fields.Many2one(
    #     comodel_name='hr.department', string='Department',
    #     related='request_by_user.department_id', store=True,
    #     help='Select an department')
    user_id = fields.Many2one(
        comodel_name='res.users',
        string='Request To',
        related="requisition_type.responsible_user_id",
        help='Select a user who is responsible for requisition')
    requisition_date = fields.Datetime(
        string="Requisition Date",
        default=lambda self: fields.Datetime.now(),
        help='Date of requisition')
    receive_date = fields.Datetime(
        string="Received Date", readonly=True,
        help='Received date')
    requisition_deadline = fields.Datetime(
        string="Requisition Deadline",
        help="End date of purchase requisition")
    company_id = fields.Many2one(
        comodel_name='res.company', string='Company',
        default=lambda self: self.env.company,
        help='Select a company')
    requisition_order_ids = fields.One2many(
        comodel_name='requisition.order',
        inverse_name='requisition_product_id',
        required=True)
    confirm_id = fields.Many2one(
        comodel_name='res.users',
        string='Confirmed By',
        default=lambda self: self.env.uid,
        readonly=True,
        help='User who confirmed the requisition.')
    manager_id = fields.Many2one(
        comodel_name='res.users',
        string='Store Manager',
        readonly=True, help='Select a department manager')
    requisition_head_id = fields.Many2one(
        comodel_name='res.users',
        string='Purchase By',
        readonly=True,
        help='User who purchase the requisition.')
    rejected_user_id = fields.Many2one(
        comodel_name='res.users',
        string='Rejected By',
        readonly=True,
        help='User who rejected the requisition')
    confirmed_date = fields.Datetime(
        string='Confirmed Date', readonly=True,
        help='Date of requisition confirmation')
    department_approval_date = fields.Datetime(
        string='Store Approval Date',
        readonly=True,
        help='Store approval date')
    approval_date = fields.Datetime(
        string='PO Create Date', readonly=True,
        help='PO Create date')
    reject_date = fields.Datetime(
        string='Rejection Date', readonly=True,
        help='Requisition rejected date')
    requisition_type = fields.Many2one('requisition.type', string='Requisition Type')
    source_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Source Location',
        help='Source location of requisition.',
        related='requisition_type.default_location_src_id'
    )
    destination_location_id = fields.Many2one(
        comodel_name='stock.location',
        string="Destination Location",
        help='Destination location of requisition.',
        related='requisition_type.default_location_dest_id'
    )
    # delivery_type_id = fields.Many2one(
    #     comodel_name='stock.picking.type',
    #     string='Delivery To',
    #     help='Type of delivery.')
    internal_picking_id = fields.Many2one(
        comodel_name='stock.picking.type',
        string="Internal Picking")
    requisition_description = fields.Text(
        string="Reason For Requisition")
    requisition_reason = fields.Many2one('requisition.reason',
        string="Reason For Requisition")
    purchase_count = fields.Integer(
        string='Purchase Count',
        help='Purchase count',
        compute='_compute_purchase_count')
    internal_transfer_count = fields.Integer(
        string='Internal Transfer count',
        help='Internal transfer count',
        compute='_compute_internal_transfer_count')
    state = fields.Selection(
        [('new', 'New'),
         ('quality','Quality'),
         ('waiting_store_approval', 'Waiting for Approval'),
         ('approved', 'Approved'),
         ('picking_created','Picking Created'),
         ('waiting_po_approval', 'Waiting PO Approval'),
         ('order_created', 'PO Created'),
         ('received', 'Received'),
         ('cancelled', 'Cancelled')],
        default='new', copy=False, tracking=True)

    mo_id = fields.Many2one(
        comodel_name='mrp.production', string='MO Ref')
    product_id = fields.Many2one(
        comodel_name='product.product', string='MO Product')
    fixture_product_id = fields.Many2one(related="mo_id.fixture_product_id")
    product_qty = fields.Float('Quantity')
    hide_create_internal_transfer = fields.Boolean('Hide Internal', compute='_compute_hide_internal_transfer_btn')
    hide_create_po_button = fields.Boolean('Hide PO button', compute='_compute_hide_po_btn')
    hide_show_receive_button = fields.Boolean('Hide receive button', compute="_compute_hide_receive_button")
    is_user_id_a_log_user = fields.Boolean(compute='_compute_hide_receive_button')
    req_domain = fields.Char('Requisition Domain', default='[]')
    fg_transfer = fields.Boolean(related="requisition_type.fg_transfer",store=True)
    fixture_transfer = fields.Boolean(related="requisition_type.fixture_transfer",store=True)
    do_quality = fields.Boolean(related="requisition_type.do_quality",store=True)
    is_mtn = fields.Boolean(compute='_compute_is_mtn', store=True)
    lot_number_id = fields.Many2one(related="mo_id.lot_producing_id")
    status = fields.Selection([("accepted", "Accepted"), ("rejected", "Rejected"), ("under_hold", "Under Hold")], string="Status")
    checked_by_id = fields.Many2one('hr.employee', string="Checked By")
    approved_by_id = fields.Many2one('hr.employee', string="Approved By")
    service_color = fields.Many2one('color.color', related="mo_id.service_color")
    mo_state = fields.Selection(related='mo_id.state', string="MO state", store="True")
    check_pending_transfers = fields.Integer('Pending Transfers',compute="_check_any_pending_transfers")
    coa_inspection_ids = fields.One2many('coa.inspection', 'inverse_id_requisition', string="Picking")
    sale_order_id = fields.Many2one('sale.order','Sale Order',related='mo_id.sale_order_id',store=True)
    partner_id = fields.Many2one('res.partner','Customer',related='sale_order_id.partner_id',store=True)
    coa_attachment_ids = fields.Many2many('ir.attachment',string='COA Attachment')
    coa_message = fields.Char('COA Message')
    has_coa = fields.Boolean('Has COA',compute="_compute_has_coa")
    ok_produced_fg = fields.Integer(related="mo_id.ok_produced_fg",depends=['mo_id.ok_produced_fg'])
    total_fg_scrap = fields.Integer(related="mo_id.total_fg_scrap",depends=['mo_id.total_fg_scrap'])
    packing_man_hours = fields.Float('Packing Man Hours')
    loading_unloading_man_hours = fields.Float('Loading & Unloading Man Hours')

    def _compute_has_coa(self):
        for rec in self:
            rec.has_coa = False
            if rec.do_quality:
                if rec.coa_inspection_ids:
                    rec.has_coa = True
                else:
                    rec.has_coa = False

    @api.depends('requisition_type.code')
    def _compute_is_mtn(self):
        for rec in self:
            code = rec.requisition_type.code or ''
            rec.is_mtn = 'MTN' in code

    def populate_coa_inspection_report(self):
        self.ensure_one()
        self.name = self._generate_name()

        # commenting it because Number of box will be added by store person
        # if self.fg_transfer:
        #     if self.requisition_order_ids:
        #         for rec in self.requisition_order_ids:
        #             if rec.number_of_boxes <= 0:
        #                 raise ValidationError(_("Please enter number of boxes!"))

        partner_id = self.partner_id
        self.coa_inspection_ids = [(5, 0, 0)]
        lines = []
        for req_line in self.requisition_order_ids:
            product_template = req_line.product_id.product_tmpl_id
            matching_vals = product_template.coa_inspection_ids.filtered(lambda coa: coa.customer_id == partner_id)
            if matching_vals:
                lines.append((0, 0, {
                    'product_id': req_line.product_id.id,
                    'demanded_qty': req_line.quantity,
                    # 'type_of_defect': matching_vals[0].type_of_defect,
                    'critical_val': matching_vals[0].critical_val if matching_vals[0].type_of_defect == 'visual' else None,
                    'major_val': matching_vals[0].major_val if matching_vals[0].type_of_defect == 'visual' else None,
                    'minor_val': matching_vals[0].minor_val if matching_vals[0].type_of_defect == 'visual' else None
                }))
        if lines:
            self.coa_inspection_ids = lines
        self.state = 'quality'
        template_id = self.env.ref('employee_purchase_requisition.email_template_coa_inspection')
        quality_user_group = self.env.ref('ks_aupl_custom.quality_users_group')
        quality_user = quality_user_group.users.partner_id.mapped('email')
        email_to = quality_user[0]
        quality_user.remove(email_to)
        email_cc = quality_user
        context_data = {'email_to':email_to,
                        'email_cc':','.join(email_cc),
                        'requisition_id':self.id
                    }
        template_id.with_context(context_data).send_mail(self.id, force_send=True)

    @api.onchange('requisition_type')
    def reset_lines(self):
        for rec in self:
            if rec.requisition_type.fixture_transfer:
                rec.requisition_order_ids = [(5, 0, 0)]
                if rec.fixture_product_id:
                    rec.requisition_order_ids = [(0, 0, {
                        'product_id': rec.fixture_product_id.id
                    })]

    @api.model
    def create(self,vals):
        line_data = self._context.get('default_requisition_order_ids')
        if line_data:
            requisition_lines = vals['requisition_order_ids']
            for requisition in requisition_lines:
                for rec in line_data:
                    data = requisition[2]
                    demand_qty = data.get('demand_qty')
                    if not demand_qty:
                        if requisition[2]['product_id']== rec['product_id']:
                            requisition[2]['demand_qty'] = rec['demand_qty']
                            line_data.remove(rec)
        res = super(PurchaseRequisition,self).create(vals)
        return res

    @api.depends('state')
    def _check_any_pending_transfers(self):
        for requisition in self:
            pickings = self.env['stock.picking'].search([('requisition_order_id', '=', requisition.id), ('state', '!=', 'done')])
            requisition.check_pending_transfers = len(pickings)


    @api.depends_context('uid')
    def _compute_hide_receive_button(self):
        picking_pool = self.env['stock.picking']
        for rec in self:
            # Hide the receive button if the request is not made by the current user
            if rec.request_by_user.id == self.env.uid:
                rec.hide_show_receive_button = self.fg_transfer
            elif rec.user_id.id == self.env.uid:
                rec.hide_show_receive_button = not self.fg_transfer
            else:
                rec.hide_show_receive_button = True
                # Check if there are any unfinished pickings for the requisition order
            pickings = picking_pool.search([('requisition_order_id', '=', rec.id), ('state', '!=', 'done')])
            rec.hide_show_receive_button |= bool(pickings)
            rec.is_user_id_a_log_user = rec.user_id.id == self.env.uid

    @api.depends('requisition_order_ids.requisition_type')
    def _compute_hide_internal_transfer_btn(self):
        for rec in self:
            internal_transfer_line = rec.requisition_order_ids.filtered(lambda line: line.requisition_type == 'internal_transfer')
            rec.hide_create_internal_transfer = len(internal_transfer_line) == 0 or rec.user_id.id != self.env.uid

    def _compute_hide_po_btn(self):
        for rec in self:
            po_line = rec.requisition_order_ids.filtered(lambda line: line.requisition_type == 'purchase_order')
            rec.hide_create_po_button = not bool(po_line)


    # @api.onchange('requisition_order_ids')
    # def _onchange_requisition_type(self):
    #     picking_type_mapping = {'purchase_order': 'incoming', 'internal_transfer': 'internal'}
    #     for rec in self.requisition_order_ids:
    #         if rec.requisition_type:
    #             picking_type_code = picking_type_mapping.get(rec.requisition_type)
    #             if picking_type_code:
    #                 picking_type_id = self.env['stock.picking.type'].search([('code', '=', picking_type_code)], limit=1)
    #                 if picking_type_id:
    #                     rec.requisition_product_id.write({'internal_picking_id': picking_type_id.id})

    # @api.constrains('requisition_order_ids', 'state')
    # def _check_requisition_order_ids(self):
    #     for rec in self:
    #         if not rec.requisition_order_ids :
    #             raise ValidationError(_("Requisition Orders are mandatory"))

    @api.constrains('requisition_deadline')
    def _check_requisition_deadline(self):
        for rec in self:
            if rec.requisition_deadline < fields.Datetime.now():
                    raise ValidationError(_("Past date cannot be selected as Requisition Deadline"))

    @api.model
    def _generate_name(self):
        if self.requisition_type and self.requisition_type.code:
            code = self.requisition_type.code
            year = self.requisition_date.year
            sequence = self._get_sequence_number(year)
            return f"{code}/{year}/{str(sequence).zfill(5)}"
        return "New"

    def _get_sequence_number(self, year):
        # Fetch the maximum existing sequence number for the same document type and year
        self.ensure_one()
        domain = [
            ('requisition_type', '=', self.requisition_type.id), ('name', '!=', False), ('name', '!=', 'New'),
            ('requisition_date', '>=', datetime.now().replace(year=year, month=1, day=1, hour=0, minute=0, second=0)),
            ('requisition_date', '<=', datetime.now().replace(year=year, month=12, day=31, hour=23, minute=59, second=59)),
            ('company_id', '=', self.company_id.id)
        ]
        last_record = self.sudo().search(domain, order='id desc', limit=1)
        if last_record:
            return int(last_record.name.split('/')[-1]) + 1  # Increment the sequence
        return 1  # Start from 1 if no record found

    def create_coa_line(self):
        partner_id = self.partner_id
        self.coa_inspection_ids = [(5, 0, 0)]  # Clear existing lines
        lines = []

        for req_line in self.requisition_order_ids:
            product_template = req_line.product_id.product_tmpl_id
            matching_vals = product_template.coa_inspection_ids.filtered(lambda coa: coa.customer_id == partner_id)

            if matching_vals:
                # Copy rt_line as a list of dicts
                rt_line_vals = []
                for rt in matching_vals[0].rt_line:
                    rt_line_vals.append((0, 0, {
                        'test_name': rt.test_name.id,
                        'expected': rt.expected.id,
                    }))

                lines.append((0, 0, {
                    'product_id': req_line.product_id.id,
                    'demanded_qty': req_line.quantity,
                    'critical_val': matching_vals[0].critical_val,
                    'major_val': matching_vals[0].major_val,
                    'minor_val': matching_vals[0].minor_val,
                    'rt_line': rt_line_vals,
                }))

        if lines:
            self.coa_inspection_ids = lines

    def action_confirm_requisition(self):
        """Function to confirm purchase requisition"""
        if self.do_quality:
            # requisition_line = self.requisition_order_ids[0]
            # product_template = requisition_line.product_id.product_tmpl_id
            # partner_id = self.partner_id
            # matching_vals = product_template.coa_inspection_ids.filtered(lambda coa: coa.customer_id == partner_id)
            # if not matching_vals:
            #     raise ValidationError("COA Inspection not found on Products")
            if not self.coa_inspection_ids and not self.coa_attachment_ids:
                raise ValidationError("Either COA Inspection line or COA Attachment  must be provided for quality.")


        if not self.do_quality:
            self.name = self._generate_name()
        self.write({'state': 'waiting_store_approval'})
        self.confirm_id = self.env.uid
        self.confirmed_date = fields.Datetime.now()

        # for rec in self.requisition_order_ids:
        #     if self.fg_transfer and rec.number_of_boxes == 0:
        #         raise ValidationError(f'Please add number of box for {rec.product_id.name}')

        mail_template_id = self.env.ref('employee_purchase_requisition.email_template_purchase_requisition_confirmed')
        if mail_template_id and self.user_id.id != self.env.uid:
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
            url = base_url + f"/web?db={self._cr.dbname}#id={self.id}&view_type=form&model={self._name}"
            mail_template_id.with_context(url=url).send_mail(self.id, force_send=True)

    @api.onchange('requisition_type')
    def onchange_requisition_type(self):
        src_location_id = self.requisition_type.default_location_src_id
        if src_location_id:
            self.requisition_order_ids.write({'source_location_id': src_location_id.id})

    def create_internal_transfer(self):
        if not self.destination_location_id:
            raise ValidationError('Please select Destination Location')

        source_location_groups = {}
        is_waiting_for_po = False
        for rec in self.requisition_order_ids:
            if rec.requisition_type == 'internal_transfer':
                if self.fg_transfer and rec.number_of_boxes <= 0:
                    raise ValidationError(_("Please enter number of boxes!"))

                # For MTN, source location comes from stock_quant_id; for MRN, from order
                source_location = rec.source_location_id or self.source_location_id
                if not source_location:
                    raise ValidationError('Please select source location for %s' % rec.product_id.name)

                if rec.is_mtn:
                    if not rec.stock_quant_id:
                        raise ValidationError('Please select source stock quant for %s' % rec.product_id.name)

                    # Validate requested quantity does not exceed available quantity in the selected lot
                    available_qty = rec.stock_quant_id.available_quantity
                    if rec.quantity > available_qty:
                        raise ValidationError(_(
                            'Requested quantity %(req)s exceeds available quantity %(avail)s for %(product)s (Lot: %(lot)s).',
                            req=rec.quantity, avail=available_qty,
                            product=rec.product_id.name,
                            lot=rec.stock_quant_id.lot_id.name or _('N/A')
                        ))

                if source_location not in source_location_groups:
                    source_location_groups[source_location] = {}

                # Group by product_id within the same source_location
                if rec.product_id.id not in source_location_groups[source_location]:
                    source_location_groups[source_location][rec.product_id.id] = {
                        'product': rec.product_id,
                        'quantity': 0,
                        'uom': rec.uom,
                        'no_of_box': 0,
                        'box_count': 0,
                        'lots': {}  # lot_id -> quantity
                    }

                # Sum up the quantity for the same product in the same location
                source_location_groups[source_location][rec.product_id.id]['quantity'] += rec.quantity
                source_location_groups[source_location][rec.product_id.id]['no_of_box'] += rec.number_of_boxes

                # Track quant-level quantities for move lines (lot + package + owner) only for MTN
                if rec.is_mtn and rec.stock_quant_id:
                    quant = rec.stock_quant_id
                    quant_key = (
                        quant.lot_id.id if quant.lot_id else False,
                        quant.package_id.id if quant.package_id else False,
                        quant.owner_id.id if quant.owner_id else False,
                    )
                    if quant_key not in source_location_groups[source_location][rec.product_id.id]['lots']:
                        source_location_groups[source_location][rec.product_id.id]['lots'][quant_key] = 0.0
                    source_location_groups[source_location][rec.product_id.id]['lots'][quant_key] += rec.quantity

                rec.is_picking_created = True
            else:
                is_waiting_for_po = True

        for source_location, products in source_location_groups.items():
            picking_values = {
                'location_id': source_location.id,
                'location_dest_id': self.destination_location_id.id,
                'picking_type_id': source_location.warehouse_id.int_type_id.id,
                'requisition_order_id': self.id,
                'origin': self.mo_id.name if self.mo_id else '',
                'move_ids_without_package': []
            }

            # For each product in the source location, create a move with lot-specific move lines
            for product_id, product_data in products.items():
                move_vals = {
                    'name': product_data['product'].name,
                    'product_id': product_data['product'].id,
                    'product_uom': product_data['uom'].id,
                    'product_uom_qty': product_data['quantity'],
                    'location_id': source_location.id,
                    'location_dest_id': self.destination_location_id.id,
                    'no_of_box': product_data['no_of_box'],
                    'box_count': product_data['box_count'],
                }

                # Only pre-create move lines for MTN with explicit lot selection;
                # for MRN let action_assign() apply FIFO automatically
                if product_data['lots']:
                    move_line_commands = []
                    for (lot_id, package_id, owner_id), lot_qty in product_data['lots'].items():
                        line_vals = {
                            'product_id': product_data['product'].id,
                            'product_uom_id': product_data['uom'].id,
                            'quantity': lot_qty,
                            'location_id': source_location.id,
                            'location_dest_id': self.destination_location_id.id,
                            'package_id': package_id,
                            'owner_id': owner_id,
                        }
                        if lot_id:
                            line_vals['lot_id'] = lot_id
                        move_line_commands.append((0, 0, line_vals))
                    move_vals['move_line_ids'] = move_line_commands

                picking_values['move_ids_without_package'].append((0, 0, move_vals))

            picking = self.env['stock.picking'].create(picking_values)
            picking.action_assign()

        if is_waiting_for_po:
            self.state = 'waiting_po_approval'
        else:
            self.state = 'picking_created'


    def action_store_approval(self):
        for rec in self.requisition_order_ids:
            if rec.requisition_type == 'internal_transfer' and rec.is_mtn:
                if not rec.stock_quant_id:
                    raise ValidationError('Please select source location for %s' % rec.product_id.name)
                if rec.quantity > rec.stock_quant_id.available_quantity:
                    raise ValidationError(_(
                        'Requested quantity %(req)s exceeds available quantity %(avail)s for %(product)s (Lot: %(lot)s).',
                        req=rec.quantity, avail=rec.stock_quant_id.available_quantity,
                        product=rec.product_id.name,
                        lot=rec.stock_quant_id.lot_id.name or _('N/A')
                    ))
        for rec in self:
            po_lines = rec.requisition_order_ids.filtered(lambda line: line.requisition_type == 'purchase_order')

            if po_lines and not self.env.user.has_group('ks_aupl_custom.group_tool_room'):
                # Send mail to purchase manager
                mail_template_id = self.env.ref(
                    'employee_purchase_requisition.email_template_notify_purchase_requisition')
                if mail_template_id:
                    purchase_manager_id = self.env['ir.config_parameter'].sudo().get_param(
                        'purchase_requisition_manager')
                    if not purchase_manager_id:
                        raise ValidationError('Please set purchase manager in settings')
                    purchase_manager_user_id = self.env['res.users'].search([('id', '=', int(purchase_manager_id))])
                    base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
                    url = base_url + f"/web?db={rec._cr.dbname}#id={rec.id}&view_type=form&model={rec._name}"
                    context_dict = {
                        'po_lines': po_lines,
                        'url': url,
                        'manager_name': purchase_manager_user_id.name,
                        'purchase_manager_email': purchase_manager_user_id.email,
                    }
                    mail_template_id.with_context(context_dict).send_mail(rec.id, force_send=True)

            # Send notification to the requestor
            requestor_email = rec.request_by_user.email
            if requestor_email:
                requestor_template_id = self.env.ref(
                    'employee_purchase_requisition.email_template_notify_requestor_approval')
                if requestor_template_id and rec.request_by_user.id != self.env.user.id:
                    requestor_template_id.with_context({
                        'requisition_name': rec.name,
                        'requestor_name': rec.request_by_user.name,
                    }).send_mail(rec.id, force_send=True)

            # Update the state and manager_id
            rec.state = 'approved'
            rec.manager_id = self.env.uid
            rec.department_approval_date = fields.Datetime.now()

    # def action_department_approval(self):
    #     """Approval from department"""
    #     for rec in self.requisition_order_ids:
    #         if rec.requisition_type == 'purchase_order' and not rec.partner_id:
    #             raise ValidationError('Select a vendor')
    #     self.write({'state': 'waiting_po_approval'})
    #     self.manager_id = self.env.uid
    #     self.department_approval_date = fields.Date.today()

    def action_department_cancel(self):
        """Cancellation from department (Rejecting the requisition)"""
        return self.env.ref('employee_purchase_requisition.action_rejection_reason_wizard')._get_action_dict()

    # def action_head_approval(self):
    #     """Approval from department head"""
    #     self.write({'state': 'approved'})
    #     self.requisition_head_id = self.env.uid
    #     self.approval_date = fields.Date.today()

    def action_head_cancel(self):
        """Cancellation from department head"""
        self.write({'state': 'cancelled'})
        self.rejected_user_id = self.env.uid
        self.reject_date = fields.Datetime.now()

    def action_create_po(self):
        purchase_pool = self.env['purchase.order']
        message_lines = []  # List to store individual messages for each action
        po_msg_lines = {}
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        for rec in self.requisition_order_ids:
            if rec.requisition_type == 'purchase_order':
                if not rec.partner_id:
                    raise ValidationError('Please add vendor')

                # Search for any draft purchase order with the same vendor
                any_draft_po_id = purchase_pool.search(
                    [('partner_id', '=', rec.partner_id.id), ('state', '=', 'draft')], order='date_order DESC', limit=1)

                if any_draft_po_id:
                    # Add new product line to the existing purchase order
                    po_line = any_draft_po_id.order_line.filtered(lambda line: line.product_id == rec.product_id)
                    if po_line:
                        po_line.product_qty += rec.quantity
                        req_url = base_url + '/web#id=' + str(
                            self.id) + '&view_type=form&model=employee.purchase.requisition'
                        if any_draft_po_id not in po_msg_lines:
                            po_msg_lines[any_draft_po_id] = [(_("<b>%s</b> qty increase by %s due to <b><a href='%s'>%s</a></b>") % (
                                    rec.product_id.name, rec.quantity, req_url, self.name))]
                        else:
                            po_msg_lines[any_draft_po_id].append(_("<b>%s</b> qty increase by %s due to <b><a href='%s'>%s</a></b>") % (
                                rec.product_id.name, rec.quantity, req_url, self.name))
                    else:
                        any_draft_po_id.write({
                            "order_line": [(0, 0, {
                                'product_id': rec.product_id.id,
                                'product_qty': rec.quantity,
                            })]
                        })

                    # add requisition ref if not
                    if self not in any_draft_po_id.requisition_order_ids:
                        if not any_draft_po_id.origin:
                            any_draft_po_id.origin = ''
                        new_origin = any_draft_po_id.origin + ',' + self.mo_id.name if self.mo_id else any_draft_po_id.origin
                        any_draft_po_id.write({
                            'requisition_order_ids' : [(4,self.id)],
                            'origin': new_origin
                        })
                    
                    # Generate a clickable link to the purchase order
                    po_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url') + '/web#id=' + str(
                        any_draft_po_id.id) + '&view_type=form&model=purchase.order'
                    message_lines.append(
                        _("<b>%s</b> added to the existing PO: <b><a href='%s'>%s</a></b>") % (
                        rec.product_id.name, po_url, any_draft_po_id.name))
                else:
                    # Create a new purchase order
                    new_po = self.env['purchase.order'].create({
                        'partner_id': rec.partner_id.id,
                        'requisition_order_ids': [(4,self.id)],
                        "origin": self.mo_id.name if self.mo_id else '', 
                        "order_line": [(0, 0, {
                            'product_id': rec.product_id.id,
                            'product_qty': rec.quantity,
                        })]
                    })
                    new_po.message_post(
                        body=Markup((_("<b>%s</b> by %s") % (
                                rec.product_id.name, self.name)))
                    )
                    # Generate a clickable link to the new purchase order
                    po_url = base_url + '/web#id=' + str(
                        new_po.id) + '&view_type=form&model=purchase.order'
                    message_lines.append(_("New purchase order created for <b>%s</b>: <b><a href='%s'>%s</a></b>") % (
                    rec.product_id.name, po_url, new_po.name))

        # Post a single summary message at the end of the loop
        if po_msg_lines:
            for po, msg in po_msg_lines.items():
                po.message_post(
                    body=Markup("<br>".join(msg))
                )
        if message_lines:
            self.message_post(
                body=Markup("<br>".join(message_lines))  # Join all the messages into a single one
            )

        self.state = 'order_created'
        self.requisition_head_id = self.env.uid
        self.approval_date = fields.Datetime.now()



    def _compute_internal_transfer_count(self):
        """Function to compute the transfer count"""
        self.internal_transfer_count = self.env['stock.picking'].search_count([
            ('requisition_order_id', '=', self.id)])

    def _compute_purchase_count(self):
        """Function to compute the purchase count"""
        self.purchase_count = self.env['purchase.order'].search_count([
            ('requisition_order_ids', '=', self.id)])

    def action_receive(self):
        """Received purchase requisition"""
        self.write({'state': 'received'})
        self.receive_date = fields.Datetime.now()
        mail_template_id = self.env.ref('employee_purchase_requisition.email_template_purchase_requisition_received')
        if mail_template_id and self.user_id.id != self.env.uid:
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
            url = base_url + f"/web?db={self._cr.dbname}#id={self.id}&view_type=form&model={self._name}"
            mail_template_id.with_context(url=url).send_mail(self.id, force_send=True)

    def get_purchase_order(self):
        """Purchase order smart button view"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Purchase Order',
            'view_mode': 'tree,form',
            'res_model': 'purchase.order',
            'context': {'create': False},
            'domain': [('requisition_order_ids', '=', self.id)],
        }

    def get_internal_transfer(self):
        """Internal transfer smart tab view"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Internal Transfers',
            'view_mode': 'tree,form',
            'res_model': 'stock.picking',
            'context': {'create':False},
            'domain': [('requisition_order_id', '=', self.id)],
        }

    def action_print_report(self):
        """Print purchase requisition report"""
        data = {
            'employee': self.request_by_user.name,
            'records': self.read(),
            'order_ids': self.requisition_order_ids.read(),
        }
        return (self.env.ref(
            'employee_purchase_requisition.'
            'action_report_purchase_requisition').report_action(
            self, data=data))

    def action_set_default_location(self):
        """
        This method sets the default location in the `source_location_ids` one2many field
        based on the parent record's `source_location_ids`.
        """
        for record in self:
            # Get the default location (in this case, the first one from the parent or some logic)
            if record.source_location_id:
                default_location = record.source_location_id.id  # You can adjust this logic if needed

                # Update all lines in the `source_location_ids` one2many field
                for line in record.requisition_order_ids:
                    line.source_location_id = default_location  # Set the location for each line in the one2many field

                # Optionally, if needed, trigger the onchange or any custom logic after setting locations

        return True


    # @api.constrains('requisition_order_ids')
    # def check_quantity(self):
    #     for record in self:
    #         product_ids = record.requisition_order_ids.filtered(lambda r: r.product_id == record.product_id)
    #
    #         total_demand_qty = sum(product_ids.mapped('demand_qty'))
    #         total_qty = sum(product_ids.mapped('quantity'))
    #
    #         if total_demand_qty > record.product_qty:
    #             raise ValidationError("Total demand quantity cannot be more than MO Quantity.")
    #         if total_qty > record.product_qty:
    #             raise ValidationError("Total quantity cannot be more than MO Quantity.")

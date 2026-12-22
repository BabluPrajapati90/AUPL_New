# -*- coding: utf-8 -*-

from datetime import datetime

from odoo import api, fields, models, _, exceptions
from odoo.exceptions import ValidationError, UserError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    bonus_partner_id = fields.Many2one(
        'res.partner',
        string="Default Bonus Partner",
        config_parameter='ks_employee_bonus.bonus_partner_id',
        help="Select the default partner to be associated with bonus records. This partner will be used as the default when creating bonus entries."
    )
    

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    job_type = fields.Selection(
        [('job_work', 'Job Work'), ('self_prod', 'Self Production'), ('mould_mf', 'Mould Manufacturing')],
        string='Job Type')
    # in_picking_ids = fields.Many2many('stock.picking', string="Receipts", copy=False)
    operation_note = fields.Char('Operations', copy=False)
    job_work_count = fields.Integer('Job Order Count', compute="_count_job_work_order")
    job_order_pdf = fields.Binary("Job Order/PO Upload",copy=False)
    origin = fields.Char(tracking=True)
    job_order_pdf_name = fields.Char("PDF Name",copy=False)

    in_picking_ref = fields.Many2one('stock.picking', 'Incoming Receipt', domain="[]",copy=False)
    in_challan_number = fields.Char("Customer Challan No",copy=False)
    in_challan_pdf = fields.Binary("Customer Challan",copy=False)
    in_challan_pdf_name = fields.Char("In Customer PDF Name",copy=False)

    title = fields.Char("Title", default="Sir/Mam")
    top_content = fields.Html('Top content')
    important_note = fields.Html('Important note')
    specification = fields.Html('Specifications')
    tentative = fields.Html('Tentative info')
    terms_and_condition = fields.Html('Terms and condition')
    procedure = fields.Html('Procedure')
    scheduling = fields.Html('Scheduling')
    rejection = fields.Html('Rejection')
    complaint_and_debit = fields.Html('Complaint and Debit Notes')

    payment_terms = fields.Html('Payment terms', compute='_compute_payment_terms', store=True)

    scrap_count = fields.Float(string='Scrapped Quantity', compute='_compute_scrap_count')

    incoterm_text = fields.Char(string='Incoterm Text', readonly=True)

    # process_ids = fields.Many2many('mrp.process', string="Process")
    payment_count = fields.Integer(string="payment count", compute="_count_payments",copy=False)
    proforma_line_ids = fields.One2many(
        'proforma.line', 'sale_order_id', string='Proforma Lines'
    )
    price_subtotal_amt = fields.Monetary(string='Total excl', compute='_compute_total_amt')
    price_total_amt = fields.Monetary(string='Total incl', compute='_compute_total_amt')
    price_total_tax_amt = fields.Monetary(string='Tax', compute='_compute_total_amt')
    contact_name = fields.Char('Contact Person Name')
    expected_receive_date = fields.Datetime('Expected Goods Receiving Date', copy=False)
    hide_on_sale_calender = fields.Boolean('Hide on Sale Calender')

    create_grn = fields.Boolean(string='Create GRN', tracking=3, default=True, help='If the sales order is reconfirmed and you want to re-create GRN then this field will be True.')

    # is_bom_request_sent = fields.Boolean(default=False,copy=False)
    # is_bom_created = fields.Boolean(compute="compute_is_bom_created",copy=False)

    # @api.depends('order_line.product_id','order_line.product_template_id')
    # def compute_is_bom_created(self):
    #     for rec in self:
    #         products_without_bom = rec.order_line.filtered(
    #             lambda sol: sol.product_template_id.detailed_type == "product" and not sol.product_id.bom_ids).mapped(
    #             'product_id')
    #         if products_without_bom or not rec.order_line:
    #             rec.is_bom_created = False
    #         else:
    #             rec.is_bom_created = True

    @api.depends('proforma_line_ids.price_subtotal')
    def _compute_total_amt(self):
        for order in self:
            order.price_subtotal_amt = sum([line.price_subtotal for line in order.proforma_line_ids])
            order.price_total_amt = sum([line.price_total for line in order.proforma_line_ids])
            order.price_total_tax_amt = sum([line.tax_amt for line in order.proforma_line_ids])

    def _count_payments(self):
        for rec in self:
            rec.payment_count = len(self.env['account.payment'].search(
                [('sale_id', '=', rec.id)]))

    @api.depends('payment_term_id')
    def _compute_payment_terms(self):
        for record in self:
            payment_term_name = record.payment_term_id.name if record.payment_term_id else '__________'
            record.payment_terms = f"""
                <ol>
                    <li>Payment Terms:
                        {payment_term_name}
                        Credit. Once the credit limit of
                        ___
                        lakhs is exhausted, First
                        Party needs
                        to release payment against previous invoices.
                    </li>
                    <li>
                        First three transactions 50% advance and balance Against proforma invoice before delivery after then 30 days credit.
                    </li>
                    <li>
                        First three transactions 50% advance and balance Against proforma invoice before delivery.
                    </li>
                    <li>
                        50% with Purchase Order, 25% after submission of T1 (trial 1) samples and 25% after final trial and approval of samples.
                    </li>
                    
                </ol>
                """

    @api.onchange('incoterm')
    def _onchange_incoterm(self):
        for rec in self:
            if rec.incoterm:
                rec.incoterm_text = rec.incoterm.name
            else:
                rec.incoterm_text = '_________'
        self.set_terms_and_condition()

    @api.onchange('expected_receive_date')
    def onchange_expected_receive_date(self):
        for rec in self:
            if rec.expected_receive_date:
                if rec.expected_receive_date.date() < datetime.today().date():
                    raise ValidationError(
                        _('Expected Goods Receiving Date cannot be previous date. Please select a future date'))


    def action_view_delivery_custom(self):

        ctx = {
            'create': False,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': 'View Delivery',
            'view_mode': 'tree',
            'res_model': 'stock.picking',
            'context': ctx,
            'domain': [('id', 'in', list(self.picking_ids.ids))],
        }

    @api.depends('order_line.move_ids.scrapped', 'order_line.move_ids.product_uom_qty','mrp_production_ids')
    def _compute_scrap_count(self):
        for order in self:
            scrap_count = 0
            for line in order.order_line:
                # Get related manufacturing orders
                manufacturing_orders = self.env['mrp.production'].search([
                    ('origin', '=', order.name),
                    ('product_id', '=', line.product_id.id)
                ])

                # Get scrapped moves from raw materials
                scrap_count += sum(mo.scrap_count for mo in manufacturing_orders)
            order.scrap_count = scrap_count
        self._count_job_work_order()

    def action_view_scraps(self):
        self.ensure_one()
        manufacturing_orders = self.env['mrp.production'].search([
            ('origin', '=', self.name),
        ])

        action = self.env["ir.actions.actions"]._for_xml_id("stock.action_stock_scrap")

        if len(manufacturing_orders) == 1:
            # If there's only one manufacturing order, use it directly
            action['domain'] = [('production_id', '=', manufacturing_orders.id)]
            action['context'] = dict(self._context, default_origin=manufacturing_orders.name)
        else:
            # If there are multiple manufacturing orders, use their IDs in the domain
            action['domain'] = [('production_id', 'in', manufacturing_orders.ids)]
            action['context'] = dict(self._context, default_origin=self.name)

        return action

    @api.onchange('job_type','partner_id')
    def set_terms_and_condition(self):
        for sale_order in self:
            if sale_order.job_type == 'job_work':
                sale_order.terms_and_condition = f"""
                <ol>                    
                    <li>
                        Rejection allowance ____% of ordered material.
                    </li>
                    <li>
                        Delivery - {sale_order.incoterm_text}
                    </li>

                    <li>
                        All taxes if applicable will be charged extra. (As per GST)
                    </li>
                    <li>
                        This is not included the plastic component cost.
                    </li>
                    <li>
                        Jigs will be made after receiving payment in advance.
                    </li>
                    <li>
                        <span class="fw-bold text-decoration-underline ">Jig Charges:</span>
                        <ol style="list-style-type:upper-alpha">
                            <li>
                                UPTO 70 MM DIA ₹ 30000/ C. 70 TO 100 MM DIA ₹ 40000/ D. 100 TO 125
                                MM
                                DIA ₹ 50000/
                                (50% Will be paid by client and 50% will be paid by Aadinath
                                Uvpack Pvt. Ltd.).
                            </li>
                            <li>
                                Estimated Jig development time – Minimum 15 Days after receiving payment
                                against Jig Charges.
                            </li>
                        </ol>
                    </li>
                    <li>
                        <span class="fw-bold text-decoration-underline">Lead time:</span>
                        <ol style="list-style-type:upper-alpha">
                            <li>
                                ____ days after receiving the material can vary as per demand.
                            </li>
                            <li>
                                10 to 12 days after receiving the material if purchase order is received
                                20 days in advance.
                            </li>
                        </ol>
                    </li>
                    <li>
                        <span class="fw-bold text-decoration-underline">Sampling Charges:</span>
                        Sampling cost will be Rs. 3000 for 10 pcs per color and this amount will be
                        adjusted
                        according to our MOQ once the order is placed.
                    </li>
                    <li>
                        <span class="fw-bold text-decoration-underline">Packing Charges:</span>
                        ₹___/pcs extra on above given prices.
                    </li>
                    <li>Any kind of quality or quantity discrepancy should be intimated within 7 days
                        after receipt of material.
                    </li>
                    <li>
                        <span class="fw-bold text-decoration-underline ">Inspection:</span>
                        First time inspection per item will be held at Aadinath Uvpack Pvt. Ltd. premises so
                        that acceptable quality standards
                        could be established.
                    </li>
                    <li>
                        <span class="fw-bold text-decoration-underline">Validity:</span>
                        Due to fluctuation in prices of raw material, validity of quotation is 30 days.
                    </li>
                    <li>
                        <span class="fw-bold text-decoration-underline">Line losses charges:</span>
                        Shared prices are as per our MOQ. For less order quantity line losses charges
                        will be
                        applicable.

                    </li>
                    
                    <li>Under force majeure condition supplies can be delayed without any penalty.
                    </li>
                </ol>
                """
                sale_order.tentative = """
                This is a tentative price, actual cost will be determined after processing the first commercial lot.
                Colors other than silver, golden & rose gold glossy and matt finish will be charged 0.10/- paisa extra (can vary item to item) on the rate given above.
                """
                sale_order.important_note = """
                Moulding defect and Oil on plastic by way of silicone spray and from mould ejectors and
                improper handling will not be considered as our fault and will be charged in full.
                """
                sale_order.complaint_and_debit = """
                                <ol>
                                <li>If the First Party observes any defects in the components supplied by the Second
                                    Party, it will
                                    intimate the First Party within
                                    ___
                                    days of receipt of material via an email including
                                    complete
                                    details of rejected material’s batch number, rejected quantity and box image etc.
                                </li>
                                <li>In case of any debit by First Party, the same will be informed through an email
                                    within
                                    ___
                                    days
                                    from date of invoice. Debit note will be accepted only after receiving the material
                                    from the First
                                    Party, post thorough inspection, given that packing standards mentioned are
                                    followed.
                                </li>
                                <li>Packing standard of Rejection ; The rejected material should be packed in the same
                                    way it was
                                    packed when the material was sent by the Second Party, so that there will be scope
                                    of rework
                                    and to avoid scratches. Mis-handling and scratches will not be considered as the
                                    Second Party’s
                                    fault.
                                </li>
                                <li>Debit material freight will be paid by the Second Party .</li>
                            </ol>
                                """
                sale_order.rejection = """
                <ol>
                                <li>The Parties agree to __% rejection allowance on quantity
                                    of approximately 1 lakh
                                    &amp; process
                                    loss
                                    during metallizing, excluding the normal wear and tear or damage acceptable in the
                                    trade.
                                    Incase quantity is less than 1 lakh, the rejection rate would be higher than
                                    standard.
                                </li>
                                <li>However, if in any specific case a higher/lower rejection allowance/process loss is
                                    acceptable,
                                    the same will be specifically communicated in writing.
                                </li>
                                <li>Rejection would be returned to the First Party, however 2-3% rejection is
                                    unrecoverable and
                                    would not be returned.
                                </li>
                            </ol>
                """
                sale_order.top_content = f"""
                <p style="text-indent: 4em; line-height: 1.5;">
                        THIS AGREEMENT made between
                        is made on <b>{sale_order.date_order.day}</b>
                        day of <b>{sale_order.date_order.strftime('%B')}</b>
                        year <b>{sale_order.date_order.year}</b> between First Party - <b>{sale_order.partner_id.name}</b>
                        having its registered office and factory at <b>{' ' if not sale_order.partner_shipping_id.parent_id.name else sale_order.partner_shipping_id.parent_id.name + ', '} {sale_order.partner_shipping_id.name}, {sale_order.partner_shipping_id.street}{' ' if sale_order.partner_shipping_id.street2 else ''}{sale_order.partner_shipping_id.street2 if sale_order.partner_shipping_id.street2 else ''}, {sale_order.partner_shipping_id.city}, {sale_order.partner_shipping_id.state_id.name}, {sale_order.partner_shipping_id.zip if sale_order.partner_shipping_id.zip else ''}
                        </b> here in after referred to as FIRST PARTY
                        and
                        Second Party - <b>Aadinath Uvpack Pvt. Ltd. MSME NO. {sale_order.company_id.msme_no}</b> having its office
                        at
                        CP-7, Pitampura, New Delhi 110034 and factory at
                        Plot no. 8, Phase 5, Sector 53, Kundli Industrial Estate, Haryana 131028 hereinafter
                        referred to as
                        SECOND PARTY. Individually referred to as Party and collectively referred to as Parties.
                    </p>
                    <p  style="text-indent: 4em;">
                        WHEREAS the First Party is a manufacturer of rigid plastic packaging for
                        ____
                        and the Second Party has a facility for metallizing the plastic components. The First
                        Party has entered
                        into an agreement with the Second Party, for the metalizing of the products by the
                        Second Party on the
                        products to be supplied by the First Party.
                    </p>
                """
                sale_order.procedure = """
                <ol>
                                <li>The First Party will supply the products for uv metalizing to the Second Party</li>
                                <li>The first party will give the purchase order as per agreed MOQ (Minimum Order
                                    Quantity).
                                    For
                                    less
                                    order quantity price will be revised
                                </li>
                                <li>The First Party will provide the colour and specifications for metallizing of the
                                    products
                                    sent to the
                                    Second Party.
                                </li>
                                <li>The Second Party will send back the received goods, after metalizing to the First
                                    Party,
                                    as
                                    per the
                                    specifications provided.
                                </li>
                                <li>All movement of goods from one Party to the other Party will be accompanied by the
                                    requisite
                                    forms of various government departments applicable at that time.
                                </li>
                                <li>The First Party will ensure that the components sent for metallizing are free from
                                    defects
                                    / Silicone oil, Moulding surface defects such as scratches, dots, and grease marks
                                    in
                                    components
                                    which can cause problems in the metallizing process will be considered First Party
                                    fault
                                    and
                                    charged in full by Second Party.
                                </li>
                                <li>If the Second Party observes any defects in the components supplied by the First
                                    Party,
                                    it
                                    will
                                    intimate the First Party in this regard and the issue will be resolved with mutual
                                    discussion before
                                    production.
                                </li>
                                <li>First time quality approval and inspection- per item will be held at Second Party&apos;s
                                    factory
                                    premises in order to understand the First Party&apos;s requirements and to establish
                                    acceptable
                                    quality
                                    standards as per the customer&apos;s specification.
                                </li>
                                <li>The Second Party will ensure that all the goods are sent back to the First Party as
                                    per
                                    the agreed
                                    timelines.
                                </li>
                            </ol>
                """
                sale_order.scheduling = """
                <ol>
                                <li>The First Party will provide the projection of expected quantities to be processed
                                    by
                                    the
                                    Second
                                    Party in advance to ensure capacity allocation and timely processing of the
                                    components.
                                    The
                                    First
                                    Party should send the components to the Second Party allowing a minimum 1 week of
                                    conducting
                                    the incoming inspection.
                                </li>
                                <li>
                                    For scheduled supply payment terms apply, payment delays can lead to delay in
                                    supply.
                                </li>
                                <li>
                                    All timelines are subject to force majeure.
                                </li>
                                <li>
                                     In case of force majeure/fire or damage of goods in Aadinath (second party), liability is only for loss of plastic components on its cost and not higher than the value mentioned in  the challan. (first party) can deduct the amount in 4 equal monthly installments.
                                </li>
                            </ol>
                """

            elif sale_order.job_type == 'self_prod':
                sale_order.terms_and_condition = f"""
                                <ol>
                <li>Delivery – {sale_order.incoterm_text}
                </li>
                <li>All taxes if applicable will be charged extra (as per GST)
                </li>
                <li>Lead time: For first order __ days after receiving the purchase order and 50% advance
                    payment.
                </li>
                <li>Sampling Charges: Rs. 3000 will be charged for 10 pcs per item per color. Amount will be
                    adjusted in the Commercial order whose order quantity will be as per agreed MOQ.
                </li>
                <li>Packing Charges: Tray packing charges are 0.25/- per piece.
                </li>
                <li>Any kind of quality or quantity discrepancy should be intimated within
                    seven days after receipt of material.
                </li>
                <li>Incase fluctuation in raw material price is greater than 5%, prices will be revised.
                </li>
                <li>Validity: Due to fluctuation in prices of raw material, validity of quotation is 30 days.
                </li>
                <li>Approval: First time approval and inspection per item will be held at Aadinath
                    Uvpack Pvt. Ltd’s premises in order to establish acceptable quality standards as per the
                    customer’s specification.
                </li>
                <li>Line losses charges: Shared prices are as per our MOQ. For less order quantity line
                    losses charges will be Applicable.
                </li>
                
                <li>Under force majeure condition supplies can be delayed without any penalty.
                </li>
                <li>All disputes are subject to New Delhi jurisdiction.
                </li>
            </ol>
                                """
                sale_order.tentative = """
                    This is price is tentative, actual cost will be determined after processing the first commercial lot.
                    
                """

            elif sale_order.job_type == 'mould_mf':
                sale_order.terms_and_condition = """
                <ol>
                        <li>
                            All taxes if applicable will be charged extra. (As per GST)

                        </li>
                        <li>
                            Mould development time: 60 working days.

                        </li>
                        <li>
                            Incase fluctuation in raw material price is greater than 5%, prices will be
                            revised.
                        </li>
                        
                        <li>
                            Freight charges: freight charges included if quantity is more than 1 lac pcs.
                        </li>
                    </ol>                
                """
                sale_order.specification = """
                <ol>
                    <li>Material used for core and cavities is ___.</li>
                    <li>Material used for mould base is ___</li>
                    <li>The quotation is without the hot runner temperature controller</li>
                    <li>Mould accessories are by ____.</li>
                </ol>
                """

            if sale_order.job_type in ['self_prod', 'mould_mf']:
                sale_order.procedure = """
                <ol>
                                <li>
                                    The First Party will give a confirmed purchase order ___
                                    days prior to dispatch to
                                    the Second Party.
                                </li>
                                <li>After receiving the purchase order from the First Party, the Second Party will do
                                    ___
                                </li>
                                <li>First party will give the purchase order as per agreed MOQ (Minimum order of
                                    quantity). For less
                                    order quantity price will be revised.
                                </li>
                                <li>Incase fluctuation in raw material price is greater than 5%, prices will be revised
                                    by the Second
                                    Party.
                                </li>
                                <li>The First Party will provide the colour reference sample and specifications for
                                    metallizing.
                                </li>
                                <li>The Second Party will send metalized samples to the First Party for approval.
                                </li>
                                <li>All movement of goods from one Party to the other Party will be accompanied by the
                                    requisite
                                    forms of various government departments applicable at that time.
                                </li>
                                <li>The Second Party will ensure that ready material post moulding and metalizing is
                                    sent to the First
                                    Party as per agreed timelines
                                </li>
                            </ol>
                """
                sale_order.complaint_and_debit = """
                <ol>
                                <li>
                                    If the First Party observes any defects in the components supplied by the Second
                                    Party, it will
                                    intimate the First Party within
                                    ___
                                    days of receipt of material via an email including
                                    complete
                                    details of rejected material’s batch number, rejected quantity and box image etc.
                                </li>
                                <li>In case of any debit by First Party, the same will be informed through an email
                                    within
                                    ___
                                    days
                                    from date of invoice. Debit note will be accepted only after receiving the material
                                    from the First
                                    Party, post thorough inspection, given that packing standards mentioned are
                                    followed. Rejected
                                    material must be sent to the Second Party against delivery challan.
                                </li>
                                <li>Packing standard of Rejection ; The rejected material should be packed in the same
                                    way it was
                                    packed when the material was sent by the Second Party, so that there will be scope
                                    of rework
                                    and to avoid scratches. Mis-handling and scratches will not be considered as the
                                    Second Party’s
                                    fault.
                                </li>
                                <li>Debit material freight will be paid by the Second Party .
                                </li>
                            </ol>
                """
                sale_order.rejection = """
                <ol>
                    <li>The Parties agree to normal wear and tear or damage acceptable in the trade.
                    </li>
                </ol>
                """
                sale_order.top_content = f"""
                <p style="text-indent: 4em; line-height: 1.5;">
                        THIS AGREEMENT made between
                        is made on <b>{sale_order.date_order.day}</b>
                        day of <b>{sale_order.date_order.strftime('%B')}</b>
                        year <b>{sale_order.date_order.year}</b> between First Party - <b>{sale_order.partner_id.name}</b>
                        having its registered office and factory at <b>{' ' if not sale_order.partner_shipping_id.parent_id.name else sale_order.partner_shipping_id.parent_id.name + ', '}{sale_order.partner_shipping_id.name}, {sale_order.partner_shipping_id.street}{' ' if sale_order.partner_shipping_id.street2 else ''}{sale_order.partner_shipping_id.street2 if sale_order.partner_shipping_id.street2 else ''}, {sale_order.partner_shipping_id.city if sale_order.partner_shipping_id.city else ''}, {sale_order.partner_shipping_id.state_id.name if sale_order.partner_shipping_id.state_id.name else ''}, {sale_order.partner_shipping_id.zip if sale_order.partner_shipping_id.zip else ''}
                        </b> here in after referred to as FIRST PARTY
                        and
                        Second Party - <b>Aadinath Uvpack Pvt. Ltd. MSME NO. {sale_order.company_id.msme_no}</b> having its office
                        at
                        CP-7, Pitampura, New Delhi 110034 and factory at
                        Plot no. 8, Phase 5, Sector 53, Kundli Industrial Estate, Haryana 131028 hereinafter
                        referred to as
                        SECOND PARTY. Individually referred to as Party and collectively referred to as Parties.
                    </p>
                    <p  style="text-indent: 4em;">
                        WHEREAS the First Party is a buyer of moulded and metalized components and the Second
                        Party has a facility for moulding and metallizing plastic components. The First Party has
                        entered into an
                        agreement with the Second Party for procurement of moulding and metalizing of products.
                    </p>
                """
                sale_order.scheduling = """
                <ol>
                                <li>The First Party will provide the projection of expected quantities to be processed
                                    by the Second
                                    Party in advance to ensure capacity allocation and timely processing of the
                                    components.
                                </li>
                                <li>
                                    For scheduled supply payment terms apply, payment delays can lead to delay in
                                    supply.
                                </li>
                                <li>
                                    All timelines are subject to force majeure.
                                </li>
                                <li>
                                     In case of force majeure/fire or damage of goods in Aadinath (second party), liability is only for loss of plastic components on its cost and not higher than the value mentioned in  the challan. (first party) can deduct the amount in 4 equal monthly installments.
                                </li>
                            </ol>
                """
    #To Avoid Image restriction
    # @api.constrains('in_challan_pdf')
    # def _check_pdf_file(self):
    #     for record in self:
    #         if record.in_challan_pdf:
    #             file_content = base64.b64decode(record.in_challan_pdf)
    #             if file_content[:4] != b'%PDF':
    #                 raise ValidationError("You can only upload PDF file...")

    #To Avoid Image restriction
    # @api.constrains('job_order_pdf')
    # def _check_pdf_file(self):
    #     for record in self:
    #         if record.job_order_pdf:
    #             file_content = base64.b64decode(record.job_order_pdf)
    #             if file_content[:4] != b'%PDF':
    #                 raise ValidationError("You can only upload PDF file...")

    @api.model
    def _get_all_mos(self, mrp_production_ids):
        all_mos = set()  # A set to ensure unique MO entries

        # Recursive function to get all MOs from MOs that are part of this Sale Order
        def fetch_mos(mo):
            all_mos.add(mo.id)
            # If the MO has child MOs, recurse to collect them
            for child_mo in mo._get_children():
                fetch_mos(child_mo)

        # Fetch MOs from the Sale Order
        for mrp in mrp_production_ids:
            fetch_mos(mrp)

        return all_mos

    def _count_job_work_order(self):
        sudo_self = self.sudo()
        # data = sudo_self.env['procurement.group']._read_group([('sale_id', 'in', self.ids)], ['sale_id'],
        #                                                       ['id:recordset'])
        # mrp_productions = {}
        # for sale, procurement_groups in data:
        #     mrp_productions[
        #         sale.id] = procurement_groups.stock_move_ids.created_production_id.procurement_group_id.mrp_production_ids | procurement_groups.mrp_production_ids

        for so in sudo_self:
            # mrp_production_ids = mrp_productions.get(so.id, sudo_self.env['mrp.production'])
            # if mrp_production_ids:
                # distinct_child_ids = list()
                # for mrp in mrp_production_ids:
                #     distinct_child_ids.append(mrp.id)
                #     distinct_child_ids += mrp._get_children().ids
                # child_ids = mrp_production_ids[0]._get_children().ids
                # all_ids = mrp_production_ids.ids + distinct_child_ids
                # all_ids = distinct_child_ids
            child_mo_ids = self._get_all_mos(self.mrp_production_ids)
            distinct_child_mo_id = set(child_mo_ids)
            im_mo_ids = self.env['mrp.production'].search([('origin', '=', self.name)])
            if im_mo_ids:
                im_mo_with_child = self._get_all_mos(im_mo_ids)
                distinct_child_mo_id = distinct_child_mo_id.union(im_mo_with_child)
            so.job_work_count = len(distinct_child_mo_id)
            so.mrp_production_count = len(distinct_child_mo_id)
            # else:
            #     so.job_work_count = len(mrp_production_ids)

            # Iterate over each sale order line
            for sale_line in so.order_line:
                scrap_sfg = 0
                scrap_fg = 0
                untraced_scrap = 0
                for mo in so.mrp_production_ids:
                    if mo.scrap_ids and mo.product_id == sale_line.product_id:
                        scrap_fg += sum(sc.scrap_qty for sc in mo.scrap_ids if sc.product_id == mo.product_id and sc.state == 'done' and sc.scrap_location_id.id != self.env.ref('ks_aupl_custom.stock_location_untraced').id)
                        untraced_scrap += sum(sc.scrap_qty for sc in mo.scrap_ids if sc.product_id == mo.product_id and sc.state == 'done' and sc.scrap_location_id.id == self.env.ref('ks_aupl_custom.stock_location_untraced').id)
                        scrap_sfg += mo.total_sfg_scrap
                sale_line.write({
                    "scrap_fg": scrap_fg,
                    "scrap_qty": scrap_sfg,
                    "scrap_untraced": untraced_scrap,
                })
                # Collect the lot IDs for the sale line's product based on job work orders
                lot_ids = [mo.lot_producing_id for mo in so.mrp_production_ids if mo.lot_producing_id and mo.product_id == sale_line.product_id]

                # Update the sale order line with the lot_ids and other data
                if lot_ids:
                    sale_line.write({
                        'ok_qty': sum(lot.ok_produced_qty for lot in lot_ids),
                        'lot_ids': [(6, 0, [lot.id for lot in lot_ids])]  # 6 indicates "set" in Odoo relation
                    })
                    proforma_line_id = self.env['proforma.line'].search([('sale_order_line_id','=',sale_line.id)])
                    if proforma_line_id:
                        proforma_line_id.ok_qty = sale_line.ok_qty


    def send_inspection_mail_to_customer(self):
        self.ensure_one()
        done_pickings = self.picking_ids.filtered(lambda picking:picking.state == 'done'
                                                  and (picking.location_dest_id.is_rejection_location
                                                                 or picking.location_dest_id.is_hold_location)
                                                  and not picking.is_inspection_mail_send)
        if not done_pickings:
            raise ValidationError('There are no Transfers on hold/rejection')
        else:
            # without filling the inspection report pickings will not be validated
            if not self.partner_id.email:
                raise ValidationError(f'{self.partner_id.name} does not have email configured.')

            template = self.env.ref('ks_aupl_custom.inspection_email_template')
            for picking in done_pickings:
                # Prepare attachments
                attachments = []
                for report in picking.inspection_report_ids:
                    if report.photo_ids:  # Assuming photo_ids is the field for multiple images
                        for photo in report.photo_ids:
                            attachments.append((photo.name, photo.datas))

                email_to = self.partner_id.email
                # if not email_to:
                #     picking.message_post(body=f'{picking.partner_id.name} does not have email configured.')
                    # raise ValidationError(f'{self.rel_partner_id.name} does not have email configured.')
                # purchase_manager_id = self.env['ir.config_parameter'].sudo().get_param(
                #     'purchase_requisition_manager')
                # purchase_manager_user_id = self.env['res.users'].search([('id', '=', int(purchase_manager_id))])
                # email_cc = purchase_manager_user_id.email if purchase_manager_user_id else ''

                # Send email with attachments
                template.with_context(email_to=email_to, email_cc='').send_mail(picking.id, force_send=True,
                                                                                      email_values={
                                                                                          'attachments': attachments})

                picking.message_post(body="Confirmation Email Sent with Attachments")
                picking.is_inspection_mail_send = True
                self.message_post(body=f"Inspection email for {picking.name} sent with Attachments")

    def action_view_mrp_production_custom(self):
        self_sudo = self.sudo()
        mrp_user_group = self.env.ref('mrp.group_mrp_user')
        # distinct_child_ids = list()
        # for mrp in self.mrp_production_ids:
        #     distinct_child_ids.append(mrp.id)
        #     distinct_child_ids += mrp._get_children().ids
        # child_ids = mrp_production_ids[0]._get_children().ids
        # all_ids = mrp_production_ids.ids + distinct_child_ids
        # child_ids = self.mrp_production_ids[0]._get_children().ids
        # mo_ids = list(self_sudo.mrp_production_ids.ids)
        # all_mo_ids = mo_ids + child_ids
        child_mo_ids = self._get_all_mos(self.mrp_production_ids)
        distinct_child_mo_id = set(child_mo_ids)
        im_mo_ids = self.env['mrp.production'].search([('origin','=',self.name)])
        if im_mo_ids:
            im_mo_with_child = self._get_all_mos(im_mo_ids)
            distinct_child_mo_id = distinct_child_mo_id.union(im_mo_with_child)
        all_mo_ids = list(distinct_child_mo_id)
        ctx = {
            'create': False ,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': 'View Production',
            'view_mode': 'tree',
            'res_model': 'mrp.production',
            'context': ctx,
            'domain': [('id', 'in', all_mo_ids)],
        }

    def create(self, vals_list):
        order = super().create(vals_list)
        return order

    def action_open_packing_charges_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Packing Charges',
            'res_model': 'sale.packing.charge.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_sale_order_id': self.id},
        }

    def action_confirm(self):
        """checking for data validation"""
        packing_charges_product = self.env.ref('ks_aupl_custom.product_product_packing_charge_product_template')
        for rec in self:
            products_without_bom = rec.order_line.filtered(lambda sol: sol.product_template_id.detailed_type == "product" and not sol.product_id.bom_ids).mapped('product_id')
            if products_without_bom:
                raise exceptions.UserError(f"Please Add BOM for :{', '.join(prod.name for prod in products_without_bom)}")

            if rec.job_type == 'job_work':
                if not rec.expected_receive_date:
                    raise ValidationError(
                        _("Please input the following values: 'Expected Goods Receiving Date'"))
                if not all([rec.origin, rec.job_order_pdf]) and not rec.partner_id.is_po_not_required:
                    raise ValidationError(
                        _("Please input the following values: 'Job order/PO Number', 'Job Order/PO Upload'"))
                if not rec.order_line.filtered(
                        lambda sol: sol.product_template_id.detailed_type == "product" and sol.product_template_id.aupl_product_type == 'job_work'):
                    raise exceptions.UserError(_('Please add Job Work product'))

                for res in rec.order_line.filtered(lambda sol: sol.product_template_id.detailed_type=="product" and sol.product_template_id.aupl_product_type == 'job_work' ):
                    if not all([res.do_schedule_date, res.mo_schedule_date]) and res.is_fg:
                        raise ValidationError(
                            _(f"Please Enter UV Production & Dispatch Schedule Date for {res.product_id.name}"))
                    if not res.im_mo_schedule_date and res.is_sfg:
                        raise ValidationError(
                            _("Please input the 'IM Production Schedule Date'"))

            elif rec.job_type=='self_prod':
                if not all([rec.origin, rec.job_order_pdf]) and not rec.partner_id.is_po_not_required:
                    raise ValidationError(
                        _("Please input the following values: 'Job order/PO Number', 'Job Order/PO Upload'"))
                for res in rec.order_line.filtered(lambda sol: sol.product_template_id.detailed_type=="product" and sol.product_template_id.aupl_product_type == 'manufacture'):
                    if not all([res.im_mo_schedule_date,res.do_schedule_date, res.mo_schedule_date]) and res.is_fg:
                        raise ValidationError(
                            _(f"Please Enter IM, UV Production & Dispatch Schedule Date for {res.product_id.name}"))
                    if not all([res.im_mo_schedule_date,res.do_schedule_date]) and res.is_sfg:
                        raise ValidationError(
                            _("Please input the 'IM Production & Delivery Schedule Date'"))

            else:
                for res in rec.order_line.filtered(lambda sol: sol.product_template_id.detailed_type=="product" and sol.product_template_id.aupl_product_type in ['manufacture','job_work']):
                    if not res.mo_schedule_date and res.product_template_id.is_mould:
                        raise ValidationError(
                            _(f"Please Enter Mould Production Date for {res.product_id.name} in order line."))


            #Add validation if packing charges product has 0 unit price
            if rec.order_line.filtered_domain([('product_template_id','=',packing_charges_product.id),
                                               ('price_unit','=',0)]):
                raise ValidationError(
                    _("Please add unit price for the packing charges product or else you may remove it."))


        res = super(SaleOrder, self).action_confirm()
        self.set_terms_and_condition()
        for rec in self:
            if rec.job_type == 'job_work' and rec.create_grn:
                rec.create_picking()
                rec.create_grn = False
            if rec.job_type == 'self_prod':
                for sol_id in rec.order_line.filtered(lambda l: l.is_fg and l.product_id.bom_ids):
                    bom_id = sol_id.product_id.bom_ids[0]
                    # for bom_id in sol_id.product_id.bom_ids:
                    if sfg_comp_ln_ids := bom_id.bom_line_ids.filtered(lambda bl: bl.product_id.is_sfg):
                        for sfg_comp_ln in sfg_comp_ln_ids:
                            if not sfg_comp_ln.product_id.bom_ids:
                                raise ValidationError(f'{sfg_comp_ln.product_id.display_name} does not have any BOM, Please ask to create one.')
                            sfg_prod_bom = sfg_comp_ln.product_id.bom_ids[0]
            #               create MO for sfg product with sfg free qty
                            qty_to_order = sol_id.product_uom_qty - sfg_comp_ln.product_id.free_qty
                            if qty_to_order > 0:
                                self.env['mrp.production'].create({
                                    'sol_id': sol_id.id ,
                                    'product_id':sfg_comp_ln.product_id.id,
                                    'product_uom_id':sfg_comp_ln.product_uom_id.id,
                                    'bom_id':sfg_prod_bom.id,
                                    'product_qty': qty_to_order,
                                    'date_start': sol_id.im_mo_schedule_date,
                                    'origin': rec.name,
                                    'picking_type_id': sfg_prod_bom.picking_type_id.id,
                                    'location_src_id': sfg_prod_bom.picking_type_id.default_location_src_id.id,
                                    'location_dest_id': sfg_prod_bom.picking_type_id.default_location_dest_id.id
                                })
                # when SFG product on order line
                for sol_id in rec.order_line.filtered(lambda l: l.is_sfg):
                    if not sol_id.product_id.bom_ids:
                        raise ValidationError(f'{sol_id.product_id.display_name} does not have any BOM, Please ask to create one.')
                    sfg_prod_bom = sol_id.product_id.bom_ids[0]
                    # create MO for remaining qty
                    qty_to_order = sol_id.product_uom_qty - sol_id.qty_available_today

                    if qty_to_order > 0:
                        self.env['mrp.production'].create({
                            'product_id': sol_id.product_id.id,
                            'product_uom_id': sol_id.product_uom.id,
                            'bom_id': sfg_prod_bom.id,
                            'product_qty': qty_to_order,
                            'date_start': sol_id.im_mo_schedule_date,
                            'origin': rec.name,
                            'picking_type_id': sfg_prod_bom.picking_type_id.id,
                            'location_src_id': sfg_prod_bom.picking_type_id.default_location_src_id.id,
                            'location_dest_id': sfg_prod_bom.picking_type_id.default_location_dest_id.id
                        })


            # self.create_inspection_report_lines(rec)
            for mo in rec.mrp_production_ids:
                sale_line = mo.sale_line_id
                mo.service_color = sale_line.service_color
            #     # if sfg is added in saleline then IM production will be there
                if sale_line.im_mo_schedule_date and sale_line.is_sfg or sale_line.product_template_id.aupl_product_type == 'fixture':
                    mo.date_start = sale_line.im_mo_schedule_date

                elif sale_line.mo_schedule_date and sale_line.is_mould:
                #     search for mould MO and its child recursively and update date
                    mo.date_start = sale_line.mo_schedule_date
                    child_mo = self._get_all_mos(mo._get_children())
                    if child_mo:
                        child_mo_ids = self.env['mrp.production'].browse(list(child_mo))
                        child_mo_ids.date_start = sale_line.mo_schedule_date

                elif sale_line.mo_schedule_date and sale_line.is_fg:
                    mo.date_start = sale_line.mo_schedule_date

                    # im_schedule_date = sale_line.im_mo_schedule_date
                    # if not im_schedule_date:
            #             continue
            #         child_mo_ids = mo._get_children()
            #         for child_mo in child_mo_ids:
            #             child_mo.date_start = im_schedule_date
            #             child_mo.sale_order_id = rec.id
            #             if child_mo.lot_producing_id:
            #                 child_mo.lot_producing_id.customer_id= rec.partner_id.id
            #                 child_mo.lot_producing_id.mo_id = child_mo.id

            if rec.picking_ids:
                picking_sale_line_dates = rec.order_line.filtered(
                    lambda sol: sol.do_schedule_date).mapped('do_schedule_date')
                if picking_sale_line_dates:
                    """Assuming there will be only one DO for a SO"""
                    do_picking = rec.picking_ids.filtered(lambda pick: pick.picking_type_code == 'outgoing')
                    if do_picking and len(do_picking) == 1:
                        move_ids_without_package = do_picking.move_ids_without_package
                        if move_ids_without_package:
                            for move in move_ids_without_package:
                                order_line_id = move.sale_line_id
                                move.date = order_line_id.do_schedule_date
            for picking in rec.picking_ids:
                picking.po_document = rec.origin
                if not picking.partner_id:
                    picking.partner_id = rec.partner_id.id
        return res

    # def create_inspection_report_lines(self, sale_order):
    #     InspectionReport = self.env['inspection.report']  # Replace with actual model name
    #     for line in sale_order.order_line:
    #         if line.product_id.type == 'product':  # 'product' type indicates a storable product
    #             InspectionReport.create({
    #                 'picking_id': self.in_picking_ids.id,
    #                 'product_id': self.in_picking_ids.product_id.id,
    #                 'quantity': line.product_uom_qty,
    #             })




    def _prepare_picking(self,warehouse_id):
        in_pick = warehouse_id.in_type_id
        if not self.procurement_group_id:
            self.procurement_group_id = self.procurement_group_id.create({
                'name': self.name,
                'partner_id': self.partner_id.id
            })
        return {
            'picking_type_id': in_pick.id,
            'partner_id': self.partner_id.id,
            'user_id': False,
            'date': self.date_order,
            'origin': self.name,
            'location_dest_id': warehouse_id.wh_input_stock_loc_id.id,
            'location_id': self.partner_id.property_stock_supplier.id,
            'company_id': self.company_id.id,
            'state': 'draft',
            'owner_id': self.partner_id.id,
        }

    def create_picking(self):
        self.ensure_one()
        StockPicking = self.env['stock.picking']
        warehouse_id = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)],
                                                          limit=1)
        res = self._prepare_picking(warehouse_id)
        picking = StockPicking.create(res)

        picking_id = picking
        moves_val = []
        for line in self.order_line.filtered(lambda sol: sol.product_id.detailed_type == 'product'):
            # bom_id = line.product_id.bom_ids and line.product_id.bom_ids[0] or False
            # if not bom_id:
            #     raise UserError('%s does not contains any BOM, Please add' % line.product_id.display_name)
            # bom_line_id = bom_id.bom_line_ids.filtered(lambda bo_line: bo_line.product_id.is_sfg )
            # if not bom_line_id:
            #     raise UserError('%s BOM does not contains any SFG, Please add' % line.product_id.display_name)
            # if len(bom_line_id) > 1:
            #     raise UserError('%s BOM contains more than one SFG, Please fix it.' % line.product_id.display_name)
            if not line.product_template_id.linked_sfg_id:
                raise UserError('%s does not have linked SFG, Please fix it.' % line.product_template_id.name)
            sfg_product = line.product_template_id.linked_sfg_id.product_variant_id

            move_vals = {
                'state': 'draft',
                'warehouse_id': warehouse_id.id,
                'picking_type_id': picking_id.picking_type_id.id,
                'group_id': self.procurement_group_id.id,
                'name': sfg_product.name,
                'product_id': sfg_product.id,
                'product_uom_qty': line.product_uom_qty,
                'product_uom': sfg_product.uom_id.id,
                'picking_id': picking_id.id,
                'location_id': picking_id.location_id.id,
                'location_dest_id': picking_id.location_dest_id.id,
                'sale_line_id': line.id,
            }
            moves_val.append(move_vals)

        moves = self.env['stock.move'].create(moves_val)
        moves = moves.filtered(lambda x: x.state not in ('done', 'cancel'))._action_confirm()
        seq = 0
        for move in sorted(moves, key=lambda move: move.date):
            seq += 5
            move.sequence = seq
        moves._action_assign()
        # Get following pickings (created by push rules) to confirm them as well.
        forward_pickings = self.env['stock.picking']._get_impacted_pickings(moves)
        if forward_pickings:
            forward_pickings.origin = self.name
            forward_pickings.scheduled_date = self.expected_receive_date
            forward_pickings.is_job_order_grn = True
            forward_pickings.inprogress_dt = fields.Date.today()
            forward_pickings.action_confirm()

        picking.message_post_with_source(
            'mail.message_origin_link',
            render_values={'self': picking, 'origin': self},
            subtype_xmlid='mail.mt_note',
        )
        return True




    @api.model
    def get_views(self, views, options=None):
        """ Function to make default report invisible according to the"""
        res = super().get_views(views, options)
        if self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.hide_odoo_pdf'):
            for view in ['form', 'list']:
                if res['views'].get(view, {}) and res['views'].get(
                        view, {}).get('toolbar').get('print', []):
                    del res['views'].get(view, {}).get('toolbar').get('print', [])[0:3]
        return res

    def action_quotation_send(self):
        res = super().action_quotation_send()
        email_temp = self.env.ref('ks_aupl_custom.ks_email_template_edi_sale', raise_if_not_found=False)
        if self.job_type == 'job_work':
            email_temp = self.env.ref('ks_aupl_custom.ks_email_template_edi_job_work', raise_if_not_found=False)
        if self._context.get('proforma'):
            email_temp = self.env.ref('ks_aupl_custom.proforma_email_template_edi_sale', raise_if_not_found=False)
        if self._context.get('inspection'):
            inspection_data,attachments = self.inspection_data()
            res['context']['inspection_data'] = inspection_data
            res['context']['attachments'] = attachments
            email_temp = self.env.ref('ks_aupl_custom.quality_inspection_email_template',raise_if_not_found=False)
        res['context']['default_template_id'] = email_temp.id
        return res
    
    def inspection_data(self):
        quality_pickings = self.picking_ids.filtered(lambda picking:picking.location_id.is_quality_location and picking.picking_type_code == 'internal')
        template = self.env.ref('ks_aupl_custom.quality_inspection_email_template')
        inspection_data = []
        attachments = []
        for picking in quality_pickings:
            for report in picking.inspection_report_ids:
                if report.quality_status == 'hold_for_decision':
                    if report.photo_ids:
                        for photo in report.photo_ids:
                            attachments.append((photo.name, photo.datas))
                    inspection_data.append({'product':report.product_id.name,
                                            'challan_number':report.po_challan_number,
                                            'customer': report.partner_id.name,
                                            'material_type':report.material_type,
                                            'quality_status': report.quality_status,
                                            'demand_qty': report.original_qty,
                                            'qty': report.quantity,
                                            'ref': report.reference_number})
        
        return inspection_data,attachments

    def action_view_payments(self):
        self.ensure_one()
        for rec in self:
            payment_ids = self.env['account.payment'].search(
                [('sale_id', '=', self.id)])
            action = {
                'res_model': 'account.payment',
                'type': 'ir.actions.act_window',
            }
            if len(payment_ids) == 1:
                action.update({
                    'view_mode': 'form',
                    'res_id': payment_ids[0].id
                })
            else:
                action.update({
                    'name': _("Delivery generated from %s", rec.name),
                    'domain': [('id', 'in', list(payment_ids.ids))],
                    'view_mode': 'tree,form',
                })
            return action

    def action_create_invoice_custom(self):
        for sale_order in self:
            if sale_order.job_type == 'job_work':
                for line in sale_order.order_line.filtered(lambda sol: sol.product_id.detailed_type == 'product'):
                    if not line.customer_item_code or not line.hsn_code or line.customer_price_unit == 0.0:
                        raise UserError("Please process GRN first and customer item code, HSN and unit price")
                    
        return self.env.ref('sale.action_view_sale_advance_payment_inv')._get_action_dict()

    def _prepare_invoice(self):
        self.ensure_one()
        values = super()._prepare_invoice()
        values['ref'] = self.origin or ''

        return values

    def _prepare_analytic_account_data(self, prefix=None):

        res = super()._prepare_analytic_account_data(prefix=prefix)
        res['code'] = self.origin

        return res

    def action_view_mrp_production(self):
        # self.ensure_one()
        # action = super().action_view_mrp_production()
        # action['context'] = {'create': False}
        # return action
        child_mo_ids = self._get_all_mos(self.mrp_production_ids)
        distinct_child_mo_id = set(child_mo_ids)
        im_mo_ids = self.env['mrp.production'].search([('origin', '=', self.name)])
        if im_mo_ids:
            im_mo_with_child = self._get_all_mos(im_mo_ids)
            distinct_child_mo_id = distinct_child_mo_id.union(im_mo_with_child)
        all_mo_ids = list(distinct_child_mo_id)
        ctx = {
            'create': False,
        }
        return {
            'type': 'ir.actions.act_window',
            'name': 'Generated Production Order',
            'view_mode': 'tree,form',
            'res_model': 'mrp.production',
            'context': ctx,
            'domain': [('id', 'in', all_mo_ids)],
        }

    def action_view_delivery(self):
        return self.with_context(create=False)._get_action_view_picking(self.picking_ids)


class SaleOrderCancel(models.TransientModel):
    _inherit = 'sale.order.cancel'

    def action_cancel(self):
        res = super().action_cancel()
        for rec in self:
            for production in rec.order_id.mrp_production_ids:
                if production.state not in ['draft', 'cancel']:
                    raise UserError("Cannot cancel sales order as manufacturing orders are not in draft or cancelled state.")
        return res
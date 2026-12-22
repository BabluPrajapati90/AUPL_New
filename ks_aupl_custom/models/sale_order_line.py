# -*- coding: utf-8 -*-
from datetime import datetime

from odoo import api, fields, models, _, exceptions
import ast

from odoo.exceptions import ValidationError


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    service_color = fields.Many2one('color.color', 'Color', help="This is the variant's color. If not found please set up in the product variant master")
    service_product_id = fields.Many2one('product.product', 'Service')
    customer_product_name = fields.Char('C. Product Name',copy=False, help="Customer Product Name")
    customer_price_unit = fields.Float('SFG Cost',copy=False,digits='Product Price', help="SFG Cost")
    hsn_code = fields.Char(string="SFG HSN", copy=False,
                           help="SFG Product HSN")

    customer_item_code = fields.Char('SFG ItemCode',copy=False, help='SFG Item Code')
    proforma_line_ids = fields.One2many(
        'proforma.line', 'sale_order_line_id', string='Proforma Lines'
    )
    scrap_qty = fields.Integer('SFG Scrapped Qty.', help="Scrapped SFG Qty during manufacturing", copy=False)
    lot_ids = fields.Many2many('stock.lot',string="Batch", help="Batch Generated during Manufacturing", copy=False)
    do_schedule_date = fields.Date(string="Dispatch Schedule Date", copy=False)
    mo_schedule_date = fields.Date(string="UV Production Schedule Date", copy=False)
    im_mo_schedule_date = fields.Date(string="IM Production Schedule Date", copy=False)
    ok_qty = fields.Integer('OK Qty', help="OK Qty produced in all batches", copy=False)
    scrap_fg = fields.Integer('FG Scrapped Qty.', help="Scrapped FG Qty during manufacturing", copy=False)
    scrap_untraced = fields.Integer('Untraced Scrapped Qty.', help="Scrapped Untraced Qty during manufacturing", copy=False)
    is_sfg = fields.Boolean('is sfg', related="product_id.is_sfg")
    is_fg = fields.Boolean('is fg', related="product_id.is_fg")
    is_mould = fields.Boolean('is mould', related="product_id.is_mould")
    #adding dashboard report fields
    # sale_order_partner_id = fields.Many2one('res.partner',string='Customer',related='order_id.partner_id', store=True)
    stock_incoming_qty = fields.Float('Incoming Qty',compute='compute_incoming_qty')
    balance_with_aupl = fields.Float('Balance With AUPL',compute='compute_balance_with_aupl')
    sale_date_order = fields.Datetime(related='order_id.date_order', store=True)
    product_domain = fields.Char(compute="_compute_product_domain")
    request_bom_visible = fields.Boolean('Visible Request BOM',compute="_compute_bom_visiblilty")
    request_bom_invisible = fields.Boolean('InVisible Request BOM')
    is_fixture = fields.Boolean('Is fixture',compute = "_compute_ficture_product")
    hide_on_sale_calender = fields.Boolean(related='order_id.hide_on_sale_calender')
    available_qty = fields.Float('Free Qty', compute="_compute_available_qty" ,store=True,help="Free to use qty in current warehouse")
    packing_for_line_id = fields.Many2one('sale.order.line', string='Packing Charge For',
                                          ondelete='cascade', copy=False)
    packing_charge_line_ids = fields.One2many('sale.order.line', 'packing_for_line_id',
                                              string='Packing Charge Lines')

    # in sale.order.line model (inherit)

    def open_update_wizard(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Update Line',
            'res_model': 'update.sol.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_sale_order_line_id': self.id,
                'default_customer_product_name': self.customer_product_name,
                'default_customer_price_unit': self.customer_price_unit,
                'default_hsn_code': self.hsn_code,
                'default_customer_item_code': self.customer_item_code,
            }
        }

    @api.depends('product_id.qty_available', 'order_id.warehouse_id')
    def _compute_available_qty(self):
        for rec in self:
            if rec.product_id and rec.order_id.warehouse_id:
                location = rec.order_id.warehouse_id.lot_stock_id
                rec.available_qty = rec.product_id.with_context(location_ids=[location.id]).free_qty
            else:
                rec.available_qty = 0.0

    def _compute_ficture_product(self):
        for rec in self:
            bom_ids = rec.product_template_id.bom_ids
            if bom_ids:
                bom_id = bom_ids[0]
                fixture_product = bom_id.fixture_product_id
            else:
                fixture_product = False
            if rec.product_template_id.aupl_product_type == 'fixture' or fixture_product:
                rec.is_fixture = True
            else:
                 rec.is_fixture = False

    def _compute_bom_visiblilty(self):
        for rec in self:
            if rec.product_id:
                if rec.product_id.detailed_type == 'product' and rec.product_id.bom_count == 0:
                    rec.request_bom_visible = True
                else:
                    rec.request_bom_visible = False
            else:
                rec.request_bom_visible = False

    @api.onchange('mo_schedule_date', 'im_mo_schedule_date', 'do_schedule_date')
    def onchange_schedule_dates(self):
        today = datetime.today().date()
        if self.mo_schedule_date and self.mo_schedule_date < today:
            raise ValidationError('UV Production Schedule Date cannot be previous date. Please select future date.')
        if self.im_mo_schedule_date and self.im_mo_schedule_date < today:
            raise ValidationError('IM Production Schedule Date cannot be previous date. Please select future date.')
        if self.do_schedule_date and self.do_schedule_date < today:
            raise ValidationError('Dispatch Schedule Date cannot be previous date. Please select future date.')

    def action_request_bom(self):
        email_to = self.env['ir.config_parameter'].sudo().get_param('ks_aupl_custom.sale_email_to_ids')
        
        if email_to:
            email_to_list = ast.literal_eval(email_to)
            template_id = self.env.ref('ks_aupl_custom.request_bom_mail_template')
            email_list = []
            partner_name = []
            for rec in email_to_list:
                user_id = self.env['res.users'].browse(rec)
                email_list.append(user_id.partner_id.email)
                partner_name.append(user_id.partner_id.name)
            context_data = {'email_to':', '.join(rec for rec in email_list if rec),
                            'product_name': [self.product_id.name]  if self.product_id.detailed_type == 'product' else '',
                            'partner_name': ','.join(rec for rec in partner_name if rec),
                            'product_id': self.product_id.id if self.product_id.detailed_type == 'product' else ''
                            }
            template_id.with_context(context_data).send_mail(self.order_id.id, force_send=True)
            self.order_id.message_post(body=f"Email sent to {', '.join(rec for rec in email_list if rec)} for BOM creation")
            self.request_bom_invisible = True
            # self.is_bom_request_sent = True

            # Create Activity (Task) for each user to create the BOM
            # for rec in email_to_list:
            #     user_id = self.env['res.users'].browse(rec)
            #     if user_id:
            #         # Create an Activity for the user to create the BOM
            #         self.env['mail.activity'].create({
            #             'res_model_id': self.env['ir.model']._get_id('sale.order'),  # You can associate this activity with Sale Order
            #             'res_id': self.order_id.id,
            #             'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,  # 'Todo' activity type
            #             'user_id': user_id.id,  # Assign the activity to the user
            #             'summary': 'Please create the Bill of Material for the sale order products.',
            #             # Activity note/message
            #             'date_deadline': fields.Date.today(),  # You can adjust the deadline date as needed
            #         })
        else:
            raise ValidationError(
                _('Please add the name of the BoM request person. Settings --> General Settings --> Sale --> Request BoM'))

    @api.onchange('product_template_id')
    def _compute_product_domain(self):
        for rec in self:
            packing_product = self.env.ref('ks_aupl_custom.product_product_packing_charge_product_template').id
            if rec.order_id.job_type == 'job_work':
                rec.product_domain = [
                                        '|',  
                                        '|',
                                        '&',
                                        '&',
                                        ('is_fg', '!=', False),
                                        ('aupl_product_type', '=', 'job_work'),
                                        ('sale_ok', '=', True),
                                        '&',
                                        ('aupl_product_type', '=', 'fixture'),
                                        ('sale_ok', '=', True),
                                        ('id','=',packing_product)
                                    ]
            elif rec.order_id.job_type == 'self_prod':
                rec.product_domain = [
                                        '|',  
                                        '|',
                                        '&',
                                        '&',
                                        ('is_mould', '=', False),
                                        ('aupl_product_type', '=', 'manufacture'),
                                        ('sale_ok', '=', True),
                                        '&',
                                        ('aupl_product_type', '=', 'fixture'),
                                        ('sale_ok', '=', True),
                                        ('id','=',packing_product)
                                    ]
            elif rec.order_id.job_type == 'mould_mf':
                rec.product_domain = [
                                        '|',  
                                        '|',
                                        '&',
                                        '&',
                                        ('is_mould', '=', True),
                                        ('aupl_product_type', 'in', ['manufacture','job_work']),
                                        ('sale_ok', '=', True),
                                        '&',
                                        ('aupl_product_type', '=', 'fixture'),
                                        ('sale_ok', '=', True),
                                        ('id','=',packing_product)
                                    ]
            else:
                rec.product_domain = "[('id', 'in', [])]"

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for rec in self:
            if rec.product_id.is_fg == True:
                color_attribute = self.env.ref('ks_aupl_custom.color_attribute')
                attribute_values = rec.product_id.product_template_variant_value_ids
                if attribute_values:
                    color = attribute_values.filtered(lambda att: att.attribute_id.id == color_attribute.id)
                    if color:
                        service_color = self.env['color.color'].search([('name', '=', color.name)],limit=1)
                        if service_color:
                            rec.service_color = service_color.id
                        else:
                            new_color = self.env['color.color'].create({
                                'name': color.name
                            })
                            rec.service_color = new_color.id
            else:
                rec.service_color = False

    @api.depends('stock_incoming_qty','qty_delivered')
    def compute_balance_with_aupl(self):
        for rec in self:
            rec.balance_with_aupl = rec.stock_incoming_qty - rec.qty_delivered

    @api.depends('order_id.picking_ids','product_uom_qty')
    def compute_incoming_qty(self):
        for rec in self:
            if rec.order_id.picking_ids:
                for recs in rec.order_id.picking_ids.filtered(lambda p: p.origin == rec.order_id.name and p.picking_type_id.code == 'incoming'):
                        for rec_move in recs.move_ids_without_package:
                            rec.stock_incoming_qty = rec_move.quantity
            else:
                rec.stock_incoming_qty = rec.product_uom_qty


    def _create_proforma_lines(self, sale_order_line):
        for sol in sale_order_line:
            proforma_line_vals = {
                'sale_order_id': sol.order_id.id,
                'sale_order_line_id': sol.id,
                'product_id': sol.product_id.id,
                'name': sol.name,
                'quantity': sol.product_uom_qty,
                'price_unit': sol.price_unit,
                'tax_ids': [(6, 0, sol.tax_id.ids)],
                'discount': sol.discount,
                'ok_qty': sol.ok_qty,
                'sale_line_id': sol.id
            }
            self.env['proforma.line'].create(proforma_line_vals)

    @api.model_create_multi
    def create(self, vals):
        sale_order_line = super(SaleOrderLine, self).create(vals)
        self._create_proforma_lines(sale_order_line)
        return sale_order_line

    def _update_proforma_lines(self, vals):
        for line in self:
            if line.state in ['sale','cancel']:
                continue

            for proforma_line in line.proforma_line_ids:
                proforma_line_values = {}
                if 'product_id' in vals:
                    proforma_line_values['product_id'] = line.product_id.id
                if 'name' in vals:
                    proforma_line_values['name'] = line.name
                if 'product_uom_qty' in vals:
                    proforma_line_values['quantity'] = line.product_uom_qty
                if 'price_unit' in vals:
                    proforma_line_values['price_unit'] = line.price_unit
                if 'tax_id' in vals:
                    proforma_line_values['tax_ids'] = [(6, 0, line.tax_id.ids)]
                if 'discount' in vals:
                    proforma_line_values['discount'] = line.discount
                if proforma_line_values:
                    proforma_line.write(proforma_line_values)

    def _compute_price_unit(self):
        # packing charge lines keep their manually set price; the packing
        # product's list price is 0, so recomputing would wipe it
        packing_template = self.env.ref('ks_aupl_custom.product_product_packing_charge_product_template')
        packing_lines = self.filtered(
            lambda l: l.packing_for_line_id or l.product_template_id.id == packing_template.id)
        return super(SaleOrderLine, self - packing_lines)._compute_price_unit()

    def write(self, vals):
        res = super().write(vals)
        self._update_proforma_lines(vals)
        self._sync_packing_charge_qty()
        return res

    def _sync_packing_charge_qty(self):
        for line in self:
            if line.packing_charge_line_ids:
                line.packing_charge_line_ids.write({'product_uom_qty': line.product_uom_qty})

    @api.onchange('product_uom_qty')
    def _onchange_product_uom_qty_packing(self):
        for line in self:
            if not line.order_id:
                continue
            packing_lines = line.order_id.order_line.filtered(
                lambda l: l.packing_for_line_id
                and l.packing_for_line_id._origin.id == line._origin.id)
            for packing_line in packing_lines:
                packing_line.product_uom_qty = line.product_uom_qty

    def unlink(self):
        for rec in self:
            rec.proforma_line_ids.unlink()
        return super().unlink()


    def _prepare_invoice_line(self, **optional_values):
        res = super(SaleOrderLine, self)._prepare_invoice_line(**optional_values)
        res.update({
            "sale_line_id" : self.id,
            "service_color": self.service_color.id,
            "service_product_id": self.service_product_id.id,
            "customer_price_unit": self.customer_price_unit,
            "customer_product_name": self.customer_product_name,
            "hsn_code": self.hsn_code,
            # "product_packaging_id": self.product_packaging_id.id,
            # "product_packaging_qty": self.product_packaging_qty,
            "customer_item_code": self.customer_item_code,
            "rejected_qty": self.scrap_qty,
        })
        # Get delivered move lines from done outgoing delivery move lines.
        delivered_move_lines = self.move_ids.move_line_ids.filtered(
            lambda sml: sml.state == 'done' and sml.picking_code == 'outgoing' and sml.lot_id
        )
        if delivered_move_lines:
            res['lot_ids_domain'] = str([('id', 'in', delivered_move_lines.mapped('lot_id').ids)])
            # Auto-select when there is exactly one delivered move line to avoid confusion.
            # If multiple partial deliveries exist, let the user select manually on the invoice line.
           
            # if delivered_move_lines:
            #     res['delivered_move_line_ids'] = [(6, 0, delivered_move_lines.ids)]
            if len(delivered_move_lines) == 1:
                res['delivered_move_line_ids'] = [(6, 0, delivered_move_lines.ids)]
                res['ok_qty'] = sum(delivered_move_lines.mapped('quantity'))
        return res

    @api.onchange('product_id')
    def check_job_type_set(self):
        for rec in self:
            if not rec.order_id.job_type:
                raise exceptions.UserError("Please set a job type before adding products.")
    
    def action_view_onhand_quantity(self):
        # Open the list view of stock.quant with the product_id filter
        action = self.env.ref('stock.dashboard_open_quants').read()[0]
        # Set the domain to filter by product_id
        bom_ids = self.product_template_id.bom_ids
        if bom_ids:
            bom_id = bom_ids[0]
            product_id = bom_id.fixture_product_id.id
        else:
            product_id = False

        if product_id:
            action['domain'] = [('product_id', '=', product_id)]
        else:
            action['domain'] = [('product_id', '=', None)]

        action['context'] = {'search_default_internal_loc': 1,
                             'create':False, 'edit': False, 'delete':False,
                             'sample':False,
                             'js_class':False,
                             'decoration-muted':True,
                             'search_default_in_stock':1,
                             'no_at_date':1
                             }
        action['target'] = 'new'
        return action


class ColorColor(models.Model):
    """Model Color."""

    _name = "color.color"
    _description = "Colors"

    code = fields.Char(string='Code', size=12, translate=True)
    name = fields.Char(string='Name', size=32, required=True, translate=True)

    @api.model
    def create(self, vals):
        res = super(ColorColor, self).create(vals)
        color_name = res.name
        if color_name:
            res.name = color_name.capitalize()
        return res

    def copy(self, default=None):
        """Copy method cannot duplicate record and overide method."""
        if not default:
            default = {}
        raise exceptions.UserError(_('You can\'t duplicate record!'))
        return super(ColorColor, self).copy(default=default)

    # @api.constrains("name")
    # def check_color(self):
    #     """Method to check duplicate value."""
    #     for rec in self:
    #         if self.env["color.color"].search_count(
    #                 [("name", "=", rec.name.strip()), ("id", "!=", rec.id)]):
    #             msg = _("This color already exist")
    #             raise exceptions.ValidationError(msg)

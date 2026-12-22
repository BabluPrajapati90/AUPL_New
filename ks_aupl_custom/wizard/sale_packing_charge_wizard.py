# -*- coding: utf-8 -*-

from odoo import models, fields, api, exceptions, _


class SalePackingChargeWizard(models.TransientModel):
    _name = 'sale.packing.charge.wizard'
    _description = 'Sale Packing Charge Wizard'

    sale_order_id = fields.Many2one('sale.order', string='Sale Order', required=True)
    line_ids = fields.One2many('sale.packing.charge.wizard.line', 'wizard_id', string='Packing Charge Lines')
    allowed_product_ids = fields.Many2many('product.product', compute='_compute_allowed_product_ids')

    @api.depends('sale_order_id')
    def _compute_allowed_product_ids(self):
        packing_charge_product = self.env.ref('ks_aupl_custom.product_product_packing_charge')
        for wiz in self:
            wiz.allowed_product_ids = wiz.sale_order_id.order_line.filtered(
                lambda l: not l.display_type
                and l.product_id
                and l.product_id.id != packing_charge_product.id
                and not l.packing_for_line_id
                and l.product_id.product_tmpl_id.aupl_product_type == 'job_work'
            ).mapped('product_id')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        sale_order_id = res.get('sale_order_id') or self.env.context.get('default_sale_order_id')
        if sale_order_id:
            order = self.env['sale.order'].browse(sale_order_id)
            packing_charge_product = self.env.ref('ks_aupl_custom.product_product_packing_charge')
            lines = []
            for sol in order.order_line.filtered(
                    lambda l: not l.display_type
                    and l.product_id
                    and l.product_id.id != packing_charge_product.id
                    and not l.packing_for_line_id):
                packing_line = sol.packing_charge_line_ids[:1]
                if packing_line and packing_line.price_unit:
                    unit_price = packing_line.price_unit
                else:
                    product_data = self.env['packing.charges'].search(
                        [('customer_id', '=', order.partner_id.id),
                         ('product_id', '=', sol.product_template_id.id)], limit=1)
                    unit_price = product_data.packing_unit_price
                lines.append((0, 0, {
                    'sale_line_id': sol.id,
                    'product_id': sol.product_id.id,
                    'qty': sol.product_uom_qty,
                    'unit_price': unit_price,
                }))
            res['line_ids'] = lines
        return res

    def action_apply(self):
        self.ensure_one()
        order = self.sale_order_id
        packing_charge_product = self.env.ref('ks_aupl_custom.product_product_packing_charge')
        sale_order_line_pool = self.env['sale.order.line']
        handled_packing_lines = sale_order_line_pool
        for line in self.line_ids:
            packing_line = sale_order_line_pool
            qty = line.qty
            if line.sale_line_id:
                packing_line = line.sale_line_id.packing_charge_line_ids[:1]
                qty = line.sale_line_id.product_uom_qty
            if packing_line:
                packing_line.write({
                    'name': _("Packing Charges: %s") % line.product_id.display_name,
                    'price_unit': line.unit_price,
                    'product_uom_qty': qty,
                })
            else:
                packing_line = sale_order_line_pool.create({
                    'order_id': order.id,
                    'product_id': packing_charge_product.id,
                    'name': _("Packing Charges: %s") % line.product_id.display_name,
                    'price_unit': line.unit_price,
                    'product_uom_qty': qty,
                    'packing_for_line_id': line.sale_line_id.id if line.sale_line_id else False,
                })
            handled_packing_lines |= packing_line
        # remove packing lines not handled by this apply: lines whose source
        # product line is gone from the wizard, plus unlinked leftovers from
        # the old lump-sum flow
        obsolete_lines = order.order_line.filtered(
            lambda l: l.product_id.id == packing_charge_product.id
            and l not in handled_packing_lines
            and (not l.packing_for_line_id
                 or not l.packing_for_line_id._exists()
                 or l.packing_for_line_id not in self.line_ids.mapped('sale_line_id')))
        obsolete_lines.unlink()
        self._resequence_order_lines(order)
        return {'type': 'ir.actions.act_window_close'}

    def _resequence_order_lines(self, order):
        # keep each packing charge line directly below its product line
        seq = 10
        main_lines = order.order_line.filtered(lambda l: not l.packing_for_line_id)
        for sol in main_lines.sorted(lambda l: (l.sequence, l.id)):
            sol.sequence = seq
            child_seq = seq + 1
            for packing_line in sol.packing_charge_line_ids.sorted('id'):
                packing_line.sequence = child_seq
                child_seq += 1
            seq += 10

    def action_update_product_and_apply(self):
        self.ensure_one()
        order = self.sale_order_id
        for line in self.line_ids:
            if not line.product_id:
                continue
            product_template = line.product_id.product_tmpl_id
            product_data = self.env['packing.charges'].search(
                [('customer_id', '=', order.partner_id.id),
                 ('product_id', '=', product_template.id)], limit=1)
            if product_data:
                if product_data.packing_unit_price != line.unit_price:
                    old_price = product_data.packing_unit_price
                    product_data.packing_unit_price = line.unit_price
                    product_template.message_post(
                        body=_("Packing charge for customer %(customer)s updated from %(old)s to %(new)s via %(order)s by %(user)s.",
                               customer=order.partner_id.name, old=old_price,
                               new=line.unit_price, order=order.name, user=self.env.user.name))
            else:
                self.env['packing.charges'].create({
                    'customer_id': order.partner_id.id,
                    'product_id': product_template.id,
                    'packing_unit_price': line.unit_price,
                })
                product_template.message_post(
                    body=_("Packing charge for customer %(customer)s set to %(new)s via %(order)s by %(user)s.",
                           customer=order.partner_id.name, new=line.unit_price,
                           order=order.name, user=self.env.user.name))
        return self.action_apply()

    def action_cancel(self):
        return {'type': 'ir.actions.act_window_close'}


class SalePackingChargeWizardLine(models.TransientModel):
    _name = 'sale.packing.charge.wizard.line'
    _description = 'Sale Packing Charge Wizard Line'

    wizard_id = fields.Many2one('sale.packing.charge.wizard', string='Wizard', required=True, ondelete='cascade')
    sale_line_id = fields.Many2one('sale.order.line', string='Order Line', readonly=True)
    product_id = fields.Many2one('product.product', string='Product', required=True)
    qty = fields.Float(string='Quantity')
    unit_price = fields.Float(string='Unit Price', digits='Product Price')

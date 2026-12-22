# -*- coding: utf-8 -*-
import re

from odoo import models, fields, _
from odoo.exceptions import ValidationError


class Ewaybill(models.Model):
    _inherit = "l10n.in.ewaybill"

    challan_type = fields.Selection([
        ('delivery_challan', 'Delivery Challan'),
        ('job_work_return', 'Job Work Return Challan'),
    ], string='Challan Type', default='delivery_challan')

    def _check_lines(self):
        error_message = []
        AccountEDI = self.env['account.edi.format']
        for line in self.move_ids:
            hsn_code = AccountEDI._l10n_in_edi_extract_digits(line.ewaybill_hsn_code or line.product_id.l10n_in_hsn_code)
            if not hsn_code:
                error_message.append(_("HSN code is not set in product %s", line.product_id.name))
            elif not re.match("^[0-9]+$", hsn_code):
                error_message.append(_(
                    "Invalid HSN Code (%(hsn_code)s) in product %(product)s",
                    hsn_code=hsn_code,
                    product=line.product_id.name,
                ))
        return error_message

    def _get_l10n_in_ewaybill_line_details(self, line, tax_details):
        line_details = super()._get_l10n_in_ewaybill_line_details(line, tax_details)
        AccountEDI = self.env['account.edi.format']
        hsn_code = AccountEDI._l10n_in_edi_extract_digits(line.ewaybill_hsn_code or line.product_id.l10n_in_hsn_code)
        line_details['hsnCode'] = hsn_code
        return line_details

    def _prepare_ewaybill_tax_details_json_payload(self):
        res = super()._prepare_ewaybill_tax_details_json_payload()
        self.ensure_one()
        if self.picking_id.sale_id and self.picking_id.sale_id.job_type == 'job_work':
            AccountEDI = self.env['account.edi.format']
            itemList = res.get('itemList')
            res.update({
                'totalValue': 0.0,
                'cgstValue': 0.0,
                'sgstValue': 0.0,
                'igstValue': 0.0,
                'cessValue': 0.0,
                'cessNonAdvolValue': 0.0,
                'otherValue': 0.0,
                'totInvValue': 0.0,
            })
            idx = 0
            for itemline in itemList:
                # Assuming there will be only unique name product on sale order line
                move_line = self.move_ids[idx]
                # if len(move_line) > 1:
                #     raise ValidationError('You have added same product multiple time.')
                sale_line_id = move_line.sale_line_id
                hsn_code = move_line.ewaybill_hsn_code or sale_line_id.hsn_code or move_line.product_id.l10n_in_hsn_code
                itemline.update({"hsnCode": hsn_code})
                itemline['cgstRate'] = 0.0
                itemline['igstRate'] = 0.0
                itemline['sgstRate'] = 0.0
                total_amt = move_line.quantity * sale_line_id.customer_price_unit
                total_amt = AccountEDI._l10n_in_round_value(total_amt)
                itemline['taxableAmount'] = total_amt
                res['totalValue'] += total_amt
                res['totInvValue'] += total_amt
                if not itemline.get('cessRate'):
                    itemline['cessRate'] = 0.00
                if not itemline.get('cessNonadvol'):
                    itemline['cessNonadvol'] = 0.00

                idx += 1
            res['itemList'] = itemList
        return res


    def generate_hsn_summary(self):
        grouped_data = {}
        # Aggregating data by HSN/SAC code
        has_igst = has_gst = has_cess = False

        line_list = []
        for line in self.move_ids:
            hsn_code = line.ewaybill_hsn_code or line.product_id.l10n_in_hsn_code
            uom = line.product_id.uom_id.name
            # Accumulating the total quantity and taxable values
            quantity = line.quantity
            price = line.ewaybill_price_unit
            amount = round(quantity * price, 2)
            rate = 0
            sgst = 0
            cgst = 0
            igst = 0
            # assuming only one type of tax will be there
            for tax in line.ewaybill_tax_ids:
                # Calculating tax
                if 'IGST' in tax.name:
                    rate = tax.amount
                    tax_amt = round(amount * rate / 100,2)
                    igst = tax_amt
                    has_igst = True

                elif 'GST' in tax.name:
                    rate = sum(t.amount for t in tax.children_tax_ids)
                    tax_amt = round(amount * rate / 100,2)
                    sgst = tax_amt / 2
                    cgst = tax_amt / 2
                    has_gst = True


            line_list.append({
                'hsn': hsn_code,
                'qty': quantity,
                'taxable_value': amount,
                'rate': rate,
                'cgst': cgst,
                'sgst': sgst,
                'igst': igst,
                'uom': uom,
            })
            key = str(hsn_code) + str(rate)
            if key not in grouped_data:
                grouped_data[key] = {
                    'hsn': hsn_code,
                    'qty': 0,
                    'taxable_value': 0,
                    'rate': rate,
                    'cgst': 0,
                    'sgst': 0,
                    'igst': 0,
                    'uom':uom,
                }
            grouped_data[key]['qty'] += quantity
            grouped_data[key]['taxable_value'] += amount
            grouped_data[key]['cgst'] += cgst
            grouped_data[key]['sgst'] += sgst
            grouped_data[key]['igst'] += igst

        # Generating summary table
        items = []
        for key, values in grouped_data.items():
            items.append({
                'l10n_in_hsn_code': values['hsn'],
                'quantity': values['qty'],
                'amount_untaxed': values['taxable_value'],
                'rate': values['rate'],
                'tax_amount_cgst': values['cgst'],
                'tax_amount_sgst': values['sgst'],
                'tax_amount_igst': values['igst'],
                'uom': values['uom'],
                'tax_amount_cess': 0
            })

        nb_columns = 5
        if has_igst:
            nb_columns += 1
        if has_gst:
            nb_columns += 2
        if has_cess:
            nb_columns += 1

        return {
            'has_igst': has_igst,
            'has_gst': has_gst,
            'has_cess': has_cess,
            'nb_columns': nb_columns,
            'display_uom': True,
            'items': items,
        }

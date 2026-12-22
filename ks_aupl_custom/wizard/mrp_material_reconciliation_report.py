# -*- coding: utf-8 -*-
import json
import urllib.parse

from odoo import api, fields, models


class MrpMaterialReconciliationWizard(models.TransientModel):
    _name = 'mrp.material.reconciliation.wizard'
    _description = 'MO Material Reconciliation Wizard'

    date_from = fields.Date(string='From Date')
    date_to = fields.Date(string='To Date')
    warehouse_id = fields.Many2one('stock.warehouse', string='Warehouse',
                                     help='Filter MOs by their operating warehouse. Defaults to IM warehouse.')
    mo_ids = fields.Many2many('mrp.production', string='Manufacturing Orders',
                              domain="[('state', '!=', 'cancel')]")
    so_ids = fields.Many2many('sale.order', string='Sale Orders')
    customer_ids = fields.Many2many('res.partner', string='Customers',
                                    domain="[('customer_rank', '>', 0)]")
    product_ids = fields.Many2many('product.product', string='Products')
    job_type = fields.Selection([
        ('job_work', 'Job Work'),
        ('self_prod', 'Self Production'),
        ('mould_mf', 'Mould Manufacturing'),
    ], string='Job Type')

    line_ids = fields.One2many('mrp.material.reconciliation.line', 'wizard_id',
                               string='Report Lines', readonly=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'warehouse_id' in fields_list and not res.get('warehouse_id'):
            im_warehouse = self.env['stock.warehouse'].search([
                '|',
                ('code', '=ilike', 'IM'),
                ('name', 'ilike', 'Injection Molding'),
            ], limit=1, order='id')
            if im_warehouse:
                res['warehouse_id'] = im_warehouse.id
        return res

    def _get_mos_domain(self):
        domain = [('state', '=', 'done')]
        if self.warehouse_id:
            domain.append(('picking_type_id.warehouse_id', '=', self.warehouse_id.id))
        if self.mo_ids:
            domain.append(('id', 'in', self.mo_ids.ids))
        if self.so_ids:
            domain.append(('sale_order_id', 'in', self.so_ids.ids))
        if self.customer_ids:
            domain.append(('sale_order_id.partner_id', 'in', self.customer_ids.ids))
        if self.product_ids:
            domain.append(('product_id', 'in', self.product_ids.ids))
        if self.job_type:
            domain.append(('sale_order_job_type', '=', self.job_type))
        if self.date_from:
            domain.append(('date_start', '>=', self.date_from))
        if self.date_to:
            domain.append(('date_start', '<=', self.date_to))
        return domain

    def action_generate_report(self):
        self.ensure_one()
        self.line_ids.unlink()

        mo_ids = self.env['mrp.production'].search(self._get_mos_domain())
        product_uom_kg = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)

        line_vals = []
        sequence = 1
        component_totals = {}
        color_index = 0

        for mo in mo_ids:
            mo_component_lines = self._prepare_mo_component_lines(mo, product_uom_kg)
            mo_color = 'yellow' if color_index % 2 == 0 else 'blue'
            for i, comp_line in enumerate(mo_component_lines):
                comp_line['sequence'] = sequence
                comp_line['is_first_component'] = (i == 0)
                comp_line['is_total_row'] = False
                comp_line['group_color'] = mo_color
                line_vals.append((0, 0, comp_line))
                sequence += 1

                # Accumulate totals by BOM component product
                comp_id = comp_line['bom_component_id']
                if not comp_id:
                    continue
                if comp_id not in component_totals:
                    component_totals[comp_id] = {
                        'bom_component_id': comp_id,
                        'bom_component_name': comp_line['bom_component_name'],
                        'uom_id': comp_line.get('uom_id'),
                        'issued_qty': 0.0,
                        'consumed_qty': 0.0,
                        'returned_qty': 0.0,
                        'balance_qty': 0.0,
                        'bom_qty': 0.0,
                        'difference_qty': 0.0,
                    }
                for k in ('issued_qty', 'consumed_qty', 'returned_qty', 'balance_qty', 'bom_qty', 'difference_qty'):
                    component_totals[comp_id][k] += comp_line[k]
            color_index += 1

        # Total rows: one per unique BOM component
        for comp_id, total in sorted(component_totals.items(), key=lambda x: x[1]['bom_component_name'] or ''):
            total['sequence'] = sequence
            total['is_total_row'] = True
            total['is_first_component'] = False
            total['group_color'] = 'total'
            total['bom_component_name'] = 'Total: %s' % total['bom_component_name']
            line_vals.append((0, 0, total))
            sequence += 1

        if line_vals:
            self.write({'line_ids': line_vals})

        action = self.env.ref('ks_aupl_custom.action_mrp_material_reconciliation_line_tree')._get_action_dict()
        action['name'] = 'IM Material Reconciliation'
        action['domain'] = [('wizard_id', '=', self.id)]
        action['context'] = {'search_default_group_by_customer': 1}
        return action

    def _convert_to_ref_uom(self, qty, from_uom, ref_uom):
        """Convert qty to the reference UOM of its category."""
        if not qty or not from_uom or not ref_uom:
            return 0.0
        return from_uom._compute_quantity(qty, ref_uom)

    def _prepare_mo_component_lines(self, mo, product_uom_kg):
        """Return one dict per BOM component for the given MO."""
        so = mo.sale_order_id
        product = mo.product_id
        product_tmpl = product.product_tmpl_id
        bom = mo.bom_id
        weight_per_pcs = bom.weight_per_pcs or product_tmpl.weight or 0.0

        ok_qty = mo.ok_produced_fg or 0.0
        rej_qty = mo.total_fg_scrap or 0.0
        untraced_qty = mo.untraced_qty_fg or 0.0
        produced_qty = mo.qty_producing or 0.0

        # Master batch ratio from BOM expected quantities (in KG)
        mb_ratio = 0.0
        if bom and bom.product_qty:
            factor = mo.product_qty / bom.product_qty
            granules_line = bom.bom_line_ids.filtered(
                lambda l: self._product_report_column(l.product_id) == 'granules'
            )[:1]
            master_batch_line = bom.bom_line_ids.filtered(
                lambda l: self._product_report_column(l.product_id) == 'master_batch'
            )[:1]
            granules_bom_kg = self._convert_to_ref_uom(
                granules_line.product_qty * factor, granules_line.product_uom_id, product_uom_kg
            ) if granules_line else 0.0
            master_batch_bom_kg = self._convert_to_ref_uom(
                master_batch_line.product_qty * factor, master_batch_line.product_uom_id, product_uom_kg
            ) if master_batch_line else 0.0
            mb_ratio = (master_batch_bom_kg / granules_bom_kg) if granules_bom_kg else 0.0

        common_vals = {
            'wizard_id': self.id,
            'so_id': so.id,
            'mo_id': mo.id,
            'customer_id': so.partner_id.id if so else False,
            'product_id': product.id,
            'order_qty': mo.product_qty,
            'produced_qty': produced_qty,
            'total_produce_qty_pcs': produced_qty,
            'ok_qty': ok_qty,
            'rejection_in_pcs': rej_qty,
            'rejection_in_kg': (rej_qty * weight_per_pcs) / 1000.0,
            'untraced_qty': untraced_qty,
            'ok_rej_untraced': '%s/%s/%s' % (ok_qty, rej_qty, untraced_qty),
            'ordered_produced': '%s/%s' % (mo.product_qty, produced_qty),
            'material_type': product_tmpl.material_type or 'other',
            'mb_ratio': mb_ratio,
            'weight_per_pcs': weight_per_pcs,
            'per_pcs_weight': weight_per_pcs,
            'bom_id': bom.id,
        }

        # Requisition orders linked to this MO
        requisitions = self.env['employee.purchase.requisition'].search([
            ('mo_id', '=', mo.id),
            ('state', '!=', 'cancelled'),
        ])

        # Return requisitions: material returned from workshop back to store
        return_requisitions = requisitions.filtered(
            lambda r: r.requisition_type and 'RETURNS' in (r.requisition_type.code or '').upper()
        )
        return_req_lines = return_requisitions.mapped('requisition_order_ids')

        # Issued qty must NOT include return requisitions
        requisition_lines = requisitions.mapped('requisition_order_ids') - return_req_lines

        # Done raw material moves on the MO
        raw_moves = mo.move_raw_ids.filtered(lambda m: m.state == 'done')

        lines = []
        bom_lines = bom.bom_line_ids if bom else self.env['mrp.bom.line']
        if not bom_lines:
            return lines

        for bom_line in bom_lines:
            component = bom_line.product_id
            factor = mo.product_qty / bom.product_qty if bom.product_qty else 1.0

            # Use the reference UOM of the component's category (e.g. kg, L)
            ref_uom = self.env['uom.uom'].search([
                ('category_id', '=', component.uom_id.category_id.id),
                ('uom_type', '=', 'reference'),
            ], limit=1) or component.uom_id

            bom_qty = bom_line.product_qty * factor
            bom_qty_ref = self._convert_to_ref_uom(bom_qty, bom_line.product_uom_id, ref_uom)

            # Issued = requisition quantity for this component in reference UOM
            comp_req_lines = requisition_lines.filtered(lambda r: r.product_id == component)
            issued_qty = sum(
                self._convert_to_ref_uom(r.quantity, r.uom, ref_uom)
                for r in comp_req_lines
            )

            # Consumed = actual raw move quantity for this component in reference UOM
            comp_raw_moves = raw_moves.filtered(lambda m: m.product_id == component)
            consumed_qty = sum(
                self._convert_to_ref_uom(m.quantity, m.product_uom, ref_uom)
                for m in comp_raw_moves
            )

            # Returned = quantity returned to store via return requisitions in reference UOM
            comp_return_lines = return_req_lines.filtered(lambda r: r.product_id == component)
            returned_qty = sum(
                self._convert_to_ref_uom(r.quantity, r.uom, ref_uom)
                for r in comp_return_lines
            )

            balance_qty = issued_qty - consumed_qty - returned_qty
            difference_qty = consumed_qty - bom_qty_ref

            lines.append({
                **common_vals,
                'bom_component_id': component.id,
                'bom_component_name': component.display_name,
                'uom_id': ref_uom.id,
                'issued_qty': issued_qty,
                'consumed_qty': consumed_qty,
                'returned_qty': returned_qty,
                'balance_qty': balance_qty,
                'bom_qty': bom_qty_ref,
                'difference_qty': difference_qty,
            })

        return lines

    def _product_report_column(self, product):
        """Return the IM report column for a product.

        Priority:
          1. Product's own im_report_column if set and not 'other'
          2. Product category's im_report_column
          3. 'other'
        """
        if product.im_report_column and product.im_report_column != 'other':
            return product.im_report_column
        if product.categ_id.im_report_column and product.categ_id.im_report_column != 'other':
            return product.categ_id.im_report_column
        return 'other'


class MrpMaterialReconciliationLine(models.TransientModel):
    _name = 'mrp.material.reconciliation.line'
    _description = 'IM Material Reconciliation Line'
    _order = 'sequence, id'

    wizard_id = fields.Many2one('mrp.material.reconciliation.wizard', ondelete='cascade')
    sequence = fields.Integer(string='S.No', readonly=True)
    is_total_row = fields.Boolean(string='Is Total Row', readonly=True)
    is_first_component = fields.Boolean(string='Is First Component', readonly=True)
    group_color = fields.Char(string='Group Color', readonly=True,
                              help='Internal color token used by the list view to highlight MO groups.')

    # MO header info
    so_id = fields.Many2one('sale.order', string='Sale Order', readonly=True,
                            help='Linked Sale Order (mrp.production.sale_order_id).')
    so_name = fields.Char(related='so_id.name', string='SO Number', readonly=True,
                          help='Sale Order name.')
    customer_id = fields.Many2one('res.partner', string='Customer', readonly=True,
                                  help='Customer from the linked Sale Order (sale.order.partner_id).')
    mo_id = fields.Many2one('mrp.production', string='Manufacturing Order', readonly=True,
                            help='Manufacturing Order record.')
    mo_start_date = fields.Datetime(related='mo_id.date_start', string='MO Start Date', readonly=True,
                                    help='MO scheduled start date (mrp.production.date_start).')
    mo_name = fields.Char(related='mo_id.name', string='MO Number', readonly=True,
                          help='Manufacturing Order name.')
    product_id = fields.Many2one('product.product', string='Product', readonly=True,
                                 help='Finished product being manufactured (mrp.production.product_id).')
    bom_id = fields.Many2one('mrp.bom', string='BOM', readonly=True,
                             help='Bill of Material used for the MO.')

    order_qty = fields.Float(string='Order Qty.', readonly=True,
                             help='Quantity ordered / planned on the MO (mrp.production.product_qty).')
    produced_qty = fields.Float(string='Produced Qty.', readonly=True,
                                help='Total quantity produced on the MO (mrp.production.qty_producing).')
    total_produce_qty_pcs = fields.Float(string='Total Produce Qty in pcs', readonly=True,
                                         help='Total quantity produced on the MO (mrp.production.qty_producing).')
    ok_qty = fields.Float(string='OK Qty', readonly=True,
                          help='OK finished quantity (mrp.production.ok_produced_fg).')
    rejection_in_pcs = fields.Float(string='Rejection in pcs', readonly=True,
                                    help='Rejected FG quantity in pieces (mrp.production.total_fg_scrap).')
    rejection_in_kg = fields.Float(string='Rejection in kg', readonly=True,
                                   help='Formula: Rejection in pcs × Per Pcs Weight / 1000.')
    untraced_qty = fields.Float(string='Untraced Qty', readonly=True,
                                help='Untraced / missing FG quantity (mrp.production.untraced_qty_fg).')
    ok_rej_untraced = fields.Char(string='OK/Rej/Untraced', readonly=True,
                                  help='Combined output status: OK qty / Rejection / Untraced.')
    ordered_produced = fields.Char(string='Ordered/Produced', readonly=True,
                                   help='Combined planned/produced qty: Order Qty / Produced Qty.')
    material_type = fields.Selection([
        ('job_work', 'Job Work'),
        ('raw_material', 'Raw Material'),
        ('master_batch', 'Master Batch'),
        ('packing', 'Packing'),
        ('consumable_material', 'Consumable'),
        ('spare_parts', 'Spare Parts'),
        ('oil_geases_ink', 'Oil/Greases/Ink'),
        ('office_stationary', 'Office Stationary'),
        ('other', 'Other'),
    ], string='Material TYPE', readonly=True,
        help='Raw Material Type set on the finished product (product.template.material_type).')
    mb_ratio = fields.Float(string='MB', digits=(16, 4), readonly=True,
                            help='Master Batch ratio = Master Batch expected qty / Granules expected qty from BOM.')
    weight_per_pcs = fields.Float(string='Weight Per Pcs (BOM)', digits=(16, 4), readonly=True,
                                  help='Weight per piece from BOM (mrp.bom.weight_per_pcs), fallback to product weight.')
    per_pcs_weight = fields.Float(string='Per Pcs Weight', digits=(16, 4), readonly=True,
                                  help='Same as Weight Per Pcs (BOM).')

    # Component info
    bom_component_id = fields.Many2one('product.product', string='BOM Item', readonly=True,
                                       help='BOM component product.')
    bom_component_name = fields.Char(string='BOM Item Name', readonly=True,
                                     help='Display name of the BOM component.')
    uom_id = fields.Many2one('uom.uom', string='UOM', readonly=True,
                             help='Reference unit of measure of the BOM component category (e.g. kg, L).')
    issued_qty = fields.Float(string='Qty Issued From Store', readonly=True,
                              help='Quantity issued from store via MRN/requisition linked to the MO, converted to the component category reference UOM (e.g. kg, L).')
    consumed_qty = fields.Float(string='Qty Actual Consumption', readonly=True,
                                help='Actual quantity consumed on the MO raw moves, converted to the component category reference UOM.')
    returned_qty = fields.Float(string='Qty Returned To Store', readonly=True,
                                help='Quantity returned to store via return requisitions (IM/RETURNS) linked to the MO, converted to the component category reference UOM.')
    balance_qty = fields.Float(string='Qty Balance At Workshop', readonly=True,
                               help='Formula: Issued − Consumed − Returned.')
    bom_qty = fields.Float(string='Qty As Per BOM', readonly=True,
                           help='Component quantity expected as per BOM, converted to the component category reference UOM.')
    difference_qty = fields.Float(string='Difference Between BOM And Actual', readonly=True,
                                  help='Formula: Actual Consumption − BOM Qty.')

    def action_open_mo(self):
        self.ensure_one()
        if not self.mo_id:
            return {'type': 'ir.actions.act_window_close'}
        return {
            'type': 'ir.actions.act_window',
            'name': 'Manufacturing Order',
            'res_model': 'mrp.production',
            'res_id': self.mo_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_export_excel(self):
        """Return a URL action that downloads the selected/current report lines as Excel."""
        active_ids = self.env.context.get('active_ids', [])
        active_domain = self.env.context.get('active_domain', [])

        # Build the export domain. Prefer the view's active domain (which includes wizard_id)
        # so we only export the current report run.
        if active_domain and isinstance(active_domain, list):
            domain = list(active_domain)
        elif self:
            domain = [('wizard_id', '=', self[0].wizard_id.id)]
        else:
            domain = []

        params = {'active_domain': json.dumps(domain)}
        if active_ids:
            params['active_ids'] = ','.join(str(x) for x in active_ids)

        query = urllib.parse.urlencode(params)
        return {
            'type': 'ir.actions.act_url',
            'url': '/im_material_reconciliation_report/download?%s' % query,
            'target': 'download',
        }

# -*- coding: utf-8 -*-
from markupsafe import Markup

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_is_zero, float_compare


class SplitProductionLotWizardLine(models.TransientModel):
    _name = 'split.production.lot.wizard.line'
    _description = 'Production Lot Split Line'

    wizard_id = fields.Many2one('split.production.lot.wizard', required=True, ondelete='cascade')
    grade = fields.Selection([
        ('oil_mark', 'Oil Mark'),
        ('other_mark', 'Other Mark'),
        ('moulding_mark', 'Moulding Mark'),
        ('minus_one', '(-1)'),
    ], string='Quality Grade', required=True)
    quantity = fields.Float(string='Quantity', required=True, digits='Product Unit of Measure')


class SplitProductionLotWizard(models.TransientModel):
    _name = 'split.production.lot.wizard'
    _description = 'Split Production Lot Wizard'

    mo_id = fields.Many2one(
        'mrp.production', string='Manufacturing Order',
        required=True, domain=[('state', '=', 'done')]
    )
    product_id = fields.Many2one('product.product', related='mo_id.product_id', readonly=True)
    parent_lot_id = fields.Many2one('stock.lot', related='mo_id.lot_producing_id', readonly=True)
    location_id = fields.Many2one('stock.location', related='mo_id.location_dest_id', readonly=True)
    available_qty = fields.Float(
        string='Available Quantity', compute='_compute_available_qty',
        readonly=True, digits='Product Unit of Measure'
    )
    split_line_ids = fields.One2many(
        'split.production.lot.wizard.line', 'wizard_id',
        string='Split Lines'
    )
    parent_remaining_qty = fields.Float(
        string='Parent Lot Remaining (Fully OK)',
        compute='_compute_parent_remaining_qty',
        readonly=True, digits='Product Unit of Measure'
    )

    @api.depends('mo_id', 'product_id', 'parent_lot_id', 'location_id')
    def _compute_available_qty(self):
        for wizard in self:
            if wizard.product_id and wizard.parent_lot_id and wizard.location_id:
                quant = self.env['stock.quant']._gather(
                    wizard.product_id,
                    wizard.location_id,
                    lot_id=wizard.parent_lot_id,
                )
                wizard.available_qty = sum(quant.mapped('quantity'))
            else:
                wizard.available_qty = 0.0

    @api.depends('available_qty', 'split_line_ids.quantity')
    def _compute_parent_remaining_qty(self):
        for wizard in self:
            split_total = sum(wizard.split_line_ids.mapped('quantity'))
            wizard.parent_remaining_qty = wizard.available_qty - split_total

    @api.constrains('split_line_ids')
    def _check_split_lines(self):
        for wizard in self:
            if not wizard.split_line_ids:
                continue
            grades = [line.grade for line in wizard.split_line_ids if line.grade]
            if len(grades) != len(set(grades)):
                raise ValidationError(_('Each quality grade can only be used once in the split lines.'))

    def _get_lot_name(self, grade):
        """Generate a unique lot name based on MO name and grade."""
        self.ensure_one()
        suffix_map = {
            'oil_mark': 'OIL',
            'other_mark': 'OTH',
        }
        base_name = self.mo_id.name or 'LOT'
        suffix = suffix_map.get(grade, grade.upper())
        name = f"{base_name}-{suffix}"

        # Ensure uniqueness within product + company
        existing = self.env['stock.lot'].search([
            ('name', '=', name),
            ('product_id', '=', self.product_id.id),
            ('company_id', '=', self.mo_id.company_id.id),
        ], limit=1)
        if existing:
            count = 1
            candidate = f"{name}-{count}"
            while self.env['stock.lot'].search([
                ('name', '=', candidate),
                ('product_id', '=', self.product_id.id),
                ('company_id', '=', self.mo_id.company_id.id),
            ], limit=1):
                count += 1
                candidate = f"{name}-{count}"
            name = candidate
        return name

    def action_split(self):
        """Perform the lot split:
           - Parent lot retains the remaining quantity (Fully OK)
           - Child lots are created for each split line grade.
        """
        self.ensure_one()

        # Basic validations
        if self.mo_id.state != 'done':
            raise UserError(_('You can only split lots for done manufacturing orders.'))
        if self.mo_id.product_tracking == 'none':
            raise UserError(_('This product is not tracked by lot/serial. Splitting is not applicable.'))
        if not self.split_line_ids:
            raise UserError(_('Please define at least one split line for grades to be separated from the parent lot.'))

        product = self.product_id
        location = self.location_id
        parent_lot = self.parent_lot_id
        precision = product.uom_id.rounding

        # Validate parent remaining quantity is not negative
        if float_compare(self.parent_remaining_qty, 0.0, precision_rounding=precision) < 0:
            raise UserError(_(
                'Total split quantity (%(split)s) exceeds the available quantity (%(avail)s). '
                'The parent lot cannot have negative remaining quantity.',
                split=sum(self.split_line_ids.mapped('quantity')),
                avail=self.available_qty,
            ))

        # Validate that we are actually moving some quantity to child lots
        split_total = sum(self.split_line_ids.mapped('quantity'))
        if float_is_zero(split_total, precision_rounding=precision):
            raise UserError(_('Total split quantity cannot be zero. No child lots would be created.'))

        # Validate parent lot has stock
        quants = self.env['stock.quant']._gather(product, location, lot_id=parent_lot)
        if not quants:
            raise UserError(_(
                'No stock found for parent lot %(lot)s at location %(loc)s.',
                lot=parent_lot.name,
                loc=location.display_name,
            ))

        total_quant_qty = sum(quants.mapped('quantity'))
        if float_is_zero(total_quant_qty, precision_rounding=precision):
            raise UserError(_(
                'Parent lot %(lot)s has zero quantity at location %(loc)s. Nothing to split.',
                lot=parent_lot.name,
                loc=location.display_name,
            ))

        # 1. Reduce parent lot by the quantity being moved to child lots
        #    (inventory adjustment: new total qty = remaining qty)
        #    If multiple quants exist for same lot/location, we zero out
        #    all but the first and set the first to the remaining qty.
        new_parent_qty = self.parent_remaining_qty
        first = True
        for quant in quants:
            if float_is_zero(quant.quantity, precision_rounding=precision):
                continue
            ctx = {'inventory_name': _('Lot split: quantity moved to child lots from %(lot)s', lot=parent_lot.name)}
            # Run as superuser: the lot split is a controlled system operation,
            # not a manual inventory adjustment, so it must not require the
            # 'Inventory Adjustment User' group (see ks_aupl_custom stock.move check).
            quant = quant.sudo()
            if first:
                quant.inventory_quantity = new_parent_qty
                first = False
            else:
                quant.inventory_quantity = 0.0
            quant.with_context(**ctx).action_apply_inventory()

        # 2. Create child lots and add stock via inventory adjustment
        created_lots = self.env['stock.lot']
        for line in self.split_line_ids:
            if float_is_zero(line.quantity, precision_rounding=precision):
                continue

            lot_name = self._get_lot_name(line.grade)
            new_lot = self.env['stock.lot'].sudo().create({
                'name': lot_name,
                'product_id': product.id,
                'company_id': self.mo_id.company_id.id,
                'grade': line.grade,
                'parent_lot_id': parent_lot.id,
                'split_qty': line.quantity,
            })
            created_lots |= new_lot

            new_quant = self.env['stock.quant'].sudo().create({
                'product_id': product.id,
                'lot_id': new_lot.id,
                'location_id': location.id,
                'inventory_quantity': line.quantity,
            })
            child_ctx = {'inventory_name': _('Lot split: created %(child_lot)s from parent %(parent_lot)s', child_lot=new_lot.name, parent_lot=parent_lot.name)}
            new_quant.with_context(**child_ctx).action_apply_inventory()

        # Post a summary of the split on the MO chatter
        grade_labels = dict(self.split_line_ids._fields['grade'].selection)
        child_lines = "".join(
            "<li>%s — %s (%s %s)</li>" % (
                lot.name,
                grade_labels.get(lot.grade, lot.grade or ''),
                line.quantity,
                product.uom_id.name,
            )
            for lot, line in zip(created_lots, self.split_line_ids.filtered(
                lambda l: not float_is_zero(l.quantity, precision_rounding=precision)))
        )
        body = Markup(
            "Lot <b>%s</b> was split by %s.<br/>"
            "Parent lot remaining (Fully OK): <b>%s %s</b><br/>"
            "Child lots created:<ul>%s</ul>"
        ) % (
            parent_lot.name,
            self.env.user.name,
            self.parent_remaining_qty,
            product.uom_id.name,
            Markup(child_lines),
        )
        self.mo_id.message_post(body=body)

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Lot Split Complete'),
                'message': _(
                    'Parent lot %(parent)s retained %(remain)s %(uom)s. '
                    'Created %(count)s child lots: %(lots)s.',
                    parent=parent_lot.name,
                    remain=self.parent_remaining_qty,
                    uom=product.uom_id.name,
                    count=len(created_lots),
                    lots=', '.join(created_lots.mapped('name')),
                ),
                'type': 'success',
                'sticky': False,
                'next': {
                    'type': 'ir.actions.act_window_close'
                },
            }
        }

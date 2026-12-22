# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2024-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Gayathri V(odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
from odoo import fields, models, _
from odoo.exceptions import AccessError


class MergePicking(models.TransientModel):
    """
    Class for wizard to show selected pickings to merge
    Method:
        action_merge(self):
            Method to merge the selected pickings
    """
    _name = 'merge.picking'
    _description = "Merge Picking Wizard"

    merge_picking_ids = fields.Many2many('stock.picking', string='Orders',
                                         help="Selected orders")
    existing_pick_id = fields.Many2one(
        'stock.picking', string="Merge to existing",
        help="Select a pick if you want to merge pickings to a existing picking"
             " else leave it as empty")

    def action_merge(self):
        """
        Main method to merge selected pickings
        - If checked 'merge to existing' then the selected pickings will be
          merged to last record
        - Else a new record will be created with the existing picking lines
        - The selected pickings will be moved to cancelled state
        - The newly created picking will be in ready state
        """
        # Checking for exceptions if exist raise corresponding messages
        # ---------------------------------------------------------
        # Validation
        # ---------------------------------------------------------
        if len(list(set(
                x.partner_id if x.partner_id else None
                for x in self.merge_picking_ids
        ))) > 1:
            raise AccessError(_(
                "Merging is not allowed on Different partners, "
                "please add same partner's orders"
            ))

        if len(list(set(
                self.merge_picking_ids.mapped('picking_type_id')
        ))) > 1:
            raise AccessError(_(
                "Merging is not allowed on Different picking type, "
                "please choose same type"
            ))

        if any(
            state in ['done', 'cancel']
            for state in self.merge_picking_ids.mapped('state')
        ):
            raise AccessError(_(
                "Merging is not allowed on Done/Cancelled pickings, "
                "so please remove them and continue"
            ))

        if len(list(set(
                self.merge_picking_ids.mapped('state')
        ))) > 1:
            raise AccessError(_(
                "Merging is not allowed on Different State Pickings, "
                "please add orders in same State"
            ))

        if len(self.merge_picking_ids) == 1:
            raise AccessError(_(
                "Merging is not allowed on Single picking, "
                "please add minimum Two"
            ))

        # ---------------------------------------------------------
        # Prepare main picking
        # ---------------------------------------------------------
        source_document = []

        if self.existing_pick_id:
            main_pick = self.existing_pick_id
            orders = self.merge_picking_ids - main_pick
            moves = main_pick.move_ids
            source_document.append(main_pick.name)

        else:
            orders = self.merge_picking_ids
            moves = self.env['stock.move']
            main_pick = orders[0].copy({
                'move_ids': False,
            })

        # ---------------------------------------------------------
        # Fields which should be summed while merging
        # ---------------------------------------------------------
        sum_fields = [
            'product_uom_qty',
            'sample_size',
            'scrap_quantity',
            'no_of_box',
            'ok_qty',
            'reject_qty',
            'ok_boxes',
            'reject_boxes',
        ]

        # ---------------------------------------------------------
        # Group moves by product
        # ---------------------------------------------------------
        product_moves = {}

        # Include existing moves when merging into an existing picking
        if self.existing_pick_id:
            for move in main_pick.move_ids.filtered(
                lambda m: m.state not in ('cancel', 'done')
            ):
                product_moves[move.product_id.id] = move

        # ---------------------------------------------------------
        # Merge source picking moves
        # ---------------------------------------------------------
        for record in orders:
            source_document.append(record.name)

            for move in record.move_ids.filtered(
                lambda m: m.state not in ('cancel', 'done')
            ):

                product_id = move.product_id.id

                if product_id not in product_moves:

                    # -------------------------------------------------
                    # First move of this product
                    # -------------------------------------------------
                    new_move = move.copy({
                        'picking_id': main_pick.id,
                    })

                    # -------------------------------------------------
                    # Set Sale Order name
                    # -------------------------------------------------
                    if move.sale_line_id and move.sale_line_id.order_id:
                        new_move.merge_so = move.sale_line_id.order_id.name
                    else:
                        new_move.merge_so = False

                    product_moves[product_id] = new_move

                else:

                    # -------------------------------------------------
                    # Same product -> accumulate numeric fields
                    # -------------------------------------------------
                    existing_move = product_moves[product_id]

                    for field_name in sum_fields:

                        # Skip product_uom_qty because it is also handled
                        # here, so everything is accumulated consistently.
                        old_value = existing_move[field_name] or 0
                        new_value = move[field_name] or 0

                        existing_move[field_name] = old_value + new_value

                    # -------------------------------------------------
                    # Merge lots
                    # -------------------------------------------------
                    if move.lot_ids:
                        existing_move.lot_ids = [(6, 0, (
                            existing_move.lot_ids | move.lot_ids
                        ).ids)]

                    # -------------------------------------------------
                    # Merge Sale Order names
                    # -------------------------------------------------
                    sale_order_names = []

                    if existing_move.sale_line_id and existing_move.sale_line_id.order_id:
                        sale_order_names.append(
                            existing_move.sale_line_id.order_id.name
                        )

                    if move.sale_line_id and move.sale_line_id.order_id:
                        sale_order_names.append(
                            move.sale_line_id.order_id.name
                        )

                    # Remove duplicates while preserving order
                    sale_order_names = list(dict.fromkeys(sale_order_names))

                    existing_move.merge_so = ', '.join(sale_order_names)

            # ---------------------------------------------------------
            # Cancel original picking
            # ---------------------------------------------------------
            record.action_cancel()

        # ---------------------------------------------------------
        # Update origin
        # ---------------------------------------------------------
        main_pick.write({
            'origin': f"Merged ({', '.join(source_document)})"
        })

        # ---------------------------------------------------------
        # Confirm merged picking
        # ---------------------------------------------------------
        main_pick.action_confirm()

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': main_pick.id,
            'target': 'current',
        }


    # def action_merge(self):
    #     """
    #     Main method to merge selected pickings
    #     - If checked 'merge to existing' then the selected pickings will be
    #       merged to last record
    #     - Else a new record will be created with the existing picking lines
    #     - The selected pickings will be moved to cancelled state
    #     - The newly created picking will be in ready state
    #     """
    #     # Checking for exceptions if exist raise corresponding messages
    #     if len(list(set(x.partner_id if x.partner_id else None for x in
    #                     self.merge_picking_ids))) > 1:
    #         raise AccessError(_("Merging is not allowed on Different partners,"
    #                             " please add same partner's orders"))
    #     if len(list(set(self.merge_picking_ids.mapped('picking_type_id')))) > 1:
    #         raise AccessError(
    #             _("Merging is not allowed on Different picking type,"
    #               " please choose same type"))
    #     if any(state in ['done', 'cancel'] for state in
    #            self.merge_picking_ids.mapped('state')):
    #         raise AccessError(_('Merging is not allowed on Done/Cancelled '
    #                             'pickings, so please remove them and continue'))
    #     if len(list(set(self.merge_picking_ids.mapped('state')))) > 1:
    #         raise AccessError(_('Merging is not allowed on Different State '
    #                             'Pickings, please add orders in same State'))
    #     if len(self.merge_picking_ids) == 1:
    #         raise AccessError(_('Merging is not allowed on Single picking,'
    #                             ' please add minimum Two'))
    #     # If there is no exception, continues with the merging process
    #     source_document = []
    #     if self.existing_pick_id:
    #         main_pick = self.existing_pick_id
    #         orders = self.merge_picking_ids-main_pick
    #         moves = main_pick.move_ids
    #         source_document.append(main_pick.name)
    #     else:
    #         orders = self.merge_picking_ids
    #         moves = self.env['stock.move']
    #         main_pick = orders[0].copy({'move_ids': None})
    #     for record in orders:
    #         for line in record.move_ids:
    #             moves += line.copy({'picking_id': main_pick.id})
    #         source_document.append(record.name)
    #         record.action_cancel()
    #     main_pick.write(
    #         {'origin': f"Merged ({(', '.join(source_document))})"})
    #     main_pick.action_confirm()

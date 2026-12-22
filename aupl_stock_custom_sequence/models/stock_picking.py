from odoo import models, fields, api, _

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    original_reference = fields.Char(string='Original Reference', readonly=True, copy=False)
    is_sequenced = fields.Boolean(copy=False, default=False)

    def _get_fiscal_year_string(self):
        """Calculates FY string like '26-27' based on April 1st start."""
        today = fields.Date.context_today(self)
        year = today.year
        if today.month < 4:
            year -= 1
        # Example: 2026 -> '2627'
        return f"{str(year)[-2:]}{str(year+1)[-2:]}"

    def _get_validated_sequence_name(self):
        """Finds or creates a sequence for the current fiscal year."""
        fy_str = self._get_fiscal_year_string()
        seq_code = f'stock.picking.validated.{fy_str}'
        
        sequence = self.env['ir.sequence'].search([('code', '=', seq_code)], limit=1)
        if not sequence:
            # Auto-create sequence for the new Fiscal Year if it doesn't exist
            sequence = self.env['ir.sequence'].sudo().create({
                'name': f'Validated Stock Picking FY {fy_str}',
                'code': seq_code,
                'prefix': f'ST/OUT/{fy_str}/',
                'padding': 4,
                'implementation': 'no_gap',
            })
        return sequence.next_by_id()

    def button_validate(self):
        # Call original validation logic first
        res = super(StockPicking, self).button_validate()
        st_warehouse = self.env.ref('stock.warehouse0')
        # We only re-sequence if the validation was actually successful (state = done)
        for picking in self:
            if picking.state == 'done' and not picking.is_sequenced:
                # Filter: Only Outgoing transfers from the default Warehouse (WH)
                if picking.picking_type_code == 'outgoing' and picking.picking_type_id.warehouse_id.id == st_warehouse.id:
                    # Store original reference
                    picking.original_reference = picking.name
                    
                    # Assign the dynamic FY sequence
                    picking.name = self._get_validated_sequence_name()
                    picking.is_sequenced = True
        return res

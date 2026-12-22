from odoo import models, fields, api, _

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _get_fiscal_year_string(self):
        """Calculates FY string like '26-27' based on April 1st start."""
        today = fields.Date.context_today(self)
        year = today.year
        if today.month < 4:
            year -= 1
        # Example: 2026 -> '26-27'
        return f"{str(year)[-2:]}-{str(year+1)[-2:]}"

    def _get_sale_sequence_name(self):
        """Finds or creates a sequence for the current fiscal year."""
        fy_str = self._get_fiscal_year_string()
        seq_code = f'sale.order.fy.{fy_str}'
        
        sequence = self.env['ir.sequence'].search([('code', '=', seq_code)], limit=1)
        if not sequence:
            # Auto-create sequence for the new Fiscal Year if it doesn't exist
            sequence = self.env['ir.sequence'].sudo().create({
                'name': f'Sale Order FY {fy_str}',
                'code': seq_code,
                'prefix': f'SO/{fy_str}/',
                'padding': 4,
                'implementation': 'no_gap',
            })
        return sequence.next_by_id()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _("New")) == _("New"):
                vals['name'] = self._get_sale_sequence_name()
        return super().create(vals_list)

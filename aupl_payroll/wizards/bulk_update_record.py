from odoo import models, fields

class BulkUpdateExtraOTWizard(models.TransientModel):
    _name = "bulk.update.extra.ot.wizard"
    _description = "Bulk Update Extra OT Hours"

    extra_ot_hr = fields.Float(string="Extra OT Hours")
    extra_ot_hr_reason = fields.Char(string="Reason")

    def action_apply(self):
        active_ids = self.env.context.get("active_ids", [])
        records = self.env["salary.ot.calculation"].browse(active_ids)
        records.write({
            "extra_ot_hr": self.extra_ot_hr,
            "extra_ot_hr_reason": self.extra_ot_hr_reason,
        })
        return {"type": "ir.actions.act_window_close"}



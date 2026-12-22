# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


# class QualityCheckWizard(models.TransientModel):
#
#     _inherit = 'quality.check.wizard'
#
#     def _get_default_sample_size(self):
#         sample_size = 0
#         picking_id = self.env['stock.picking'].browse(self.env.context.get('button_validate_picking_ids'))
#         if picking_id:
#             current_check_id = self.env['quality.check'].browse(self.env.context.get('default_current_check_id'))
#
#             if current_check_id:
#                 product_id_from_check = current_check_id.product_id.id
#                 for move in picking_id.move_ids:
#                     if move.product_id.id == product_id_from_check:
#                         sample_size = move.sample_size
#                         break
#
#         return sample_size
#
#     defect_count = fields.Integer(string='Defect Count')
#     sample_size = fields.Integer(string='Sample Size', default=_get_default_sample_size)
#     defect_percent = fields.Float(string='Defect Percent')
#     sample_1 = fields.Selection([('ok', 'OK'), ('not_ok', 'NOT OK')], string='Sample 1', default='ok')
#     sample_2 = fields.Selection([('ok', 'OK'), ('not_ok', 'NOT OK')], string='Sample 2', default='ok')
#     sample_3 = fields.Selection([('ok', 'OK'), ('not_ok', 'NOT OK')], string='Sample 3', default='ok')
#     sample_4 = fields.Selection([('ok', 'OK'), ('not_ok', 'NOT OK')], string='Sample 4', default='ok')
#     sample_5 = fields.Selection([('ok', 'OK'), ('not_ok', 'NOT OK')], string='Sample 5', default='ok')
#
#     @api.onchange('defect_count')
#     def _defect_count_passes(self):
#         if self.defect_count and self.sample_size:
#             defect_per = (self.defect_count/self.sample_size)*100
#             self.defect_percent = defect_per
#
#     def action_generate_next_window(self):
#         if not self.defect_count and self.test_type == 'defect_type':
#             raise ValidationError('Please enter defect count')
#         elif not self.additional_note and self.test_type == 'passfail':
#             raise ValidationError('Please write the remark')
#         return super().action_generate_next_window()

    # def do_defect(self):
    #     quality_check = self.env['quality.check']
    #     quality_check_wizard = quality_check.browse(self.env.context.get('default_current_check_id'))
    #     stock_picking = self.env['stock.picking'].browse(self.env.context.get('button_validate_picking_ids'))
    #     if self.defect_count == 0:
    #         raise UserError(_("Please enter defect count"))
    #     else:
    #         if quality_check_wizard:
    #             quality_check_wizard.defect_count = self.defect_count
    #             quality_check_wizard.norm = self.current_check_id.point_id.norm
    #             stock_picking.write({'defect_count': self.defect_count})
    #             quality_check_wizard.sample_size = self.sample_size
    #             quality_check_wizard.defect_percent = self.defect_percent
    #             stock_picking.write({'defect_percentage':  self.defect_percent})
    #
    #             if float(self.current_check_id.point_id.norm) >= self.defect_percent:
    #                 return self.do_pass()
    #             else:
    #                 return self.do_fail()

    # def do_pass(self):
    #     res = super().do_pass()
    #     quality_check = self.env['quality.check'].browse(self.env.context.get('default_current_check_id'))
    #     if self.current_check_id:
    #         if self.current_check_id.point_id.title.split('-')[1].strip() == 'COLOUR':
    #             quality_check.write({
    #                 'reliability_type': self.current_check_id.point_id.title.split('-')[1].strip(),
    #                 'sample_1': self.sample_1,
    #                 'sample_2': self.sample_2,
    #                 'sample_3': self.sample_3,
    #                 'sample_4': self.sample_4,
    #                 'sample_5': self.sample_5,
    #             })
    #         elif self.current_check_id.point_id.title.split('-')[1].strip() == 'Size':
    #
    #             quality_check.write({
    #                 'reliability_type': self.current_check_id.point_id.title.split('-')[1].strip(),
    #                 'sample_1': self.sample_1,
    #                 'sample_2': self.sample_2,
    #                 'sample_3': self.sample_3,
    #                 'sample_4': self.sample_4,
    #                 'sample_5': self.sample_5,
    #             })
    #
    #         elif self.current_check_id.point_id.title.split('-')[1].strip() == 'TAPE TEST':
    #
    #             quality_check.write({
    #                 'reliability_type': self.current_check_id.point_id.title.split('-')[1].strip(),
    #                 'sample_1': self.sample_1,
    #                 'sample_2': self.sample_2,
    #                 'sample_3': self.sample_3,
    #                 'sample_4': self.sample_4,
    #                 'sample_5': self.sample_5,
    #             })
    #         elif self.current_check_id.point_id.title.split('-')[1].strip() == 'Packing':
    #
    #             quality_check.write({
    #                 'reliability_type': self.current_check_id.point_id.title.split('-')[1].strip(),
    #                 'sample_1': self.sample_1,
    #                 'sample_2': self.sample_2,
    #                 'sample_3': self.sample_3,
    #                 'sample_4': self.sample_4,
    #                 'sample_5': self.sample_5,
    #             })
    #
    #         return res

    # def do_fail(self):
    #     res = super().do_fail()
    #     quality_check = self.env['quality.check'].browse(self.env.context.get('default_current_check_id'))
    #     if self.current_check_id:
    #         if self.current_check_id.point_id.title.split('-')[1].strip() == 'COLOUR':
    #             quality_check.write({
    #                 'reliability_type': self.current_check_id.point_id.title.split('-')[1].strip(),
    #                 'sample_1': self.sample_1,
    #                 'sample_2': self.sample_2,
    #                 'sample_3': self.sample_3,
    #                 'sample_4': self.sample_4,
    #                 'sample_5': self.sample_5,
    #             })
    #             if not self.current_check_id.additional_note:
    #                 raise ValidationError(_("Please Enter Remarks"))
    #
    #         elif self.current_check_id.point_id.title.split('-')[1].strip() == 'Size':
    #             quality_check.write({
    #                 'reliability_type': self.current_check_id.point_id.title.split('-')[1].strip(),
    #                 'sample_1': self.sample_1,
    #                 'sample_2': self.sample_2,
    #                 'sample_3': self.sample_3,
    #                 'sample_4': self.sample_4,
    #                 'sample_5': self.sample_5,
    #             })
    #             if not self.current_check_id.additional_note:
    #                 raise ValidationError(_("Please Enter Remarks"))
    #         elif self.current_check_id.point_id.title.split('-')[1].strip() == 'TAPE TEST':
    #             quality_check.write({
    #                 'reliability_type': self.current_check_id.point_id.title.split('-')[1].strip(),
    #                 'sample_1': self.sample_1,
    #                 'sample_2': self.sample_2,
    #                 'sample_3': self.sample_3,
    #                 'sample_4': self.sample_4,
    #                 'sample_5': self.sample_5,
    #             })
    #             if not self.current_check_id.additional_note:
    #                 raise ValidationError(_("Please Enter Remarks"))
    #         elif self.current_check_id.point_id.title.split('-')[1].strip() == 'Packing':
    #             quality_check.write({
    #                 'reliability_type': self.current_check_id.point_id.title.split('-')[1].strip(),
    #                 'sample_1': self.sample_1,
    #                 'sample_2': self.sample_2,
    #                 'sample_3': self.sample_3,
    #                 'sample_4': self.sample_4,
    #                 'sample_5': self.sample_5,
    #             })
    #             if not self.current_check_id.additional_note:
    #                 raise ValidationError(_("Please Enter Remarks"))
    #
    #         return res


class QualityPointInherit(models.Model):
    _inherit = "quality.point"

    # quality_category = fields.Selection([('reliability', 'Reliability'), ('visual', 'Visual')], string='Quality Category')
    # sample_size = fields.Integer(string='Sample Size')
    # defect_count = fields.Integer(string='Defect Count')
    norm = fields.Selection([('0.4', '0.4 %'), ('1.5', '1.5 %'), ('4.0', '4.0%')], string='Norm')
    # defect_percentage = fields.Float(string='Defect %')
    # remarks = fields.Selection([('pass', 'Pass'), ('fail', 'Fail')], string='Remarks')


class QualityCheck(models.Model):
    _inherit = "quality.check"

    # defect_percent = fields.Float(string='Defect Percentage', default=0.0, digits='Quality Tests',)
    # defect_success = fields.Selection([
    #     ('none', 'No measure'),
    #     ('pass', 'Pass'),
    #     ('fail', 'Fail')], string="Defect", compute="_compute_measure_success",
    #     readonly=True, store=True)
    # sample_size = fields.Integer(string='Sample Size')
    # defect_count = fields.Integer(string='Defect Count')
    # reliability_type = fields.Char(string='Reliablity Type')
    # norm = fields.Selection([('0.4', '0.4 %'), ('1.5', '1.5 %'), ('4.0', '4.0%')], string='Norm')
    # sample_1 = fields.Selection([('ok', 'OK'), ('not_ok', 'NOT OK')], default='ok')
    # sample_2 = fields.Selection([('ok', 'OK'), ('not_ok', 'NOT OK')], default='ok')
    # sample_3 = fields.Selection([('ok', 'OK'), ('not_ok', 'NOT OK')], default='ok')
    # sample_4 = fields.Selection([('ok', 'OK'), ('not_ok', 'NOT OK')], default='ok')
    # sample_5 = fields.Selection([('ok', 'OK'), ('not_ok', 'NOT OK')], default='ok')

    workorder_remark = fields.Text(related="workorder_id.remarks")
    workorder_check_sheet = fields.Text(related="workorder_id.check_sheet")
    operation_id = fields.Many2one('mrp.routing.workcenter')




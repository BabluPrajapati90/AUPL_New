# -*- coding: utf-8 -*-
from odoo import api, fields, models, _, exceptions


class SampleScheme(models.Model):
    _name = 'sample.scheme'
    _description = 'Sample Scheme'

    sample_from = fields.Integer('From')
    sample_to = fields.Integer('To')
    sample_size = fields.Integer('Sample Size')

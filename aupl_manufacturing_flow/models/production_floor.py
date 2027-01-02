from odoo import fields, models


class ProductionFloor(models.Model):
    _name = 'production.floor'
    _description = 'Production Floor'
    _order = 'sequence, id'

    # Records of the floors of mrp.production, so that several of them can be selected at once.
    name = fields.Char(string='Floor', required=True, readonly=True)
    code = fields.Char(required=True, readonly=True)
    sequence = fields.Integer(readonly=True)

    _sql_constraints = [
        ('code_uniq', 'unique(code)', 'The floor already exists.'),
    ]

    def init(self):
        """ Keep the records equal to the floors of the manufacturing orders at each upgrade. """
        floors = self.env['mrp.production']._fields['production_flor'].selection
        self.env.cr.execute(
            'DELETE FROM production_floor WHERE code NOT IN %s', [tuple(code for code, _name in floors)])
        for sequence, (code, name) in enumerate(floors):
            self.env.cr.execute("""
                INSERT INTO production_floor (code, name, sequence) VALUES (%s, %s, %s)
                ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, sequence = EXCLUDED.sequence
            """, [code, name, sequence])

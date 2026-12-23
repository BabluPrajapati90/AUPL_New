from markupsafe import Markup

from odoo import models, SUPERUSER_ID


class ResGroups(models.Model):
    _inherit = 'res.groups'

    def _send_discuss_message(self, title, link, details, company):
        """ Send a direct Discuss message from OdooBot to each user of the group.

        :param str title: heading of the message
        :param Markup link: link to the record
        :param list details: (label, value) pairs, empty values are skipped
        :param company: only users who have access to this company get the message
        :return: True if at least one user got the message
        """
        users = self.sudo().users.filtered(
            lambda u: not u.share and (not company or company in u.company_ids)
        )
        body = Markup('<b>%s:</b> %s') % (title, link)
        for label, value in details:
            if value:
                body += Markup('<br/>%s: %s') % (label, value)

        odoobot = self.env.ref('base.partner_root')
        channel_obj = self.env['discuss.channel'].with_user(SUPERUSER_ID)
        for partner in users.partner_id:
            channel_obj.channel_get([odoobot.id, partner.id]).message_post(
                body=body,
                author_id=odoobot.id,
                message_type='comment',
                subtype_xmlid='mail.mt_comment',
            )
        return bool(users)

from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import Form, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
@freeze_time('2026-06-15')
class TestGym(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls, chart_template_ref=None):
        super().setUpClass(chart_template_ref=chart_template_ref)
        cls.env.user.groups_id |= cls.env.ref('aupl_gym_management.group_gym_manager')
        groups = 'aupl_gym_management.group_gym_user'
        company = {'company_id': cls.env.company.id, 'company_ids': [Command.set(cls.env.company.ids)]}
        cls.staff_a = new_test_user(cls.env, 'gym_staff_a', groups=groups, **company)
        cls.staff_b = new_test_user(cls.env, 'gym_staff_b', groups=groups, **company)
        cls.staff_a.email = False  # Collecting a fee must not need a sender address
        cls.branch_a, cls.branch_b = cls.env['gym.branch'].create([
            {'name': 'City', 'code': 'CITY', 'user_ids': [Command.set(cls.staff_a.ids)]},
            {'name': 'Lake', 'code': 'LAKE', 'user_ids': [Command.set(cls.staff_b.ids)]},
        ])
        cls.monthly, cls.city_only = cls.env['gym.plan'].create([
            {'name': 'Monthly', 'fee': 1000, 'admission_fee': 500},
            {'name': 'City Quarterly', 'fee': 2700, 'interval_number': 3, 'branch_ids': [Command.set(cls.branch_a.ids)]},
        ])

    def _member(self, **vals):
        return self.env['gym.member'].create({
            'name': 'Asha', 'branch_id': self.branch_a.id, 'plan_id': self.monthly.id,
            'joining_date': '2026-06-15', 'joining_weight': 80, **vals})

    def _membership(self, member, confirm=True, **vals):
        membership = self.env['gym.membership'].with_user(self.env.user).create({'member_id': member.id, **vals})
        if confirm:
            membership.action_confirm()
        return membership

    def _pay(self, membership, amount=None):
        wizard = self.env['gym.fee.payment'].create({'membership_id': membership.id})
        if amount is not None:
            wizard.amount = amount
        wizard.action_pay()

    def _date(self, value):
        return fields.Date.to_date(value)

    def test_joining_to_next_payment(self):
        member = self._member()
        self.assertEqual(member.fee, 1000)
        self.assertTrue(member.member_no.startswith('CITY/'))
        self.assertEqual(member.next_payment_date, self._date('2026-06-15'), 'The first fee is due on joining')
        self.assertEqual(member.payment_status, 'due')

        membership = self._membership(member)
        self.assertEqual(membership.date_end, self._date('2026-07-14'))
        self.assertEqual(membership.invoice_id.state, 'posted')
        self.assertEqual(membership.invoice_id.amount_total, 1500, 'Fee and admission fee, without tax')
        self.assertEqual(member.amount_due, 1500)
        self.assertEqual(member.next_payment_date, self._date('2026-06-15'))

        self._pay(membership, 600)
        self.assertEqual(membership.payment_state, 'partial')
        self.assertEqual(member.amount_due, 900)
        self.assertEqual(member.next_payment_date, self._date('2026-06-15'))

        self._pay(membership)
        self.assertEqual(membership.payment_state, 'paid')
        self.assertEqual(member.amount_due, 0)
        self.assertEqual(member.paid_until, self._date('2026-07-14'))
        self.assertEqual(member.next_payment_date, self._date('2026-07-15'))
        self.assertEqual(member.payment_status, 'paid')

    def test_payment_amount_limits(self):
        membership = self._membership(self._member())
        for amount in (0, -5, 1501):
            with self.assertRaises(UserError):
                self._pay(membership, amount)

    def test_bank_payment(self):
        member = self._member()
        membership = self._membership(member)
        bank = self.company_data['default_journal_bank']
        for amount, state, due in ((600, 'partial', 900), (900, 'paid', 0)):
            self.env['gym.fee.payment'].create({
                'membership_id': membership.id, 'amount': amount, 'journal_id': bank.id}).action_pay()
            self.assertEqual((membership.payment_state, member.amount_due), (state, due))
        self.assertEqual(member.next_payment_date, self._date('2026-07-15'))

    def test_member_search(self):
        member = self._member(phone='98000 12345')
        for text in ('Asha', member.member_no, '12345'):
            self.assertIn(member.id, [res[0] for res in self.env['gym.member'].name_search(text)])

    def test_renewal(self):
        member = self._member()
        self._pay(self._membership(member))
        renewal = self._membership(member)
        self.assertEqual(renewal.date_start, self._date('2026-07-15'))
        self.assertEqual(renewal.admission_fee, 0, 'The admission fee is charged once')
        self.assertEqual(member.next_payment_date, self._date('2026-07-15'))
        with self.assertRaises(ValidationError):
            self._membership(member, date_start='2026-07-20')

    def test_renewal_after_absence(self):
        member = self._member()
        self._pay(self._membership(member))
        with freeze_time('2026-07-20'):
            self.assertEqual(member._get_renewal_date(), self._date('2026-07-15'), 'Within the grace days')
        with freeze_time('2026-07-22'):
            self.assertEqual(member._get_renewal_date(), self._date('2026-07-15'), 'Last grace day')
        with freeze_time('2026-09-01'):
            self.assertEqual(member._get_renewal_date(), self._date('2026-09-01'))

    def test_month_end(self):
        member = self._member(joining_date='2026-01-31')
        starts = []
        for _i in range(4):
            membership = self._membership(member, date_start=(
                member.membership_ids and max(member.membership_ids.mapped('date_end')) + timedelta(days=1)
                or '2026-01-31'))
            starts.append(str(membership.date_start))
        self.assertEqual(starts, ['2026-01-31', '2026-02-28', '2026-03-31', '2026-04-30'])

    def test_member_fee_and_tax(self):
        self.monthly.tax_ids = self.env['account.tax'].create(
            {'name': 'GST 18%', 'amount': 18, 'type_tax_use': 'sale'})
        member = self._member(fee=900)
        membership = self._membership(member, admission_fee=0)
        self.assertEqual(membership.fee, 900)
        self.assertEqual(membership.amount_total, 1062)
        self.assertEqual(membership.invoice_id.amount_total, 1062)

    def test_free_membership(self):
        member = self._member(fee=0)
        membership = self._membership(member, admission_fee=0)
        self.assertFalse(membership.invoice_id)
        self.assertEqual(membership.payment_state, 'paid')
        self.assertEqual(member.next_payment_date, self._date('2026-07-15'))

    def test_cancel_and_refund(self):
        member = self._member()
        membership = self._membership(member)
        membership.action_cancel()
        self.assertEqual(membership.invoice_id.state, 'cancel')
        self.assertEqual(member.amount_due, 0)

        paid = self._membership(member)
        self.assertEqual(paid.admission_fee, 500, 'The cancelled membership does not count')
        self._pay(paid)
        with self.assertRaises(UserError):
            paid.action_cancel()
        with self.assertRaises(UserError):
            paid.unlink()

        refunded = self._membership(member)
        self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=refunded.invoice_id.ids,
        ).create({'journal_id': refunded.invoice_id.journal_id.id}).modify_moves()
        self.assertEqual(refunded.payment_state, 'cancelled')
        self.assertEqual(member.next_payment_date, self._date('2026-07-15'))

    def test_weight(self):
        with Form(self.env['gym.member']) as form:
            form.name = 'Ravi'
            form.branch_id = self.branch_a
            form.joining_weight = 80
            form.height = 200
            self.assertEqual(form.weight, 80)
            with form.weight_ids.new() as line:
                line.weight = 76
            self.assertEqual(form.weight, 76)
        member = form.record
        self.assertEqual(member.weight_change, -4)
        self.assertEqual(member.bmi, 19)
        member.weight_ids.create({'member_id': member.id, 'weight': 90, 'date': '2026-01-01'})
        self.assertEqual(member.weight, 76, 'An older entry does not change the current weight')

    def test_plan_branch(self):
        with self.assertRaises(ValidationError):
            self._member(branch_id=self.branch_b.id, plan_id=self.city_only.id)

    def test_payment_status_search(self):
        overdue = self._member(joining_date='2026-06-01')
        due = self._member(joining_date='2026-06-20')
        paid = self._member(joining_date='2026-08-01')
        members = overdue + due + paid
        Member = self.env['gym.member']
        for member, status in ((overdue, 'overdue'), (due, 'due'), (paid, 'paid')):
            self.assertEqual(member.payment_status, status)
            self.assertEqual(Member.search([('id', 'in', members.ids), ('payment_status', '=', status)]), member)
            self.assertEqual(
                Member.search([('id', 'in', members.ids), ('payment_status', '!=', status)]), members - member)
        self.assertEqual(
            (self.branch_a.member_count, self.branch_a.due_soon_count, self.branch_a.overdue_count), (3, 1, 1))

    def test_staff_flow_and_branch_access(self):
        """ Front desk staff do the whole flow without accounting rights, in their own branch only. """
        with Form(self.env['gym.member'].with_user(self.staff_a)) as form:
            form.name = 'Meena'
            self.assertEqual(form.branch_id, self.branch_a)
            form.plan_id = self.monthly
        member = form.record
        action = member.action_renew()
        with Form(self.env['gym.membership'].with_user(self.staff_a).with_context(**action['context'])) as form:
            self.assertEqual(form.amount_total, 1500)
        membership = form.record
        membership.action_confirm()
        action = member.action_collect_fee()
        with Form(self.env['gym.fee.payment'].with_user(self.staff_a).with_context(**action['context'])) as form:
            self.assertEqual(form.amount, 1500)
            self.assertEqual(form.journal_id.type, 'cash')
        form.record.action_pay()
        self.assertEqual(member.payment_status, 'paid')
        with self.assertRaises(UserError):
            membership.action_cancel()

        as_b = self.env['gym.member'].with_user(self.staff_b)
        self.assertFalse(as_b.search([('id', '=', member.id)]))
        with self.assertRaises(AccessError):
            as_b.browse(member.id).write({'joining_weight': 1})
        with self.assertRaises(AccessError):
            as_b.create({'name': 'X', 'branch_id': self.branch_a.id})
        with self.assertRaises(AccessError):
            membership.with_user(self.staff_b).action_confirm()

    def test_transfer(self):
        member = self._member(plan_id=self.city_only.id)
        membership = self._membership(member)
        self._pay(membership)
        with self.assertRaises(UserError):
            member.with_user(self.staff_a).branch_id = self.branch_b
        action = member.with_user(self.staff_a).action_request_transfer()
        with Form(self.env['gym.branch.transfer'].with_user(self.staff_a).with_context(**action['context'])) as form:
            form.to_branch_id = self.branch_b
        transfer = form.record
        with self.assertRaises(UserError):
            transfer.action_approve()
        with self.assertRaises(ValidationError):
            transfer.copy()

        transfer.with_user(self.env.user).action_approve()
        self.assertEqual(member.branch_id, self.branch_b)
        self.assertFalse(member.plan_id, 'The plan is not offered at the new branch')
        self.assertEqual(membership.branch_id, self.branch_a, 'The billed fee stays with the old branch')
        self.assertEqual(member.next_payment_date, self._date('2026-09-15'))
        self.assertFalse(self.env['gym.member'].with_user(self.staff_a).search([('id', '=', member.id)]))
        self.assertTrue(membership.with_user(self.staff_b).search([('id', '=', membership.id)]))
        renewal = self._membership(member, plan_id=self.monthly.id)
        self.assertEqual(renewal.branch_id, self.branch_b)

    def test_reminder(self):
        member = self._member(email='asha@example.com')
        Mail = self.env['mail.mail'].sudo()
        domain = [('model', '=', 'gym.member'), ('res_id', '=', member.id)]
        self.env['gym.member']._cron_send_payment_reminder()
        self.assertEqual(Mail.search_count(domain), 0, 'Off by default')
        self.branch_a.send_reminder = True
        self.env['gym.member']._cron_send_payment_reminder()
        self.env['gym.member']._cron_send_payment_reminder()
        self.assertEqual(Mail.search_count(domain), 1, 'One reminder per payment date')

# Gym Management (Odoo 17)

Manages the members, fees and payment dates of a gym with several branches.

## Setup

1. Give each user a Gym access level: *Branch Staff* or *Manager of All Branches*.
2. Under **Gym > Configuration > Branches**, create the branches and list the staff of each one.
   Staff see only the members of the branches where they are listed.
3. Under **Gym > Configuration > Plans**, set the duration, fee, admission fee and taxes.
   A plan without branches is offered everywhere. A plan without taxes is invoiced without tax.

## Daily use

1. Add a member with the branch, joining date, weight and plan. The fee comes from the plan and can be changed.
2. Choose **Start Membership** and confirm it. This posts the customer invoice.
3. Choose **Collect Fee** to register a full or partial payment.
4. Choose **Renew Membership** when the next period starts.
5. Choose **Transfer Branch** to move a member. A manager approves the request.

## Next payment date

- Before the first membership, it is the joining date.
- While a period is not fully paid, it is the first day of the oldest unpaid period.
- Otherwise it is the day after the last paid period.

A renewal continues from the end of the last period. After more than the *Grace Days* of the branch, it starts today.

Payment reminders by email are off until *Email Payment Reminders* is enabled on a branch.

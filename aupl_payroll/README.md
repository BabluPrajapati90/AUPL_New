# AUPL Payroll — Payroll & Attendance Calculation Rules

This document describes how attendance, leaves, weekly offs, public holidays
and overtime flow into the payslip, and how the half-day leave feature
interacts with each of them.

## Where the numbers come from

Pay flows through two payslip fields only; salary rules consume these, not the
worked-days lines:

- `payslip.total_days` = `working_days` + `weekly_off_count` + `public_holiday_count`
- `payslip.overtime_hrs` = sum of OT hours for the period

`working_days` (`hr.employee.get_working_days`) is the sum of:

1. `salary.ot.calculation.attendance_count` per day — already fractional
   (`worked_hours / contract.duty_hours`, e.g. 4h worked of an 8h duty = 0.5).
2. Paid-leave fractions (see leave rules below).

## Day categories and how each is paid

| # | Day type | Source | Payslip contribution |
|---|----------|--------|----------------------|
| 1 | Normal working attendance | OT line `attendance_count` | Fraction of a day (worked/duty hours) |
| 2 | Attendance + overtime | OT line `attendance_count` + `ot_hours` | Day fraction + OT hours paid separately |
| 3 | Weekly off | Contract `weekly_off` / `sec_weekly_off` weekday | 1.0 via `weekly_off_count` |
| 4 | Paid leave (time off, `is_paid=True`) | Validated `hr.leave` | Leave fraction, topped up against attendance (max 1.0/day) |
| 5 | Unpaid leave | Validated `hr.leave` (`is_paid` not set) | 0 — but counts toward the weekly-off penalty policy |
| 6 | Public holiday | `resource.calendar.leaves` (public) | 1.0 via `public_holiday_count` |

Additional rules:

- **Paid half-day leaves always add their fraction**, even on a fully worked
  day — 1.0 worked + 0.5 paid half-day leave = 1.5 paid days (the report
  cells show the same sum).
- **Full-day paid leaves keep the top-up cap**: they only top a day up to 1.0
  against attendance (unchanged historical behavior).
- **Full-day paid leave on a weekly off** is not added to working days — the
  day is already paid once as a weekly off.
- **Paid half-day leave on a weekly off REPLACES the weekly-off pay**: the
  day pays 0.5 (the leave fraction, counted in working days) and the weekly
  off itself is not counted. The weekly-off date is excluded from
  `weekly_off_count` (see `get_paid_half_leave_weekly_off_fractions`).
- **Leave covering a public holiday** is counted as leave, not as a holiday
  (no double payment).
- **Weekly-off penalty**: unpaid leave days (fractional) are matched against
  `weekly.off.policy` brackets; matching weekly offs become penalty week offs
  (unpaid) and are excluded from `weekly_off_count`.
- **Worked weekly off**: for non-OT contracts the worked weekly off counts
  twice (once as attendance, once as weekly off). For OT contracts
  (`is_overtime_applicable`) the weekly off is compensated through OT hours
  instead, so it is deducted from the payable weekly offs.
- **No work, no pay**: if the employee has neither attendance nor paid leave
  in the period, weekly offs and holidays are not paid either
  (`total_days` = 0).

## Half-day leaves

Created via **Time Off → Management → Half Day Leave** (wizard
`half.day.leave.wizard`) or manually as a half-day time off.

- A half-day leave (`request_unit_half`) counts as **0.5** everywhere:
  working days, paid/unpaid leave counts, penalty policy, attendance report,
  salary sheet. Detection uses `request_unit_half` / `request_unit_hours`,
  not `number_of_days` (Odoo ceils `number_of_days` to 1 for day-unit types).
- Paid vs unpaid is decided by the **Is Paid** flag on the time-off type.
- Period (Morning/Afternoon) is stored on the leave (`request_date_from_period`)
  but has no effect on amounts — both are 0.5 day.

### Wizard skip options (all default on)

| Option | Effect |
|--------|--------|
| Skip Weekly Offs | No half-day leave on the employee's weekly-off days |
| Skip Public Holidays | No half-day leave on public holidays |
| Skip Existing Time Off | No half-day leave on days already covered by another time off |
| Skip Days With Attendance/OT | No half-day leave on days with an attendance punch or an OT line with attendance/OT hours — prevents conflicts between the leave and the recorded work |

Unchecking *Skip Weekly Offs* / *Skip Public Holidays* allows half-day leaves
on those days (see case matrix below for how they are counted).

### Case matrix — half-day leave combined with each day type

| Case | Payroll | Attendance report / salary sheet |
|------|---------|----------------------------------|
| Half-day paid leave, no attendance | +0.5 working day | 0.5 (amber) |
| Half-day paid leave + day worked | Adds on top: 1.0 worked + 0.5 leave = 1.5 paid days | 1.5 (amber) |
| Half-day paid leave on weekly off | 0.5 only — replaces the weekly-off pay | 0.5 with weekly-off (W) color |
| Half-day paid leave on public holiday | Day counted as leave (+0.5), not holiday | 0.5 (amber) |
| Half-day unpaid leave, no attendance | 0 pay; 0.5 toward penalty policy | 0.5 (red = unplanned / blue = planned) |
| Half-day unpaid leave on weekly off | Weekly off paid normally; 0.5 toward penalty policy | 0.5 with W color (or penalty W color) |
| Half-day leave + attendance/OT same day | Leave would conflict — wizard skips such days by default | — |
| Two unpaid half days in a month | = 1.0 unpaid day for the penalty policy | 0.5 on each day |

### Edge cases to be aware of

- **Leave validation needs a working schedule**: creating a half-day leave on
  a day the employee's `resource_calendar_id` does not cover (e.g. a Sunday
  with a Mon–Sat calendar) fails with "not supposed to work during that
  period". The wizard's weekly-off/holiday skips normally prevent this.
- **Full-day leave later overlapping a declared holiday** recomputes to 0
  days; it is intentionally still treated as a full-day leave (fraction 1.0)
  by the payroll helpers.
- **Multiple half-day leaves on one day**: paid fractions add up with no
  per-day cap (e.g. two paid half leaves on a worked day = 1.0 + 0.5 + 0.5
  = 2.0 paid days). Full-day paid leaves stay capped at 1.0/day.
- **Penalty week offs** are taken from the end of the month's weekly-off list;
  a half-day leave on such a day shows 0.5 with the penalty (yellow/red)
  color. The paid 0.5 still counts; the weekly off was already unpaid.
- **"No work, no pay" interaction**: a paid half-day leave on a weekly off
  counts 0.5 as working days, so an employee whose only activity in the month
  is such a leave will also get the remaining weekly offs/holidays paid (any
  paid leave unlocks them, same as before).
- **Clearing both wizard filters resets the employee list to empty** (stored
  compute); add employees manually afterwards if needed.

## Reports

- **Attendance Report** (Employees → Attendance Report wizard): day cells show
  attendance counts; half-day leaves show **0.5** — amber for paid, red/blue
  for unpaid (planned/unplanned), weekly-off color when on a weekly off.
  The Present total mirrors the payslip: a 0.5 on a weekly-off cell replaces
  that weekly off in the total (never added on top of it).
- **Salary sheet Excel**: same markers as the attendance report, including 0.5
  with weekly-off/penalty colors.
- **Late/early indicators** only apply to days with actual attendance.

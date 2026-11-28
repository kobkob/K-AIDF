# Intent & Constraint Brief (ICB)

> Synthetic golden example. It describes a fictitious project, "Appointment Assistant" for a community clinic, and exists to show the shape, depth, and vocabulary of an accepted ICB. Copy the structure, not the content.

## Problem Statement

Patients of the clinic book, move, and cancel appointments by telephone during office hours. Calls wait a median of eleven minutes, and about one in five bookings is lost to a full line. Staff spend a large share of each day re-entering the same information from the phone into the scheduling system.

## Business Objective

Reduce the share of appointment requests that need a staff member to zero for the routine cases (new booking, reschedule, cancellation, reminder confirmation) within two quarters, without lengthening the time to a human for the cases that need one.

## Non-Negotiables

- Every request that involves a clinical question, a complaint, or an emergency is handed to a staff member at once. The assistant never triages clinical content.
- A patient can always ask for a person, and the assistant says how to do so in its first reply.
- No patient identifier, date of birth, or health detail is written to logs outside the scheduling system.
- A staff member approves any change to the clinic's published opening hours or service list before the assistant uses it.

## Constraints

- Only the scheduling system's booking interface may be used to create or change an appointment. The assistant has no direct database access.
- Calls are transcribed only for the duration of the call and deleted within 24 hours.
- The assistant runs on hardware the clinic owns, or on a provider contracted under the clinic's data-processing agreement.
- Budget for the first release is fixed; scope is reduced before the budget is exceeded.

## Out of Scope

- Clinical triage, medication questions, and test results.
- Billing, insurance checks, and payments.
- Outbound calls to patients.

## Success Metrics

- Share of routine requests closed without staff involvement: target 70 percent after the first quarter.
- Median time to a human for an escalated request: no more than the current eleven minutes.
- Count of approved changes to the service list that were applied without a staff sign-off: zero.
- Patient complaints about the assistant, reviewed monthly: trend reported, none unexplained.

## Risks & Assumptions

- Risk: a patient describes a clinical problem during a booking call. Mitigation: the assistant recognises the topic from a fixed list of keywords and transfers the call; the list is reviewed by a clinician every month.
- Risk: the scheduling system's booking interface changes without notice. Mitigation: a daily booking test against a test calendar; a failure disables self-service and routes all calls to staff.
- Assumption: at least eighty percent of routine requests use one of the four supported intents. To be checked in discovery against three months of call logs.

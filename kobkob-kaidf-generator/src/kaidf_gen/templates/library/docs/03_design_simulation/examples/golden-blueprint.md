# Blueprint

> Synthetic golden example for the fictitious "Appointment Assistant" project. It shows how an accepted blueprint links architecture, flows, simulated assumptions, and risks. Copy the structure, not the content.

## Overview

The Appointment Assistant answers the clinic's telephone line for four routine intents: book, move, cancel, and confirm a reminder. Anything else, and any call that touches clinical content, goes to the reception queue with a short summary. The design keeps the assistant behind the existing scheduling system and adds no new store of patient data.

## Architecture

- Telephony front end: receives the call, plays the opening notice, and passes speech to the speech-to-text service.
- Dialogue controller: a small rule set plus a language model used only to classify the intent and to phrase replies. It cannot call the scheduling system directly.
- Tool layer: three functions (`find_slots`, `book_slot`, `cancel_slot`) that wrap the scheduling system's booking interface and check every request against the opening hours and the approved service list.
- Escalation handler: transfers the call and attaches a two-line summary with no health detail.
- Audit log: records intent, outcome, and a pseudonymous session id. It holds no transcript and no patient identifier.

## Key Flows

1. Booking: intent detected, service confirmed against the approved list, `find_slots` offers up to three times, the patient chooses, `book_slot` confirms the reference, and the assistant reads it back.
2. Escalation: a keyword from the triage list, a repeated misunderstanding (three in one call), or a patient request for a person transfers the call within two seconds.
3. Cancellation: the assistant verifies the appointment by date and a date of birth check, cancels through `cancel_slot`, and offers a new slot.
4. Outage: if the booking interface fails its daily test or a call fails twice, self-service is switched off for the day and all calls go to reception.

## Assumptions To Simulate

- Eighty percent of calls use one of the four intents. Simulated on the three-month log replay: 83 percent matched, so the assumption holds for the first release.
- Escalation keeps the reception wait below five minutes at peak. Simulated at 40 concurrent calls: the queue stayed under four minutes in 95 percent of runs.
- The speech-to-text service handles the clinic's accents with an error rate under 8 percent on the sample recordings. Simulated on forty sample calls: 6.1 percent, within the limit.

## Risks

- A wrong slot is booked because the opening hours changed. Mitigation: the tool layer reads the approved hours on every call; a stale file blocks booking.
- A clinical topic is missed by the keyword list. Mitigation: the list is reviewed monthly; any unmatched call that a staff member later judges clinical is added the same week.
- The scheduling vendor withdraws the booking interface. Mitigation: the outage flow in Key Flows; a manual replacement procedure is kept current by reception.

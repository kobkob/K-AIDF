# Instrumentation Plan

> Synthetic golden example for the fictitious "Appointment Assistant" project. It shows how an accepted instrumentation plan defines what is measured, where it is logged, and when a person must act. Copy the structure, not the content.

## Metrics

- Self-service rate: routine calls closed without a transfer, counted per day. Source: audit log.
- Escalation rate by reason (keyword, repeated misunderstanding, patient request). Source: audit log.
- Time to a human for escalated calls, median and 95th percentile. Source: telephony platform timestamps.
- Booking errors: failed `book_slot` calls, counted per day. Source: tool layer.
- Speech recognition error rate, sampled weekly from forty calls that staff review by ear with consent.

## Logs

- Audit log: one line per call with intent, outcome, escalation reason, and pseudonymous session id. Retained for 90 days, then deleted.
- Tool log: one line per scheduling call with the function name, result code, and latency. No patient identifier, no slot content beyond the slot time.
- The transcript is never written to any log. Recordings are disabled at the telephony platform.

## Checkpoints

- Before each release: the daily booking test passes for five consecutive days on the test calendar.
- Each Monday: the clinical lead signs the escalation sample of twenty calls and the keyword list review.
- Each month: the data protection officer confirms the log retention job ran and deleted the expired lines.
- At the end of the first quarter: self-service rate and time to a human are compared against the ICB targets, and the result is recorded in the verification report.

## Alerting Thresholds

- Booking errors above three in one hour: self-service switches off automatically and the IT on-call is paged.
- Median time to a human above five minutes for two consecutive hours: reception lead is notified; no automatic action.
- Any call where the assistant read out a patient identifier: incident opened at once, the data protection officer informed the same day.
- Self-service rate below sixty percent for a full week: review of the intent list, owner the analyst.

# Verification Report

> Synthetic golden example for the fictitious "Appointment Assistant" project. It shows how an accepted verification report records evidence, results, acceptance decisions, and sign-off. Copy the structure, not the content.

## Evidence

- Booking test log: five consecutive daily runs on the test calendar, all passed (run identifiers recorded in the IT ticket).
- Replay of three months of call logs against the dialogue controller: 83 percent of routine calls matched a supported intent; the replay file is kept with the data protection record.
- Escalation sample: twenty calls per week for eight weeks, reviewed by the clinical lead; two calls judged clinical were transferred, both within the target.
- Privacy check: a search of the audit and tool logs for patient identifiers over the pilot period, zero matches.

## Test Results

- Booking, move, cancel, and confirm flows: passed in all scenarios, including the outage path.
- Escalation timing: transfer to reception within two seconds in 97 percent of trials; the remaining 3 percent were within four seconds and are logged as known.
- Speech recognition error rate on forty sample calls: 6.1 percent, below the 8 percent limit set in design.
- Load: forty concurrent calls for thirty minutes, reception wait under four minutes in 95 percent of runs.

## Acceptance Criteria Met

- Routine requests closed without staff involvement: 74 percent in the pilot, against the target of 70 percent.
- Median time to a human for escalations: 7.5 minutes, below the ICB limit of the current eleven minutes.
- Approved changes applied without staff sign-off: zero.
- Two criteria not met: the Portuguese-language intent list is incomplete (planned for the next release). Accepted with a recorded risk, owner the clinic management.

## Sign-off

- Accountable project owner, reception lead: accepted on the evidence above, with the recorded risk.
- Clinical lead: accepted the escalation procedure and the keyword list as reviewed.
- Data protection officer: accepted the retention and privacy evidence.
- Independent reviewer, from outside the project team: reviewed this report and the evidence list; accepted.

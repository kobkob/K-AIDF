# System Map

> Synthetic golden example for the fictitious "Appointment Assistant" project. It shows how an accepted system map names sources, owners, and open questions. Copy the structure, not the content.

## Systems & Data Sources

- Scheduling system (vendor product, on-premises): the source of truth for calendars, slots, and patient appointments. Read and write through its booking interface only.
- Telephony platform (hosted by the telephone provider): call routing, recordings disabled, transcripts produced for the length of a call.
- Clinic web page: publishes opening hours and the service list. Read-only for the assistant.
- Call log archive (three months, pseudonymised by the clinic's IT team): used for discovery only, never for training.

## MCP / Tooling Touchpoints

- No MCP server is used in the first release.
- The assistant calls three internal tools: `find_slots`, `book_slot`, `cancel_slot`. Each call is logged with a pseudonymous session id and no patient identifier.
- Keyword triage list: a file owned by the clinical lead, loaded at start-up and checked for changes each day.

## Actors & Owners

- Patients: call the clinic line.
- Reception staff: handle escalations and approve service-list changes. Owner of the escalation procedure: the reception lead.
- Clinical lead: owns the keyword triage list and reviews escalation samples each month.
- IT team: owns the telephony integration and the scheduling connection. Owner of the daily booking test.
- Data protection officer: approves retention periods and the data-processing agreement.

## Dependencies

- The telephony provider must support call transfer to the reception queue within two seconds.
- The scheduling vendor must confirm that its booking interface may be called by a third-party system under the current licence.
- The clinic web page must publish the service list in a machine-readable form before the first release.

## Open Questions

- Does the scheduling vendor's licence allow automated booking, or only staff booking? Owner: IT team. Due before design closes.
- Are three months of call logs enough to validate the eighty percent assumption? Owner: reception lead, with the analyst.
- Which languages must the first release support? Owner: clinic management.

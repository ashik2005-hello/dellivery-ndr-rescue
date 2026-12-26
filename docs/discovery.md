# Discovery note

## Users and current workflow

Ritu leads last-mile operations, Fatima runs the 40-person NDR desk, Karan owns the TMS integration, and couriers act on the next run. Customers need a short exchange in English, Hinglish, Hindi or Tamil. Today the desk calls from a spreadsheet, reaches roughly 35% of customers and often contacts them after return processing has started. About 18% of COD orders fail on the first attempt. A return costs the brand INR 150–200 in freight.

## Pilot scope

Poll the open NDR feed and start a reason-specific chat in the web customer channel. Capture and confirm a valid re-attempt slot, corrected address and landmark with a serviceable pincode, prepaid switch, or return. Write the confirmed outcome to the TMS and show the event trail to the desk. Send one reminder after 30 minutes of silence, then hand off after another 30 minutes. Respect STOP across shipments for the same tenant and customer. Operators can take over and resume.

The web channel is a pilot substitute for WhatsApp delivery. Production messaging, voice calls, payment collection, courier routing, refunds and discounts are outside this pilot. The TMS sends the payment link after a prepaid switch. An accepted write is a rescue candidate, and actual delivery remains a separate outcome.

## Measures

| Measure | Baseline / target | Measurement |
| --- | --- | --- |
| RTO rate | 31% to below 24% in four weeks | Returned shipments / eligible pilot shipments, compared with a matched baseline |
| Re-attempt success | Above 70% | Delivered on re-attempt / completed re-attempts, using TMS delivery events |
| Resolution time | Median below 2 hours | First contact to confirmed outcome or closure |
| Contact latency | Within 30 minutes | NDR attempt time to first outbound contact |
| Cost per rescue | Ops requested an explanation above INR 10 | Pilot messaging, compute and desk cost / rescued shipments |

The console reports confirmed rescue candidates, contacted conversations and resolution time. Measure final RTO and delivery success from downstream TMS shipment outcomes during rollout. Track opt-outs, handoffs, write failures and duplicate attempts separately. Review a sample of confirmations daily in week one.

## Risks and trade-offs

- The webhook can drop events, so polling is authoritative. The 30-request/minute limit makes a full initial scan take more than a minute. Refresh open events periodically and deduplicate by shipment.
- A lost write response can hide a successful booking. Persist an outbox entry before sending and reuse the same idempotency key on every retry. Escalate permanent failures to the desk.
- An ambiguous date, missing landmark or unserviceable pincode requires clarification. No booking occurs before confirmation. Sundays and dates beyond three days are excluded.
- Customer details are sensitive. The agent runs locally without third-party LLM prompts. Operator logs mask address-bearing messages and long numbers. The pilot database still holds the minimum state needed for pending writes and opt-outs.
- A local rule-based agent is predictable and inexpensive, with limited language coverage outside the pilot. Review unrecognized turns and hand off ambiguous cases during rollout.

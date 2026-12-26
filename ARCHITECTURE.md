# Architecture

## Components

```mermaid
flowchart LR
    TMS[Dellivery TMS] -->|Paginated open NDR feed| Worker[Polling worker]
    Worker --> Store[(SQLite event store)]
    Customer[WhatsApp-style web chat] --> Agent[Multilingual policy agent]
    Agent -->|Pincode check| TMS
    Agent -->|Confirmed outcome| Outbox[(Durable write outbox)]
    Outbox -->|Stable idempotency key| TMS
    Outbox --> Store
    Agent --> Store
    Console[Operations console] <--> Store
    Console -->|Takeover / resume| Agent
    Worker -->|One reminder, then handoff| Store
```

`app.py` hosts the HTTP console, customer channel, worker and persistence layer. `agent.py` interprets the pilot's English, Hinglish, Hindi and Tamil requests using deterministic rules. `tms.py` handles the sandbox HTTP API, pagination, a rolling request budget and retries.

## Flow

1. Poll open NDRs in pages of 50. Create one conversation per tenant and AWB.
2. Start a reason-specific conversation. Collect the requested outcome and ask for confirmation.
3. Validate re-attempt dates and slots, or check address pincode serviceability with the TMS.
4. Persist a write before calling the TMS. Reuse the same idempotency key after transient errors or lost responses.
5. Record the result in the timeline. Unresolved writes remain queued or are handed to an operator.
6. After 30 minutes of silence, send one reminder. After another 30 minutes, hand off.

## Data model

| Table | Purpose |
| --- | --- |
| conversations | Tenant and AWB, reason, status, structured conversation state and timestamps |
| timeline | Ordered customer, agent, operator and TMS events |
| writes | Stable write identifier, action, payload, status and attempt count |
| optouts | Tenant and customer reference for suppression across shipments |
| policy_overrides | Saved brand language, tone and action preferences |
| demo_writes | Simulated TMS outcomes in demo mode |

Customer-facing replies may contain the details needed for confirmation. Timeline masking removes recognized address and phone details. The database retains structured pending outcomes and tenant keys for recovery. No external LLM receives customer data.

## Trade-offs and limits

- Polling tolerates dropped webhooks. A full 2,000-event scan is constrained by the TMS request budget.
- A deterministic policy makes pilot behavior reproducible. Unrecognized language and ambiguous requests need clarification or a desk handoff.
- SQLite and in-process coordination suit a single instance. Multiple instances would require shared persistence and coordination.
- Web chat simulates the customer channel. Real WhatsApp delivery, voice calls and payment collection are outside this pilot.
- A successful write indicates a rescue candidate. Final delivery and RTO attribution require downstream TMS outcomes.
- The public demo uses synthetic shipments. On an ephemeral hosting plan, local conversation changes can be lost on restart.

# Walkthrough notes

## Wrong reschedule

Pause automated handling for the shipment and check the conversation, confirmed slot, TMS timeline and idempotency key. Tell the ops head what was requested, what was written and whether the TMS accepted it. If the slot is wrong, coordinate a correction with the TMS desk and courier before another booking. Contact the customer in their language for a fresh confirmation. Record the incident and review the rule or date interpretation that caused it. Avoid promising a refund or discount.

## Five-day scope

Day 1 covers discovery and API behavior. Day 2 covers polling, retries and durable writes. Day 3 covers multilingual conversation and confirmation. Day 4 covers the console and evaluation. Day 5 covers live sandbox verification, rollout and desk handover. Web chat keeps the pilot independent of WhatsApp onboarding. Voice and final-delivery attribution can follow the pilot.

## Week-one review

Compare RTO and completed re-attempt delivery rates with a matched cohort. Review contact latency, median resolution time, confirmed rescue candidates, cost per rescue and handoff rate by brand and language. Inspect wrong-slot reports, opt-out suppression, duplicate writes and unresolved outbox entries daily. Expand only after the desk has reviewed a representative sample.

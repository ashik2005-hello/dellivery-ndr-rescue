# Dellivery NDR Rescue

**Live demo:** https://dellivery-ndr-rescue-y4ei.onrender.com/

The public demo uses synthetic shipments and enables the evaluation endpoints. It runs on Render Free, which can sleep after inactivity. Demo data may reset on restart.

A runnable last-mile rescue pilot with a WhatsApp-style web customer channel, an operations console and a Dellivery TMS adapter. The agent uses a local multilingual policy engine for English, Hinglish, Hindi and Tamil. It does not send customer data to an external language model.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the component diagram, data model and trade-offs.

## Demo access and feature status

The demo opens directly into the operations console. There are no application login accounts or test passwords. Select a synthetic shipment and use its customer chat to try a reschedule, address update, prepaid switch, return or STOP.

| Feature | Status |
| --- | --- |
| Multilingual chat, confirmations and opt-out | Implemented |
| TMS polling, pincode checks and idempotent write-back | Implemented and sandbox tested |
| Ops queue, timeline, takeover and metrics | Implemented |
| Brand policies and sync status | Implemented |
| Real WhatsApp delivery, voice calls and final-delivery attribution | Outside the pilot |

## AI usage log

Codex assisted with implementation, UI design, tests, documentation and repository publication from the supplied brief. The implementation uses a local rule-based conversation policy at runtime. The submitter should review the code and be prepared to explain the decisions and limitations.

## Environment example

See [`.env.example`](.env.example) for launch variables. The application reads process environment variables directly. Set them in your shell or hosting dashboard before starting the service.

## Public demo deployment

The included `render.yaml` describes a free Render web service in synthetic demo mode. Connect this repository as a Blueprint in Render and deploy it. The free service can spin down after 15 minutes of inactivity, and its local SQLite data resets on restart or redeploy. A paid persistent instance is needed for durable state and always-on operation. Keep the chosen service active through the submission review period.

After deployment, open the public URL in a private browser window and test a chat. Do not use a real sandbox key for the public demo.

## Run locally

Requires Python 3.11 or newer. No third-party packages are needed.

```sh
python app.py
```

Open http://127.0.0.1:8000. The default demo contains 15 synthetic shipments and a local TMS simulator. Select a shipment, open its customer chat or type a simulated customer reply in the console. For example, select a COD case, send “Switch to prepaid please”, then “Yes, correct”. The timeline shows the write-back and the metrics update. Take over to pause the agent and send an operator message.

## Connect the Dellivery sandbox

Create a tenant with `POST /v1/sandbox/tenants` on the [TMS sandbox](https://d2fx6o52qv8n2b.cloudfront.net/). Set the returned key in the environment and start the service.

```powershell
$env:TMS_API_KEY = "<sandbox key>"
$env:DEMO_MODE = "0"
python app.py
```

The worker polls the open NDR feed in 50-row pages, repeats the scan every five minutes and starts a conversation once per tenant and AWB. A full 2,000-row scan can take more than a minute because of the TMS request budget. The web channel is the pilot delivery surface. Open a shipment’s customer chat link to exercise it. This project does not send real WhatsApp messages or collect payments.

## Evaluation hooks

Set `ENABLE_EVAL_HOOKS=1` to enable the required hooks. They are disabled by default.

| Method and path | Request | Response |
| --- | --- | --- |
| POST /api/eval/conversations | `{"awb":"…","tms_api_key":"…"}` | `{"conversation_id":"…","messages":[{"text":"…"}]}` |
| POST /api/eval/conversations/{id}/messages | `{"text":"…"}` | `{"messages":[{"text":"…"}]}` |

The first hook reads the NDR from the supplied tenant. The second waits for any confirmed TMS write. If the TMS remains unavailable, the write stays in the durable outbox for retry and the reply reports that the request is being checked. Repeated confirmations do not create another booking.

## Behavior

- A reason-specific opening asks for a slot, address, return decision or prepaid switch.
- Changes require explicit confirmation. Re-attempts must be today through three days ahead in IST, excluding Sundays, with a morning, afternoon or evening slot.
- Address updates require a house or flat, landmark and six-digit pincode. The TMS serviceability endpoint is checked before proposing the update.
- STOP records an opt-out and suppresses other conversations for the same customer and tenant. One reminder follows 30 minutes of silence, then the desk receives the conversation after a further 30 minutes.
- The local event log masks address-bearing messages and long numbers. The database retains pending structured outcomes and tenant keys for write recovery. No customer data is sent to an LLM.
- The outbox persists a stable idempotency key before the write. Retries reuse it after timeouts or 5xx responses. Permanent failures go to the human queue.

## Metrics

Contacted counts locally initiated conversations. Resolved includes completed actions, polite closures and opt-outs. Rescued counts confirmed re-attempts, address updates and prepaid switches divided by contacted shipments. These are rescue candidates until the TMS reports final delivery. Median resolution is measured from first contact to closure. Set `PILOT_COST_INR` to the total pilot spend to display cost per rescue.

## Tests and pilot evaluation

```sh
python -m unittest discover -s tests -v
python scripts/evaluate.py /path/to/sample_conversations.jsonl --output evaluation.json
```

Extract the supplied pilot ZIP to obtain the evaluation input. The dataset and tenant credentials are intentionally excluded from this repository. The harness scores action and structured slot/address fields using a fixed Monday and a local pincode validator. It does not measure live pincode coverage or delivery success. The recorded pilot result is in [docs/pilot-evaluation.json](docs/pilot-evaluation.json). Separate tests cover retries after a lost response, pagination, opt-out and reminders.

## Deployment

```sh
docker build -t dellivery-ndr-rescue .
docker run --rm -p 8000:8000 -e DEMO_MODE=1 -v rescue-data:/app/data dellivery-ndr-rescue
```

For a connected pilot, supply `TMS_API_KEY` and `DEMO_MODE=0` through the deployment environment. Run one instance with a persistent data volume. The console and chat are designed for a controlled pilot environment and have no built-in user login. Use the hosting platform’s existing access controls before sharing the service. Enable evaluation hooks only on the evaluation deployment.

| Variable | Default | Purpose |
| --- | --- | --- |
| HOST | 127.0.0.1 | Listening address, set to 0.0.0.0 in the container |
| PORT | 8000 | HTTP port |
| DB_PATH | data/rescue.sqlite3 | Persistent SQLite file |
| DEMO_MODE | 1 without TMS_API_KEY | Seed synthetic shipments |
| TMS_API_KEY | unset | Sandbox tenant key for polling |
| TMS_BASE | Dellivery sandbox URL | TMS base URL |
| ENABLE_EVAL_HOOKS | 0 | Enable the two evaluation routes |
| BRAND_CONFIG | brands.json | Brand policies |
| PILOT_COST_INR | unset | Total pilot spend in rupees |

The Brand policies screen lets operators select a brand, set languages and allowed actions, and choose a greeting tone. Save changes to persist an override in the local database. Reset override restores the file configuration. Actions and languages apply to subsequent messages; tone applies to new greetings. Opt-out remains available regardless of brand policy.

The Integration screen displays the current session's sync progress, last successful full scan, last failure and write-back queue counts. Demo mode is explicitly labeled. A sandbox connection is marked connected after a complete successful scan.

The initial policies still come from `brands.json` at startup. Saved dashboard overrides take precedence.

## Project map

- `app.py` — HTTP service, event store, worker and console endpoints
- `agent.py` — multilingual intent handling and confirmation policy
- `tms.py` — paginated, rate-limited TMS transport with retries
- `static/` — operations console and customer chat
- `docs/discovery.md` — discovery and pilot scope
- `docs/walkthrough.md` — rollout and wrong-reschedule discussion

The pilot uses a deterministic language policy. Unrecognized requests are redirected to delivery support. Broad free-form language understanding, real messaging delivery, voice calls and final-delivery attribution remain rollout work.

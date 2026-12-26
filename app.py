"""Dellivery rescue console and customer channel. Run with python app.py."""
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, unquote

import agent
from tms import TMS, TMSError

ROOT = Path(__file__).resolve().parent
DB = os.environ.get("DB_PATH", str(ROOT / "data" / "rescue.sqlite3"))
EVAL = os.environ.get("ENABLE_EVAL_HOOKS", "").lower() in ("1", "true")
DEMO = os.environ.get("DEMO_MODE", "1" if not os.environ.get("TMS_API_KEY") else "0") == "1"
LOCKS = {}
LOCK_GUARD = threading.Lock()
STOP = threading.Event()
DEFAULT_ACTIONS = ["reattempt", "address_update", "prepaid", "rto"]
CONFIG_PATH = os.environ.get("BRAND_CONFIG", str(ROOT / "brands.json"))
try:
    CONFIG = json.loads(Path(CONFIG_PATH).read_text(encoding="utf-8"))
except FileNotFoundError:
    CONFIG = {}


@contextmanager
def db():
    Path(DB).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init():
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS conversations (
          id TEXT PRIMARY KEY, tenant TEXT NOT NULL, api_key TEXT NOT NULL,
          awb TEXT NOT NULL, ndr TEXT NOT NULL, brand TEXT NOT NULL, reason TEXT NOT NULL,
          city TEXT NOT NULL, status TEXT NOT NULL, state TEXT NOT NULL,
          created REAL NOT NULL, updated REAL NOT NULL, contacted REAL NOT NULL,
          reminder INTEGER NOT NULL DEFAULT 0, resolved REAL, UNIQUE(tenant,awb));
        CREATE TABLE IF NOT EXISTS timeline (
          seq INTEGER PRIMARY KEY AUTOINCREMENT, cid TEXT NOT NULL, at REAL NOT NULL,
          kind TEXT NOT NULL, text TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS writes (
          id TEXT PRIMARY KEY, cid TEXT NOT NULL, action TEXT NOT NULL,
          payload TEXT NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS demo_writes (
          id TEXT PRIMARY KEY, awb TEXT NOT NULL, action TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS optouts (
          tenant TEXT NOT NULL, customer_ref TEXT NOT NULL, PRIMARY KEY(tenant,customer_ref));
        """)
        if "customer_ref" not in {x["name"] for x in c.execute("PRAGMA table_info(conversations)")}:
            c.execute("ALTER TABLE conversations ADD COLUMN customer_ref TEXT")


def lock_for(key):
    with LOCK_GUARD:
        return LOCKS.setdefault(key, threading.RLock())


def mask(text):
    text = str(text)
    # Address-bearing turns are omitted in full from the operator event log.
    if re.search(r"\b(flat|house|street|apartment|landmark|pincode|address|sector|nagar)\b|पता|मकान|முகவரி|வீட்டு|(?<!\d)[1-9]\d{5}(?!\d)", text, re.I):
        return "[Address details masked]"
    text = re.sub(r"(?i)\b(my name is|name:|नाम है)\s+[^,.!?]+", r"\1 [name]", text)
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email]", text)
    text = re.sub(r"(?<!\w)\+?\d[\d ()-]{7,}\d(?!\w)", "[number]", text)
    return text[:2000]


def event(c, cid, kind, text):
    c.execute("INSERT INTO timeline(cid,at,kind,text) VALUES(?,?,?,?)",
              (cid, time.time(), kind, mask(text)))


def row(cid):
    with db() as c:
        r = c.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
    if not r:
        raise ValueError("Conversation not found")
    return dict(r)


class DemoTMS:
    def serviceable(self, pin):
        return bool(re.fullmatch(r"[1-9]\d{5}", pin)) and not pin.startswith("000")

    def write(self, awb, action, payload, idem):
        with db() as c:
            c.execute("INSERT OR IGNORE INTO demo_writes VALUES(?,?,?,?)",
                      (idem, awb, action, json.dumps(payload)))
        return {"ok": True}


def client(key):
    return DemoTMS() if key == "demo" else TMS(key, os.environ.get("TMS_BASE", "https://d2fx6o52qv8n2b.cloudfront.net"))


def brand_config(brand):
    cfg = CONFIG.get(brand, CONFIG.get("default", {}))
    return cfg.get("allowed_actions", DEFAULT_ACTIONS), cfg


def start(ndr, key):
    tenant = hashlib.sha256(key.encode()).hexdigest()
    awb = ndr["awb"]
    phone = re.sub(r"\D", "", (ndr.get("customer") or {}).get("phone") or "")
    customer_ref = hashlib.sha256((tenant + ":" + phone[-10:]).encode()).hexdigest() if phone else ""
    with lock_for(tenant + awb):
        with db() as c:
            existing = c.execute("SELECT id FROM conversations WHERE tenant=? AND awb=?", (tenant, awb)).fetchone()
            if existing:
                return existing["id"]
            _, cfg = brand_config(ndr.get("brand", ""))
            lang = (ndr.get("customer") or {}).get("preferred_language") or "en"
            if lang not in cfg.get("languages", ["en", "hi", "hinglish", "ta"]):
                lang = "en"
            if lang not in agent.TEXT:
                lang = "en"
            cid = uuid.uuid4().hex
            now = time.time()
            state = {"lang": lang}
            suppressed = customer_ref and c.execute(
                "SELECT 1 FROM optouts WHERE tenant=? AND customer_ref=?", (tenant, customer_ref)).fetchone()
            c.execute("""INSERT INTO conversations
              (id,tenant,api_key,awb,ndr,brand,reason,city,status,state,created,updated,contacted)
              VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (cid, tenant, key, awb, ndr.get("ndr_id", ""), ndr.get("brand", ""),
               ndr.get("reason_code", ""), (ndr.get("address") or {}).get("city", ""),
               "active", json.dumps(state), now, now, now))
            c.execute("UPDATE conversations SET customer_ref=? WHERE id=?", (customer_ref, cid))
            event(c, cid, "ndr_received", ndr.get("reason_code", "NDR"))
            if suppressed:
                c.execute("UPDATE conversations SET status='opted_out',resolved=? WHERE id=?", (now, cid))
                event(c, cid, "suppressed", "Customer previously opted out")
                return cid
            greeting = agent.opening(ndr.get("reason_code"), lang)
            if "warm" in cfg.get("tone", "").lower():
                greeting = {"en":"Hello! ", "hi":"नमस्ते! ", "hinglish":"Namaste! ", "ta":"வணக்கம்! "}[lang] + greeting
            event(c, cid, "agent", greeting)
            return cid


def messages(cid):
    with db() as c:
        return [dict(x) for x in c.execute(
            "SELECT seq,at,kind,text FROM timeline WHERE cid=? ORDER BY seq", (cid,))]


def perform_write(wid):
    with db() as c:
        w = c.execute("SELECT * FROM writes WHERE id=?", (wid,)).fetchone()
    if not w or w["status"] == "done":
        return True
    r = row(w["cid"])
    try:
        client(r["api_key"]).write(r["awb"], w["action"], json.loads(w["payload"]), wid)
    except TMSError as exc:
        with db() as c:
            # Permanent failures require a person; transient failures remain in the outbox.
            permanent = exc.status < 500 and exc.status != 429
            c.execute("UPDATE writes SET status=?,attempts=attempts+1 WHERE id=?",
                      ("failed" if permanent else "pending", wid))
            c.execute("UPDATE conversations SET status=?,updated=? WHERE id=?",
                      ("handoff" if permanent else "write_pending", time.time(), r["id"]))
            event(c, r["id"], "write_failed" if permanent else "write_pending",
                  "TMS write awaiting review" if permanent else "TMS write queued for retry")
        return False
    with db() as c:
        now = time.time()
        c.execute("UPDATE writes SET status='done',attempts=attempts+1 WHERE id=?", (wid,))
        c.execute("UPDATE conversations SET status=?,updated=?,resolved=? WHERE id=?",
                  ("opted_out" if w["action"] == "opt_out" else "resolved", now, now, r["id"]))
        event(c, r["id"], "tms_write", w["action"] + " recorded in TMS")
    return True


def queue_write(cid, action, payload):
    # One final action per conversation. Persist the key before sending anything.
    wid = "ndr-" + cid + "-" + action
    with db() as c:
        c.execute("INSERT OR IGNORE INTO writes(id,cid,action,payload,status) VALUES(?,?,?,?, 'pending')",
                  (wid, cid, action, json.dumps(payload, ensure_ascii=False)))
        c.execute("UPDATE conversations SET status='write_pending',updated=? WHERE id=?", (time.time(), cid))
    return perform_write(wid)


def receive(cid, text):
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        raise ValueError("A message of 1–4000 characters is required")
    with lock_for(cid):
        r = row(cid)
        stop = bool(re.fullmatch(r"\s*(stop|unsubscribe|opt[ -]?out)\s*[.!]?\s*", text, re.I))
        if r["status"] not in ("active", "handoff") and not (stop and r["status"] != "opted_out"):
            return []
        with db() as c:
            event(c, cid, "customer", text)
        if r["status"] == "handoff" and not stop:
            return []
        state = json.loads(r["state"])
        allowed, cfg = brand_config(r["brand"])
        state, reply = agent.decide(text, state, r["reason"], r["city"],
                                    client(r["api_key"]).serviceable, allowed,
                                    cfg.get("languages", ["en", "hi", "hinglish", "ta"]))
        final = state.get("final")
        with db() as c:
            c.execute("UPDATE conversations SET state=?,updated=? WHERE id=?",
                      (json.dumps(state, ensure_ascii=False), time.time(), cid))
            if final in ("reattempt", "address_update", "prepaid", "rto", "opt_out"):
                wid = "ndr-" + cid + "-" + final
                c.execute("INSERT OR IGNORE INTO writes(id,cid,action,payload,status) VALUES(?,?,?,?, 'pending')",
                          (wid, cid, final, json.dumps(state.get("payload", {}), ensure_ascii=False)))
                c.execute("UPDATE conversations SET status='write_pending' WHERE id=?", (cid,))
                if final == "opt_out" and r.get("customer_ref"):
                    c.execute("INSERT OR IGNORE INTO optouts VALUES(?,?)", (r["tenant"], r["customer_ref"]))
                    others = c.execute("""SELECT id FROM conversations WHERE tenant=? AND customer_ref=?
                                          AND id<>? AND status IN ('active','handoff')""",
                                       (r["tenant"], r["customer_ref"], cid)).fetchall()
                    for other in others:
                        c.execute("UPDATE conversations SET status='opted_out',resolved=? WHERE id=?",
                                  (time.time(), other["id"]))
                        event(c, other["id"], "suppressed", "Customer opted out on another shipment")
        if final in ("reattempt", "address_update", "prepaid", "rto", "opt_out"):
            ok = perform_write("ndr-" + cid + "-" + final)
            if not ok:
                reply = {"en": "Your request is being checked by our team.",
                         "hi": "हमारी टीम आपकी अनुरोध की जाँच कर रही है।",
                         "hinglish": "Hamari team aapki request check kar rahi hai.",
                         "ta": "எங்கள் குழு உங்கள் கோரிக்கையைச் சரிபார்க்கிறது."}.get(state["lang"], "Request pending.")
        elif final == "close_politely":
            with db() as c:
                c.execute("UPDATE conversations SET status='closed',resolved=?,updated=? WHERE id=?",
                          (time.time(), time.time(), cid))
        elif state.get("handoff"):
            with db() as c:
                c.execute("UPDATE conversations SET status='handoff',updated=? WHERE id=?", (time.time(), cid))
        with db() as c:
            event(c, cid, "agent", reply)
        return [{"text": reply}]


def tick():
    """One reminder after 30 min of silence, then handoff after another 30 min."""
    with db() as c:
        pending = [dict(x) for x in c.execute("SELECT id,cid FROM writes WHERE status='pending'")]
        active = [dict(x) for x in c.execute("SELECT id FROM conversations WHERE status='active'")]
    for w in pending:
        with lock_for(w["cid"]):
            perform_write(w["id"])
    for item in active:
        cid = item["id"]
        with lock_for(cid):
            r = row(cid)
            if r["status"] != "active" or time.time() - r["updated"] < 1800:
                continue
            state = json.loads(r["state"])
            with db() as c:
                if not r["reminder"]:
                    event(c, cid, "agent", agent.phrase(state.get("lang", "en"), "remind"))
                    c.execute("UPDATE conversations SET reminder=1,updated=? WHERE id=?", (time.time(), cid))
                else:
                    event(c, cid, "handoff", "No reply after one reminder")
                    c.execute("UPDATE conversations SET status='handoff',updated=? WHERE id=?", (time.time(), cid))


def poll(key):
    for page in client(key).pages():
        if STOP.is_set():
            return
        for ndr in page:
            start(ndr, key)


def worker():
    next_poll = 0
    key = os.environ.get("TMS_API_KEY")
    while not STOP.is_set():
        try:
            tick()
            if key and time.time() >= next_poll:
                poll(key)
                next_poll = time.time() + 300
        except (TMSError, OSError, ValueError):
            # No request bodies, keys or customer data in logs.
            next_poll = time.time() + 60
        STOP.wait(15)


def seed():
    reasons = ["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED",
               "CUSTOMER_REFUSED", "COD_NOT_READY"]
    brands = ["Wakefit", "Plum", "boAt", "Bewakoof"]
    for i in range(15):
        start({"awb": f"DEMO{100000+i}", "ndr_id": f"DEMO-NDR-{i}", "brand": brands[i % 4],
               "reason_code": reasons[i % 5], "address": {"city": "Mumbai"},
               "customer": {"preferred_language": ["en", "hi", "hinglish", "ta"][i % 4]}}, "demo")


def listing(query):
    clauses, args = [], []
    for field in ("status", "brand", "reason"):
        if query.get(field):
            clauses.append(field + "=?")
            args.append(query[field][0])
    if query.get("q"):
        clauses.append("(awb LIKE ? OR brand LIKE ?)")
        args += ["%" + query["q"][0] + "%"] * 2
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    offset = max(0, min(1000000, int(query.get("offset", ["0"])[0])))
    with db() as c:
        total = c.execute("SELECT COUNT(*) FROM conversations" + where, args).fetchone()[0]
        rows = c.execute("SELECT id,awb,brand,reason,status,created,updated FROM conversations" +
                         where + " ORDER BY updated DESC,id LIMIT 100 OFFSET ?", args + [offset]).fetchall()
        allrows = c.execute("SELECT status,state,created,resolved,brand FROM conversations").fetchall()
    rescued = sum(x["status"] == "resolved" and json.loads(x["state"]).get("final") in
                  ("reattempt", "address_update", "prepaid") for x in allrows)
    resolved = sum(x["status"] in ("resolved", "closed", "opted_out") for x in allrows)
    durations = sorted((x["resolved"] - x["created"]) / 60 for x in allrows if x["resolved"])
    n = len(durations)
    median = (durations[(n-1)//2] + durations[n//2]) / 2 if n else None
    return {"items": [dict(x) for x in rows], "total": total,
            "metrics": {"contacted": len(allrows), "resolved": resolved, "rescued": rescued,
                        "rescued_pct": round(100 * rescued / len(allrows), 1) if allrows else 0,
                        "median_minutes": round(median, 1) if median is not None else None,
                        "estimated_cost_per_rescue": round(float(os.environ["PILOT_COST_INR"]) / rescued, 2) if rescued and os.environ.get("PILOT_COST_INR") else None},
            "brands": sorted({x["brand"] for x in allrows}), "demo": DEMO,
            "next_offset": offset + len(rows) if offset + len(rows) < total else None}


class Handler(BaseHTTPRequestHandler):
    server_version = "DelliveryRescue/1"

    def log_message(self, *args):
        pass

    def send(self, status, obj, content_type="application/json; charset=utf-8"):
        data = json.dumps(obj, ensure_ascii=False).encode() if content_type.startswith("application/json") else obj
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.handle_route(False)

    def do_POST(self):
        self.handle_route(True)

    def handle_route(self, post):
        try:
            u = urlparse(self.path)
            path = unquote(u.path)
            body = {}
            if post:
                size = int(self.headers.get("Content-Length", "0"))
                if size > 16384 or size < 0:
                    return self.send(413, {"error": "Request too large"})
                body = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("JSON object required")
            if not post and re.fullmatch(r"/chat/[a-f0-9]{32}", path):
                row(path.split("/")[-1])
                return self.send(200, (ROOT / "static" / "customer.html").read_bytes(), "text/html; charset=utf-8")
            if not post and path in ("/", "/app.js", "/style.css", "/customer.js"):
                name, mime = {"/": ("index.html", "text/html; charset=utf-8"),
                              "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                              "/customer.js": ("customer.js", "text/javascript; charset=utf-8"),
                              "/style.css": ("style.css", "text/css; charset=utf-8")}[path]
                return self.send(200, (ROOT / "static" / name).read_bytes(), mime)
            if not post and path == "/health":
                return self.send(200, {"status": "ok", "demo": DEMO})
            if not post and path == "/api/conversations":
                return self.send(200, listing(parse_qs(u.query)))
            if not post and path == "/api/policies":
                return self.send(200, CONFIG)
            channel = re.fullmatch(r"/api/channel/([a-f0-9]{32})", path)
            if channel:
                cid = channel.group(1)
                r = row(cid)
                if post:
                    return self.send(200, {"messages": receive(cid, body.get("text"))})
                entries = [x for x in messages(cid) if x["kind"] in ("agent", "customer", "human")]
                state = json.loads(r["state"])
                if entries and state.get("pending") and state["pending"][0] == "address_update":
                    payload = state["pending"][1]
                    if entries[-1]["kind"] == "agent":
                        detail = ", ".join(payload[k] for k in ("line1", "landmark", "city", "pincode"))
                        entries[-1]["text"] = agent.phrase(state.get("lang", "en"), "confirm", detail=detail)
                return self.send(200, {"awb": r["awb"], "status": r["status"], "messages": entries})
            if post and path == "/api/eval/conversations" and EVAL:
                awb, key = body.get("awb"), body.get("tms_api_key")
                if not isinstance(awb, str) or not isinstance(key, str) or not awb or not key:
                    raise ValueError("awb and tms_api_key required")
                ndr = client(key).ndr(awb) if key != "demo" else None
                if not ndr:
                    return self.send(404, {"error": "NDR not found"})
                cid = start(ndr, key)
                initial = [x for x in messages(cid) if x["kind"] == "agent"][:1]
                return self.send(200, {"conversation_id": cid, "messages": [{"text": x["text"]} for x in initial]})
            m = re.fullmatch(r"/api/(eval/)?conversations/([a-f0-9]{32})(?:/(messages|takeover|resume))?", path)
            if m:
                evaluation, cid, operation = m.groups()
                if evaluation and not EVAL:
                    return self.send(404, {"error": "Not found"})
                r = row(cid)
                if not post and not evaluation and not operation:
                    return self.send(200, {"id": cid, "awb": r["awb"], "status": r["status"],
                                          "brand": r["brand"], "timeline": messages(cid)})
                if post and operation == "messages":
                    if not evaluation and r["status"] == "handoff" and body.get("human"):
                        text = body.get("text", "")
                        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
                            raise ValueError("Message required")
                        with db() as c:
                            event(c, cid, "human", text)
                        return self.send(200, {"messages": [{"text": text}]})
                    return self.send(200, {"messages": receive(cid, body.get("text"))})
                if post and not evaluation and operation in ("takeover", "resume"):
                    with lock_for(cid), db() as c:
                        current = row(cid)
                        if current["status"] not in ("active", "handoff"):
                            raise ValueError("Conversation is already closed")
                        status = "handoff" if operation == "takeover" else "active"
                        c.execute("UPDATE conversations SET status=?,updated=? WHERE id=?", (status, time.time(), cid))
                        event(c, cid, operation, "Operator " + operation)
                    return self.send(200, {"status": status})
            return self.send(404, {"error": "Not found"})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return self.send(400, {"error": "Invalid request or conversation not found"})
        except TMSError:
            return self.send(503, {"error": "TMS temporarily unavailable"})
        except (OSError, sqlite3.Error):
            return self.send(503, {"error": "Service temporarily unavailable"})


if __name__ == "__main__":
    init()
    if DEMO:
        seed()
    threading.Thread(target=worker, daemon=True).start()
    server = ThreadingHTTPServer((os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8000"))), Handler)
    print("Dellivery Rescue listening on port", server.server_port, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        STOP.set()
        server.server_close()

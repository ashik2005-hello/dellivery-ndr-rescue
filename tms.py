"""Dellivery sandbox transport. One rolling-window budget per API key."""
import collections
import hashlib
import json
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://d2fx6o52qv8n2b.cloudfront.net"
_lock = threading.Lock()
_windows = {}


class TMSError(Exception):
    def __init__(self, status, message="TMS request failed"):
        self.status = status
        super().__init__(f"{message} ({status})")


def _reserve(key):
    fingerprint = hashlib.sha256(key.encode()).digest()
    while True:
        with _lock:
            window = _windows.setdefault(fingerprint, collections.deque())
            now = time.monotonic()
            while window and now - window[0] >= 60.1:
                window.popleft()
            if len(window) < 29:
                window.append(now)
                return
            delay = 60.1 - (now - window[0])
        time.sleep(max(delay, .01))


class TMS:
    def __init__(self, key, base=BASE):
        self.key, self.base = key, base.rstrip("/")

    def request(self, method, path, body=None, idem=None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": "Bearer " + self.key, "Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if idem:
            headers["Idempotency-Key"] = idem
        for attempt in range(6):
            _reserve(self.key)
            retry_after = 0
            try:
                req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
                with urllib.request.urlopen(req, timeout=20) as response:
                    raw = response.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as exc:
                if exc.code != 429 and not 500 <= exc.code <= 599:
                    raise TMSError(exc.code) from None
                try:
                    retry_after = float(exc.headers.get("Retry-After", 0))
                except (TypeError, ValueError):
                    pass
                status = exc.code
            except (OSError, ValueError, urllib.error.URLError):
                status = 503
            if attempt == 5:
                raise TMSError(status)
            time.sleep(max(retry_after, min(12, .5 * 2 ** attempt) + random.uniform(0, .25)))

    def ndr(self, awb):
        result = self.request("GET", "/v1/ndr?" + urllib.parse.urlencode({"awb": awb}))
        rows = result.get("data", [])
        return next((row for row in rows if row["awb"] == awb), None)

    def pages(self):
        page = 1
        seen = set()
        while page is not None and page not in seen:
            seen.add(page)
            result = self.request("GET", f"/v1/ndr?status=open&page={page}&per_page=50")
            yield result.get("data", [])
            page = result.get("next_page")

    def serviceable(self, pin):
        if not isinstance(pin, str) or not __import__("re").fullmatch(r"[1-9][0-9]{5}", pin):
            return False
        result = self.request("GET", "/v1/pincodes/" + pin)
        return bool(result.get("valid") and result.get("serviceable"))

    def write(self, awb, action, payload, idem):
        routes = {"reattempt": "reattempt", "address_update": "address",
                  "prepaid": "payment-mode", "rto": "rto", "opt_out": "opt-out"}
        return self.request("POST", "/v1/shipments/" + urllib.parse.quote(awb, safe="") +
                            "/" + routes[action], payload, idem)

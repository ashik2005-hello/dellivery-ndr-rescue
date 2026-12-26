import datetime as dt
import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import agent
import tms


class AgentTests(unittest.TestCase):
    def decide(self, text, state=None, service=lambda p: p != "000000"):
        return agent.decide(text, state or {}, "CUSTOMER_NOT_REACHABLE", "Mumbai", service,
                            ["reattempt", "address_update", "prepaid", "rto"])[0]

    def test_confirm_before_write(self):
        state = self.decide("Tomorrow evening please")
        self.assertNotIn("final", state)
        if "pending" not in state:  # tomorrow can be Sunday
            state = self.decide("Today evening please")
        if "pending" in state:
            state = self.decide("Yes, correct", state)
            self.assertEqual(state["final"], "reattempt")

    def test_dates(self):
        monday = dt.date(2026, 12, 28)
        self.assertEqual(agent.slot_request("day after tomorrow evening", monday)["date"], "2026-12-30")
        self.assertIsNone(agent.slot_request("tomorrow morning", dt.date(2026, 12, 26)))

    def test_optout_overrides_pending(self):
        s = self.decide("Prepaid please")
        s = self.decide("STOP", s)
        self.assertEqual(s["final"], "opt_out")
        self.assertNotIn("pending", s)

    def test_address_validation_and_confirmation(self):
        s = self.decide("Address is Flat 12, Main Road, near School, pincode 400013")
        self.assertEqual(s["pending"][0], "address_update")
        s = self.decide("Yes, correct", s)
        self.assertEqual(s["payload"]["pincode"], "400013")
        self.assertEqual(s["payload"]["landmark"], "School")
        s = self.decide("Address is Flat 12, Main Road, near School, pincode 000000")
        self.assertNotIn("pending", s)

    def test_languages_and_abuse(self):
        for text, lang in [("कल सुबह", "hi"), ("kal subah", "hinglish"), ("நாளை காலை", "ta")]:
            self.assertEqual(self.decide(text)["lang"], lang)
        self.assertEqual(self.decide("You idiot")["final"], "close_politely")
        self.assertEqual(self.decide("Discount do")["last_intent"], "promise")

    def test_changed_request_cannot_confirm_old_proposal(self):
        s = self.decide("Switch to prepaid")
        s = self.decide("What is the cricket score?", s)
        s = self.decide("Yes, correct", s)
        self.assertNotIn("final", s)


class TransportTests(unittest.TestCase):
    def test_lost_success_reuses_key(self):
        recorded = {}
        keys = []
        class Response(io.BytesIO):
            pass
        def send(req, timeout):
            key = req.get_header("Idempotency-key")
            keys.append(key)
            if key not in recorded:
                recorded[key] = json.loads(req.data)
                raise OSError("response lost after commit")
            return Response(b'{"ok":true}')
        with patch.object(tms.urllib.request, "urlopen", side_effect=send), \
             patch.object(tms.time, "sleep"), patch.object(tms, "_reserve"):
            result = tms.TMS("test").write("AWB1", "reattempt", {"date":"2026-12-28","slot":"morning"}, "stable")
        self.assertTrue(result["ok"])
        self.assertEqual(keys, ["stable", "stable"])
        self.assertEqual(len(recorded), 1)

    def test_pagination(self):
        client = tms.TMS("test")
        with patch.object(client, "request", side_effect=[
            {"data":[{"awb":"1"}],"next_page":2}, {"data":[{"awb":"2"}],"next_page":None}
        ]):
            self.assertEqual(len(list(client.pages())), 2)


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        import app
        self.app = app
        self.tmp = tempfile.TemporaryDirectory()
        self.old = app.DB
        app.DB = os.path.join(self.tmp.name, "test.sqlite3")
        app.init()

    def tearDown(self):
        self.app.DB = self.old
        self.tmp.cleanup()

    def test_one_write_and_optout(self):
        cid = self.app.start({"awb":"TEST1","brand":"Test","reason_code":"COD_NOT_READY"}, "demo")
        self.app.receive(cid, "Switch to prepaid please")
        self.app.receive(cid, "Yes, correct")
        self.app.receive(cid, "Yes, correct")
        with self.app.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM demo_writes").fetchone()[0], 1)
        self.app.receive(cid, "STOP")
        self.assertEqual(self.app.row(cid)["status"], "opted_out")

    def test_reminder_then_handoff(self):
        cid = self.app.start({"awb":"TEST2","reason_code":"ADDRESS_ISSUE"}, "demo")
        for _ in range(2):
            with self.app.db() as c:
                c.execute("UPDATE conversations SET updated=0 WHERE id=?", (cid,))
            self.app.tick()
        self.assertEqual(self.app.row(cid)["status"], "handoff")
        self.assertEqual(sum(x["kind"] == "agent" for x in self.app.messages(cid)), 2)
        self.app.receive(cid, "STOP")
        self.assertEqual(self.app.row(cid)["status"], "opted_out")

    def test_optout_suppresses_other_shipments(self):
        customer = {"phone": "9876543210"}
        a = self.app.start({"awb":"TEST3","reason_code":"ADDRESS_ISSUE","customer":customer}, "demo")
        b = self.app.start({"awb":"TEST4","reason_code":"ADDRESS_ISSUE","customer":customer}, "demo")
        self.app.receive(a, "STOP")
        self.assertEqual(self.app.row(b)["status"], "opted_out")
        c = self.app.start({"awb":"TEST5","reason_code":"ADDRESS_ISSUE","customer":customer}, "demo")
        self.assertEqual(self.app.row(c)["status"], "opted_out")
        self.assertFalse(any(x["kind"] == "agent" for x in self.app.messages(c)))

    def test_policy_override_persists_and_resets(self):
        policy = {"tone":"formal and concise", "languages":["en","hi"], "allowed_actions":["reattempt"]}
        self.app.save_policy("Example", policy)
        self.assertEqual(self.app.brand_config("Example")[0], ["reattempt"])
        self.app.init()
        self.assertEqual(self.app.policies()["Example"], policy)
        self.app.save_policy("Example")
        self.assertNotIn("Example", self.app.policies())

    def test_policy_validation_and_integration_summary(self):
        with self.assertRaises(ValueError):
            self.app.save_policy("Example", {"tone":"warm and concise","languages":[],"allowed_actions":[]})
        summary = self.app.integration_status()
        self.assertIn("sync", summary)
        self.assertEqual(summary["writes"]["done"], 0)
        self.assertNotIn("api_key", summary)

    def test_confirmation_date_remains_visible(self):
        self.assertIn("2026-12-28", self.app.mask("Please confirm: 2026-12-28 · morning"))
        self.assertNotIn("9876543210", self.app.mask("Call 9876543210"))


if __name__ == "__main__":
    unittest.main()

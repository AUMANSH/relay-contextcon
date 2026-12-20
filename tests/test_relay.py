import io
import json
import os
import tempfile
import unittest
from copy import deepcopy
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from relay.detection import replay
from relay.evaluation import evaluate
from relay.mcp import check_url, decode_result, response_message
from relay.meko import MekoMemory, digest, signal_text
from relay.memory import Memory, in_order
from relay.synthetic import generate
from run import experiment, write_report


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events, cls.truth = generate()
        cls.report = experiment(cls.events, cls.truth, Memory(), workers=4)

    def test_reproducible_and_blind(self):
        events, truth = generate()
        self.assertEqual((events, truth), (self.events, self.truth))
        self.assertNotEqual(generate(seed=11)[0], events)
        self.assertEqual(len(events), 1800)
        self.assertEqual(len(truth), 30)
        self.assertEqual(len({e["id"] for e in events}), len(events))
        allowed = {"id", "agent", "account", "at", "recognized", "verified", "request",
                   "failures", "unusual_region", "cents", "new_payee"}
        self.assertTrue(all(set(e) <= allowed for e in events))
        self.assertEqual(replay(events, Memory()), self.report["traces"]["shared"])

    def test_prefix_invariant_and_window(self):
        prefix = replay(self.events[:400], Memory())
        self.assertEqual(prefix, dict(list(self.report["traces"]["shared"].items())[:400]))
        events = {e["id"]: e for e in self.events}
        for mode, trace in self.report["traces"].items():
            for eid, item in trace.items():
                e = events[eid]
                for prev in item["previous"]:
                    self.assertLess(prev, eid)
                    self.assertEqual(e["account"], events[prev]["account"])
                    if mode == "isolated":
                        self.assertEqual(e["agent"], events[prev]["agent"])

    def test_slow_sessions_fit_the_chart(self):
        with patch("relay.synthetic.Random.triangular", side_effect=lambda low, high, mode: high - 1):
            events, _ = generate()
        self.assertLess(events[-1]["at"][11:19], "18:00:00")

    def test_shared_decisions(self):
        shared, baseline = (self.report["traces"][k] for k in ("shared", "isolated"))
        ids = self.truth[0]["events"]
        self.assertEqual([shared[k]["action"] for k in ids[:3]], ["Allow", "Step-up", "Block"])
        self.assertEqual(shared[ids[1]]["pattern"], "IR-412")
        self.assertEqual(baseline[ids[1]]["previous"], [])
        self.assertEqual(baseline[ids[1]]["action"], "Allow")
        m = self.report["metrics"]
        self.assertEqual(m["shared"]["cases"][0]["steps"], 3)
        self.assertLess(m["no_patterns"]["mean_steps"], m["shared"]["mean_steps"])
        self.assertLess(m["isolated"]["early"], m["shared"]["early"])
        self.assertGreater(m["shared"]["false_positives"], 0)

    def test_memory_minimization_and_scores(self):
        m = Memory()
        log = replay(self.events, m)
        self.assertEqual(set(m._signals), {k for k, t in log.items() if t["code"]})
        self.assertTrue(all(set(s) == {"id", "account", "agent", "at", "code"} for s in m._signals.values()))
        self.assertTrue(0 < len(m._signals) < len(self.events))
        for t in log.values():
            self.assertEqual(t["score"], min(100, sum(x["points"] for x in t["parts"])))
            self.assertEqual(t["policy"], m.rules["id"])
            self.assertIn(f"Risk {t['score']}/100", t["reason"])
            self.assertEqual(t["action"], "Block" if t["score"] >= 82 else "Step-up" if t["score"] >= 54 else "Allow")

    def test_late_is_not_early_and_miss_is_not_late(self):
        tr = {k: {"action": a, "pattern": None} for k, a in enumerate(
              ["Allow", "Block", "Allow", "Allow", "Step-up", "Block", "Block", "Allow"])}
        truth = [dict(id=n, events=[n, n+1]) for n in (0, 2, 4)]
        m = evaluate(tr, truth)
        self.assertEqual((m["early"], m["late"], m["missed"]), (1, 1, 1))
        self.assertEqual([c["steps"] for c in m["cases"]], [0, None, 1])
        self.assertEqual(m["false_pct"], 50)

    def test_expiry_and_order(self):
        e = [dict(id="1", at="2026-12-01T00:00:00Z", account="x", agent="Login", failures=5),
             dict(id="2", at="2026-12-01T00:30:00Z", account="x", agent="Device", recognized=False)]
        self.assertEqual(replay(e, Memory())["2"]["score"], 62)
        e[1]["at"] = "2026-12-01T00:30:01Z"
        self.assertEqual(replay(e, Memory())["2"]["score"], 18)
        with self.assertRaises(ValueError):
            replay(e[::-1], Memory())
        with self.assertRaises(ValueError):
            replay(e + [e[-1]], Memory())
        self.assertFalse(in_order(["DEVICE", "DENIED"], ["DENIED", "DEVICE"]))
        self.assertFalse(in_order(["RESET", "RESET"], ["RESET"]))

    def test_repeated_kind_cap_and_unconfirmed(self):
        ev = [dict(id=str(i), at="2026-12-01T00:00:00Z", account="y", agent="Support", verified=False)
              for i in range(4)]
        m = Memory()
        for p in m.library:
            p["confirmed"] = "2027-01-01"
        last = replay(ev, m)["3"]
        self.assertEqual(last["score"], 48)
        self.assertIsNone(last["pattern"])
        self.assertEqual(len(last["previous"]), 3)

    def test_artifacts(self):
        with tempfile.TemporaryDirectory() as out:
            report = deepcopy(self.report)
            report["seed"] = 73
            write_report(Path(out), report)
            self.assertEqual(len((Path(out)/"events.jsonl").read_text().splitlines()), 1800)
            self.assertEqual(len((Path(out)/"attacks.csv").read_text().splitlines()), 91)
            self.assertNotIn("/*DATA*/", (Path(out)/"index.html").read_text(encoding="utf-8"))


class TransportTests(unittest.TestCase):
    def test_decode_sse_and_errors(self):
        body = io.BytesIO(b': ping\n\ndata: {"method":"note"}\n\ndata: {"id":4,"result":{"isError":true}}\n\n')
        body.headers = Message()
        body.headers["Content-Type"] = "text/event-stream"
        result = response_message(body, 4)
        with self.assertRaises(RuntimeError):
            decode_result(result["result"])
        with self.assertRaises(RuntimeError):
            decode_result({"structuredContent": {"result": '{"error":"search_failed"}'}})
        self.assertEqual(decode_result({"content":[{"type":"text","text":'{"results":[]}'}]}), {"results":[]})
        with self.assertRaises(ValueError):
            check_url("http://example.com")
        with self.assertRaises(ValueError), patch.dict(os.environ, MEKO_PATTERNS_ID="same", MEKO_SIGNALS_ID="same"):
            MekoMemory(client=object())

    def test_confirmed_reads_only(self):
        m = MekoMemory.__new__(MekoMemory)
        m.run = "demo"
        sig = dict(id="EV-0001", at="2026-12-01T00:00:00Z", agent="Login", account="x", code="DENIED")
        text = signal_text(sig, m.run)
        m.fingerprints = {"ref": digest(text)}
        m.call = lambda *a, **k: {"results": [{"id": "other", "chunk_text": text.replace("DENIED", "RESET")}]}
        m.promoted_pages = lambda *a: iter([])
        with self.assertRaises(RuntimeError):
            m.read(sig, ["ref"])
        m.promoted_pages = lambda *a: iter([[dict(id="ref", data=text)]])
        recovered, audit = m.read(sig, ["ref"])
        self.assertEqual(recovered, [sig])
        self.assertEqual(audit["pages"], 1)

    def test_saved_live_report_if_available(self):
        source = Path("live/report.json")
        if source.exists():
            r = json.loads(source.read_text(encoding="utf-8"))
        elif Path("demo/index.html").exists():
            snapshot = Path("demo/index.html").read_text(encoding="utf-8")
            r = json.loads(snapshot.split('id="payload" type="application/json">', 1)[1].split("</script>", 1)[0])
        else:
            self.skipTest("No saved Meko run")
        self.assertEqual(len(set(r["meko"]["packs"].values())), 2)
        self.assertEqual(generate(r["seed"], len(r["events"]) == 100), (r["events"], r["truth"]))
        log = r["traces"]["shared"]
        writes = [t["saved"] for t in log.values() if t["code"]]
        self.assertEqual(len(set(writes)), len(writes))
        self.assertTrue(r["meko"]["artifact"])
        for eid, t in log.items():
            self.assertEqual(t["lookup"]["hits"], [log[x]["saved"] for x in t["previous"]])
            if t["pattern"]:
                self.assertTrue(any(h["id"] == t["pattern"] for h in t["search"]["hits"]))
        self.assertEqual(evaluate(log, r["truth"]), r["metrics"]["shared"])


if __name__ == "__main__":
    unittest.main()

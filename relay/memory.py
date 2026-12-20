"""Memory boundary. Each signal is an observation, never an adjudication."""

import json
from collections import Counter, defaultdict
from datetime import datetime
from math import sqrt
from pathlib import Path

KNOWLEDGE = Path(__file__).resolve().parents[1] / "knowledge"
LABEL = {
    "DENIED": "Failed login burst", "REGION": "Unusual location",
    "DEVICE": "New device", "RESET": "Unverified reset",
    "PROBE": "Test payment", "PAYEE": "Large new-payee transfer"
}


def load_reference():
    rules, incidents = (json.loads((KNOWLEDGE / name).read_text(encoding="utf-8"))
                        for name in ("playbook.json", "incidents.json"))
    if any(not i.get("confirmed") or len(i["sequence"]) < 2 for i in incidents):
        raise ValueError("Only confirmed, multi-signal incidents may be indexed")
    return rules, incidents


def query_for(codes):
    return " | ".join(f"{c} {LABEL[c]}" for c in codes)


def in_order(needle, observed):
    stream = iter(observed)
    return all(code in stream for code in needle)


# A small, explicit concept vocabulary for offline similarity. Near neighbors
# (e.g. region and device) share components without sharing literal keywords.
CONCEPTS = {
    "DENIED": ("access", "authentication", "failure"),
    "REGION": ("access", "environment", "location"),
    "DEVICE": ("access", "environment", "enrollment"),
    "RESET": ("access", "authentication", "recovery"),
    "PROBE": ("payments", "beneficiary", "small"),
    "PAYEE": ("payments", "beneficiary", "large")
}


def similarity(a, b):
    def vector(codes):
        return Counter(t for code in codes for t in CONCEPTS[code])
    x, y = vector(a), vector(b)
    cosine = sum(x[t] * y[t] for t in x) / sqrt(sum(v*v for v in x.values()) * sum(v*v for v in y.values()))
    literal = sum((Counter(a) & Counter(b)).values()) / sum((Counter(a) | Counter(b)).values())
    return round(0.55 * cosine + 0.45 * literal, 4)


class Memory:
    """Index account, timestamp, author and references, never raw event payloads."""

    def __init__(self, shared=True, history=True):
        self.rules, self.library = load_reference()
        self.shared, self.history = shared, history
        self._index = defaultdict(list)
        self._signals = {}
        self.policy_ref = "knowledge/playbook.json"
        self.backend = "Offline"

    def recent(self, event):
        now = datetime.fromisoformat(event["at"])
        ids = [ref for at, agent, ref in self._index[event["account"]]
               if (self.shared or agent == event["agent"])
               and 0 <= (now - at).total_seconds() <= self.rules["window_minutes"] * 60]
        if not ids:
            return [], {"method": "Account index", "hits": []}
        return self.read(event, ids)

    def read(self, event, ids):
        return [self._signals[ref] for ref in ids], {"method": "Account index", "hits": ids}

    def put(self, signal):
        ref = signal["id"]
        self._signals[ref] = signal
        return ref

    def remember(self, signal):
        if signal["code"] not in self.rules["points"]:
            raise ValueError("A memory must contain a risk signal")
        ref = self.put(signal)
        self._index[signal["account"]].append((datetime.fromisoformat(signal["at"]), signal["agent"], ref))
        return ref

    def search(self, codes, agent):
        hits = sorted((dict(id=p["id"], score=similarity(codes, p["sequence"])) for p in self.library),
                      key=lambda h: -h["score"])[:3]
        return {"method": "Keyword + concept cosine", "query": query_for(codes), "hits": hits}

    def recall(self, evidence, event):
        if not self.history or len(evidence) < 2:
            return None, None
        codes = [s["code"] for s in evidence]
        response = self.search(codes, event["agent"])
        allowed = {p["id"]: p for p in self.library if p["confirmed"] < event["at"][:10]}
        for hit in response["hits"]:
            p = allowed.get(hit["id"])
            if p and in_order(p["sequence"], codes):
                return p, response
        return None, response

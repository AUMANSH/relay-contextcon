"""Score the frozen decision stream against held-out incident boundaries."""

from collections import Counter
from statistics import mean


def evaluate(traces, truth):
    planted = {eid for case in truth for eid in case["events"]}
    alerts = {eid for eid, t in traces.items() if t["action"] != "Allow"}
    cases = []
    for case in truth:
        path = case["events"]
        first = next((eid for eid in path if eid in alerts), None)
        lead = len(path) - 1 - path.index(first) if first else None
        outcome = "Missed" if lead is None else "At takeover" if not lead else "Early"
        cases.append(dict(id=case["id"], first=first, steps=lead, outcome=outcome))
    leads = [case["steps"] for case in cases if case["outcome"] == "Early"]
    false = alerts - planted
    negatives = len(traces) - len(planted)
    return dict(early=len(leads), attempts=len(truth), late=sum(c["steps"] == 0 for c in cases),
                missed=sum(c["steps"] is None for c in cases), mean_steps=round(mean(leads), 2) if leads else None,
                early_pct=round(100 * len(leads) / len(truth), 2) if truth else None,
                false_positives=len(false), false_blocks=sum(traces[e]["action"] == "Block" for e in false),
                benign=negatives, false_pct=round(100 * len(false) / negatives, 3) if negatives else None,
                actions=dict(Counter(t["action"] for t in traces.values())),
                pattern_uses=sum(bool(t["pattern"]) for t in traces.values()), cases=cases)

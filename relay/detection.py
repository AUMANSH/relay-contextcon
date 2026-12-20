"""Channel agents share an auditable decision policy. No labels enter this module."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .memory import LABEL


class ChannelAgent:
    def __init__(self, memory):
        self.memory = memory

    def decide(self, event):
        code, finding = self.observe(event)
        rules = self.memory.rules
        earlier, lookup = self.memory.recent(event)
        signal = None
        if code:
            signal = {k: event[k] for k in ("id", "at", "agent", "account")}
            signal["code"] = code

        # Keep the most recent occurrences. Record even discarded hits for audit.
        seen = Counter()
        retained = []
        for s in reversed(earlier + ([signal] if signal else [])):
            seen[s["code"]] += 1
            if seen[s["code"]] <= rules["max_per_kind"]:
                retained.append(s)
        retained.reverse()
        parts = [dict(label=LABEL[s["code"]], event=s["id"], points=rules["points"][s["code"]])
                 for s in retained]
        if len({s["agent"] for s in retained}) > 1:
            parts.append(dict(label="Multiple channels", points=rules["cross_channel"]))
        pattern, search = self.memory.recall(retained, event)
        if pattern:
            parts.append(dict(label=pattern["id"] + " · " + pattern["title"], points=rules["pattern_match"]))
        total = sum(p["points"] for p in parts)
        score = min(100, total)
        if score >= rules["block"]:
            action, why = "Block", f"at or above the block threshold of {rules['block']}"
        elif score >= rules["step_up"]:
            action, why = "Step-up", f"between the step-up and block thresholds ({rules['step_up']}–{rules['block']-1})"
        else:
            action, why = "Allow", f"below the step-up threshold of {rules['step_up']}"
        write = self.memory.remember(signal) if signal else None
        return dict(event=event["id"], agent=event["agent"], code=code, finding=finding, action=action,
                    reason=f"{finding}. Risk {score}/100 is {why}.", score=score, raw=total,
                    parts=parts, previous=[s["id"] for s in earlier], lookup=lookup, search=search,
                    pattern=pattern["id"] if pattern else None, saved=write, policy=rules["id"])


class LoginAgent(ChannelAgent):
    def observe(self, e):
        if e["failures"] >= 3:
            return "DENIED", f"{e['failures']} failed logins"
        if e["unusual_region"]:
            return "REGION", "Unusual login location"
        return None, "Recognized login location"


class DeviceAgent(ChannelAgent):
    def observe(self, e):
        if not e["recognized"]:
            return "DEVICE", "New device detected"
        return None, "Recognized device"


class SupportAgent(ChannelAgent):
    def observe(self, e):
        if not e["verified"]:
            return "RESET", "Unverified password reset"
        return None, "Verified password reset"


class PaymentAgent(ChannelAgent):
    def observe(self, e):
        amount = f"${e['cents']/100:,.2f}"
        if e["new_payee"] and 0 < e["cents"] < 300:
            return "PROBE", f"Small test payment of {amount}"
        if e["new_payee"] and e["cents"] >= 100000:
            return "PAYEE", f"{amount} to a new payee"
        return None, f"Routine payment of {amount}"


def replay(events, memory, workers=1):
    agents = {"Login": LoginAgent(memory), "Device": DeviceAgent(memory),
              "Support": SupportAgent(memory), "Payment": PaymentAgent(memory)}
    previous, seen = None, set()
    groups = defaultdict(list)
    for event in events:
        at = datetime.fromisoformat(event["at"])
        if event["id"] in seen or (previous and at < previous):
            raise ValueError("Expected unique events in chronological order")
        previous = at
        seen.add(event["id"])
        groups[event["account"]].append(event)

    def score(stream):
        return {e["id"]: agents[e["agent"]].decide(e) for e in stream}

    if workers == 1:
        return score(events)
    # Only independent account streams overlap. Each account has exactly one
    # writer, and no score may use another account's data.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        runs = pool.map(score, groups.values())
        all_rows = {k: v for rows in runs for k, v in rows.items()}
    return {e["id"]: all_rows[e["id"]] for e in events}

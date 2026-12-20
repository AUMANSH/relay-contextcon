"""Synthetic observations. Only the evaluator sees the exercise answer key."""

from datetime import datetime, timedelta, timezone
from random import Random


BASE = datetime(2026, 12, 15, 6, tzinfo=timezone.utc)
DURATION = 12 * 3600


def observation(kind, rng):
    """Translate a scenario into fields that a channel could actually observe."""
    if kind in ("login", "failures", "travel"):
        return dict(agent="Login", failures=rng.randint(3, 7) if kind == "failures" else 0,
                    unusual_region=kind == "travel")
    if kind in ("new", "known"):
        return dict(agent="Device", recognized=kind == "known")
    if kind in ("reset", "verified"):
        return dict(agent="Support", request="password_reset", verified=kind == "verified")
    amount = {"test": (25, 299), "purchase": (400, 45000), "transfer": (110000, 420000)}
    return dict(agent="Payment", cents=rng.randint(*amount[kind]), new_payee=kind != "purchase")


# The last event is the simulated takeover boundary. Interventions never truncate
# a stream, so the counterfactual sees exactly the same sequence.
SCENARIOS = {
    "Recovery diversion": ["failures", "new", "reset", "test", "transfer"],
    "Travel and reset": ["travel", "reset", "new", "transfer"],
    "Device switch": ["new", "travel", "test", "transfer"],
    "Repeated denials": ["failures", "failures", "new", "reset", "transfer"],
    "Payee probe": ["new", "test", "reset", "transfer"],
    "Recovery retry": ["reset", "reset", "new", "test", "transfer"],
    "Quiet session": ["known", "test", "transfer"],
    "Remote recovery": ["reset", "new", "travel", "test", "transfer"],
    "Login drift": ["failures", "travel", "new", "transfer"],
    "Slow handoff": ["travel", "new", "reset", "transfer"],
}


def generate(seed=73, mini=False):
    rng = Random(seed)
    count, population, attempts = (100, 24, 3) if mini else (1800, 240, 30)
    accounts = [f"AC-{x}" for x in rng.sample(range(1000, 10000), population)]
    rows = []
    answers = []

    def add(at, account, kind, case=None):
        rows.append((at, account, observation(kind, rng), case))

    for n, account in enumerate(accounts[:attempts]):
        name = list(SCENARIOS)[n % len(SCENARIOS)]
        case = dict(id=f"ATO-{n + 1:03}", account=account, name=name, events=[])
        answers.append(case)
        # Scatter the attempts over the day, with two clusters of activity.
        at = int(rng.triangular(100, DURATION - 5700, rng.choice([10500, 32300])))
        if name == "Slow handoff":
            at = min(at, DURATION - (len(SCENARIOS[name]) - 1) * 2400 - 1)
        if not n:
            at = 900
        for kind in SCENARIOS[name]:
            add(at, account, kind, case)
            at += rng.randint(1920, 2400) if name == "Slow handoff" else rng.randint(45, 230)

    # Legitimate travel, equipment upgrades and genuine recovery retries are
    # deliberately hard negatives. They can look like attacks to these agents.
    for n, account in enumerate(accounts[attempts:attempts + (2 if mini else 16)]):
        at = rng.randint(0, DURATION - 1200)
        for kind in (["travel", "new"], ["reset", "reset"], ["new", "verified"],
                     ["new", "test"])[n % 4]:
            add(at, account, kind)
            at += rng.randint(90, 500)

    while len(rows) < count:
        at = int(rng.triangular(0, DURATION, rng.choice([7200, 14400, 35500])))
        kind = rng.choices(
            ["login", "known", "purchase", "verified", "new", "failures", "travel", "reset", "test", "transfer"],
            weights=[32, 20, 34, 5, 3, 1, 1, 1, 2, 1]
        )[0]
        add(at, rng.choice(accounts), kind)

    events = []
    for n, (at, account, fields, case) in enumerate(sorted(rows, key=lambda row: row[0]), 1):
        eid = f"EV-{n:04}"
        timestamp = (BASE + timedelta(seconds=at)).isoformat().replace("+00:00", "Z")
        events.append(dict(id=eid, at=timestamp, account=account, **fields))
        if case is not None:
            case["events"].append(eid)
    return events, answers

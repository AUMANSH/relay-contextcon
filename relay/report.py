"""Render all reviewer materials from the same immutable decision logs."""

import csv
import json
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "ui"


def render(out, data):
    def source(name):
        return (UI / name).read_text(encoding="utf-8")

    with (out / "attacks.csv").open("w", encoding="utf-8", newline="") as fp:
        rows = csv.writer(fp)
        rows.writerow(["case", "scenario", "account", "boundary", "mode", "outcome", "first_alert", "steps_early"])
        for i, case in enumerate(data["truth"]):
            for mode, metric in data["metrics"].items():
                result = metric["cases"][i]
                rows.writerow([case["id"], case["name"], case["account"], case["events"][-1], mode,
                               result["outcome"], result["first"], result["steps"]])
    (out / "walkthrough.md").write_text(walkthrough(data), encoding="utf-8")
    html = source("index.html").replace("/*CSS*/", source("styles.css"))
    app = source("app.js").replace("/*SIMULATOR*/", source("simulator.js"))
    html = html.replace("/*ICONS*/", source("icons.js")).replace("/*APP*/", app)
    payload = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    (out / "index.html").write_text(html.replace("/*DATA*/", payload), encoding="utf-8")


def walkthrough(data):
    case = data["truth"][0]
    lines = ["# Decision walkthrough", "", f"{data['backend']} · {case['id']} · {case['name']} · {case['account']}",
             "", "The same observed steps run through both configurations. The last step marks the simulated takeover. "
             "Later events remain in the replay even after intervention.", ""]
    for n, eid in enumerate(case["events"], 1):
        t = data["traces"]["shared"][eid]
        base = data["traces"]["isolated"][eid]
        lines.extend([f"## {n}. {t['action']} · {t['agent']} · {eid}", "", t["reason"], "",
                      " + ".join(f"{p['label']} ({p['points']})" for p in t["parts"]) + f" = {t['raw']} points. "
                      + ("Displayed score capped at 100." if t["raw"] > 100 else ""), "",
                      f"Prior events in scope were {', '.join(t['previous']) or 'absent'}. "
                      f"The isolated agent chose **{base['action']}** at {base['score']}/100.", ""])
        if t["search"]:
            hits = ", ".join(h["id"] for h in t["search"]["hits"])
            lines.extend([f"The search returned {hits or 'no confirmed candidates'}. "
                          f"The ordered match was {t['pattern'] or 'absent'}.", ""])
        lines.extend([f"Playbook {t['policy']} · signal reference `{t['saved'] or 'none'}`", ""])
    return "\n".join(line.rstrip() for line in lines)

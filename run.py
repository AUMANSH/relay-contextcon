"""Build two counterfactual decision logs and a self-contained review console."""

import argparse
import getpass
import json
import os
import re
from pathlib import Path

from relay.synthetic import generate
from relay.detection import replay
from relay.evaluation import evaluate
from relay.memory import Memory, LABEL
from relay.meko import MekoMemory, compact


def experiment(events, truth, memory, workers=1):
    isolated = Memory(shared=False)
    isolated.rules, isolated.library = memory.rules, memory.library
    # Same static reference service, independent agent-local event histories.
    isolated.search = memory.search
    no_patterns = Memory(history=False)
    no_patterns.rules = memory.rules
    shared = replay(events, memory, workers)
    traces = {"shared": shared, "isolated": replay(events, isolated, workers)}
    metrics = {mode: evaluate(t, truth) for mode, t in traces.items()}
    metrics["no_patterns"] = evaluate(replay(events, no_patterns), truth)
    return dict(backend=memory.backend, events=events, truth=truth, traces=traces, metrics=metrics,
                rules=memory.rules, policy_ref=memory.policy_ref, library=memory.library, labels=LABEL)


def write_report(out, data):
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(compact(data), encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps(data["metrics"], indent=2), encoding="utf-8")
    (out / "events.jsonl").write_text("".join(compact(e) + "\n" for e in data["events"]), encoding="utf-8")
    (out / "ground-truth.json").write_text(json.dumps(data["truth"], indent=2), encoding="utf-8")
    for mode in ("shared", "isolated"):
        traces = data["traces"][mode]
        (out / f"{mode}.jsonl").write_text("".join(compact(t) + "\n" for t in traces.values()), encoding="utf-8")
        m = data["metrics"][mode]
        lead = f"{m['mean_steps']} steps early on average" if m["early"] else "no early warnings"
        print(f"{mode}: {m['early']}/{m['attempts']} early, {lead}, "
              f"{m['false_positives']}/{m['benign']} false positives")
    from relay.report import render
    render(out, data)
    print((out / "index.html").resolve())


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--seed", type=int, default=73)
    cli.add_argument("--workers", type=int, choices=range(1, 13), default=6, help="Independent account streams")
    cli.add_argument("--mini", action="store_true", help="100 events and three attempts")
    cli.add_argument("--out", type=Path)
    cli.add_argument("--meko", action="store_true", help="Use the Meko MCP endpoint")
    cli.add_argument("--prompt", action="store_true", help="Read the key from a hidden terminal prompt")
    cli.add_argument("--provision", action="store_true", help="Find or create the two Relay datapacks")
    cli.add_argument("--promote", action="store_true", help="Move this run's generated synthetic memories to collective memory")
    cli.add_argument("--resume", help="Continue a partially published run using the same seed and size")
    cli.add_argument("--render", type=Path, help="Rebuild a saved report.json without contacting Meko")
    args = cli.parse_args()
    if args.render:
        write_report(args.out or args.render.parent, json.loads(args.render.read_text(encoding="utf-8")))
        return
    if args.meko and not args.promote:
        cli.error("Specify --promote to publish the generated signals and confirmed patterns in the two demo packs.")
    if not args.meko and (args.provision or args.promote or args.prompt or args.resume):
        cli.error("Meko options require --meko")
    if args.resume and not re.fullmatch("[0-9a-f]{12}", args.resume):
        cli.error("Invalid run identifier")
    if args.prompt:
        os.environ["MEKO_API_KEY"] = getpass.getpass("Meko API key (hidden): ").strip()
    events, truth = generate(args.seed, args.mini)
    memory = MekoMemory(provision=args.provision, resume=args.resume) if args.meko else Memory()
    report = experiment(events, truth, memory, args.workers)
    report["seed"] = args.seed
    out = args.out or Path("live" if args.meko else "results")
    if args.meko:
        report["meko"] = dict(run=memory.run, packs=memory.packs, conversations=memory.sessions,
                              patterns=memory.library_ids, calls=memory.counts)
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(compact(report), encoding="utf-8")
        report["meko"]["artifact"] = memory.archive(report)
    write_report(out, report)


if __name__ == "__main__":
    main()

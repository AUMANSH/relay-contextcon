"""Read the private Meko artifact back and reconcile it with the saved dashboard."""
import argparse
import base64
import getpass
import gzip
import hashlib
import json
import os
from pathlib import Path

from relay.mcp import MCP
from relay.meko import memory_text, signal_text, incident_text


def verify(report):
    client = MCP()
    meta = report["meko"]
    cid = meta["conversations"]["signals-relay-audit"]
    signal_pack = meta["packs"]["signals"]
    artifact = client.call("artifact_get", datapack_id=signal_pack, conversation_id=cid,
                           agent_id="relay-audit", content_hash=meta["artifact"])
    content = base64.b64decode(artifact["content_base64"])
    if hashlib.sha256(content).hexdigest() != meta["artifact"]:
        raise RuntimeError("Audit artifact checksum mismatch")
    archive = json.loads(gzip.decompress(content))
    for key in ("events", "truth", "traces", "metrics", "rules", "library", "policy_ref"):
        if report[key] != archive[key]:
            raise RuntimeError("Local and archived reports differ in " + key)
    print("Audit archive matched")

    expected = {"signals": {}, "patterns": {}}
    for event in report["events"]:
        t = report["traces"]["shared"][event["id"]]
        if t["code"]:
            signal = {k: event[k] for k in ("id", "at", "agent", "account")}
            signal["code"] = t["code"]
            expected["signals"][t["saved"]] = signal_text(signal, meta["run"])
        elif t["saved"]:
            raise RuntimeError("A routine event was saved to memory")
    for p in report["library"]:
        expected["patterns"][meta["patterns"][p["id"]]] = incident_text(p)

    for role, pack in meta["packs"].items():
        scope = dict(datapack_id=pack, agent_id="relay-audit",
                     conversation_id=meta["conversations"].get(role+"-relay-audit") or
                     meta["conversations"][role+"-relay-reviewer"])
        page, actual = 1, {}
        while True:
            reply = client.call("memory_get_all", promoted=True, page=page, page_size=100, **scope)
            actual.update({row["id"]: memory_text(row) for row in reply["promoted_memories"]})
            if page >= reply["total_pages"]:
                break
            page += 1
        missing = [ref for ref, text in expected[role].items() if actual.get(ref) != text]
        if missing:
            raise RuntimeError(f"{len(missing)} {role} memories missing or changed")
        pending = client.call("memory_get_all", promoted=False, page_size=1, **scope)["total"]
        print(f"{role}: {len(expected[role])} exact references verified, {len(actual)} promoted, {pending} private")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", action="store_true")
    parser.add_argument("report", type=Path, nargs="?", default=Path("live/report.json"))
    args = parser.parse_args()
    if args.prompt:
        os.environ["MEKO_API_KEY"] = getpass.getpass("Meko API key (hidden): ").strip()
    verify(json.loads(args.report.read_text(encoding="utf-8")))

"""Prepare a distributable demo without disclosing private Meko identifiers."""

import json
import re
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from relay.report import render

REMOTE_ID = re.compile(r"\b(?:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|[0-9a-f]{32,64})\b", re.I)


def public_snapshot(source):
    run = source["meko"]["run"]
    aliases = {}

    def alias(match):
        return aliases.setdefault(match[0], f"ref-{len(aliases)+1:04}")

    public = json.loads(REMOTE_ID.sub(alias, json.dumps(source)).replace(run, "demo"))
    public["meko"]["packs"] = {"signals": "relay-ato-signals", "patterns": "relay-ato-patterns"}
    public["meko"]["artifact"] = "Private · remote IDs replaced by local references"
    public["meko"]["redacted"] = True
    return public


def build():
    demo = Path("demo")
    demo.mkdir(exist_ok=True)
    saved = Path("live/report.json")
    if saved.exists():
        source = json.loads(saved.read_text(encoding="utf-8"))
        if "artifact" not in source["meko"]:
            raise RuntimeError("The live audit archive is incomplete")
        render(demo, public_snapshot(source))
    files = [Path(name) for name in ("README.md", ".gitignore", "run.py", "bundle.py", "verify.py",
                                      "site.mjs", "vercel.json", ".vercelignore",
                                      "Relay-demo.mp4", "demo/index.html", "demo/overview.png",
                                      "demo/attacks.csv", "demo/walkthrough.md")]
    for pattern in ["relay/*.py", "tests/*.py", "knowledge/*.json", "ui/*.css", "ui/*.html", "ui/*.js", "ui/*.txt"]:
        files.extend(sorted(Path(".").glob(pattern)))
    with ZipFile("Relay-ContextCon.zip", "w", ZIP_DEFLATED) as z:
        for path in files:
            if path.suffix not in (".mp4", ".png"):
                text = path.read_text(encoding="utf-8")
                if re.search(r"mko[_]tkn_\w+", text) or (path.parent == demo and REMOTE_ID.search(text)):
                    raise ValueError(f"Unredacted credentials or identifiers in {path}")
            z.write(path, "Relay/" + path.as_posix())
    print(f"Bundled {len(files)} files in Relay-ContextCon.zip")


if __name__ == "__main__":
    build()

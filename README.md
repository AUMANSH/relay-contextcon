# Relay · Remember the Attacker


> Every signal matters. Every attack leaves a trace.

**ContextCon contributors** · [@AUMANSH](https://github.com/AUMANSH) and [Komal Kumari (@komalkumari88-kk)](https://github.com/komalkumari88-kk)

[ContextCon Challenge 03](https://www.hackerearth.com/lp/challenges/contextcon#challenge-3) asks whether agents can connect weak observations before an account takeover. Relay runs four deterministic detection agents on the same synthetic event stream, then compares their decisions with and without shared signals.

[Open the live website](https://relay-contextcon.vercel.app/) · [Try the simulator](https://relay-contextcon.vercel.app/#simulator) · [Watch the 98-second demo](https://relay-contextcon.vercel.app/Relay-demo.mp4) · [Read five decision traces](demo/walkthrough.md) · [Inspect each attack](demo/attacks.csv)

[![Relay dashboard with 24 early detections and 14 false positives](demo/overview.png)](https://relay-contextcon.vercel.app/)

Download the repository or unzip the submission and open `demo/index.html` in a browser. The snapshot has no external dependencies. It contains the measured Meko results with consistent local aliases in place of private resource IDs. The demo video uses screen captures from the same run with synthetic narration and captions.

## Website

Choose **Watch demo** for a guided tour or open **Simulator** to build a new signal sequence. Start with the preloaded login and device signals. Add an unverified reset at one minute, undo it, then repeat with a 31-minute gap. Compare the shared decision with the isolated agent's decision each time.

The simulator runs in the browser and uses the first ordered match in the bundled incident library. The benchmark dashboard displays the recorded Meko hybrid searches. Public interactions do not write memories or use a Meko API key.

To run the public website locally, use Node.js 22 or newer and Python 3.11 or newer.

```sh
node site.mjs
python -m http.server 8000 --bind 127.0.0.1 --directory dist
```

Open [localhost](http://127.0.0.1:8000/). The Vercel configuration runs the same build and serves only `dist/`. To replace the benchmark after a private run, rebuild the anonymized snapshot with `python bundle.py` first. Keep the private reports, credentials and Vercel configuration directory out of Git.

## Why Relay?

Account takeover is rarely a single suspicious event. Attackers often leave small signals across different systems before completing an attack.

Relay connects these signals through Meko's collective memory, enabling four independent detection agents to make informed decisions.

### Key capabilities

- **Cross-channel intelligence:** Correlates login, device, support and payment activity across a shared 30-minute window.
- **Historical pattern recognition:** Retrieves confirmed attack patterns using semantic and keyword-based search.
- **Explainable decisions:** Provides an auditable evidence trail for every allow, step-up and block decision.
- **Privacy-conscious memory:** Stores only risk signals and confirmed attack patterns as memories.
- **Interactive simulation:** Allows reviewers to explore how different event sequences influence fraud detection.

## The result

In the recorded Meko run, 30 takeover attempts were planted among 1,800 events on 239 accounts. The shared configuration detected **18 more attempts early** and issued **nine more false alerts** than the isolated agents. The tradeoff matters because five of those 14 false alerts blocked benign activity.

| Configuration | Early | At takeover | Missed | Mean steps early | False alerts / 1,671 benign | False blocks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Meko shared memory and prior incidents | 24 (80%) | 3 | 3 | 2.12 | 14 (0.84%) | 5 |
| Isolated agents with the same prior incidents | 6 (20%) | 15 | 9 | 3.00 | 5 (0.30%) | 0 |
| Shared signals without prior incidents | 24 (80%) | 3 | 3 | 1.62 | 9 (0.54%) | 4 |

The isolated run's higher mean lead covers only six early catches. Compare the two shared runs to measure the effect of the incident library. It advanced warnings by half a step on average across the 24 early cases and added five false alerts. In the full run, twelve cases were caught three steps early, three were caught two steps early, and nine were caught one step early.

These are benchmark results on scripted synthetic cases. No real account was accessed or blocked. Scores express policy points, not calibrated probabilities.

## A three-minute review

1. In **Overview**, choose **Compare runs**. Switch between **Shared memory** and **Isolated** to see how the interventions change.
2. Open **Attack replay** and select the second step of **ATO-001**. Three failed logins contribute 24 points. A new device contributes 18. Two channels add eight. That totals 50, below the step-up threshold of 54.
3. Open **Full trace**. An ordered match with historical incident IR-412 adds 12 points. The device agent steps up at 62, three steps before the final payment. In isolation it allows at 18. Support later blocks the unverified reset at 86. Every event links to its contributing observations.
4. Select **ATO-010** for a miss. The attack steps fell more than 30 minutes apart. All three slow-handoff attempts escaped detection. The three quiet-session attempts first triggered at the takeover boundary.
5. In **Decisions**, filter to **False positives**. EV-1359 shows repeated legitimate reset requests matching a known pattern. EV-1257 shows how recent activity on a compromised account can cause a benign observation to be blocked.
6. In **Memory**, open any confirmed incident to see its matching decisions. **Export** downloads the report, per-case comparison, event stream or current mode's log.

## Run it

Use Python 3.11 or later. The detector, Meko client, tests and dashboard generator use the standard library.

```powershell
python run.py
python -m unittest discover -s tests -v
```

Open `results/index.html`. This command runs a reproducible **offline** comparison using a local signal store and a small concept vocabulary. It makes no network calls. Change the seed with `--seed 42` or try `--mini` for 100 events. The default seed is 73.

### Meko Cloud

Use a write-capable API key from [Meko Cloud](https://cloud.mekodata.ai/) with owner or maintainer access to two dedicated packs. The CLI uses a hidden prompt with `--prompt`. For automation, omit that flag and supply `MEKO_API_KEY` through the process environment. Do not put credentials in the source or command line.

```powershell
python run.py --meko --prompt --provision --promote
python verify.py --prompt
```

- `--provision` finds or creates the owned packs `relay-ato-signals` and `relay-ato-patterns`. To use existing dedicated packs instead, set `MEKO_SIGNALS_ID` and `MEKO_PATTERNS_ID` to distinct datapack IDs and omit `--provision`. An account ID is not a datapack ID.
- `--promote` moves the generated memories out of private memory into the two packs' collective memory. All pack members can read them. Use dedicated synthetic packs. Review [the six confirmed fixtures](knowledge/incidents.json) and the offline log's non-null `code` fields before running. Promotion applies only to these generated records.
- The default endpoint is `https://mcp.mekodata.ai/mcp`. The client accepts `MEKO_MCP_URL` for another trusted Meko deployment. The Python client connects directly over Streamable HTTP. Configuring the separate Codex connector is optional.
- A fresh run writes a distinct batch of signals and reuses exact confirmed patterns. It can take several minutes and consume hundreds of metered searches. See [Meko's tool reference and quotas](https://docs.mekodata.ai/reference/mcp-server/). Use `--mini --out live/mini` for a smaller run. Check it with `python verify.py --prompt live/mini/report.json`.
- If the connection drops, rerun the original command with `--resume RUN_ID` using the 12-character run ID printed at startup. Keep the same event size, seed, packs and code. The client reconciles pending and promoted memories by exact content. It repeats the searches, so retries can use more quota. Never use the same run ID for a different exercise.
- `verify.py` reads back the compressed report artifact, checks its content hash and compares its events, decisions, labels, metrics and policy with the local copy. It then reconciles exact text and references against both promoted memory lists.
- The private output lives in `live/`. Rebuild the front end without network access with `python run.py --render live/report.json`. Run `python bundle.py` to create `Relay-ContextCon.zip` with the alias-based snapshot and a whitelist of project files. For a new benchmark, refresh the video and README figures before distributing.

## How shared memory changes a decision

| Component | Responsibility |
| --- | --- |
| [Event generator](relay/synthetic.py) | Interleaves account activity with ten scenario families, legitimate lookalikes and a separate answer key. |
| [Login, device, support and payment agents](relay/detection.py) | Each observes only its channel's fields. The active agent reads the account window, evaluates evidence, records the decision and publishes a signal only when its observation warrants one. |
| [Meko client](relay/mcp.py) and [memory adapter](relay/meko.py) | Discover server tool schemas, create per-agent trace contexts, read promoted evidence, retrieve confirmed patterns, load the playbook and archive the report. |
| [Playbook](knowledge/playbook.json) | Defines the 30-minute inclusive lookback, point weights, repetition cap, channel bonus, historical bonus and thresholds. |
| [Evaluator](relay/evaluation.py) | Joins frozen decisions with the answer key. Agents never receive labels, attempt IDs, step numbers or takeover boundaries. |
| [Report generator](relay/report.py) | Builds the self-contained browser UI, walkthrough and CSV from those same decisions. |

**Collective memory.** A login burst, unfamiliar region, new device, unverified reset, small payment to a new payee or large new-payee transfer produces one record. A record contains event ID, time, synthetic account, channel and signal code. The live adapter uses `memory_add` followed by `memory_promote`. It acknowledges promotion before continuing that account. Concurrent workers process independent accounts, preserving chronological order within each. `--workers 1` enforces a single global stream.

**Exact account context.** An in-process index holds times, authors, opaque references and content fingerprints. It cannot supply a risk code on its own. `knowledgebase_search` retrieves collective signals. The detector accepts only exact matches for the eligible references. If ranking omits a signal, it checks paged promoted records with `memory_get_all` and stops on incomplete context. In the recorded run, 152 of 179 nonempty account lookups needed this extra read. A larger deployment would need a more efficient exact index. No live request silently switches to offline memory.

**Hybrid retrieval.** The patterns pack contains six reviewed synthetic cases dated before the stream. After two eligible signals, Meko searches using codes and natural-language descriptions. Of the top three verified candidates, only the first whose sequence appears in order can add points. Repeated steps require distinct events. The recorded run used a pattern in 77 shared decisions. The offline approximation ranks by code overlap and cosine similarity over explicitly mapped concepts. It does not reproduce Meko's ranking.

**Knowledge base.** Relay uploads a compact versioned policy through a presigned upload and reads the verified document back by search. A partial or modified revision cannot silently change policy. Each event counts the last two observations per signal kind, then adds eight points for multiple channels and twelve for one matching incident. Raw points are capped at 100. An agent allows below 54, requests extra verification at 54–81, and blocks at 82 or higher. All actions are simulated.

**Auditability.** Tool calls carry Meko conversation IDs per agent and pack. The JSON logs contain the current observation, time-linked evidence, retrieved references and candidates, score contributions, policy and final action. The playbook reference and conversation map are in the full report. `artifact_put` stores a compressed audit copy in the signals pack. Raw observations, benign events and decisions remain in the audit report, separate from memory. Relay avoids posting conversation turns that could generate additional memories automatically. See [Meko datapacks](https://docs.mekodata.ai/concepts/datapacks/) and [the API reference](https://docs.mekodata.ai/reference/datapack-api/).

## Measurement and limits

- Each planted attempt ends at its last labeled event. A step-up or block counts as early only on a labeled step strictly before that boundary. A first intervention at the boundary has zero lead. A miss has no lead. Interventions do not truncate the counterfactual replay.
- Lead counts remaining attack steps, ignoring unrelated events in the interleaved stream. The mean includes only early detections. False positives count benign **events** with either intervention, including benign activity during an attack window.
- Isolated agents keep their own account histories and use the same playbook and historical retrieval service. The no-pattern comparison replays the same rules locally with shared signals and historical retrieval disabled.
- The 30-minute lookback limits eligibility, not retention in Meko. The demo stores synthetic data only. No model is trained, and an alert never becomes a confirmed incident automatically.
- Each run produces `events.jsonl`, `ground-truth.json`, `shared.jsonl`, `isolated.jsonl`, `metrics.json`, `attacks.csv`, `walkthrough.md`, `report.json` and `index.html`. Treat unredacted Meko exports as private. The saved call counters cover the final invocation only if a run was resumed.

Interface icons are from [Lucide](https://lucide.dev/) under the [included license](ui/LUCIDE-LICENSE.txt).

# Scribner

Scribner flags possible near misses in warehouse video. When a person gets close to a moving vehicle, the dashboard shows the clip and keeps the alert open for an operator to review.

[My contributions](#my-contributions) · [Screenshots](#screenshots) · [Run the local demo](#local-demo) · [Event photos](https://joshuamuellenbach.com/projects/andon-vision-system)

## One scan, step by step

What happens when the operator scans the indexed clips from camera `sdg_warehouse_cam-2` in VAST and reviews them. The local demo uses generated clips instead.

```mermaid
%%{init: {"themeCSS": "* { filter: none !important; box-shadow: none !important; } [name='Z'], [name='Z'] + text { display: none; }", "themeVariables": {"noteBkgColor": "#fff8c5", "noteBorderColor": "#9a6700", "noteTextColor": "#000000"}, "sequence": {"actorFontSize": 18, "messageFontSize": 18, "noteFontSize": 18, "actorMargin": 40, "width": 140, "height": 50, "noteMargin": 10, "boxMargin": 6, "messageMargin": 22, "diagramMarginX": 20, "diagramMarginY": 10, "mirrorActors": true}}}%%
sequenceDiagram
    participant O as Andon board
    participant S as Server
    participant V as VAST video
    participant Z as x
    O->>S: Scan
    S->>V: list clips from<br/>sdg_warehouse_cam-2
    V-->>S: each clip: Cosmos<br/>Reason caption,<br/>YOLO classes
    Note over S: a logistic model on caption<br/>and YOLO: CLEAR, HOLD or<br/>ALERT. Caption warnings<br/>block CLEAR. About 10% of<br/>CLEAR and ALERT audited
    S-->>O: lamp per clip, line lamp:<br/>worst clip awaiting review
    O->>S: operator marks a held or<br/>audited clip CLEAR or UNSAFE
    Note over S: overrule saved with a reason,<br/>ALERT to CLEAR needs confirm.<br/>Every 10 labels or Retrain: refit<br/>model, decide every clip again
```

## My contributions

Bryce McGrath and I built Scribner for the [VAST Builders Challenge](https://github.com/vast-data/vast-builders-challenge). Bryce designed the board. I connected it to VAST's video search tools, merged our work and presented the demo.

- [Backend changes](https://github.com/0-Scribner/Vast-Builders-Challenge-Andon-Factory-Workflow/commit/57df441f75a9647ba9fb43882fd501db2b57a7e8) added four API routes for the dashboard, suggested searches, clip metadata and questions about the footage.
- [Operator dashboard changes](https://github.com/0-Scribner/Vast-Builders-Challenge-Andon-Factory-Workflow/commit/e6dcce8c4da33ae9cbb6586a8b0e31626c4cd11c) connected those routes to the controls on the board.

We deployed Scribner on Kubernetes and used live VAST video at the event. The screenshots below show the local demo, which uses generated clips so it can run without event credentials.

## Screenshots

![Andon board: the line is stopped on a red lamp, coverage and hold rates across the top, the current clip with its caption fields, and the review queue](docs/media/scribner-andon-board.jpg)

![Shift report: lamp counts, verified CLEAR and UNSAFE units, thresholds, and alerts by scene and variant](docs/media/scribner-shift-report.jpg)

## How Scribner reviews a clip

The challenge footage came from warehouse camera `sdg_warehouse_cam-2` in Pack C. To search for a person near a moving vehicle, the [caption prompt](prompts/warehouse_near_miss_v1.txt) asks NVIDIA Cosmos Reason about people, vehicles, motion, distance and whether the path is clear. [Scribner](tools/scribner/inspection.py) reads those fields alongside YOLO11 detections.

The board shows green for a clear aisle, yellow when a clip needs review and red for a possible near miss. An operator has to clear a red alert. YOLO detections alone cannot turn the light green. Operator labels update a logistic regression model that helps decide which clips to send for review.

## Local demo

Run these commands from the repository root with Python 3.12, Bash and FFmpeg.

**Scribner needs FFmpeg.** The mock board draws its warehouse stand-in clips with FFmpeg
(`tools/scribner/andon.py`), two tests decode those clips, and `workshop/05` uses it to check that
live `/clip` bytes decode. Without it the board has no mock clips to play and those tests fail. Install
it with `sudo apt-get install ffmpeg` (Debian, Ubuntu), `brew install ffmpeg` (macOS) or
`winget install Gyan.FFmpeg` (Windows), then check `ffmpeg -version`.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r tools/scribner/requirements.txt
export BUILDERS_CHALLENGE_DIR="$HOME/vast-builders-challenge"
./scripts/run_adversarial.sh
export SCRIBNER_MOCK=1
./scripts/run_mock.sh
# http://127.0.0.1:8080   keys: A/C 正常 CLEAR, O/U 異常 andon cord, N next
```

The scripts use `.venv/bin/python` when present. If port 8080 is occupied,
run `PORT=8081 ./scripts/run_mock.sh` and open `http://127.0.0.1:8081`.
Mock clips are generated warehouse stand-ins; live Pack C playback requires VSS credentials.

`./scripts/run_adversarial.sh` runs all 149 tests. It clones the official challenge repository
at the commit recorded in `tools/scribner/builders_stack_lock.json` and checks Scribner against it.
GitHub Actions runs the same script on every push.

To measure detection on footage Scribner has not seen, `scripts/evaluate_detection.py` scores the
board's decisions against human labels. [eval/README.md](eval/README.md) lists the clips and
labels a run needs.

Oracle loop:

```bash
PYTHONPATH=tools/scribner python3 scripts/simulate_reviews.py
```

## Event deployment

These steps require the workshop VM and team configuration. The [workshop guide](workshop/README.md) describes the checks and where the runner saves its reports.

1. Re-ingest Pack C with the warehouse-aisle prompt (`workshop/03_reingest_one_pack_c.py`, then `workshop/04_reingest_remaining_pack_c.py`). Camera `sdg_warehouse_cam-2`.
2. Deploy at `/app` (`workshop/07_deploy_scribner.sh`, [deploy/DEPLOY.md](deploy/DEPLOY.md)).
3. Review HOLD units (`CLEAR` / `UNSAFE`), hit Retrain, show coverage.

## Layout

| Path | Role |
|------|------|
| [docs/BUILDERS_STACK.md](docs/BUILDERS_STACK.md) | Official challenge repo contract |
| [docs/DEMO.md](docs/DEMO.md) | Two-minute judge demo script |
| `tools/scribner/` | App (flat imports; this dir is the ConfigMap) |
| `tools/scribner/kits.py` | Scene schema (source of truth) |
| `prompts/warehouse_near_miss_v1.txt` | Generated ingest prompts (800 chars max) |
| `workshop/` | Numbered workshop VM steps |
| `eval/`, `scripts/evaluate_detection.py` | Scoring on unseen, human-labeled clips |
| `deploy/DEPLOY.md` | kubectl for `/app` |

## Builders Stack usage

The table maps tools from the [event guide](https://github.com/vast-data/vast-builders-challenge/blob/main/BUILD_DAY.md) to the code that uses them. Numbers refer to the [workshop scripts](workshop/README.md).

| BUILD_DAY tool | Where Scribner uses it |
|----------------|------------------------|
| VAST S3 | Holds the Pack C clips. Live `/clip` streams them through the VSS stream route (`tools/scribner/vss_client.py`); `workshop/05` checks `/clip` bytes against the VSS source. |
| VAST DataEngine | Runs the Pack C re-ingest jobs that `workshop/03` and `workshop/04` start. Scribner does not rebuild or redeploy it. |
| VAST DataBase (VastDB) | `workshop/09` reads it directly with `vastdb-read`. The app stays on HTTP. |
| Cosmos Reason | Captions each segment from `prompts/warehouse_near_miss_v1.txt`; `tools/scribner/inspection.py` parses the fields; `workshop/06` checks health and a non-empty completion. |
| Cosmos Embed | Indexes the segments that the live scan searches; `workshop/06` checks health and a 256-value embedding. |
| YOLO | Person and vehicle detections corroborate the caption and never sole-source AUTO_CLEAR; `workshop/06` runs inference on a Pack C clip. |
| W&B Serverless Inference | Optional prior in `tools/scribner/llm.py`, clamped on near-miss; retrain runs log through `tools/scribner/tracking.py`; `workshop/06` checks both. |
| Cursor | Coding agent on the workshop VM, driven by the official skills in `~/vast-builders-challenge/.cursor/skills`. |
| Video Search & Summary UI | Not called by the app; `workshop/02` reads the same Explore inventory through the API. |
| `reingest-chunk` | `workshop/03`: one complete Pack C chunk first, then a caption-field check. |
| `reingest-videos` | `workshop/04`: the remaining Pack C clips, one job at a time. |
| `search` | Live scan in `tools/scribner/scan.py`; `workshop/02` runs the payoff query *person close to a moving vehicle*. |
| `videos` | Explore inventory, segment metadata, detections and clip stream in `tools/scribner/vss_client.py`; `workshop/02`, `03` and `05`. |
| `agent-qa` | `/api/stack/ask` |
| `dashboard` | `/api/stack/dashboard` |
| `suggest-prompts` | `/api/stack/suggest` |
| `list-metadata` | `/api/stack/metadata`; `workshop/02` and `03` read the live prompt limit. |
| `vastdb-read` | `workshop/09` |
| Deploy (`deploy-app-no-registry`) | `workshop/07` deploys under the team Ingress host at `/app`. |
| Health check | `workshop/02` preflight; the app's `/health` returns the stack line. |
| `submission` | `workshop/08` fills `SUBMISSION.md`. |
| `ask-cosmos` | Support snippet when a health check fails; no app dependency. |

The workshop runner writes live results to the VM. `SUBMISSION.md` is the event template. Its placeholders predate our deployment.

## Two-minute walkthrough

1. Open the aisle queue. Compare the current clip's light with the line status, which reflects the most serious open ticket.
2. Check the caption for a moving vehicle and a nearby person. If distance is unclear, leave the clip on hold.
3. Review the held clips, mark each decision and select Retrain. Open the shift report to see how the thresholds and review rate changed.

[Full event demo script](docs/DEMO.md)

## Team

Joshua Muellenbach and Bryce McGrath. This personal fork preserves the event code as a snapshot. The [team repository](https://github.com/0-Scribner/Vast-Builders-Challenge-Andon-Factory-Workflow) contains the original development history.

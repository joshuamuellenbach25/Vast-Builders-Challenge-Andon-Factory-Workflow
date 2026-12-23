#!/usr/bin/env python3
"""Score Scribner's near-miss decisions against a person's labels on unseen clips.

Scribner decides each clip from two model outputs: the Cosmos Reason caption and
the YOLO object classes. This script runs the same decision code the live board
runs (scan -> parse_caption -> prior -> gate.decide_one) on clips that were NOT
used to build or tune Scribner, and compares every decision with a human label.

Inputs (see eval/README.md for the exact formats):
  --clips   clips.jsonl, one clip per line:
            {"id": ..., "caption": ..., "object_classes": ..., "camera_id": ..., "kit_id": ...}
  --labels  labels.csv with columns id,label,labeled_by
            label is CLEAR or UNSAFE, labeled_by is the person who watched the clip
  --seen    optional file of clip ids used during the event (one per line).
            Any overlap with --clips stops the run: those clips are not unseen.

Output: a Markdown report on stdout and, with --out, the same numbers as JSON.

    PYTHONPATH=tools/scribner python3 scripts/evaluate_detection.py \
        --clips eval/clips.jsonl --labels eval/labels.csv --seen eval/seen_ids.txt --out eval/result.json
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "scribner"))

# The prior must come from the caption alone, never from a W&B call, so a run is repeatable.
os.environ.pop("WANDB_API_KEY", None)

from gate import DECISION_ALERT, DECISION_CLEAR, DECISION_HOLD, decide_one  # noqa: E402
from inspection import parse_caption  # noqa: E402
from llm import prior_for  # noqa: E402
from scan import _kit_from, _yolo_flags  # noqa: E402

LABELS = ("CLEAR", "UNSAFE")
DECISIONS = (DECISION_CLEAR, DECISION_HOLD, DECISION_ALERT)
# The thresholds the board starts with before any operator label (gate.decide_one defaults).
COLD_START = {"t_pass": 0.18, "t_fail": 0.82}


# ---- reading the inputs ---------------------------------------------------

def read_clips(path: Path) -> List[Dict[str, Any]]:
    clips = []
    for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        clip = json.loads(line)
        if not clip.get("id"):
            raise SystemExit(f"{path}:{number}: clip has no id")
        clips.append(clip)
    return clips


def read_labels(path: Path) -> Dict[str, Dict[str, str]]:
    """Every row needs a CLEAR/UNSAFE label and the name of the person who gave it."""
    labels = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for number, row in enumerate(csv.DictReader(handle), start=2):
            clip_id = (row.get("id") or "").strip()
            label = (row.get("label") or "").strip().upper()
            who = (row.get("labeled_by") or "").strip()
            if label not in LABELS:
                raise SystemExit(f"{path}:{number}: label must be CLEAR or UNSAFE, got {label!r}")
            if not who:
                raise SystemExit(f"{path}:{number}: labeled_by is empty; every label needs the person who watched the clip")
            if clip_id in labels:
                raise SystemExit(f"{path}:{number}: clip {clip_id} is labeled twice")
            labels[clip_id] = {"label": label, "labeled_by": who}
    return labels


def read_seen(path: Path | None) -> set[str]:
    if not path:
        return set()
    return {line.strip() for line in path.read_text("utf-8").splitlines() if line.strip()}


# ---- deciding one clip, the same way scan.py and gate.py do ----------------

def unit_from_clip(clip: Dict[str, Any]) -> Dict[str, Any]:
    camera_id = str(clip.get("camera_id") or "")
    kit_id = clip.get("kit_id") or _kit_from(list(clip.get("tags") or []), str(clip.get("filename") or ""), camera_id)
    inspection = parse_caption(clip.get("caption") or "", kit_id=kit_id)
    yolo_person, yolo_vehicle = _yolo_flags(str(clip.get("object_classes") or "").lower())
    unit = {"id": clip["id"], "kit_id": kit_id, "inspection": inspection, "occlusion": False,
            "yolo_person": yolo_person, "yolo_vehicle": yolo_vehicle}
    unit["prior"] = prior_for(inspection, kit_id or "unknown")
    return unit


def decide(clips: List[Dict[str, Any]], scorer: Dict[str, Any] | None, thresholds: Dict[str, float]) -> Dict[str, str]:
    # audit_fraction=0: the random audit sample changes who reviews a clip, not the decision.
    return {c["id"]: decide_one(unit_from_clip(c), scorer, thresholds, audit_fraction=0.0)["decision"] for c in clips}


# ---- the numbers ----------------------------------------------------------

def score(decisions: Dict[str, str], labels: Dict[str, Dict[str, str]]) -> Dict[str, Any]:
    matrix = {lab: {dec: 0 for dec in DECISIONS} for lab in LABELS}
    for clip_id, decision in decisions.items():
        matrix[labels[clip_id]["label"]][decision] += 1
    unsafe = sum(matrix["UNSAFE"].values())
    clear = sum(matrix["CLEAR"].values())
    alerts = matrix["UNSAFE"][DECISION_ALERT] + matrix["CLEAR"][DECISION_ALERT]
    total = unsafe + clear

    def rate(part: int, whole: int) -> float | None:
        return round(part / whole, 4) if whole else None

    return {
        "clips": total,
        "unsafe_clips": unsafe,
        "clear_clips": clear,
        "matrix": matrix,
        # The red line: an unsafe clip that the board marked CLEAR with no person looking.
        "false_clear": matrix["UNSAFE"][DECISION_CLEAR],
        "false_clear_rate": rate(matrix["UNSAFE"][DECISION_CLEAR], unsafe),
        # Unsafe clips that reach a person (red alert or held for review).
        "unsafe_caught_rate": rate(matrix["UNSAFE"][DECISION_ALERT] + matrix["UNSAFE"][DECISION_HOLD], unsafe),
        "alert_precision": rate(matrix["UNSAFE"][DECISION_ALERT], alerts),
        "hold_rate": rate(matrix["UNSAFE"][DECISION_HOLD] + matrix["CLEAR"][DECISION_HOLD], total),
        "auto_clear_rate_on_clear": rate(matrix["CLEAR"][DECISION_CLEAR], clear),
        "labelers": sorted({labels[c]["labeled_by"] for c in decisions}),
    }


def report(result: Dict[str, Any]) -> str:
    def pct(value):
        return "n/a" if value is None else f"{value * 100:.1f}%"

    m = result["matrix"]
    rows = [f"| {lab} | {m[lab][DECISION_CLEAR]} | {m[lab][DECISION_HOLD]} | {m[lab][DECISION_ALERT]} |" for lab in LABELS]
    return "\n".join([
        f"Clips scored: {result['clips']} ({result['unsafe_clips']} UNSAFE, {result['clear_clips']} CLEAR), "
        f"labeled by {', '.join(result['labelers'])}",
        "",
        "| Human label | AUTO_CLEAR | HOLD | AUTO_ALERT |",
        "|---|---:|---:|---:|",
        *rows,
        "",
        f"- False CLEAR (unsafe clip auto-cleared): {result['false_clear']} ({pct(result['false_clear_rate'])} of unsafe clips)",
        f"- Unsafe clips sent to a person (alert or hold): {pct(result['unsafe_caught_rate'])}",
        f"- Alerts that were unsafe: {pct(result['alert_precision'])}",
        f"- Clips held for review: {pct(result['hold_rate'])}",
        f"- Clear clips auto-cleared: {pct(result['auto_clear_rate_on_clear'])}",
    ])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clips", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--seen", type=Path)
    parser.add_argument("--store", type=Path, help="a Scribner data folder (scorer.json, thresholds.json) after a retrain; "
                        "default: cold start, the caption prior only")
    parser.add_argument("--out", type=Path)
    options = parser.parse_args()

    clips = read_clips(options.clips)
    labels = read_labels(options.labels)
    # 1. Unseen means unseen: no clip from the event or from tuning may be scored.
    overlap = sorted({c["id"] for c in clips} & read_seen(options.seen))
    if overlap:
        raise SystemExit(f"{len(overlap)} clips were used during the event and are not unseen: {overlap[:5]}")
    # 2. Every clip needs a person's label, and every label needs a clip.
    unlabeled = sorted({c["id"] for c in clips} - set(labels))
    unknown = sorted(set(labels) - {c["id"] for c in clips})
    if unlabeled or unknown:
        raise SystemExit(f"labels do not match clips: {len(unlabeled)} clips without a label, {len(unknown)} labels without a clip")
    scorer, thresholds = None, dict(COLD_START)
    if options.store:
        scorer = json.loads((options.store / "scorer.json").read_text("utf-8"))
        thresholds.update(json.loads((options.store / "thresholds.json").read_text("utf-8")))
    # 3. Decide every clip and compare with the labels.
    result = score(decide(clips, scorer, thresholds), labels)
    result["scorer"] = str(options.store) if options.store else "cold start"
    result["thresholds"] = thresholds
    print(report(result))
    if options.out:
        options.out.write_text(json.dumps(result, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()

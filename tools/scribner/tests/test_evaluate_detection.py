"""Checks for scripts/evaluate_detection.py, the unseen-footage scoring harness.

The captions below are made-up test inputs in the caption prompt's format.
They test the arithmetic and the guards, and say nothing about real accuracy.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "evaluate_detection.py"

UNSAFE = ("PERSON: YES; VEHICLE: forklift; MOTION: MOVING; DISTANCE: CLOSE; PATH_CLEAR: NO; NEAR_MISS: YES; "
          "HAZARD: forklift-near-person; UNCLEAR: NONE; CONFIDENCE: HIGH; a worker steps in front of the forklift.")
CLEAR = ("PERSON: NO; VEHICLE: NONE; MOTION: NONE; DISTANCE: NONE; PATH_CLEAR: YES; NEAR_MISS: NO; "
         "HAZARD: NONE; UNCLEAR: NONE; CONFIDENCE: HIGH; the aisle is empty.")


class EvaluateDetectionTests(unittest.TestCase):
    def run_harness(self, clips, labels_csv, seen=None):
        folder = Path(tempfile.mkdtemp(prefix="scribner-eval-"))
        (folder / "clips.jsonl").write_text("\n".join(json.dumps(c) for c in clips) + "\n", "utf-8")
        (folder / "labels.csv").write_text(labels_csv, "utf-8")
        args = [sys.executable, str(SCRIPT), "--clips", str(folder / "clips.jsonl"),
                "--labels", str(folder / "labels.csv"), "--out", str(folder / "result.json")]
        if seen is not None:
            (folder / "seen.txt").write_text("\n".join(seen) + "\n", "utf-8")
            args += ["--seen", str(folder / "seen.txt")]
        done = subprocess.run(args, capture_output=True, text=True)
        result = json.loads((folder / "result.json").read_text("utf-8")) if done.returncode == 0 else None
        return done, result

    def clips(self):
        return [
            {"id": "u1", "caption": UNSAFE, "object_classes": "person, forklift", "camera_id": "sdg_warehouse_cam-2"},
            {"id": "c1", "caption": CLEAR, "object_classes": "", "camera_id": "sdg_warehouse_cam-2"},
        ]

    def test_scores_each_clip_against_its_label(self):
        done, result = self.run_harness(self.clips(), "id,label,labeled_by\nu1,UNSAFE,tester\nc1,CLEAR,tester\n")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(result["clips"], 2)
        self.assertEqual(result["matrix"]["UNSAFE"]["AUTO_ALERT"], 1)
        self.assertEqual(result["false_clear"], 0)
        self.assertEqual(sum(result["matrix"]["CLEAR"].values()), 1)

    def test_a_clip_used_at_the_event_is_refused(self):
        done, _ = self.run_harness(self.clips(), "id,label,labeled_by\nu1,UNSAFE,tester\nc1,CLEAR,tester\n", seen=["c1"])
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("not unseen", done.stderr)

    def test_a_label_needs_the_person_who_gave_it(self):
        done, _ = self.run_harness(self.clips(), "id,label,labeled_by\nu1,UNSAFE,\nc1,CLEAR,tester\n")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("labeled_by is empty", done.stderr)

    def test_every_clip_needs_a_label(self):
        done, _ = self.run_harness(self.clips(), "id,label,labeled_by\nu1,UNSAFE,tester\n")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("without a label", done.stderr)


if __name__ == "__main__":
    unittest.main()

# Detection on unseen footage

`scripts/evaluate_detection.py` scores Scribner's decisions against a person's labels on clips
that were not used to build or tune Scribner. It runs the board's own decision code: the caption
parser, the caption prior and the gate, with the thresholds the board uses before any operator
label (or a retrained model with `--store`). This folder has no result yet: a run needs unseen
clips and human labels.

## What a run needs

1. **Unseen clips.** Footage that was not part of Pack C at the event and was not used to write the
   caption prompt or tune the gate, from a source you have the right to use. Index it in VSS with
   `prompts/warehouse_near_miss_v1.txt`, then save one JSON line per segment in `eval/clips.jsonl`:

   ```json
   {"id": "clip-001", "caption": "PERSON: YES; VEHICLE: forklift; ...", "object_classes": "person, forklift", "camera_id": "sdg_warehouse_cam-2"}
   ```

   `caption` is the segment's Cosmos Reason text (`reasoning_content` in the VSS Explore data) and
   `object_classes` is the YOLO class list from the `videos` detections route.
2. **Human labels.** A person watches every clip and records `CLEAR` or `UNSAFE` in
   `eval/labels.csv`, without looking at Scribner's decision first:

   ```csv
   id,label,labeled_by
   clip-001,UNSAFE,Joshua Muellenbach
   ```
3. **The event clip list.** `eval/seen_ids.txt`, one clip id per line, for every clip used at the
   event. The script stops if any scored clip is on it.

## Run it

```bash
PYTHONPATH=tools/scribner python3 scripts/evaluate_detection.py \
  --clips eval/clips.jsonl --labels eval/labels.csv --seen eval/seen_ids.txt --out eval/result.json
```

The report gives the decision-by-label table, false CLEARs (an unsafe clip cleared with no person
looking, the red line), the share of unsafe clips sent to a person, alert precision and hold rate.

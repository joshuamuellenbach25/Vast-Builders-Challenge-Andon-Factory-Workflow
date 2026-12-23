#!/usr/bin/env bash
# Attack Scribner against the official Builders Stack clone, then poka-yoke tests.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="$ROOT/.venv/bin/python"
[[ -x "$PYTHON" ]] || PYTHON=python3
DIR="${BUILDERS_CHALLENGE_DIR:-/tmp/vast-builders-challenge}"
# The challenge repo kept changing after the event. Check out the commit the
# lock file was extracted from, so the contract tests compare like with like.
PIN="$("$PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1]))["extracted_commit"])' "$ROOT/tools/scribner/builders_stack_lock.json")"
if [[ ! -f "$DIR/config.example" ]]; then
  git clone --quiet https://github.com/vast-data/vast-builders-challenge.git "$DIR"
  git -C "$DIR" checkout --quiet "$PIN"
fi
export BUILDERS_CHALLENGE_DIR="$DIR"
export PYTHONPATH="$ROOT/tools/scribner"
"$PYTHON" "$ROOT/scripts/extract_builders_stack.py"
"$PYTHON" -m unittest discover -s "$ROOT/tools/scribner/tests" -v

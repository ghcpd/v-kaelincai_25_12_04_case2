#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PRE_DIR="$ROOT/issue_project"
POST_DIR="$ROOT/raptor-secondary"
RESULTS_DIR="$ROOT/raptor-secondary/Shared/results"
mkdir -p "$RESULTS_DIR"

python - <<'PYCODE'
import json, subprocess, sys, os
from pathlib import Path

root = Path(__file__).resolve().parents[1]
pre_dir = root / 'issue_project'
post_dir = root / 'raptor-secondary'
results_dir = post_dir / 'Shared' / 'results'
results_dir.mkdir(parents=True, exist_ok=True)


def run_pytest(cwd: Path):
    try:
        proc = subprocess.run([sys.executable, '-m', 'pytest', '-q'], cwd=cwd, capture_output=True, text=True)
        out = proc.stdout + proc.stderr
        return proc.returncode, out
    except FileNotFoundError as ex:
        return 127, str(ex)

pre_code, pre_out = run_pytest(pre_dir)
pre_result = {"exit_code": pre_code, "output": pre_out.splitlines()[-20:]}
(pre_result_path := results_dir / 'results_pre.json').write_text(json.dumps(pre_result, indent=2))

post_code, post_out = run_pytest(post_dir)
post_result = {"exit_code": post_code, "output": post_out.splitlines()[-20:]}
(post_result_path := results_dir / 'results_post_raw.json').write_text(json.dumps(post_result, indent=2))

print(f"Pre results -> {pre_result_path}")
print(f"Post results (raw) -> {post_result_path}")
PYCODE

# Copy structured post results if produced
if [[ -f "$POST_DIR/results/results_post.json" ]]; then
  cp "$POST_DIR/results/results_post.json" "$RESULTS_DIR/"
fi

#!/usr/bin/env bash
set -e
mkdir -p results
pytest ../issue_project/tests -q --disable-warnings --maxfail=1 > results/results_pre.txt || true
pytest -q --disable-warnings --maxfail=1 > results/results_post.txt || true
# Basic aggregate
python - <<'PY'
import json,sys
from pathlib import Path
pre = Path('results/results_pre.txt').read_text()
post = Path('results/results_post.txt').read_text()
agg = {'pre': pre[:2000], 'post': post[:2000]}
Path('results/aggregated_metrics.json').write_text(json.dumps(agg, indent=2))
print('Wrote results/aggregated_metrics.json')
PY

#!/usr/bin/env bash
set -euo pipefail

echo "Running v2 PoC tests (pytest)"
pytest -q --maxfail=1 tests/ | tee results_post.txt || true

echo "Done"

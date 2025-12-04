#!/usr/bin/env bash
# Run pytest and capture outputs; then run the outbox processor to produce results
mkdir -p results logs
python -m pytest -q --maxfail=1 --disable-warnings | tee results/pytest_output.txt || true
python -c "from src.processor import process_once, dump_results; process_once(); dump_results()"
echo "Done: tests and processing results written to results/"

#!/usr/bin/env bash
# High level runner: run unit/integration tests and capture artifacts
./run_tests.sh
mkdir -p results logs
cp tests/log_post.txt logs/ || true
echo "Run complete"
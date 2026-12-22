#!/bin/sh
# Prototype runner: tests first, then decisions + measurements + case export (outputs in test/sim/out/, cases in test/smothe_cases.json).
cd "$(dirname "$0")" || exit 1
conda run -n m4l-dev python -m pytest -q . || exit 1
conda run -n m4l-dev python smothe_sim.py "${1:-all}"

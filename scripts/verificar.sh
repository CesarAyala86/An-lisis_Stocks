#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 scripts/validar_analisis.py --git
python3 -m unittest discover -s app/tests
git diff --check
git diff --cached --check

#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 scripts/validar_analisis.py --git
git diff --check
git diff --cached --check

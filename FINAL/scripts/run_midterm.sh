#!/usr/bin/env bash
# One command for the midterm bar: build (first time), run LTE vs NR at (20, 5), analyse.
#   bash scripts/run_midterm.sh                       # seed 1 only (~4 min after the build)
#   SEEDS="1 2 3 4 5" bash scripts/run_midterm.sh     # what is in results/p2/baseline
#   PLAN=diag SEEDS="1 2 3 4 5" bash scripts/run_midterm.sh   # -> results/p2/diag
#   PLAN=p1 bash scripts/run_midterm.sh               # P1 logging check -> results/p1
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export NS3_DIR="${NS3_DIR:-$REPO/ns-3.48}"
PLAN="${PLAN:-p2}"
SEEDS="${SEEDS:-1}"
JOBS="${JOBS:-$(( $(nproc) > 1 ? $(nproc) / 2 : 1 ))}"

python3 -c "import numpy, pandas, matplotlib" 2>/dev/null || {
  echo "Missing Python packages: sudo apt install python3-pandas python3-matplotlib python3-scipy" >&2
  exit 1; }
compgen -G "$NS3_DIR/build/scratch/*p6-iot*" > /dev/null || bash "$REPO/scripts/setup.sh"

OUT="$(python3 "$REPO/scripts/run.py" --plan "$PLAN" --print-dir)"
python3 "$REPO/scripts/run.py" --plan "$PLAN" --seeds $SEEDS --jobs "$JOBS"
if [[ "$PLAN" == "p1" ]]; then
  python3 "$REPO/scripts/check_p1.py" --results "$OUT"
else
  python3 "$REPO/scripts/analyse.py" --results "$OUT"
fi

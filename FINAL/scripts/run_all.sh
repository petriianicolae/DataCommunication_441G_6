#!/usr/bin/env bash
# One command for the final result: build (first time), run the core matrix of the brief
# (55 runs), compute the KPIs with 95 % confidence intervals and draw every plot.
#
#   bash scripts/run_all.sh                  # core matrix, seeds 1-5
#   SEEDS="1" bash scripts/run_all.sh        # quick pass with one seed (no confidence intervals)
#   EXT=1 bash scripts/run_all.sh            # + NR as-is reference, video-downlink check, extensions C and A
#   JOBS=3 bash scripts/run_all.sh           # simulations in parallel (default: half the cores)
#
# Runs that already have results are skipped, so the command can be interrupted and repeated.
# Run time (sum over runs on a 2-core 2.1 GHz VM, see docs/FINAL.md section 9): core about 2.2 h,
# with EXT=1 about 5.1 h; divide by JOBS for the wall-clock time.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export NS3_DIR="${NS3_DIR:-$REPO/ns-3.48}"
SEEDS="${SEEDS:-1 2 3 4 5}"
JOBS="${JOBS:-$(( $(nproc) > 1 ? $(nproc) / 2 : 1 ))}"
R="$REPO/results"
run() { python3 "$REPO/scripts/run.py" --plan "$1" --seeds $SEEDS --jobs "$JOBS"; }
analyse() { python3 "$REPO/scripts/analyse.py" "$@" > /dev/null; echo "analysed: $2"; }

python3 -c "import numpy, pandas, matplotlib" 2>/dev/null || {
  echo "Missing Python packages: sudo apt install python3-pandas python3-matplotlib python3-scipy" >&2
  exit 1; }
compgen -G "$NS3_DIR/build/scratch/*p6-iot*" > /dev/null || bash "$REPO/scripts/setup.sh"

# ---- core matrix (brief): 30 + 15 + 10 = 55 runs with 5 seeds
run load
run sweeps
run handover
if [[ -n "${EXT:-}" ]]; then
  run load-asis                                                       # (20, 5), all seeds
  python3 "$REPO/scripts/run.py" --plan load-asis-hi --jobs "$JOBS"   # (50, 10), (100, 10): seed 1
  run load-videodl
  run extc
  run exta
fi

# ---- KPIs, confidence intervals, plots
analyse --results "$R/p3/load"
analyse --results "$R/p3/sweeps" "$R/p3/load" --out "$R/p3/sweeps" --loads 50,10
analyse --results "$R/p4/handover"
if [[ -d "$R/p3/videodl" ]]; then
  analyse --results "$R/p3/videodl"
fi
if [[ -d "$R/ext/c-mu2" ]]; then
  analyse --results "$R/ext/c-mu2" "$R/p3/load" --out "$R/ext/c-mu2" --loads 20,5 50,10
fi
if [[ -d "$R/ext/a-handover" ]]; then
  analyse --results "$R/ext/a-handover"
fi
python3 "$REPO/scripts/report_tables.py"
echo "Done. Tables: results/*/*/kpi_summary.md and results/final_tables.md; plots: results/*/*/plots/"

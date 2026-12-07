#!/usr/bin/env bash
# Pack the per-run files of results folders into raw.tar.gz (what the repository ships;
# scripts/analyse.py unpacks it into raw/, which is git-ignored). Folders with more than
# 40 runs are split into raw.tar.gz, raw-2.tar.gz, ... to keep every file below 25 MB.
#   bash scripts/pack_results.sh results/p3/load results/p3/sweeps ...
# Runs already packed are kept; a newly simulated run replaces the packed run with the same name.
set -euo pipefail
PER=40
for d in "$@"; do
  [[ -d "$d" ]] || { echo "skip $d (not a folder)"; continue; }
  mkdir -p "$d/raw"
  if compgen -G "$d/raw*.tar.gz" > /dev/null && ! compgen -G "$d/raw/*_meta.csv" > /dev/null; then
    for t in "$d"/raw*.tar.gz; do tar -xzf "$t" -C "$d/raw"; done
  fi
  if compgen -G "$d/*_seed*_*" > /dev/null; then mv "$d"/*_seed*_* "$d/raw/"; fi
  rm -f "$d"/raw*.tar.gz
  mapfile -t tags < <(cd "$d/raw" && ls *_meta.csv | sed 's/_meta.csv$//' | sort)
  part=1
  for ((i = 0; i < ${#tags[@]}; i += PER)); do
    name="raw.tar.gz"; [[ $part -gt 1 ]] && name="raw-$part.tar.gz"
    (cd "$d/raw" && for t in "${tags[@]:i:PER}"; do ls "${t}"_*; done | tar -czf "../$name" -T -)
    part=$((part + 1))
  done
  if [[ -d "$d/logs" ]]; then
    tar -czf "$d/logs.tar.gz" -C "$d" logs && rm -r "$d/logs"
  fi
  echo "$d: ${#tags[@]} runs in $(ls "$d"/raw*.tar.gz | wc -l) archive(s), $(du -ch "$d"/raw*.tar.gz | tail -1 | cut -f1)"
done

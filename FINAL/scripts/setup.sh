#!/usr/bin/env bash
# Fetch ns-3.48 and 5G-LENA (nr) v5.1 from their official repositories, verify the
# exact release commits, link our scenario into scratch/, configure and build.
#
#   usage: bash scripts/setup.sh              # ns-3 goes to ./ns-3.48 (not in git)
#          NS3_DIR=/opt/ns-3.48 bash scripts/setup.sh
#          DEMOS=1 bash scripts/setup.sh      # also build cttc-nr-demo and lena-simple-epc (P0)
#
# Requirements: git, CMake >= 3.13, g++ >= 11 (C++20), Python 3, ~4 GB disk.
# Do NOT run with sudo.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NS3="${NS3_DIR:-$REPO/ns-3.48}"
JOBS="${JOBS:-$(nproc)}"

# Official sources and the commits the releases point to (checked below).
NS3_URL="${NS3_URL:-https://gitlab.com/nsnam/ns-3-dev.git}"
NS3_MIRROR="https://github.com/nsnam/ns-3-dev-git.git"   # official GitHub mirror (fallback)
NS3_TAG="ns-3.48"
NS3_COMMIT="d2add90b452d600cfb4859baed8e9ea633519447"
NR_URL="${NR_URL:-https://gitlab.com/cttc-lena/nr.git}"
NR_TAG="v5.1"
NR_COMMIT="cedceadda17392c90587fb9400eb9b1f8c236713"

if [[ $EUID -eq 0 && -z "${ALLOW_ROOT:-}" ]]; then
  echo "Do not run this with sudo (the build would be owned by root)." >&2
  exit 1
fi

verify() {  # dir expected_commit name
  local got
  got="$(git -C "$1" rev-parse HEAD)"
  if [[ "$got" != "$2" ]]; then
    echo "ERROR: $3 in $1 is at $got, expected $2" >&2
    exit 1
  fi
  echo "OK: $3 at $got"
}

if [[ ! -d "$NS3/.git" ]]; then
  echo "Cloning $NS3_TAG ..."
  git clone --depth 1 --branch "$NS3_TAG" "$NS3_URL" "$NS3" \
    || git clone --depth 1 --branch "$NS3_TAG" "$NS3_MIRROR" "$NS3"
fi
verify "$NS3" "$NS3_COMMIT" "ns-3 ($NS3_TAG)"

if [[ ! -d "$NS3/contrib/nr/.git" ]]; then
  echo "Cloning 5G-LENA nr $NR_TAG ..."
  git clone --depth 1 --branch "$NR_TAG" "$NR_URL" "$NS3/contrib/nr"
fi
verify "$NS3/contrib/nr" "$NR_COMMIT" "5G-LENA nr ($NR_TAG)"

# Our scenario: a symlink, so edits in sim/ are picked up by the next build.
ln -sf "$REPO/sim/p6-iot.cc" "$NS3/scratch/p6-iot.cc"

cd "$NS3"
# Configure on the first run, and again when the P0 demos are asked for but examples are off.
need_configure=""
[[ -f cmake-cache/CMakeCache.txt ]] || need_configure=1
if [[ -n "${DEMOS:-}" ]] && ! grep -qs "NS3_EXAMPLES:BOOL=ON" cmake-cache/CMakeCache.txt; then
  need_configure=1
fi
if [[ -n "$need_configure" ]]; then
  # optimized: no asserts/logging, several times faster simulations (use -d default to debug)
  extra=""
  [[ -n "${DEMOS:-}" ]] && extra="--enable-examples"
  python3 ns3 configure -d optimized --disable-werror $extra \
    --enable-modules="lte;nr;flow-monitor;applications;point-to-point;buildings;stats"
fi
python3 ns3 build -j "$JOBS" p6-iot
if [[ -n "${DEMOS:-}" ]]; then
  python3 ns3 build -j "$JOBS" cttc-nr-demo lena-simple-epc
fi
python3 ns3 run --no-build "p6-iot --mode=channelcheck" | tail -n 1
echo "Ready: ns-3 $(cat VERSION) + nr $NR_TAG, scenario p6-iot built."

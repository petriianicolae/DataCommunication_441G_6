#!/usr/bin/env python3
"""Run a set of p6-iot simulations in parallel.

usage: python3 scripts/run.py --plan load [--seeds 1 2 3 4 5] [--jobs 2] [--out DIR]
       python3 scripts/run.py --plan p1              # logging check (seed 1)
       python3 scripts/run.py --plan demo            # one LTE + one NR run, 10 s (live demo)
       python3 scripts/run.py --plan diag --print-dir   # where a plan writes its results

Results go to results/<phase>/... (PLAN_DIRS below): P1 evidence in results/p1, the P2 baseline
in results/p2/baseline and everything that explains or sizes it in results/p2/<plan>, the core
matrix in results/p3 (static) and results/p4 (handover), the extensions in results/ext.

Core matrix of the brief (55 runs with seeds 1-5):
  load      {(20,5), (50,10), (100,10)} x {LTE, NR}                       30 runs
  sweeps    NR one-factor sweeps at (50,10): mu = 0, 40 MHz, round-robin   15 runs
  handover  mobility scenario, default A3 (3 dB, 160 ms), LTE vs NR        10 runs
Reference and extensions (not part of the 55):
  load-asis     NR with the 5G-LENA defaults at (20,5) (reference for the two corrections) ...
  load-asis-hi  ... and at (50,10) and (100,10), seed 1 only (indicative)
  load-videodl  the three load points with the video in the downlink, both RATs
  extc      extension C: NR numerology 2 at (20,5) and (50,10)
  exta      extension A: A3 hysteresis {1, 3} dB x time-to-trigger {80, 160} ms,
            vehicular (15 m/s) and pedestrian (1.5 m/s), both RATs

Plans (all at the scenario defaults unless stated; one entry = one configuration,
run for every seed; default seeds: 1-5, or seed 1 for p1, iso, sizing and demo):
  p1      P1 logging check: LTE and NR with the mobility scenario (15 static UEs + 10 moving
          across two cell borders), so one run shows every log: per-packet CSVs of the common
          application layer, FlowMonitor -> CSV, attachment and handover events
  p2      midterm bar: LTE vs NR at (20 sensors, 5 video); NR both with the 5G-LENA
          defaults ("asis") and with the model artefacts corrected ("fixed")
  diag    NR "ladder": start from an NR carrier configured like the LTE one
          (same UL frequency, 20 MHz, 15 kHz SCS, every slot can carry UL) and change
          one factor at a time until the NR baseline is reached; plus the BSR-timer
          correction alone, an UL-heavy TDD pattern and video in the downlink
  sizing  run time / memory at the larger load points (50, 10) and (100, 10)
  iso     a single sensor UE alone in the network (seed 1 is enough: deterministic):
          access + processing latency of each RAT/configuration, with the MAC timeline
"""
import argparse
import glob

import flowmon_to_csv
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ALL_F = "F|F|F|F|F|F|F|F|F|F|"
DDDFU = "DL|DL|DL|F|UL|DL|DL|DL|F|UL|"
DFUUU = "DL|F|UL|UL|UL|DL|F|UL|UL|UL|"

# Corrections of 5G-LENA model artefacts / LTE-NR model asymmetries (see docs/AUDIT.md):
#  rlcBsrTimerMs=1  NR RLC re-reports its buffer after 1 ms (LENA's LTE UE reports every 1 ms);
#                   with the 10 ms default a 2-byte segment left over after the SR "bootstrap"
#                   grant waits 10 ms + a new SR cycle (+15 ms on every sensor packet)
#  nrUlAmc=shannon  NR UL link adaptation with the same rule LENA uses for the LTE UL
#                   (Shannon gap, BER 5e-5) instead of the 10 % BLER error-model rule
FIXED = dict(rlcBsrTimerMs=1, nrUlAmc="shannon")
# "LTE-like" NR carrier: LTE band-1 UL frequency, 20 MHz, mu = 0, every slot can carry UL
LTELIKE = dict(FIXED, nrFrequency=1.95e9, nrBandwidthMhz=20, numerology=0, tddPattern=ALL_F)

LOADS = ((20, 5), (50, 10), (100, 10))
MOB = dict(scenario="mobility")

PLANS = {
    "p1": [
        ("lte", "p1log", dict(scenario="mobility")),
        ("nr", "p1log", dict(FIXED, scenario="mobility")),
    ],
    "p2": [
        ("lte", "base", {}),
        ("nr", "asis", {}),        # 5G-LENA defaults: what the previous repository measured
        ("nr", "fixed", FIXED),    # model artefacts corrected: the NR baseline
    ],
    "diag": [
        ("nr", "fixbsr", dict(rlcBsrTimerMs=1)),          # only the BSR-timer correction
        ("nr", "L0-ltelike", LTELIKE),
        ("nr", "L1-mu1", dict(LTELIKE, numerology=1)),
        ("nr", "L2-100MHz", dict(LTELIKE, numerology=1, nrBandwidthMhz=100)),
        ("nr", "L3-3p5GHz", dict(LTELIKE, numerology=1, nrBandwidthMhz=100, nrFrequency=3.5e9)),
        # L4 = L3 + TDD DDDFU = "fixed" of the p2 plan
        ("nr", "fixed-ulheavy", dict(FIXED, tddPattern=DFUUU)),
        ("lte", "videodl", dict(videoDir="dl")),
        ("nr", "fixed-videodl", dict(FIXED, videoDir="dl")),
    ],
    "sizing": [
        (rat, var, dict(kw, nSensors=ns, nVideo=nv))
        for ns, nv in ((50, 10), (100, 10))
        for rat, var, kw in (("lte", "base", {}), ("nr", "asis", {}), ("nr", "fixed", FIXED))
    ],
    # one sensor UE, nothing else in the network: pure access + processing latency
    "iso": [
        (rat, var, dict(kw, nSensors=1, nVideo=0, macTrace="true"))
        for rat, var, kw in (
            ("lte", "iso", {}),
            ("nr", "iso-asis", {}),
            ("nr", "iso-fixed", FIXED),
            ("nr", "iso-fixed-allF", dict(FIXED, tddPattern=ALL_F)),
            ("nr", "iso-fixed-mu0", dict(FIXED, numerology=0)),
            ("nr", "iso-fixed-mu2", dict(FIXED, numerology=2)),
            ("nr", "iso-ltelike-asis", dict(LTELIKE, rlcBsrTimerMs=-1, nrUlAmc="errormodel")),
            ("nr", "iso-ltelike-fixed", LTELIKE),
        )
    ],
    # P3 core matrix, load: 3 load points x {LTE, NR}. NR = the corrected baseline ("fixed").
    "load": [
        (rat, var, dict(kw, nSensors=ns, nVideo=nv))
        for ns, nv in LOADS
        for rat, var, kw in (("lte", "base", {}), ("nr", "fixed", FIXED))
    ],
    # reference, not in the brief: NR with the 5G-LENA defaults at the same load points
    "load-asis": [("nr", "asis", {})],
    "load-asis-hi": [("nr", "asis", dict(nSensors=ns, nVideo=nv)) for ns, nv in LOADS[1:]],  # seed 1
    # check, not in the brief: the same load points with the video in the downlink, so the uplink
    # carries only the sensors (separates RAN capacity from the 5G-LENA uplink MAC model)
    "load-videodl": [
        (rat, var, dict(kw, nSensors=ns, nVideo=nv, videoDir="dl"))
        for ns, nv in LOADS
        for rat, var, kw in (("lte", "videodl", {}), ("nr", "fixed-videodl", FIXED))
    ],
    # P3 core matrix, NR one-factor sweeps at (50, 10); the reference point is "fixed" of "load"
    "sweeps": [
        ("nr", "fixed-mu0", dict(FIXED, nSensors=50, nVideo=10, numerology=0)),
        ("nr", "fixed-40MHz", dict(FIXED, nSensors=50, nVideo=10, nrBandwidthMhz=40)),
        ("nr", "fixed-rr", dict(FIXED, nSensors=50, nVideo=10, scheduler="rr")),
    ],
    # P4 core matrix, handover: 10 vehicular UEs (5 sensors + 5 cameras) drive at 15 m/s across
    # two cell borders, A3 handover (3 dB, 160 ms); the other 15 sensors are static
    "handover": [
        ("lte", "mob", MOB),
        ("nr", "mob", dict(FIXED, **MOB)),
    ],
    # Extension C: numerology 2 (60 kHz, 0.25 ms slots) for latency
    "extc": [
        ("nr", "fixed-mu2", dict(FIXED, nSensors=ns, nVideo=nv, numerology=2))
        for ns, nv in ((20, 5), (50, 10))
    ],
    # Extension A: A3 hysteresis x time-to-trigger, vehicular and pedestrian, both RATs.
    # Pedestrians (1.5 m/s) walk 54 m in a run, so they start just west of the first cell border.
    "exta": [
        (rat, f"{who}-h{h}-t{ttt}", dict(kw, hysteresis=h, ttt=ttt, **mob))
        for who, mob in (("veh", MOB), ("ped", dict(MOB, ueSpeed=1.5, routeStartX=140, routeSpacing=2)))
        for h in (1, 3)
        for ttt in (80, 160)
        for rat, kw in (("lte", {}), ("nr", FIXED))
    ],
    "demo": [  # the baseline path end to end at the smallest scale; 10 s window to keep it short
        ("lte", "base", dict(simTime=10)),
        ("nr", "fixed", dict(FIXED, simTime=10)),
    ],
}


# where each plan writes its results (relative to results/)
PLAN_DIRS = {
    "p1": "p1",
    "p2": "p2/baseline",
    "diag": "p2/diag",
    "iso": "p2/iso",
    "sizing": "p2/sizing",
    "demo": "p2/demo",
    "load": "p3/load",
    "load-asis": "p3/load",
    "load-asis-hi": "p3/load",
    "load-videodl": "p3/videodl",
    "sweeps": "p3/sweeps",
    "handover": "p4/handover",
    "extc": "ext/c-mu2",
    "exta": "ext/a-handover",
}
ONE_SEED = {"p1", "iso", "sizing", "demo", "load-asis-hi"}


def plan_dir(plan):
    return os.path.join(REPO, "results", PLAN_DIRS[plan])


def find_binary(ns3):
    c = sorted(glob.glob(os.path.join(ns3, "build", "scratch", "*p6-iot*")))
    c = [x for x in c if os.access(x, os.X_OK) and not x.endswith(".o")]
    if not c:
        sys.exit(f"p6-iot binary not found under {ns3}/build/scratch: run scripts/setup.sh first")
    return c[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True, choices=sorted(PLANS))
    ap.add_argument("--seeds", type=int, nargs="+", default=None)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--out", default=None)
    ap.add_argument("--ns3", default=os.environ.get("NS3_DIR", os.path.join(REPO, "ns-3.48")))
    ap.add_argument("--only", default=None, help="run only entries whose variant contains this")
    ap.add_argument("--force", action="store_true", help="re-run even if results exist")
    ap.add_argument("--print-dir", action="store_true", help="print the plan's results folder and exit")
    a = ap.parse_args()
    out = os.path.abspath(a.out or plan_dir(a.plan))
    if a.print_dir:
        print(out)
        return
    if a.seeds is None:
        a.seeds = [1] if a.plan in ONE_SEED else [1, 2, 3, 4, 5]
    os.makedirs(os.path.join(out, "logs"), exist_ok=True)
    binary = find_binary(a.ns3)

    # runs that already have results: loose in the folder, unpacked in raw/, or packed in raw*.tar.gz
    done = {os.path.basename(m) for d in (out, os.path.join(out, "raw"))
            for m in glob.glob(os.path.join(d, "*_meta.csv"))}
    for packed in glob.glob(os.path.join(out, "raw*.tar.gz")):
        import tarfile
        with tarfile.open(packed) as t:
            done |= {os.path.basename(n) for n in t.getnames() if n.endswith("_meta.csv")}

    jobs = []
    for seed in a.seeds:
        for rat, variant, kw in PLANS[a.plan]:
            if a.only and a.only not in variant:
                continue
            args = dict(nSensors=20, nVideo=5)
            args.update(kw)
            args.update(rat=rat, variant=variant, seed=seed, outputDir=out)
            tag = f"{rat}_{variant}_s{args['nSensors']}_v{args['nVideo']}_seed{seed}"
            if not a.force and (tag + "_meta.csv") in done:
                print(f"skip {tag} (done)")
                continue
            jobs.append((tag, [binary] + [f"--{k}={v}" for k, v in args.items()]))

    def run(job):
        tag, cmd = job
        t0 = time.time()
        # run from the ns-3 root so relative paths behave as with "./ns3 run"
        with open(os.path.join(out, "logs", tag + ".log"), "w") as log:
            log.write(" ".join(cmd) + "\n")
            log.flush()
            rc = subprocess.call(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=a.ns3)
        xml = os.path.join(out, tag + "_flowmon.xml")
        if rc == 0 and os.path.exists(xml):
            flowmon_to_csv.convert(xml)  # FlowMonitor -> CSV (P1 deliverable)
        print(f"[{time.strftime('%H:%M:%S')}] {tag}: rc={rc} {time.time() - t0:.0f} s", flush=True)
        return rc

    print(f"{len(jobs)} runs, {a.jobs} in parallel -> {out}", flush=True)
    with ThreadPoolExecutor(a.jobs) as ex:
        rcs = list(ex.map(run, jobs))
    if any(rcs):
        sys.exit(f"{sum(1 for r in rcs if r)} runs failed (see {out}/logs)")


if __name__ == "__main__":
    main()

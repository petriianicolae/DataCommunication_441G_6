#!/usr/bin/env python3
"""Tables of the final report, generated from the kpi_points.csv files (never typed by hand).

usage: python3 scripts/report_tables.py

Reads   results/p3/load, results/p3/sweeps, results/p3/videodl, results/p4/handover, results/ext/c-mu2,
        results/ext/a-handover (whichever exist; run scripts/analyse.py on them first)
Writes  results/final_tables.md
        and replaces the text between <!-- BEGIN:name --> and <!-- END:name --> in docs/FINAL.md

Every cell is the mean over the seeds ± the half-width of the 95 % confidence interval
(Student t), exactly as in kpi_points.csv.
"""
import math
import os
import re

import pandas as pd

from analyse import SUMMARY

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(REPO, "results")
NAMES = {k: (name, nd) for k, name, nd in SUMMARY}
NAMES.update({
    "video_goodput_min_ue_mbps": ("Video goodput, worst camera (Mbit/s)", 3),
    "sensor_ul_mcs_mean": ("Sensor UL MCS (mean)", 1),
    "video_ul_mcs_mean": ("Video UL MCS (mean)", 1),
    "video_retx_per_tb": ("Video HARQ retransmissions per TB", 2),
})

SANITY = ["sensor_offered_pps", "sensor_offered_kbps", "video_offered_mbps", "sensor_samples", "video_samples"]
STATIC = ["sensor_lat_mean_ms", "sensor_lat_p50_ms", "sensor_lat_p95_ms", "sensor_lat_p99_ms",
          "sensor_jitter_ms", "sensor_pdr_pct", "sensor_pdr_min_flow_pct", "video_goodput_mbps_per_ue",
          "video_goodput_min_ue_mbps", "video_loss_pct", "video_stall_frac", "video_lat_p50_ms",
          "video_lat_p95_ms", "cell_tput_total_mbps", "video_jain", "video_ul_bler_pct",
          "video_harq_dropped_per_1k_tb", "rlf"]
HO = ["ho_count", "ho_per_mobile_ue", "ho_pingpong", "ho_failures", "rlf", "ho_exec_ms",
      "ho_samples_video", "ho_interruption_video_mean_ms", "ho_interruption_video_max_ms",
      "video_gap_p99_no_ho_ms", "ho_interruption_sensor_mean_ms", "mobile_sensor_samples",
      "mobile_sensor_lat_mean_ms", "mobile_sensor_lat_p50_ms", "mobile_sensor_lat_p95_ms",
      "mobile_sensor_pdr_pct", "static_sensor_lat_p50_ms", "static_sensor_lat_p95_ms",
      "static_sensor_pdr_pct", "mobile_video_loss_pct", "ho_near_time_frac", "ho_loss_near_pct",
      "ho_loss_away_pct"]


def load(sub):
    path = os.path.join(RES, sub, "kpi_points.csv")
    return pd.read_csv(path) if os.path.exists(path) else None


def pick(pts, rat, variant, ns=None, nv=None):
    if pts is None:
        return None
    m = pts[(pts.rat == rat) & (pts.variant == variant)]
    if ns is not None:
        m = m[(m.n_sensors == ns) & (m.n_video == nv)]
    return m.iloc[0] if len(m) else None


def cell(row, k, nd):
    if row is None or k not in row or (isinstance(row[k], float) and math.isnan(row[k])):
        return "n/a"
    v, c = row[k], row.get(k + "_ci95", float("nan"))
    if k.endswith("loss_pct") and 0 <= v < 0.005:
        return "< 0.01"
    if row.n_seeds > 1 and not math.isnan(c):
        return f"{v:.{nd}f} ± {c:.{nd}f}"
    return f"{v:.{nd}f}"


def table(cols, kpis):
    """cols: [(header, kpi_points row or None)]; rows of None are dropped"""
    cols = [(h, r) for h, r in cols if r is not None]
    if not cols:
        return "_not run_\n"
    out = ["| KPI | " + " | ".join(h for h, _ in cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for k in kpis:
        name, nd = NAMES[k]
        cells = [cell(r, k, nd) for _, r in cols]
        if all(c == "n/a" for c in cells):
            continue
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    seeds = sorted({int(r.n_seeds) for _, r in cols})
    out.append("")
    out.append("Seeds per column: " + ", ".join(f"{h}: {int(r.n_seeds)}" for h, r in cols)
               if len(seeds) > 1 else f"{seeds[0]} seeds per column.")
    return "\n".join(out) + "\n"


def main():
    t = {}
    ld, sw, ho = load("p3/load"), load("p3/sweeps"), load("p4/handover")
    xc, xa = load("ext/c-mu2"), load("ext/a-handover")
    for ns, nv in ((20, 5), (50, 10), (100, 10)):
        t[f"load_{ns}_{nv}"] = table(
            [("LTE", pick(ld, "lte", "base", ns, nv)), ("**NR**", pick(ld, "nr", "fixed", ns, nv)),
             ("NR as-is (reference)", pick(ld, "nr", "asis", ns, nv))], SANITY + STATIC)
    t["sweeps"] = table(
        [("LTE", pick(sw, "lte", "base", 50, 10)), ("NR baseline (μ = 1, 100 MHz, PF)", pick(sw, "nr", "fixed", 50, 10)),
         ("NR μ = 0", pick(sw, "nr", "fixed-mu0", 50, 10)), ("NR 40 MHz", pick(sw, "nr", "fixed-40MHz", 50, 10)),
         ("NR round-robin", pick(sw, "nr", "fixed-rr", 50, 10))], SANITY[3:] + STATIC)
    dl = load("p3/videodl")
    t["videodl"] = table(
        [(f"{lab} ({ns}, {nv})", pick(dl, rat, var, ns, nv)) for ns, nv in ((20, 5), (50, 10), (100, 10))
         for rat, var, lab in (("lte", "videodl", "LTE"), ("nr", "fixed-videodl", "NR"))],
        ["sensor_samples", "video_samples", "sensor_lat_p50_ms", "sensor_lat_p95_ms", "sensor_pdr_pct",
         "video_goodput_mbps_per_ue", "video_loss_pct", "video_stall_frac", "video_lat_p50_ms",
         "video_lat_p95_ms", "cell_tput_total_mbps"])
    t["handover"] = table([("LTE", pick(ho, "lte", "mob")), ("NR", pick(ho, "nr", "mob"))], HO)
    for ns, nv in ((20, 5), (50, 10)):
        t[f"mu2_{ns}_{nv}"] = table(
            [("LTE", pick(xc, "lte", "base", ns, nv)), ("NR μ = 1", pick(xc, "nr", "fixed", ns, nv)),
             ("NR μ = 2", pick(xc, "nr", "fixed-mu2", ns, nv))], SANITY[3:] + STATIC)
    short = ["ho_count", "ho_pingpong", "rlf", "ho_failures", "ho_interruption_video_mean_ms",
             "ho_interruption_video_max_ms", "mobile_sensor_lat_p95_ms", "mobile_sensor_pdr_pct",
             "mobile_video_loss_pct", "ho_loss_near_pct", "ho_loss_away_pct"]
    for who in ("veh", "ped"):
        t[f"exta_{who}"] = table(
            [(f"{rat.upper()} {h} dB / {ttt} ms", pick(xa, rat, f"{who}-h{h}-t{ttt}"))
             for rat in ("lte", "nr") for h in (1, 3) for ttt in (80, 160)], short)
    # run time: mean per run and the sum over all runs of each results folder
    rows = []
    for sub, label in (("p3/load", "Load matrix (incl. NR as-is reference)"), ("p3/sweeps", "NR sweeps"),
                       ("p4/handover", "Handover"), ("p3/videodl", "Video-downlink check"), ("ext/c-mu2", "Extension C"), ("ext/a-handover", "Extension A")):
        path = os.path.join(RES, sub, "kpi_runs.csv")
        if not os.path.exists(path):
            continue
        runs = pd.read_csv(path)
        if sub == "p3/sweeps":
            runs = runs[runs.variant.str.startswith("fixed-")]
        if sub == "ext/c-mu2":
            runs = runs[runs.variant == "fixed-mu2"]
        for (rat, var, ns, nv), g in runs.groupby(["rat", "variant", "n_sensors", "n_video"], sort=False):
            core = sub in ("p3/sweeps", "p4/handover") or (sub == "p3/load" and var in ("base", "fixed"))
            rows.append((label, f"{rat.upper()} {var}", f"({ns}, {nv})", len(g), g.run_wall_s.mean(),
                         g.run_wall_s.sum(), g.peak_rss_mb.max(), core))
    rt = pd.DataFrame(rows, columns=["block", "cfg", "load", "runs", "mean_s", "sum_s", "mem", "core"])
    lines = ["| Block | Runs | Run time, sum (h) | Longest configuration: mean per run (s) | Peak memory (MB) |",
             "|---|---|---|---|---|"]
    for b, g in rt.groupby("block", sort=False):
        w = g.loc[g.mean_s.idxmax()]
        lines.append(f"| {b} | {int(g.runs.sum())} | {g.sum_s.sum() / 3600:.2f} | "
                     f"{w.cfg} {w.load}: {w.mean_s:.0f} | {g.mem.max():.0f} |")
    if len(rt):
        lines.append(f"| **Total** | **{int(rt.runs.sum())}** | **{rt.sum_s.sum() / 3600:.2f}** | | |")
        c = rt[rt.core]
        lines.append(f"| of which the core matrix of the brief | {int(c.runs.sum())} | {c.sum_s.sum() / 3600:.2f} | | |")
    t["runtime"] = "\n".join(lines) + "\n"
    lines = ["| Configuration | Load | Runs | Mean run time (s) | Peak memory (MB) |", "|---|---|---|---|---|"]
    for r in rt[rt.block.str.startswith("Load")].itertuples():
        lines.append(f"| {r.cfg} | {r.load} | {r.runs} | {r.mean_s:.0f} | {r.mem:.0f} |")
    t["runtime_load"] = "\n".join(lines) + "\n"

    with open(os.path.join(RES, "final_tables.md"), "w") as f:
        f.write("# Tables of the final report (generated by scripts/report_tables.py)\n\n")
        for k, v in t.items():
            f.write(f"## {k}\n\n{v}\n")
    doc = os.path.join(REPO, "docs", "FINAL.md")
    if os.path.exists(doc):
        s = open(doc).read()
        for k, v in t.items():
            pat = re.compile(rf"(<!-- BEGIN:{k} -->\n).*?(<!-- END:{k} -->)", re.S)
            s = pat.sub(lambda m: m.group(1) + v + m.group(2), s)
        open(doc, "w").write(s)
    print("tables -> results/final_tables.md" + (", docs/FINAL.md updated" if os.path.exists(doc) else ""))


if __name__ == "__main__":
    main()

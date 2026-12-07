"""Plots for analyse.py (matplotlib, static PNG for the report).

Colour = configuration identity, fixed order (never re-assigned when a config is missing):
  LTE            slot 1 blue
  NR as-is       slot 2 orange   (5G-LENA defaults, what the previous repository measured)
  NR fixed       slot 3 aqua     (model artefacts corrected)
Other NR variants (ladder steps) are shown on one axis in a neutral ink, labelled directly.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK2 = "#52514e"
GRID = "#e4e3df"
COLORS = {("lte", "base"): "#2a78d6", ("nr", "asis"): "#eb6834", ("nr", "fixed"): "#1baf7a"}
LABELS = {("lte", "base"): "LTE", ("nr", "asis"): "NR as-is", ("nr", "fixed"): "NR fixed"}
NEUTRAL = "#8a8984"

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "axes.spines.top": False, "axes.spines.right": False,
    "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold", "legend.frameon": False,
})

KPIS = [
    ("sensor_lat_p50_ms", "Sensor latency p50 (ms)"),
    ("sensor_lat_p95_ms", "Sensor latency p95 (ms)"),
    ("sensor_pdr_pct", "Sensor PDR (%)"),
    ("video_goodput_mbps_per_ue", "Video goodput per UE (Mbit/s)"),
    ("video_loss_pct", "Video loss (%)"),
    ("video_lat_p95_ms", "Video latency p95 (ms)"),
]


def _fmt(v):
    if np.isnan(v):
        return "n/a"
    if abs(v) < 0.01:
        return "<0.01" if v > 0 else "0"
    return f"{v:.3g}"


def _main_configs(pts, ns, nv):
    sel = []
    for key in COLORS:
        m = pts[(pts.rat == key[0]) & (pts.variant == key[1]) & (pts.n_sensors == ns) & (pts.n_video == nv)]
        if len(m):
            sel.append((key, m.iloc[0]))
    return sel


def kpi_bars(pts, ns, nv, path):
    sel = _main_configs(pts, ns, nv)
    if len(sel) < 2:
        return
    fig, axes = plt.subplots(2, 3, figsize=(10, 5.6))
    for ax, (k, title) in zip(axes.flat, KPIS):
        x = np.arange(len(sel))
        vals = [p[k] for _, p in sel]
        errs = [0 if np.isnan(p.get(k + "_ci95", np.nan)) else p[k + "_ci95"] for _, p in sel]
        ax.bar(x, vals, width=0.55, color=[COLORS[c] for c, _ in sel], edgecolor=SURFACE, linewidth=2)
        ax.errorbar(x, vals, yerr=errs, fmt="none", ecolor=INK, elinewidth=1, capsize=3)
        ax.set_xticks(x, [LABELS[c] for c, _ in sel])
        ax.set_title(title, loc="left")
        ax.grid(axis="x", visible=False)
        for xi, v, e in zip(x, vals, errs):
            ax.annotate(_fmt(v), (xi, v + e), xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=8, color=INK2)
        top = max(v + e for v, e in zip(vals, errs))
        if "pdr" in k:
            ax.set_ylim(min(90, min(vals) - 2), max(101, top + 1))
        else:
            ax.set_ylim(0, top * 1.15 if top > 0 else 1)
    n = int(sel[0][1]["n_seeds"])
    fig.suptitle(f"({ns} sensors, {nv} video): mean over {n} seeds, error bars = 95 % CI",
                 x=0.01, ha="left", fontsize=10, color=INK2)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def latency_cdf(cdfs, ns, nv, path):
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    n = 0
    for key, col in COLORS.items():
        d = cdfs.get((key[0], key[1], ns, nv))
        if not d:
            continue
        x = np.sort(np.concatenate(d))
        if not len(x):
            continue
        ax.plot(x, np.arange(1, len(x) + 1) / len(x), color=col, lw=2, label=LABELS[key])
        n += 1
    if n < 2:
        plt.close(fig)
        return
    ax.set_xlim(0, np.percentile(np.concatenate([np.concatenate(cdfs[(k[0], k[1], ns, nv)])
                                                   for k in COLORS if (k[0], k[1], ns, nv) in cdfs]), 99.5) * 1.1)
    ax.set_xlabel("Sensor packet latency (ms), all seeds pooled")
    ax.set_ylabel("CDF")
    ax.set_title(f"Sensor latency CDF ({ns} sensors, {nv} video)", loc="left")
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


LADDER = [("lte", "base", "LTE\n20 MHz FDD\n2 GHz"),
          ("nr", "L0-ltelike", "NR L0\nLTE-like\n(15 kHz, 20 MHz,\n1.95 GHz, all-F)"),
          ("nr", "L1-mu1", "L1\n+ 30 kHz SCS"),
          ("nr", "L2-100MHz", "L2\n+ 100 MHz"),
          ("nr", "L3-3p5GHz", "L3\n+ 3.5 GHz"),
          ("nr", "fixed", "L4 = NR fixed\n+ TDD DDDFU"),
          ("nr", "asis", "NR as-is\n(5G-LENA\ndefaults)")]


def ladder(pts, path, ns=20, nv=5):
    rows = []
    for rat, var, lab in LADDER:
        m = pts[(pts.rat == rat) & (pts.variant == var) & (pts.n_sensors == ns) & (pts.n_video == nv)]
        if len(m):
            rows.append((rat, var, lab, m.iloc[0]))
    if len(rows) < 4:
        return
    panels = [("sensor_lat_p50_ms", "Sensor latency p50 (ms)"),
              ("sensor_pdr_pct", "Sensor PDR (%)"),
              ("video_loss_pct", "Video loss (%)"),
              ("video_ul_bler_pct", "Video UL first-transmission BLER (%)")]
    fig, axes = plt.subplots(len(panels), 1, figsize=(10, 9.5), sharex=True)
    x = np.arange(len(rows))
    cols = [COLORS.get((r, v), NEUTRAL) for r, v, _, _ in rows]
    for ax, (k, title) in zip(axes, panels):
        vals = np.array([p[k] for *_, p in rows])
        errs = np.array([0 if np.isnan(p.get(k + "_ci95", np.nan)) else p[k + "_ci95"] for *_, p in rows])
        ax.errorbar(x, vals, yerr=errs, fmt="none", ecolor=INK2, elinewidth=1, capsize=3, zorder=2)
        ax.scatter(x, vals, s=60, c=cols, edgecolors=SURFACE, linewidths=2, zorder=3)
        for xi, v in zip(x, vals):
            ax.annotate(_fmt(v), (xi, v), xytext=(8, 0), textcoords="offset points",
                        va="center", fontsize=8, color=INK2)
        ax.set_title(title, loc="left")
        ax.grid(axis="x", visible=False)
        if "pdr" in k:
            ax.set_ylim(min(97, np.nanmin(vals - errs) - 0.5), 100.3)
        else:
            ax.set_ylim(bottom=0)
    axes[-1].set_xticks(x, [lab for *_, lab, _ in rows], fontsize=8)
    fig.suptitle(f"One factor at a time from an LTE-like NR carrier to the NR deployment "
                 f"({ns}, {nv}); mean ± 95 % CI", x=0.01, ha="left", fontsize=10, color=INK2)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def per_ue(flows, ns, nv, path):
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=False)
    any_ = False
    for key, col in COLORS.items():
        g = flows[(flows.rat == key[0]) & (flows.variant == key[1])]
        g = g[g.tag.str.contains(f"_s{ns}_v{nv}_")]
        if not len(g):
            continue
        any_ = True
        axes[0].scatter(g.cl_ul_serving_db, g.ul_bler_pct, s=14, color=col, alpha=0.75,
                        edgecolors="none", label=LABELS[key])
        axes[1].scatter(g.cl_ul_serving_db, 100 - g.pdr_pct, s=14, color=col, alpha=0.75,
                        edgecolors="none", label=LABELS[key])
    if not any_:
        plt.close(fig)
        return
    axes[0].set_title("UL first-transmission BLER per UE", loc="left")
    axes[0].set_ylabel("BLER (%)")
    axes[1].set_title("Packet loss per UE", loc="left")
    axes[1].set_ylabel("loss (%)")
    for ax in axes:
        ax.set_xlabel("UL coupling loss to the serving cell (dB)")
    axes[0].legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def runtime(runs, path):
    # one seed per load point (seed 1), the same runs at every point
    g = runs[runs.seed == 1].groupby(["rat", "variant", "n_sensors", "n_video"]).run_wall_s.mean().reset_index()
    g = g[g.variant.isin(["base", "asis", "fixed"])]
    if g.n_sensors.nunique() < 2:
        return
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    for key, col in COLORS.items():
        s = g[(g.rat == key[0]) & (g.variant == key[1])].sort_values("n_sensors")
        if len(s):
            lab = [f"({a},{b})" for a, b in zip(s.n_sensors, s.n_video)]
            ax.plot(lab, s.run_wall_s, marker="o", ms=7, lw=2, color=col, label=LABELS[key])
    ax.set_ylabel("wall-clock per run (s)")
    ax.set_xlabel("load point (sensors, video)")
    ax.set_title("Run time per simulation, seed 1 (36 s simulated, 2 runs in parallel)", loc="left")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


RAT_COLOR = {"lte": COLORS[("lte", "base")], "nr": COLORS[("nr", "fixed")]}
LOAD_KPIS = KPIS[:5] + [("cell_tput_total_mbps", "Aggregate throughput, 3 cells (Mbit/s)")]


def _err(p, k):
    e = p.get(k + "_ci95", np.nan)
    return 0 if np.isnan(e) else e


def _grid(n):
    fig, axes = plt.subplots(2, (n + 1) // 2, figsize=(3.6 * ((n + 1) // 2), 5.8))
    return fig, list(axes.flat)


def load_lines(pts, path):
    """Core matrix, load: every KPI against the load point, one line per configuration."""
    loads = sorted({(int(a), int(b)) for a, b in zip(pts.n_sensors, pts.n_video)})
    series = {}
    for key in COLORS:
        m = pts[(pts.rat == key[0]) & (pts.variant == key[1])]
        if m[["n_sensors", "n_video"]].drop_duplicates().shape[0] >= 2:
            series[key] = {(int(r.n_sensors), int(r.n_video)): r for _, r in m.iterrows()}
    if len(loads) < 2 or len(series) < 2:
        return
    fig, axes = _grid(len(LOAD_KPIS))
    x = np.arange(len(loads))
    for ax, (k, title) in zip(axes, LOAD_KPIS):
        for j, (key, byload) in enumerate(series.items()):
            xs = [xi + (j - 1) * 0.06 for xi, l in zip(x, loads) if l in byload]
            vals = [byload[l][k] for l in loads if l in byload]
            errs = [_err(byload[l], k) for l in loads if l in byload]
            ax.errorbar(xs, vals, yerr=errs, color=COLORS[key], marker="o", markersize=5, linewidth=2,
                        elinewidth=1, capsize=3, label=LABELS[key],
                        linestyle="--" if key == ("nr", "asis") else "-")
        ax.set_xticks(x, [f"({a}, {b})" for a, b in loads])
        ax.set_title(title, loc="left")
        ax.grid(axis="x", visible=False)
        if "pdr" not in k:
            ax.set_ylim(bottom=0)
    axes[0].legend(fontsize=8)
    fig.suptitle("Load (sensors, video): mean over seeds, error bars = 95 % CI",
                 x=0.01, ha="left", fontsize=10, color=INK2)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def variants(pts, rows, panels, path, title):
    """Dot plot of a list of configurations: rows = (rat, variant, n_sensors, n_video, label)."""
    sel = []
    for rat, var, ns, nv, lab in rows:
        m = pts[(pts.rat == rat) & (pts.variant == var) & (pts.n_sensors == ns) & (pts.n_video == nv)]
        if len(m):
            sel.append((rat, var, lab, m.iloc[0]))
    if len(sel) < 3:
        return
    fig, axes = _grid(len(panels))
    x = np.arange(len(sel))
    cols = [COLORS.get((r, v), RAT_COLOR[r] if v in ("mob",) else NEUTRAL) for r, v, _, _ in sel]
    for ax, (k, t) in zip(axes, panels):
        vals = np.array([p[k] for *_, p in sel])
        errs = np.array([_err(p, k) for *_, p in sel])
        ax.errorbar(x, vals, yerr=errs, fmt="none", ecolor=INK2, elinewidth=1, capsize=3, zorder=2)
        ax.scatter(x, vals, s=60, c=cols, edgecolors=SURFACE, linewidths=2, zorder=3)
        for xi, v in zip(x, vals):
            ax.annotate(_fmt(v), (xi, v), xytext=(7, 0), textcoords="offset points", va="center",
                        fontsize=8, color=INK2)
        ax.set_xticks(x, [lab for *_, lab, _ in sel], fontsize=7.5)
        ax.set_xlim(-0.5, len(sel) - 0.3)
        ax.set_title(t, loc="left")
        ax.grid(axis="x", visible=False)
        if "pdr" not in k:
            ax.set_ylim(bottom=0)
    fig.suptitle(title, x=0.01, ha="left", fontsize=10, color=INK2)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


SWEEP_ROWS = [("lte", "base", 50, 10, "LTE"), ("nr", "fixed", 50, 10, "NR\nbaseline"),
              ("nr", "fixed-mu0", 50, 10, "NR\nμ = 0"), ("nr", "fixed-40MHz", 50, 10, "NR\n40 MHz"),
              ("nr", "fixed-rr", 50, 10, "NR\nround-robin")]
MU2_ROWS = [(r, v, ns, nv, f"{lab}\n({ns}, {nv})") for ns, nv in ((20, 5), (50, 10))
            for r, v, lab in (("lte", "base", "LTE"), ("nr", "fixed", "NR μ = 1"), ("nr", "fixed-mu2", "NR μ = 2"))]
HO_KPIS = [
    ("ho_count", "Handovers completed per run"),
    ("ho_pingpong", "Ping-pong handovers per run"),
    ("rlf_window", "Radio link failures per run"),
    ("ho_interruption_video_mean_ms", "Interruption, cameras (ms)"),
    ("mobile_sensor_lat_p95_ms", "Moving sensors: latency p95 (ms)"),
    ("mobile_sensor_pdr_pct", "Moving sensors: PDR (%)"),
    ("mobile_video_loss_pct", "Moving cameras: loss (%)"),
    ("ho_loss_near_pct", "Cameras: loss within ±1 s of handover (%)"),
]


def handover_bars(pts, path):
    """P4: LTE vs NR with the default A3 parameters."""
    sel = [(r, pts[(pts.rat == r) & (pts.variant == "mob")]) for r in ("lte", "nr")]
    sel = [(r, m.iloc[0]) for r, m in sel if len(m)]
    if len(sel) < 2 or "ho_count" not in pts:
        return
    fig, axes = plt.subplots(2, 4, figsize=(13, 5.8))
    x = np.arange(len(sel))
    for ax, (k, title) in zip(axes.flat, HO_KPIS):
        vals = [p[k] for _, p in sel]
        errs = [_err(p, k) for _, p in sel]
        ax.bar(x, vals, width=0.55, color=[RAT_COLOR[r] for r, _ in sel], edgecolor=SURFACE, linewidth=2)
        ax.errorbar(x, vals, yerr=errs, fmt="none", ecolor=INK, elinewidth=1, capsize=3)
        ax.set_xticks(x, [r.upper() for r, _ in sel])
        ax.set_title(title, loc="left", fontsize=9)
        ax.grid(axis="x", visible=False)
        for xi, v, e in zip(x, vals, errs):
            ax.annotate(_fmt(v), (xi, v + e), xytext=(0, 3), textcoords="offset points", ha="center",
                        va="bottom", fontsize=8, color=INK2)
        top = max(v + e for v, e in zip(vals, errs))
        if "pdr" in k:
            ax.set_ylim(min(90, min(vals) - 2), max(101, top + 1))
        else:
            ax.set_ylim(0, top * 1.18 if top > 0 else 1)
    n = int(sel[0][1]["n_seeds"])
    fig.suptitle(f"Handover scenario, A3 3 dB / 160 ms: mean over {n} seeds, error bars = 95 % CI",
                 x=0.01, ha="left", fontsize=10, color=INK2)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def handover_params(pts, who, path):
    """Extension A: hysteresis x time-to-trigger for one speed class (who = veh | ped)."""
    combos = [(h, t) for h in (1, 3) for t in (80, 160)]
    series = {}
    for rat in ("lte", "nr"):
        rows = []
        for h, t in combos:
            m = pts[(pts.rat == rat) & (pts.variant == f"{who}-h{h}-t{t}")]
            rows.append(m.iloc[0] if len(m) else None)
        if all(r is not None for r in rows):
            series[rat] = rows
    if len(series) < 2:
        return
    fig, axes = plt.subplots(2, 4, figsize=(13, 5.8))
    x = np.arange(len(combos))
    for ax, (k, title) in zip(axes.flat, HO_KPIS):
        for j, (rat, rows) in enumerate(series.items()):
            vals = [p[k] for p in rows]
            errs = [_err(p, k) for p in rows]
            ax.errorbar(x + (j - 0.5) * 0.12, vals, yerr=errs, color=RAT_COLOR[rat], marker="o",
                        markersize=5, linewidth=0, elinewidth=1, capsize=3, label=rat.upper())
        ax.set_xticks(x, [f"{h} dB\n{t} ms" for h, t in combos], fontsize=8)
        ax.set_xlim(-0.5, len(combos) - 0.5)
        ax.set_title(title, loc="left", fontsize=9)
        ax.grid(axis="x", visible=False)
        if "pdr" not in k:
            ax.set_ylim(bottom=0)
    axes.flat[0].legend(fontsize=8)
    speed = "vehicular, 15 m/s" if who == "veh" else "pedestrian, 1.5 m/s"
    fig.suptitle(f"A3 hysteresis / time-to-trigger, {speed}: mean ± 95 % CI over seeds",
                 x=0.01, ha="left", fontsize=10, color=INK2)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def make_plots(runs, pts, flows, cdfs, out, hos=None):
    os.makedirs(out, exist_ok=True)
    mob = "ho_count" in pts and pts.ho_count.notna().any()
    for (ns, nv) in sorted({(int(a), int(b)) for a, b in zip(pts.n_sensors, pts.n_video)}):
        if mob:
            break
        kpi_bars(pts, ns, nv, os.path.join(out, f"kpis_s{ns}_v{nv}.png"))
        latency_cdf(cdfs, ns, nv, os.path.join(out, f"sensor_latency_cdf_s{ns}_v{nv}.png"))
        per_ue(flows, ns, nv, os.path.join(out, f"per_ue_s{ns}_v{nv}.png"))
    ladder(pts, os.path.join(out, "ladder_s20_v5.png"))
    load_lines(pts, os.path.join(out, "load.png"))
    sw = LOAD_KPIS[:5] + [("video_lat_p95_ms", "Video latency p95 (ms)")]
    if (pts.variant == "fixed-mu0").any():
        variants(pts, SWEEP_ROWS, sw, os.path.join(out, "sweeps_s50_v10.png"),
                 "NR one-factor sweeps at (50, 10): mean ± 95 % CI over seeds")
    if (pts.variant == "fixed-mu2").any():
        variants(pts, MU2_ROWS, sw, os.path.join(out, "mu2.png"),
                 "Extension C, NR numerology 2: mean ± 95 % CI over seeds")
    if mob:
        handover_bars(pts, os.path.join(out, "handover.png"))
        for who in ("veh", "ped"):
            handover_params(pts, who, os.path.join(out, f"handover_params_{who}.png"))
    runtime(runs, os.path.join(out, "runtime.png"))
    print("plots ->", out)

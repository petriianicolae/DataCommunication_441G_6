"""Figure 1 (topology) and Figure 2 (architecture / data flow) of docs/FINAL_REPORT.

Run from the repository root: python3 scripts/make_report_figures.py
"""
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, FancyBboxPatch, FancyArrowPatch

ISD = 500.0
R = ISD / math.sqrt(3)
SITES = [(0.0, 0.0), (ISD, 0.0), (ISD / 2, ISD * math.sqrt(3) / 2)]
BLUE, GREEN, ORANGE, GREY = "#2a78d6", "#1aaf78", "#e8673a", "#555555"


def hexagon(cx, cy):
    return [(cx + R * math.cos(math.radians(30 + 60 * k)), cy + R * math.sin(math.radians(30 + 60 * k)))
            for k in range(6)]


def topology():
    fig, ax = plt.subplots(figsize=(5.4, 5.3))
    for i, (x, y) in enumerate(SITES):
        ax.add_patch(Polygon(hexagon(x, y), closed=True, fill=True, fc="#f3f6fa", ec="#9aa7b5", lw=1.2))
        ax.plot(x, y, marker="^", ms=13, color=BLUE, mec="black", zorder=5)
        ax.annotate(f"Site {i} (cell {i + 1})", (x, y), xytext=(0, 18), textcoords="offset points",
                    ha="center", va="bottom", fontsize=8, fontweight="bold")
        ax.add_patch(plt.Circle((x, y), 35, fill=False, ls=":", ec=GREY, lw=0.8))
    white = dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85)
    # ISD annotation
    ax.annotate("", xy=(ISD, -60), xytext=(0, -60), arrowprops=dict(arrowstyle="<->", color=GREY))
    ax.text(ISD / 2, -72, "ISD = 500 m", ha="center", va="top", fontsize=8, color=GREY, bbox=white)
    # route
    y = 200
    ax.annotate("", xy=(520, y), xytext=(-60, y), arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.2))
    for bx, lab in [(153.6, "0 → 2"), (346.4, "2 → 1")]:
        ax.plot([bx, bx], [y - 28, y + 28], color=ORANGE, lw=1.2, ls="--")
        ax.text(bx, y + 34, f"border {lab}\nx ≈ {bx:.0f} m", ha="center", va="bottom", fontsize=6.5,
                color=ORANGE, bbox=white)
    # route description in the empty top-left corner, with a pointer to the route start
    ax.text(-315, 715, "Vehicle route (P4, ext. A)\n5 sensors + 5 cameras\n15 m/s east\ny = 195 / 205 m",
            fontsize=7, color=ORANGE, va="top", ha="left", linespacing=1.25)
    ax.annotate("", xy=(-55, y + 8), xytext=(-200, 500),
                arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=1.0, connectionstyle="arc3,rad=0.25"))
    # legend below the axes, outside the scheme
    ax.plot([], [], marker="^", ls="", color=BLUE, mec="black", ms=10, label="BS: eNB (LTE) or gNB (NR), 25 m, 1 cell per site")
    ax.plot([], [], ls=":", color=GREY, label="no UE closer than 35 m to a site")
    ax.add_patch(Polygon([[0, 0]], fc="#f3f6fa", ec="#9aa7b5", label="hexagon in which static UE i mod 3 is dropped"))
    ax.plot([], [], color=ORANGE, lw=2, label="mobility route with A3 handover")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=1, fontsize=7.5, frameon=False,
              handlelength=1.8, labelspacing=0.3)
    ax.set_xlim(-330, 830)
    ax.set_ylim(-330, 740)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig("docs/figures/topology.png", dpi=200, bbox_inches="tight")


def box(ax, x, y, w, h, text, fc, fs=8.5, ec="black"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fc, ec=ec, lw=1.0))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)


def arrow(ax, p, q, text=None, style="-|>", ls="-", color="black", off=(0, 0.12), fs=7.5):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=12, lw=1.1, ls=ls, color=color))
    if text:
        ax.text((p[0] + q[0]) / 2 + off[0], (p[1] + q[1]) / 2 + off[1], text, ha="center", va="bottom",
                fontsize=fs, color=color)


def architecture():
    fig, ax = plt.subplots(figsize=(9.6, 5.0))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 6.4)
    ax.axis("off")
    # UEs
    box(ax, 0.2, 3.3, 2.4, 2.6, "UE nodes (25-110)\nsame positions in\nboth RATs\n\nP6Source\nsensor: 128 B, 2 Hz,\n10 Hz bursts\ncamera: 1250 B / 5 ms", "#eaf2fb")
    # RAN
    box(ax, 3.6, 4.85, 2.8, 1.25, "LTE RAN: 3 eNBs (LENA)\nband 1 FDD, 20 MHz, 1 ms TTI\nPF/RR scheduler, ideal BSR", "#dbe9f8")
    box(ax, 3.6, 3.15, 2.8, 1.35, "NR RAN: 3 gNBs (5G-LENA)\nn78 TDD 100/40 MHz, μ = 0/1/2\nSR → grant → BSR, PF/RR\n+ corrections A and B", "#d9f2e6")
    ax.text(5.0, 4.62, "one of the two per run (--rat)", ha="center", fontsize=7.5, style="italic", color=GREY)
    # channel
    box(ax, 3.6, 1.35, 2.8, 1.15, "P6UmaLoss (our code)\nTR 38.901 UMa: path loss, LOS,\nshadowing; one link table per seed", "#fdf0e6")
    # EPC + host
    box(ax, 7.4, 3.9, 1.8, 1.3, "EPC core\nSGW/PGW\nideal RRC, X2", "#eeeeee")
    box(ax, 10.0, 3.9, 1.8, 1.3, "Remote host\nP6Sink per flow\n(FlowMonitor)", "#eeeeee")
    # logs
    box(ax, 0.2, 1.35, 2.4, 1.0, "_tx.csv\n(1 row / packet sent)", "#fff8d6", fs=8)
    box(ax, 7.4, 1.35, 2.2, 1.0, "_rrc.csv, _phy.csv,\n_mac.csv, _ues.csv", "#fff8d6", fs=8)
    box(ax, 10.0, 1.35, 1.8, 1.0, "_rx.csv,\n_flowmon.csv", "#fff8d6", fs=8)
    box(ax, 0.2, 0.1, 11.6, 0.8, "analyse.py → KPIs per run and mean ± 95 % CI (kpi_*.csv)   ·   plot_kpis.py → figures   ·   report_tables.py → tables", "#f1e8fb", fs=8.5)
    # arrows
    arrow(ax, (2.6, 5.3), (3.6, 5.45), "UDP / IP")
    arrow(ax, (2.6, 4.2), (3.6, 3.85), "UDP / IP", off=(0, -0.35))
    arrow(ax, (6.4, 5.45), (7.4, 4.75), "S1-U")
    arrow(ax, (6.4, 3.85), (7.4, 4.25), "N3 / S1-U", off=(0, -0.38))
    arrow(ax, (9.2, 4.55), (10.0, 4.55), "1 ms")
    arrow(ax, (5.0, 2.5), (5.0, 3.15), style="<->", ls="--", color="#b5561f")
    ax.text(5.08, 2.72, "Rx power of every link", fontsize=7.5, color="#b5561f")
    arrow(ax, (1.4, 3.3), (1.4, 2.35), ls="--", color=GREY)
    arrow(ax, (6.4, 3.4), (8.0, 2.35), ls="--", color=GREY)
    ax.text(7.45, 2.95, "trace callbacks", fontsize=7.5, color=GREY)
    arrow(ax, (10.9, 3.9), (10.9, 2.35), ls="--", color=GREY)
    for x in (1.4, 8.5, 10.9):
        arrow(ax, (x, 1.35), (x, 0.9), ls="--", color=GREY)
    ax.text(6.0, 6.25, "sim/p6-iot.cc (ns-3.48)  ·  one C++ program for both RATs", ha="center",
            fontsize=9, fontweight="bold")
    fig.tight_layout()
    fig.savefig("docs/figures/architecture.png", dpi=200)


if __name__ == "__main__":
    topology()
    architecture()

#!/usr/bin/env python3
"""KPIs, 95 % confidence intervals and plots from the per-packet logs of p6-iot.

usage: python3 scripts/analyse.py --results results/p3/load [more dirs ...] [--out DIR] [--plots DIR] [--loads 50,10]

Every number comes from the CSV files written by the simulator:
  <tag>_tx.csv, <tag>_rx.csv   one row per application packet sent / received
  <tag>_ues.csv                UE map (type, serving cell, coupling loss, geometry)
  <tag>_phy.csv                per-UE UL PHY/MAC counters
  <tag>_rrc.csv                RRC events
  <tag>_meta.csv               parameters, run time, memory
  <tag>_flowmon.xml            FlowMonitor (cross-check)

KPI definitions (measurement window W = [warmup, warmup + simTime) on SEND time;
the simulator keeps running for `drain` seconds after the sources stop, so a packet
sent in W counts as lost only if it has not arrived within the drain time):
  latency      t_rx - t_tx per received packet (ms): mean, p50, p95, p99 over packets
  jitter       mean |D_k - D_k-1| over consecutive received packets of a flow, averaged over flows
  PDR          unique (flow, seq) received / sent, packets sent in W
  goodput      bytes received of packets sent in W * 8 / simTime, per video UE
  stall        fraction of 1-s bins of W (receive time) in which a video UE got < 90 % of 2 Mbit/s
  UL BLER      first-transmission transport blocks received in error / first transmissions
Handover KPIs (mobility scenario; H = a completed handover = HANDOVER_START .. HANDOVER_END_OK):
  handovers    completed handovers per run (all by the moving UEs)
  ping-pong    a handover back to the cell the UE left less than 1 s earlier
  RLF          radio link failures per run; HO failures = HANDOVER_END_ERROR
  interruption longest gap between two consecutive packet arrivals of the UE that overlaps H
               (cameras send every 5 ms, so their gap resolves the interruption; sensors send
               every 100-500 ms, so theirs is dominated by the send period and reported apart)
  mobile/static sensor latency and PDR: the same KPIs split by the "mobile" flag of the UE map
Output: kpi_runs.csv (one row per run), kpi_points.csv (mean and CI half-width per
configuration over seeds), kpi_flows.csv (one row per UE), plots/*.png
"""
import argparse
import glob
import math
import os
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
       9: 2.262, 10: 2.228, 15: 2.131, 20: 2.086, 30: 2.042}


def t95(df):
    if df in T95:
        return T95[df]
    try:
        from scipy import stats
        return float(stats.t.ppf(0.975, df))
    except ImportError:
        return 1.96


def ci_half(x):
    x = np.asarray([v for v in x if not (isinstance(v, float) and math.isnan(v))], dtype=float)
    if len(x) < 2:
        return float("nan")
    return t95(len(x) - 1) * x.std(ddof=1) / math.sqrt(len(x))


def jitter(rx):
    out = []
    for _, g in rx.sort_values("t_tx_s").groupby("flow"):
        d = g["delay_ms"].to_numpy()
        if len(d) > 1:
            out.append(np.mean(np.abs(np.diff(d))))
    return float(np.mean(out)) if out else float("nan")


def flowmon_counts(path):
    """total tx / rx packets over all flows of the FlowMonitor CSV (or XML)"""
    csv_path = path[: -len(".xml")] + ".csv"
    if os.path.exists(csv_path):
        fm = pd.read_csv(csv_path)
        return int(fm.tx_packets.sum()), int(fm.rx_packets.sum())
    if not os.path.exists(path):
        return float("nan"), float("nan")
    root = ET.parse(path).getroot()
    tx = rx = 0
    for f in root.iter("Flow"):
        if "txPackets" in f.attrib:
            tx += int(f.attrib["txPackets"])
            rx += int(f.attrib["rxPackets"])
    return tx, rx


PINGPONG_S = 1.0  # minimum time-of-stay: returning to the previous cell sooner is a ping-pong


def handover_kpis(r, rx, txw, rxw, ues, rrc, w0, w1):
    """Handover KPIs of one run of the mobility scenario; adds columns to r, returns per-HO rows."""
    mob = set(ues.flow[ues.mobile == 1])
    kind = dict(zip(ues.flow, ues.type))
    ev = rrc[rrc.ue.isin(mob)].sort_values("time_s")
    hos = []
    for ue, g in ev.groupby("ue"):
        start = None
        prev = None  # (time of the last completed handover, cell left by it)
        for e in g.itertuples():
            if e.event == "HANDOVER_START":
                start = e
            elif e.event == "HANDOVER_END_OK" and start is not None:
                src, dst = int(start.cell_id), int(e.cell_id)
                pp = prev is not None and prev[1] == dst and start.time_s - prev[0] < PINGPONG_S
                hos.append(dict(tag=r["tag"], rat=r["rat"], variant=r["variant"], seed=r["seed"], ue=ue,
                                type=kind[ue], t_start_s=start.time_s, t_end_s=e.time_s, src_cell=src,
                                dst_cell=dst, exec_ms=(e.time_s - start.time_s) * 1e3, pingpong=int(pp)))
                prev = (e.time_s, src)
                start = None
    hos = pd.DataFrame(hos, columns=["tag", "rat", "variant", "seed", "ue", "type", "t_start_s", "t_end_s",
                                     "src_cell", "dst_cell", "exec_ms", "pingpong"])
    # interruption: longest inter-arrival gap of the UE's packets that overlaps the handover
    arr = {f: np.sort(g.t_rx_s.to_numpy()) for f, g in rx[rx.flow.isin(mob)].groupby("flow")}
    txt = {f: np.sort(g.t_tx_s.to_numpy()) for f, g in txw[txw.flow.isin(mob)].groupby("flow")}
    rxkeys = {f: set(g.seq) for f, g in rxw[rxw.flow.isin(mob)].groupby("flow")}
    gaps, lost = [], []
    for h in hos.itertuples():
        t = arr.get(h.ue, np.array([]))
        i = np.searchsorted(t, h.t_start_s)  # first arrival at or after the start
        j = np.searchsorted(t, h.t_end_s)    # first arrival at or after the end
        if 0 < i and j < len(t):
            gaps.append(float(np.max(np.diff(t[i - 1: j + 1]))) * 1e3)
        else:
            gaps.append(np.nan)
        # packets sent within +-1 s of the handover that never arrived
        g = txw[(txw.flow == h.ue) & (txw.t_tx_s >= h.t_start_s - 1) & (txw.t_tx_s < h.t_end_s + 1)]
        lost.append(int((~g.seq.isin(rxkeys.get(h.ue, set()))).sum()))
    hos["interruption_ms"] = gaps
    hos["lost_pm1s"] = lost
    hw = hos[(hos.t_start_s >= w0) & (hos.t_start_s < w1)]
    r["mobile_ues"] = len(mob)
    r["ho_count"] = len(hw)
    r["ho_per_mobile_ue"] = len(hw) / len(mob) if mob else np.nan
    r["ho_pingpong"] = int(hw.pingpong.sum())
    r["ho_failures"] = int(((rrc.event == "HANDOVER_END_ERROR") & (rrc.time_s >= w0)).sum())
    r["rlf_window"] = int(((rrc.event == "RADIO_LINK_FAILURE") & (rrc.time_s >= w0)).sum())
    r["ho_exec_ms"] = hw.exec_ms.mean() if len(hw) else np.nan
    for t in ("video", "sensor"):
        g = hw[hw.type == t]
        r[f"ho_samples_{t}"] = int(g.interruption_ms.notna().sum())
        r[f"ho_interruption_{t}_mean_ms"] = g.interruption_ms.mean() if len(g) else np.nan
        r[f"ho_interruption_{t}_max_ms"] = g.interruption_ms.max() if len(g) else np.nan
    v = hw[hw.type == "video"]
    r["ho_video_lost_per_ho"] = v.lost_pm1s.mean() if len(v) else np.nan
    # reference: the same gap statistic for the same cameras away from any handover
    ref = []
    for f in mob:
        if kind[f] != "video" or f not in arr:
            continue
        t = arr[f][(arr[f] >= w0) & (arr[f] < w1)]
        if len(t) < 2:
            continue
        d, mid = np.diff(t), (t[1:] + t[:-1]) / 2
        keep = np.ones(len(d), bool)
        for h in hos[hos.ue == f].itertuples():
            keep &= ~((mid > h.t_start_s - 1) & (mid < h.t_end_s + 1))
        if keep.any():
            ref.append(np.percentile(d[keep], 99) * 1e3)
    r["video_gap_p99_no_ho_ms"] = float(np.mean(ref)) if ref else np.nan
    # sensor and video KPIs split by mobile / static
    for name, sel in (("mobile", True), ("static", False)):
        fl = set(ues.flow[(ues.mobile == 1) == sel])
        st = txw[txw.flow.isin(fl) & (txw.type == "sensor")]
        sr = rxw[rxw.flow.isin(fl) & (rxw.type == "sensor")]
        d = sr.delay_ms.to_numpy()
        r[f"{name}_sensor_samples"] = len(d)
        r[f"{name}_sensor_lat_mean_ms"] = d.mean() if len(d) else np.nan
        r[f"{name}_sensor_lat_p50_ms"] = np.percentile(d, 50) if len(d) else np.nan
        r[f"{name}_sensor_lat_p95_ms"] = np.percentile(d, 95) if len(d) else np.nan
        r[f"{name}_sensor_pdr_pct"] = 100.0 * len(sr) / len(st) if len(st) else np.nan
    vt = txw[txw.flow.isin(mob) & (txw.type == "video")]
    vr = rxw[rxw.flow.isin(mob) & (rxw.type == "video")]
    r["mobile_video_loss_pct"] = 100.0 * (1 - len(vr) / len(vt)) if len(vt) else np.nan
    # loss of the moving cameras for packets sent within +-1 s of one of their handovers, and away
    near = np.zeros(len(vt), bool)
    tt, ff = vt.t_tx_s.to_numpy(), vt.flow.to_numpy()
    for h in hos.itertuples():
        near |= (ff == h.ue) & (tt >= h.t_start_s - 1) & (tt < h.t_end_s + 1)
    got = np.array([q in rxkeys.get(f, ()) for f, q in zip(ff, vt.seq.to_numpy())], bool)
    r["ho_near_time_frac"] = near.mean() if len(near) else np.nan
    r["ho_loss_near_pct"] = 100.0 * (1 - got[near].mean()) if near.any() else np.nan
    r["ho_loss_away_pct"] = 100.0 * (1 - got[~near].mean()) if (~near).any() else np.nan
    return hos


def analyse_run(prefix):
    meta = pd.read_csv(prefix + "_meta.csv").iloc[0].to_dict()
    tx = pd.read_csv(prefix + "_tx.csv")
    rx = pd.read_csv(prefix + "_rx.csv")
    ues = pd.read_csv(prefix + "_ues.csv")
    phy = pd.read_csv(prefix + "_phy.csv")
    rrc = pd.read_csv(prefix + "_rrc.csv")
    w0 = float(meta["warmup_s"])
    T = float(meta["sim_time_s"])
    w1 = w0 + T

    fm_tx, fm_rx = flowmon_counts(prefix + "_flowmon.xml")
    app_tx_all, app_rx_all = len(tx), len(rx)

    rx = rx.drop_duplicates(["flow", "seq"])
    rx["delay_ms"] = (rx["t_rx_s"] - rx["t_tx_s"]) * 1e3
    txw = tx[(tx.t_tx_s >= w0) & (tx.t_tx_s < w1)]
    rxw = rx[(rx.t_tx_s >= w0) & (rx.t_tx_s < w1)]
    kind = dict(zip(ues.flow, ues.type))
    txw = txw.assign(type=txw.flow.map(kind))
    rxw = rxw.assign(type=rxw.flow.map(kind))

    r = {k: meta[k] for k in ["tag", "rat", "variant", "n_sensors", "n_video", "seed", "scheduler",
                              "video_dir", "numerology", "nr_bw_mhz", "nr_freq_ghz", "tdd_pattern",
                              "run_wall_s", "peak_rss_mb"]}
    for k in ("ue_speed_mps", "hysteresis_db", "ttt_ms"):  # absent in runs made before the final
        r[k] = meta.get(k, np.nan)
    # ---------------- sensors
    st, sr = txw[txw.type == "sensor"], rxw[rxw.type == "sensor"]
    d = sr["delay_ms"].to_numpy()
    # sanity numbers: offered load, window, samples
    r["window_s"] = T
    r["sensor_sent"] = len(st)
    r["sensor_samples"] = len(sr)
    r["sensor_offered_pps"] = len(st) / T
    r["sensor_offered_kbps"] = st["bytes"].sum() * 8 / T / 1e3
    r["sensor_lat_mean_ms"] = d.mean() if len(d) else np.nan
    for q in (50, 95, 99):
        r[f"sensor_lat_p{q}_ms"] = np.percentile(d, q) if len(d) else np.nan
    r["sensor_jitter_ms"] = jitter(sr)
    r["sensor_pdr_pct"] = 100.0 * len(sr) / len(st) if len(st) else np.nan
    per_flow_pdr = (sr.groupby("flow").size() / st.groupby("flow").size()).fillna(0) * 100
    r["sensor_pdr_min_flow_pct"] = per_flow_pdr.min() if len(per_flow_pdr) else np.nan
    # ---------------- video
    vt, vr = txw[txw.type == "video"], rxw[rxw.type == "video"]
    r["video_samples"] = len(vr)
    r["video_offered_pps"] = len(vt) / T
    r["video_offered_mbps"] = vt["bytes"].sum() * 8 / T / 1e6
    vflows = sorted(ues.flow[ues.type == "video"])
    gp = vr.groupby("flow")["bytes"].sum().reindex(vflows, fill_value=0) * 8 / T / 1e6
    r["video_goodput_mbps_per_ue"] = gp.mean() if len(gp) else np.nan
    r["video_goodput_min_ue_mbps"] = gp.min() if len(gp) else np.nan
    r["video_jain"] = (gp.sum() ** 2) / (len(gp) * (gp ** 2).sum()) if len(gp) and gp.sum() > 0 else np.nan
    r["video_loss_pct"] = 100.0 * (1 - len(vr) / len(vt)) if len(vt) else np.nan
    dv = vr["delay_ms"].to_numpy()
    r["video_lat_p50_ms"] = np.percentile(dv, 50) if len(dv) else np.nan
    r["video_lat_p95_ms"] = np.percentile(dv, 95) if len(dv) else np.nan
    stalls = []
    vr_rxw = rx[(rx.t_rx_s >= w0) & (rx.t_rx_s < w1) & rx.flow.isin(vflows)]
    for f in vflows:
        g = vr_rxw[vr_rxw.flow == f]
        bins = np.floor(g.t_rx_s - w0).astype(int)
        mbps = (g.groupby(bins)["bytes"].sum().reindex(range(int(T)), fill_value=0) * 8 / 1e6)
        stalls.append((mbps < 0.9 * 2.0).mean())
    r["video_stall_frac"] = float(np.mean(stalls)) if stalls else np.nan
    # ---------------- cells
    serv = dict(zip(ues.flow, ues.serving_cell))
    cell_mbps = rxw.assign(cell=rxw.flow.map(serv)).groupby("cell")["bytes"].sum() * 8 / T / 1e6
    r["cell_tput_total_mbps"] = cell_mbps.sum()
    r["ues_per_cell"] = "/".join(str(v) for v in ues.serving_cell.value_counts().sort_index())
    # ---------------- RRC / PHY diagnostics
    r["rlf"] = int((rrc.event == "RADIO_LINK_FAILURE").sum())
    r["handovers"] = int((rrc.event == "HANDOVER_END_OK").sum())
    r["unattached_ues"] = int((ues.serving_cell < 0).sum())
    pj = phy.merge(ues[["flow", "type"]], on="flow")
    for t in ("sensor", "video"):
        g = pj[pj.type == t]
        n = g.tb_first.sum()
        r[f"{t}_ul_bler_pct"] = 100.0 * g.tb_first_err.sum() / n if n else np.nan
        r[f"{t}_ul_mcs_mean"] = (g.mcs_mean * g.tb_first).sum() / n if n else np.nan
        r[f"{t}_pusch_at_pmax_frac"] = g.pusch_at_pmax_frac.mean()
        r[f"{t}_retx_per_tb"] = g.tb_retx.sum() / n if n else np.nan
        # failed TBs that never got a retransmission (HARQ process dropped) per 1000 TBs
        unrec = (g.tb_first_err + g.tb_retx_err - g.tb_retx).clip(lower=0).sum()
        # only for NR: LENA's LTE UL trace numbers HARQ attempts from the eNB's HARQ buffer and
        # the difference does not show up as application loss, so it is not interpretable there
        r[f"{t}_harq_dropped_per_1k_tb"] = 1000.0 * unrec / n if n and meta["rat"] == "nr" else np.nan
    sp = pj[pj.type == "sensor"]
    r["sr_per_sensor_pkt"] = sp.sr_count.sum() / max(1, len(tx[tx.flow.map(kind) == "sensor"]))
    r["dlctrl_below_qout_frac"] = pj.dlctrl_below_qout_frac.mean() if "dlctrl_below_qout_frac" in pj else np.nan
    # ---------------- cross-check
    r["flowmon_tx_match"] = int(fm_tx == app_tx_all) if not math.isnan(fm_tx) else -1
    r["flowmon_rx_match"] = int(fm_rx == app_rx_all) if not math.isnan(fm_rx) else -1

    # ---------------- per UE
    flows = []
    for _, u in ues.iterrows():
        f = u.flow
        s_ = txw[txw.flow == f]
        g = rxw[rxw.flow == f]
        p = phy[phy.flow == f].iloc[0]
        ss = int(u.serving_site) if u.serving_site >= 0 else None
        flows.append({
            "tag": meta["tag"], "rat": meta["rat"], "variant": meta["variant"], "seed": meta["seed"],
            "flow": f, "type": u.type, "serving_cell": u.serving_cell,
            "cl_ul_serving_db": u[f"cl_ul{ss}_db"] if ss is not None else np.nan,
            "los_serving": u[f"los{ss}"] if ss is not None else np.nan,
            "dl_geometry_db": u.dl_geometry_db,
            "sent": len(s_), "received": len(g),
            "pdr_pct": 100.0 * len(g) / len(s_) if len(s_) else np.nan,
            "goodput_mbps": g.bytes.sum() * 8 / T / 1e6,
            "lat_p50_ms": g.delay_ms.median() if len(g) else np.nan,
            "lat_p95_ms": g.delay_ms.quantile(0.95) if len(g) else np.nan,
            "ul_bler_pct": 100.0 * p.tb_first_err / p.tb_first if p.tb_first else np.nan,
            "ul_mcs_mean": p.mcs_mean, "pusch_sinr_db": p.pusch_sinr_db_mean,
            "pusch_power_dbm": p.pusch_power_dbm_mean, "pusch_at_pmax_frac": p.pusch_at_pmax_frac,
            "sr_count": p.sr_count, "rlf": int(((rrc.event == "RADIO_LINK_FAILURE") & (rrc.ue == f)).sum()),
        })
    hos = None
    if meta.get("scenario", "static") == "mobility" and "mobile" in ues and (ues.mobile == 1).any():
        hos = handover_kpis(r, rx, txw, rxw, ues, rrc, w0, w1)
    return r, pd.DataFrame(flows), d, hos


KPI_POINT_KEYS = ["rat", "variant", "n_sensors", "n_video"]

SUMMARY = [
    ("window_s", "Measurement window (s), after 5 s warm-up", 0),
    ("sensor_offered_pps", "Sensor offered load (packets/s, all sensors)", 1),
    ("sensor_offered_kbps", "Sensor offered load (kbit/s, UDP payload)", 1),
    ("video_offered_mbps", "Video offered load (Mbit/s, all cameras, UDP payload)", 2),
    ("sensor_samples", "Sensor latency samples per run", 0),
    ("video_samples", "Video latency samples per run", 0),
    ("sensor_lat_mean_ms", "Sensor latency mean (ms)", 2),
    ("sensor_lat_p50_ms", "Sensor latency p50 (ms)", 2),
    ("sensor_lat_p95_ms", "Sensor latency p95 (ms)", 2),
    ("sensor_lat_p99_ms", "Sensor latency p99 (ms)", 2),
    ("sensor_jitter_ms", "Sensor jitter (ms)", 2),
    ("sensor_pdr_pct", "Sensor PDR (%)", 2),
    ("sensor_pdr_min_flow_pct", "Sensor PDR, worst UE (%)", 1),
    ("video_goodput_mbps_per_ue", "Video goodput per UE (Mbit/s)", 3),
    ("video_loss_pct", "Video loss (%)", 2),
    ("video_lat_p50_ms", "Video latency p50 (ms)", 1),
    ("video_lat_p95_ms", "Video latency p95 (ms)", 1),
    ("video_stall_frac", "Video stall fraction (1-s bins < 1.8 Mbit/s)", 3),
    ("video_jain", "Jain index, video goodput", 3),
    ("cell_tput_total_mbps", "Aggregate throughput, 3 cells (Mbit/s)", 2),
    ("video_ul_bler_pct", "Video UL first-tx BLER (%)", 1),
    ("sensor_ul_bler_pct", "Sensor UL first-tx BLER (%)", 1),
    ("video_harq_dropped_per_1k_tb", "Video TBs failed, never retransmitted (per 1000)", 1),
    ("sr_per_sensor_pkt", "Scheduling requests per sensor packet", 2),
    ("rlf", "Radio link failures per run", 1),
    ("ue_speed_mps", "Speed of the moving UEs (m/s)", 1),
    ("ho_count", "Handovers completed per run", 1),
    ("ho_per_mobile_ue", "Handovers per moving UE", 2),
    ("ho_pingpong", "Ping-pong handovers per run (return within 1 s)", 1),
    ("ho_failures", "Handover failures per run", 1),
    ("ho_exec_ms", "Handover execution time, start to end (ms)", 1),
    ("ho_samples_video", "Handovers of cameras with a measured gap, per run", 1),
    ("ho_interruption_video_mean_ms", "Interruption, cameras: mean over handovers (ms)", 1),
    ("ho_interruption_video_max_ms", "Interruption, cameras: worst handover of the run (ms)", 1),
    ("video_gap_p99_no_ho_ms", "Cameras, p99 inter-arrival gap away from handovers (ms)", 1),
    ("ho_near_time_frac", "Moving cameras: share of packets sent within ±1 s of a handover", 3),
    ("ho_loss_near_pct", "Moving cameras: loss within ±1 s of a handover (%)", 2),
    ("ho_loss_away_pct", "Moving cameras: loss elsewhere (%)", 2),
    ("ho_interruption_sensor_mean_ms", "Interruption, moving sensors: mean (ms; send period 100-500 ms)", 0),
    ("mobile_sensor_samples", "Moving sensors: latency samples per run", 0),
    ("mobile_sensor_lat_mean_ms", "Moving sensors: latency mean (ms)", 2),
    ("mobile_sensor_lat_p50_ms", "Moving sensors: latency p50 (ms)", 2),
    ("mobile_sensor_lat_p95_ms", "Moving sensors: latency p95 (ms)", 2),
    ("mobile_sensor_pdr_pct", "Moving sensors: PDR (%)", 2),
    ("static_sensor_lat_p50_ms", "Static sensors, same runs: latency p50 (ms)", 2),
    ("static_sensor_lat_p95_ms", "Static sensors, same runs: latency p95 (ms)", 2),
    ("static_sensor_pdr_pct", "Static sensors, same runs: PDR (%)", 2),
    ("mobile_video_loss_pct", "Moving cameras: loss (%)", 2),
    ("run_wall_s", "Run time per simulation (s)", 1),
    ("peak_rss_mb", "Peak memory (MB)", 0),
]


def write_summary(pts, path):
    """markdown table: one column per configuration, mean +- 95 % CI half-width"""
    cols = [f"{r.rat.upper()} {r.variant} ({int(r.n_sensors)},{int(r.n_video)})" for r in pts.itertuples()]
    lines = ["| KPI | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for k, name, nd in SUMMARY:
        if k not in pts:
            continue
        cells = []
        for _, r in pts.iterrows():
            v, c = r[k], r.get(k + "_ci95", float("nan"))
            if isinstance(v, float) and math.isnan(v):
                cells.append("n/a")
            elif isinstance(c, float) and not math.isnan(c) and r.n_seeds > 1:
                cells.append(f"{v:.{nd}f} ± {c:.{nd}f}")
            else:
                cells.append(f"{v:.{nd}f}")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines.append("")
    lines.append(f"n seeds: " + ", ".join(f"{c}: {int(n)}" for c, n in zip(cols, pts.n_seeds)))
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True, nargs="+", help="one or more result directories")
    ap.add_argument("--out", default=None, help="where the KPI tables go (default: first --results)")
    ap.add_argument("--plots", default=None)
    ap.add_argument("--loads", nargs="+", default=None, metavar="S,V",
                    help="keep only these load points, e.g. --loads 50,10")
    a = ap.parse_args()
    out = a.out or a.results[0]
    os.makedirs(out, exist_ok=True)
    plots = a.plots or os.path.join(out, "plots")
    runs, flows, cdfs, hos_all = [], [], {}, []
    metas = []
    for d in a.results:
        # runs found loose in the folder (e.g. just simulated) ...
        loose = {os.path.basename(m): m for m in glob.glob(os.path.join(d, "*_meta.csv"))}
        # ... plus the shipped runs packed in raw*.tar.gz (unpacked once into <dir>/raw/);
        # a loose run replaces the packed run with the same name, never the whole set
        raw = os.path.join(d, "raw")
        packed = sorted(glob.glob(os.path.join(d, "raw*.tar.gz")))
        if packed and not glob.glob(os.path.join(raw, "*_meta.csv")):
            import tarfile
            for pk in packed:
                print(f"unpacking {pk} -> {raw}")
                with tarfile.open(pk) as t:
                    try:
                        t.extractall(raw, filter="data")
                    except TypeError:  # Python without extraction filters
                        t.extractall(raw)
        runs_here = {os.path.basename(m): m for m in glob.glob(os.path.join(raw, "*_meta.csv"))}
        runs_here.update(loose)
        metas += runs_here.values()
    metas = sorted(metas, key=os.path.basename)
    if a.loads:
        keep = tuple(f"_s{l.split(',')[0]}_v{l.split(',')[1]}_seed" for l in a.loads)
        metas = [m for m in metas if any(k in os.path.basename(m) for k in keep)]
    for m in metas:
        prefix = m[: -len("_meta.csv")]
        r, f, d, hos = analyse_run(prefix)
        if hos is not None:
            hos_all.append(hos)
        runs.append(r)
        flows.append(f)
        key = (r["rat"], r["variant"], r["n_sensors"], r["n_video"])
        cdfs.setdefault(key, []).append(d)
    if not runs:
        raise SystemExit(f"no *_meta.csv in {a.results}")
    a.results = out
    runs = pd.DataFrame(runs).sort_values(KPI_POINT_KEYS + ["seed"])
    flows = pd.concat(flows)
    runs.to_csv(os.path.join(a.results, "kpi_runs.csv"), index=False, float_format="%.4f")
    flows.to_csv(os.path.join(a.results, "kpi_flows.csv"), index=False, float_format="%.4f")

    hos_all = pd.concat(hos_all) if hos_all else None
    if hos_all is not None:
        hos_all.to_csv(os.path.join(a.results, "kpi_handovers.csv"), index=False, float_format="%.6f")

    num = [c for c in runs.columns if c not in KPI_POINT_KEYS + ["tag", "seed", "scheduler", "video_dir",
                                                                  "tdd_pattern", "ues_per_cell"]
           and pd.api.types.is_numeric_dtype(runs[c])]
    pts = []
    for key, g in runs.groupby(KPI_POINT_KEYS, sort=False):
        p = dict(zip(KPI_POINT_KEYS, key))
        p["n_seeds"] = len(g)
        for c in num:
            p[c] = g[c].mean()
            p[c + "_ci95"] = ci_half(g[c])
        pts.append(p)
    pts = pd.DataFrame(pts)
    pts.to_csv(os.path.join(a.results, "kpi_points.csv"), index=False, float_format="%.4f")

    show = ["sensor_lat_p50_ms", "sensor_lat_p95_ms", "sensor_pdr_pct", "video_goodput_mbps_per_ue",
            "video_loss_pct", "video_lat_p95_ms", "video_ul_bler_pct", "rlf", "run_wall_s"]
    with pd.option_context("display.width", 250, "display.max_columns", 50):
        cols = KPI_POINT_KEYS + ["n_seeds"] + [c for s in show for c in (s, s + "_ci95")]
        print(pts[cols].round(3).to_string(index=False))
    fm = runs[runs.flowmon_tx_match >= 0]
    ok = fm[(fm.flowmon_tx_match == 1) & (fm.flowmon_rx_match == 1)]
    print(f"FlowMonitor cross-check: {len(ok)}/{len(fm)} runs with FlowMonitor match the application logs")

    write_summary(pts, os.path.join(out, "kpi_summary.md"))
    try:
        import plot_kpis
        plot_kpis.make_plots(runs, pts, flows, cdfs, plots, hos_all)
    except ImportError as e:
        print("plots skipped:", e)


if __name__ == "__main__":
    main()

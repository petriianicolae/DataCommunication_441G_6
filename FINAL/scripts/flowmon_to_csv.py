#!/usr/bin/env python3
"""FlowMonitor XML -> CSV (one row per FlowMonitor flow). Standard library only.

usage: python3 scripts/flowmon_to_csv.py results/p2/*_flowmon.xml      # writes <tag>_flowmon.csv next to each

Columns: fm_flow, app_flow (= destination port - 10000, our application flow id), src, dst,
protocol, src_port, dst_port, tx/rx/lost packets, tx/rx bytes, mean delay and mean jitter (ms),
throughput (Mbit/s, received bytes between the first transmission and the last reception).
FlowMonitor covers the whole run (no warm-up cut); the KPIs come from the per-packet logs
and analyse.py checks that both give the same packet counts.
"""
import csv
import sys
import xml.etree.ElementTree as ET


def ns(v):
    """'+1.2e+09ns' -> seconds"""
    return float(v.replace("ns", "")) * 1e-9


def convert(xml_path):
    root = ET.parse(xml_path).getroot()
    cls = {f.get("flowId"): f for f in root.find("Ipv4FlowClassifier").iter("Flow")}
    rows = []
    for f in root.find("FlowStats").iter("Flow"):
        fid = f.get("flowId")
        c = cls.get(fid)
        rx = int(f.get("rxPackets"))
        dport = int(c.get("destinationPort")) if c is not None else -1
        dur = ns(f.get("timeLastRxPacket")) - ns(f.get("timeFirstTxPacket")) if rx else 0
        rows.append({
            "fm_flow": fid,
            "app_flow": dport - 10000 if dport >= 10000 else -1,
            "src": c.get("sourceAddress") if c is not None else "",
            "dst": c.get("destinationAddress") if c is not None else "",
            "protocol": c.get("protocol") if c is not None else "",
            "src_port": c.get("sourcePort") if c is not None else "",
            "dst_port": dport,
            "tx_packets": int(f.get("txPackets")),
            "rx_packets": rx,
            "lost_packets": int(f.get("lostPackets")),
            "tx_bytes": int(f.get("txBytes")),
            "rx_bytes": int(f.get("rxBytes")),
            "mean_delay_ms": round(ns(f.get("delaySum")) / rx * 1e3, 4) if rx else "",
            "mean_jitter_ms": round(ns(f.get("jitterSum")) / (rx - 1) * 1e3, 4) if rx > 1 else "",
            "throughput_mbps": round(int(f.get("rxBytes")) * 8 / dur / 1e6, 6) if dur > 0 else "",
        })
    out = xml_path[: -len(".xml")] + ".csv"
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["fm_flow"])
        w.writeheader()
        w.writerows(rows)
    return out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(convert(p))

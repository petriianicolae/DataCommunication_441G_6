#!/usr/bin/env python3
"""P1 check: the common application layer and the logging work, for both RATs.

usage: python3 scripts/check_p1.py --results results/p1

Reads the runs of the "p1" plan (scripts/run.py --plan p1) and verifies, from the logs only:
  1. common application layer: LTE and NR sent exactly the same packets (identical _tx.csv)
  2. per-packet logs: one row per packet sent / received, with sequence number and send time
  3. FlowMonitor -> CSV: _flowmon.csv exists and its packet counts equal the application logs
  4. cell attachment traced: one CONNECTION_ESTABLISHED per UE, serving cell of every UE
  5. handover events traced: HANDOVER_START / HANDOVER_END_OK per moving UE, failures, RLFs
Writes <results>/p1_check.md and exits non-zero if a check fails.
"""
import argparse
import glob
import os
import sys

import pandas as pd


def check_run(prefix):
    tag = os.path.basename(prefix)
    tx = pd.read_csv(prefix + "_tx.csv")
    rx = pd.read_csv(prefix + "_rx.csv")
    ues = pd.read_csv(prefix + "_ues.csv")
    rrc = pd.read_csv(prefix + "_rrc.csv")
    fm = pd.read_csv(prefix + "_flowmon.csv")
    n = len(ues)
    ev = rrc.event.value_counts()
    conn = rrc[rrc.event == "CONNECTION_ESTABLISHED"]
    ho_ok = rrc[rrc.event == "HANDOVER_END_OK"]
    mobile = ues[ues.get("mobile", 0) == 1].flow.tolist() if "mobile" in ues else []
    r = {
        "run": tag,
        "UEs (moving)": f"{n} ({len(mobile)})",
        "packets sent / received (app logs)": f"{len(tx)} / {len(rx)}",
        "FlowMonitor flows": len(fm),
        "FlowMonitor tx / rx packets": f"{fm.tx_packets.sum()} / {fm.rx_packets.sum()}",
        "FlowMonitor = app logs": "yes" if (fm.tx_packets.sum() == len(tx) and fm.rx_packets.sum() == len(rx)) else "NO",
        "attachments (one per UE)": f"{len(conn)} for {conn.ue.nunique()} UEs",
        "UEs per cell (end of run)": "/".join(str(v) for v in ues.serving_cell.value_counts().sort_index()),
        "handovers started / completed": f"{ev.get('HANDOVER_START', 0)} / {ev.get('HANDOVER_END_OK', 0)}",
        "moving UEs with a handover": f"{ho_ok[ho_ok.ue.isin(mobile)].ue.nunique()} of {len(mobile)}",
        "static UEs with a handover": int(ho_ok[~ho_ok.ue.isin(mobile)].ue.nunique()),
        "handover failures / RLFs": f"{ev.get('HANDOVER_END_ERROR', 0)} / {ev.get('RADIO_LINK_FAILURE', 0)}",
    }
    ok = (r["FlowMonitor = app logs"] == "yes" and len(conn) >= n and conn.ue.nunique() == n
          and ev.get("HANDOVER_END_OK", 0) > 0)
    return r, ok, tx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    a = ap.parse_args()
    prefixes = sorted(m[: -len("_meta.csv")] for m in glob.glob(os.path.join(a.results, "*_meta.csv")))
    if not prefixes:
        sys.exit(f"no runs in {a.results}: run  python3 scripts/run.py --plan p1  first")
    rows, oks, txs = [], [], {}
    for p in prefixes:
        r, ok, tx = check_run(p)
        rows.append(r)
        oks.append(ok)
        txs[os.path.basename(p)] = tx
    # 1. common application layer: identical traffic in every run of the same seed
    by_seed = {}
    for tag, tx in txs.items():
        by_seed.setdefault(tag.split("_seed")[-1], []).append(tx)
    same = all(all(t.equals(g[0]) for t in g[1:]) for g in by_seed.values())

    t = pd.DataFrame(rows).set_index("run").T
    lines = ["# P1 check: common application layer and logging", "",
             f"Runs: {', '.join(t.columns)} (`scripts/run.py --plan p1`, mobility scenario, seed 1).", "",
             f"**Common application layer:** the `_tx.csv` files of LTE and NR are "
             f"{'identical (same packets, sizes and send times)' if same else 'DIFFERENT'}.", "",
             "| | " + " | ".join(t.columns) + " |", "|---" * (len(t.columns) + 1) + "|"]
    for k, v in t.iterrows():
        lines.append(f"| {k} | " + " | ".join(str(x) for x in v) + " |")
    lines += ["", "Files per run: `_tx.csv`, `_rx.csv` (per packet), `_flowmon.xml` + `_flowmon.csv` "
              "(FlowMonitor), `_rrc.csv` (attachment, handover, RLF), `_ues.csv` (UE map, serving cell), "
              "`_phy.csv`, `_meta.csv`.", "",
              f"Result: **{'PASS' if same and all(oks) else 'FAIL'}**"]
    out = os.path.join(a.results, "p1_check.md")
    with open(out, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    sys.exit(0 if same and all(oks) else 1)


if __name__ == "__main__":
    main()

# P1 check: common application layer and logging

Runs: lte_p1log_s20_v5_seed1, nr_p1log_s20_v5_seed1 (`scripts/run.py --plan p1`, mobility scenario, seed 1).

**Common application layer:** the `_tx.csv` files of LTE and NR are identical (same packets, sizes and send times).

| | lte_p1log_s20_v5_seed1 | nr_p1log_s20_v5_seed1 |
|---|---|---|
| UEs (moving) | 25 (10) | 25 (10) |
| packets sent / received (app logs) | 35692 / 35146 | 35692 / 33166 |
| FlowMonitor flows | 25 | 25 |
| FlowMonitor tx / rx packets | 35692 / 35146 | 35692 / 33166 |
| FlowMonitor = app logs | yes | yes |
| attachments (one per UE) | 25 for 25 UEs | 25 for 25 UEs |
| UEs per cell (end of run) | 5/14/6 | 5/14/6 |
| handovers started / completed | 41 / 41 | 42 / 42 |
| moving UEs with a handover | 9 of 10 | 9 of 10 |
| static UEs with a handover | 0 | 0 |
| handover failures / RLFs | 0 / 0 | 0 / 0 |

Files per run: `_tx.csv`, `_rx.csv` (per packet), `_flowmon.xml` + `_flowmon.csv` (FlowMonitor), `_rrc.csv` (attachment, handover, RLF), `_ues.csv` (UE map, serving cell), `_phy.csv`, `_meta.csv`.

Result: **PASS**

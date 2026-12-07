# P0 evidence

Built by `DEMOS=1 bash scripts/setup.sh` (ns-3.48 at d2add90b, nr v5.1 at cedceadd, optimized build).

- `cttc-nr-demo.txt`: `./ns3 run cttc-nr-demo` (default arguments). Flow 1: 10.24 Mbit/s offered,
  10.237 Mbit/s received, mean delay 0.276 ms; flow 2: 102.4 Mbit/s offered, 102.23 Mbit/s
  received, mean delay 0.901 ms. This is the same output as the P0 report of the previous version,
  so the two builds behave identically.
- `lena-simple-epc.txt` and the `*Stats.txt` files: `./ns3 run lena-simple-epc` (2 eNBs, 2 UEs, EPC).
  The example prints nothing; its LENA trace files are the evidence: MCS 28 in DL and UL, all transport
  blocks correct (`DlRxPhyStats.txt`, `UlRxPhyStats.txt`).
- Handover support (brief pitfall: "confirm in P0 that your nr version supports handover") is shown
  by the P1 logging check in `../p1/` (mobility scenario, LTE and NR: 12 handovers each, no failure).

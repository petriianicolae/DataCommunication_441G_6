# Data Communications, Project 6: LTE vs 5G NR for mixed IoT traffic

Group 441Gb: Nancă Cristian, Petriia Iulian-Nicolae, Stan Alexandru-Gabriel

We compare LTE (ns-3 LENA) and 5G NR (5G-LENA) carrying the same mixed IoT traffic in the same
3-site urban-macro layout. The traffic is low-rate uplink sensors (128 B at 2–10 Hz) and 2 Mbit/s
uplink video cameras. Both RATs get identical UE positions, radio channel and traffic, so every
difference comes from the radio technology or its simulator model.

**Main results** (5 seeds per point, mean ± 95 % confidence interval):

- **Latency.** NR has the lower median sensor latency at every load: 10.2–10.5 ms against
  13.5–14.1 ms for LTE. Numerology is the lever: 19.5 ms at μ = 0 and 5.7 ms at μ = 2.
- **Bandwidth and scheduler.** No measurable effect at the brief's loads, which never fill a cell.
- **Reliability.** LTE delivers ≥ 99.9 % of packets. NR loses 3.5–9.2 % of the uplink video,
  which we trace to the 5G-LENA uplink HARQ model, not to NR itself. With the video in the
  downlink, NR loses ≤ 0.3 %.
- **Handover.** Both RATs make the same handovers (about 41 per run for 10 vehicles) with no
  failures. The video stream is interrupted for 61 ms in NR and 88 ms in LTE.

## Repository layout

The repository follows the phases of the project brief:

| Folder | Content |
|---|---|
| [`P0_step/`](./P0_step/) | P0: the roadmap document (`P0.pdf`), the first ns-3 working tree with the demo outputs and the first P1 prototype (`test_scenarious/`), and LTE trace statistics (`Evidences/`) |
| [`MIDTERM/`](./MIDTERM/) | Midterm: the midterm report (`documentation_05_11_2026.pdf` / `.docx`), the P1 logging runs (`P1/`) and the P2 results (`P2/p2/`) |
| [`FINAL/`](./FINAL/) | Final version: the simulator (`sim/p6-iot.cc`), all scripts (`scripts/`), the results of every phase (`results/`) and the report figures (`docs/figures/`) |

`FINAL/` is self-contained: its scripts rebuild the simulator and reproduce every result of P1–P4
and the extensions. The ns-3 trees (`MIDTERM/ns-3.48/`, `FINAL/ns-3.48/`) are build folders.
`FINAL/scripts/setup.sh` recreates `FINAL/ns-3.48/`, which is git-ignored.

## What we did in each phase

### P0: foundations

- Built ns-3 and ran the two reference demos, `lena-simple-epc` (LTE) and `cttc-nr-demo` (NR).
  - The roadmap is [`P0_step/P0.pdf`](./P0_step/P0.pdf).
  - The demo outputs are in [`P0_step/test_scenarious/`](./P0_step/test_scenarious/)
    (`p0_5g_cttc_nr_demo.txt`, `output_cttc_nr_demo.txt`).
  - The LENA trace statistics (MAC, RLC, PDCP, PHY, SINR, interference) are in
    [`P0_step/Evidences/`](./P0_step/Evidences/).
- For the final version, the set-up is automated and pinned. `FINAL/scripts/setup.sh` installs
  **ns-3.48** and **5G-LENA nr v5.1** (the brief asks for v5.0 or newer) from their official
  repositories and refuses to build unless they are at the release commits (see *Running*).
  Neither simulator is modified.
- We re-ran both demos with that build: [`FINAL/results/p0/`](./FINAL/results/p0/). The
  `cttc-nr-demo` output is identical to the P0 one: flow 1 receives 10.24 Mbit/s with 0.276 ms
  mean delay, flow 2 receives 102.23 Mbit/s with 0.901 ms.
- The brief's pitfall, that the nr version must support handover, is confirmed by the P1 logging
  check: both RATs complete every handover with no failure.

### P1: common application layer and logging

- **First prototype**, in [`P0_step/test_scenarious/`](./P0_step/test_scenarious/):
  - `scratch/project6-p1-iot.cc` generates the sensor and video traffic and records FlowMonitor
    and RRC events.
  - `p1_flowmon_to_csv.py` converts FlowMonitor XML to CSV.
  - `p1_outputs/` holds an example LTE run, the analysis scripts and the first KPI plots.
- **Final implementation**: one simulation program for both RATs,
  [`FINAL/sim/p6-iot.cc`](./FINAL/sim/p6-iot.cc). `--rat=lte` builds the network with LENA and
  `--rat=nr` with 5G-LENA. Topology, channel, traffic and core network are shared.
  - **Channel**: our own 3GPP TR 38.901 urban-macro model, `P6UmaLoss` (path loss, LOS
    probability, shadowing). It draws one value per UE–site link and seed, read by both RATs.
    `--mode=channelcheck` confirms it matches ns-3's own UMa model within 0.005 dB.
  - **Traffic**: `P6Source` / `P6Sink`. Sensors send 128 B at 2 Hz, rising to 10 Hz for 3 s every
    30 s; cameras send 1250 B every 5 ms (2 Mbit/s). Every packet carries a sequence number and
    its send time. For a given seed, LTE and NR send byte-identical traffic.
  - **Logs**: `_tx.csv` / `_rx.csv` (one row per packet), FlowMonitor XML and CSV, `_rrc.csv`
    (attachment, handover, radio link failure), `_phy.csv` (per-UE uplink counters), `_ues.csv`
    (UE map) and `_meta.csv` (parameters, run time, memory).
- **Logging check** with `FINAL/scripts/check_p1.py` on one LTE and one NR mobility run:
  - The midterm runs are in [`MIDTERM/P1/`](./MIDTERM/P1/).
  - The final runs and their report are in [`FINAL/results/p1/`](./FINAL/results/p1/)
    ([`p1_check.md`](./FINAL/results/p1/p1_check.md)): **PASS**.
  - Both RATs sent the same 35,692 packets, and FlowMonitor counts equal the application logs.
  - Each of the 25 UEs attached once.
  - 41 (LTE) and 42 (NR) handovers were completed, with 0 handover failures and 0 radio-link
    failures.

### P2: static baseline and diagnosis (midterm)

Results: [`MIDTERM/P2/p2/`](./MIDTERM/P2/p2/), the same data the final scripts use in
[`FINAL/results/p2/`](./FINAL/results/p2/). Report:
[`MIDTERM/documentation_05_11_2026.pdf`](./MIDTERM/documentation_05_11_2026.pdf).

- **Baseline** (`baseline/`): LTE vs NR at (20 sensors, 5 cameras), static UEs, with **5 seeds**
  (the brief asks for 1). Each KPI is reported as mean ± 95 % CI.
- **Simulator review.** Tracing single packets slot by slot showed that 5G-LENA's default
  attributes are not comparable with LENA:
  - **A.** A 2-byte leftover of every sensor packet waited for a 10 ms RLC timer and a new
    scheduling-request round, which added **14.5 ms per packet**.
  - **B.** The two simulators used different uplink link-adaptation rules.

  We corrected both with standard attributes (`--rlcBsrTimerMs=1 --nrUlAmc=shannon`). "NR fixed"
  is the corrected NR; "NR as-is" (the defaults) stays as a reference.
- **Midterm result.** Median sensor latency was 13.5 ms for LTE, 25.2 ms for NR as-is and
  **10.5 ms for NR fixed**. LTE delivered every packet; NR fixed delivered 98.1 % of sensor
  packets and lost 3.5 % of the video.
- **Diagnosis**:
  - *Single UE alone in the network* (`iso/`). Access latency: LTE 13.8 ms, NR as-is 23.4 ms,
    NR fixed 8.9 ms, and 18.9 / 5.2 ms at numerology 0 / 2. NR's latency follows its slot length.
  - *One factor at a time* (`diag/`, plotted in `combined/`). Starting from NR configured exactly
    like LTE (20 MHz, 15 kHz, uplink in every slot), we changed one parameter per step up to the
    real NR deployment. NR configured like LTE still lost 5.3 % of the video, so the loss comes
    from the 5G-LENA uplink model, not from NR's radio settings.
- **Sizing** (`sizing/`): run time and memory at the three load points. Every run takes under
  10 minutes, so the whole core matrix gets 5 seeds.
- **Demo** (`demo/`): LTE and NR at (20, 5) end to end in about 1 minute.

### P3: load matrix and NR sweeps (core matrix)

Results: [`FINAL/results/p3/`](./FINAL/results/p3/) ([`load/`](./FINAL/results/p3/load/),
[`sweeps/`](./FINAL/results/p3/sweeps/), [`videodl/`](./FINAL/results/p3/videodl/)). Each folder
holds the KPI tables (`kpi_runs.csv`, `kpi_points.csv`, `kpi_flows.csv`). `load/` and `sweeps/`
also have their plots, for example [`load/plots/load.png`](./FINAL/results/p3/load/plots/load.png).
The per-run logs are not in the repository; `run.py --plan load | sweeps | load-videodl`
regenerates them.

- **Load matrix**: (20, 5), (50, 10), (100, 10) × {LTE, NR} × 5 seeds, 30 runs.
- **NR sweeps** at (50, 10), one factor at a time: numerology 0, 40 MHz, round-robin scheduler.
  3 × 5 seeds, 15 runs.
- **Our own check**: the three load points again with the video streamed downlink, 30 runs. With
  a lightly loaded uplink, NR is as reliable as LTE and faster.

### P4: handover (core matrix)

Results: [`FINAL/results/p4/handover/`](./FINAL/results/p4/handover/). It holds the KPI tables,
[`kpi_handovers.csv`](./FINAL/results/p4/handover/kpi_handovers.csv) (one row per handover) and
[`plots/handover.png`](./FINAL/results/p4/handover/plots/handover.png). The per-run logs are not in
the repository; `run.py --plan handover` regenerates them.

- **Scenario.** 10 vehicles (5 sensors and 5 cameras, alternating in a convoy) drive east at
  15 m/s across two cell borders. The other 15 sensors stay static. Both RATs use A3 handover
  (hysteresis 3 dB, time-to-trigger 160 ms) over X2, 5 seeds, 10 runs.
- **Why cameras.** They send every 5 ms, so they can resolve the handover interruption; a sensor
  sends only every 100–500 ms.
- **Shadowing.** It changes smoothly along the road (AR(1), 50 m decorrelation distance), the same
  in both RATs.
- **KPIs.** Handovers, ping-pongs (a return within 1 s), handover and radio-link failures, the
  interruption (the longest gap between packet arrivals around each handover), and the latency
  of moving against static sensors.

### P5: analysis and report

- **Every number from the logs.** `FINAL/scripts/analyse.py` computes all KPIs with 95 %
  confidence intervals, and `FINAL/scripts/report_tables.py` writes the report tables to
  `FINAL/results/final_tables.md`. The report figures are drawn by
  `FINAL/scripts/make_report_figures.py` into [`FINAL/docs/figures/`](./FINAL/docs/figures/).
- **Mechanisms.** Every LTE–NR difference is traced to its cause. Latency is the access time,
  set by the slot length. NR's loss follows failed uplink transport blocks that 5G-LENA never
  retransmits (correlation 0.99 over 44 runs).
- **Reproducibility.** For a given seed the runs are deterministic: seed 1 gave byte-identical
  logs on a second machine with a different compiler.

### Extensions (after the core matrix)

- **C, numerology 2** ([`FINAL/results/ext/c-mu2/`](./FINAL/results/ext/c-mu2/)): NR at
  (20, 5) and (50, 10) × 5 seeds. The median sensor latency drops to 5.7 ms, 2.4× faster than
  LTE.
- **A, handover parameters** ([`FINAL/results/ext/a-handover/`](./FINAL/results/ext/a-handover/)):
  hysteresis {1, 3} dB × time-to-trigger {80, 160} ms, vehicular and pedestrian, both RATs ×
  5 seeds, 80 runs.
  - For vehicles, 1 dB gives about 10 ping-pongs per run instead of 1, and less LTE handover loss.
  - 80 ms and 160 ms trigger the same handovers, because both simulators measure only every
    200 ms.

## Running

Linux (Ubuntu 22.04+ or WSL), as a normal user. All commands run from `FINAL/`.

```bash
cd FINAL
sudo apt install git cmake g++ python3 python3-pandas python3-matplotlib python3-scipy
bash scripts/run_all.sh            # build (first time, 30-60 min) + 55-run core matrix + KPIs + plots + tables
EXT=1 bash scripts/run_all.sh      # + NR as-is reference, video-downlink check, extensions C and A
SEEDS="1" bash scripts/run_all.sh  # quick single-seed pass
```

Finished runs are skipped, so `run_all.sh` can be interrupted and restarted. Run time (sum over
runs on a 2-core VM): about 2.2 h for the core matrix and 5.1 h with `EXT=1`. Divide by the
number of parallel jobs (`JOBS=3`) for the wall-clock time.

`scripts/setup.sh` (called by `run_all.sh` when needed) clones ns-3 and 5G-LENA into
`FINAL/ns-3.48/` and checks the release commits:

| | tag | commit |
|---|---|---|
| ns-3 | `ns-3.48` | `d2add90b452d600cfb4859baed8e9ea633519447` |
| 5G-LENA | `v5.1` | `cedceadda17392c90587fb9400eb9b1f8c236713` |

`DEMOS=1 bash scripts/setup.sh` also builds the P0 demos.

Single steps:

```bash
python3 scripts/run.py --plan load --seeds 1 2 3 4 5 --jobs 2   # core: load | sweeps | handover
                                                                # others: p1 | p2 | diag | iso | sizing | demo
                                                                #         load-asis | load-videodl | extc | exta
python3 scripts/analyse.py --results results/p3/load            # KPIs, CIs, plots
python3 scripts/analyse.py --results results/p4/handover        # + handover KPIs (kpi_handovers.csv)
python3 scripts/report_tables.py                                # results/final_tables.md
python3 scripts/run.py --plan p1 && python3 scripts/check_p1.py --results results/p1   # P1 logging check
python3 scripts/run.py --plan demo --seeds 1 && python3 scripts/analyse.py --results results/p2/demo   # demo, ~1 min
bash scripts/run_midterm.sh                                     # the midterm bar alone (P2 baseline)
```

One run by hand (from `FINAL/ns-3.48/`):

```bash
./ns3 run "p6-iot --rat=nr --nSensors=20 --nVideo=5 --seed=1 --rlcBsrTimerMs=1 --nrUlAmc=shannon --outputDir=/tmp/x"
./ns3 run "p6-iot --PrintHelp"           # every option
./ns3 run "p6-iot --mode=channelcheck"   # our UMa model vs ns-3's
```

Main options: `--rat` (`lte`/`nr`), `--nSensors`, `--nVideo`, `--seed`, `--scheduler` (`pf`/`rr`),
`--videoDir` (`ul`/`dl`), `--numerology`, `--nrBandwidthMhz`, `--tddPattern`, `--rlcBsrTimerMs`
and `--nrUlAmc` (corrections A and B), `--scenario=mobility` with `--ueSpeed`, `--hysteresis`
and `--ttt`.

## Outputs

Per run, `<rat>_<variant>_s<sensors>_v<video>_seed<seed>_*`:

| File | Content |
|---|---|
| `_tx.csv`, `_rx.csv` | one row per application packet sent / received (flow, sequence number, send time) |
| `_ues.csv` | UE type, position, LOS and coupling loss to every site, serving cell |
| `_phy.csv` | per UE: uplink transport blocks, first-transmission errors, retransmissions, MCS, SINR, transmit power, scheduling requests |
| `_rrc.csv` | connection, handover and radio-link-failure events |
| `_meta.csv` | every parameter, run time, peak memory |
| `_flowmon.xml`, `_flowmon.csv` | FlowMonitor and its CSV; the packet counts equal the application logs |

Per results folder:

- `kpi_runs.csv`: one row per run.
- `kpi_points.csv`: mean and 95 % CI per configuration.
- `kpi_flows.csv`: one row per UE.
- `kpi_handovers.csv`: one row per handover, for mobility runs.
- `kpi_summary.md`: every KPI of every configuration, in readable form.
- `plots/`: the figures.
- `raw.tar.gz`: the per-run files, which `analyse.py` unpacks when needed. These are included for
  P2 and the extensions; for P3 and P4, re-run the plan first.

## KPI definitions

The measurement window is [5 s, 35 s) of simulated time on the packet's send time; the first 5 s
are a discarded warm-up. Each run gives one value per KPI. Tables give the mean over 5 seeds ±
the half-width of the 95 % confidence interval (Student t).

| KPI | Definition |
|---|---|
| Latency | receive time − send time of each packet; mean, p50, p95, p99 |
| Jitter | mean difference between consecutive packet delays of a sensor (RFC 3550 style) |
| PDR | packets received / packets sent |
| Video goodput, loss, stall | camera bytes received × 8 / 30 s; 100 − video PDR; share of 1 s intervals below 90 % of 2 Mbit/s |
| Aggregate throughput, Jain index | bytes received from all UEs × 8 / 30 s; fairness of the camera goodputs |
| Handovers, ping-pongs, failures | completed handovers; returns to the previous cell within 1 s; handover and radio-link failures |
| Interruption | longest gap between two packet arrivals of a UE that overlaps its handover |

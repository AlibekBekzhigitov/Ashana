# ASHANA — Spatial Visibility, Seat Selection, Group Coordination, and Observer Patrol Schedules in a Multi-Level University Cafeteria

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Dataset: 304,000 Episodes](https://img.shields.io/badge/Dataset-304%2C000%20Episodes-orange.svg)](data/)

**ASHANA** is a hybrid discrete-event and continuous-geometry agent-based simulation of a two-level university cafeteria (`12:30 – 14:00`, 156 seats), modeling pedestrian queue dynamics, thermal discomfort migration, solo and multi-agent seat-reservation tactics, staff patrol attention cones, and low-exposure navigation under uncertainty.

> **Preprint (Paper 1 — Solo Behavior):** *Spatial Visibility, Seat Selection, and Observer Patrol Schedules in a Multi-Level University Cafeteria: A Factorial Agent-Based Simulation and Symmetric Ablation Study* — see [`paper/paper_v1.md`](paper/paper_v1.md).  
> **Paper 2 (Group Coordination & Congestion, `v2.3`):** *Asynchronous Scout Reservation vs. Spatial Congestion in Multi-Agent Covert Seating* — see [`paper/paper_v2.md`](paper/paper_v2.md), [`group_behavior/`](group_behavior/), and [`visual_groups/`](visual_groups/).

![ASHANA 2D Canteen Simulation Demo](Simulation/First_simulation/ashana_demo.gif)

---

## Part I: Solo-Agent Methodological & Experimental Results (`v1.6.1`)

Using a $2 \times 2$ factorial design (`Floor` $\times$ `Seat Selection Policy`) across seven observation schedules with paired **Common Random Numbers (CRN)** ($N = 1,000$ scenarios per cell; **28,000 episodes** total), we conducted a **symmetric detection ablation** comparing an initial asymmetric specification (`v1.4`) against a strictly symmetric physical detection model (`v1.6.1`):

| Metric (Active Patrol Mean, $\tau \in [4, 30]\text{ min}$) | `v1.4` (Asymmetric Shield) | `v1.6.1` (Symmetric Ablation) | Key Takeaway |
| :--- | :---: | :---: | :--- |
| **`UP_RAND` Detection Rate** | 20.45% | **14.82%** | Shared neighbor shielding lowers baseline upper risk |
| **`UP_PREF` Detection Rate** | 11.90% | **11.27%** | Consistent micro-spatial protection upstairs (`-3.55 pp`) |
| **`DOWN_RAND` Detection Rate** | 13.80% | **5.45%** | Lower-floor isolation dominates random seating |
| **`DOWN_PREF` Detection Rate** | 3.85% | **4.50%** | **3.3× lower** detection risk vs. `UP_RAND` |
| **Main Seat Effect ($\Delta_{\text{seat}}$)** | +9.25 pp | **+2.25 pp** | Survives symmetric ablation (`95% CI > 0` across all schedules) |
| **Main Floor Effect ($\Delta_{\text{floor}}$)** | +7.35 pp | **+8.07 pp** | Architectural layout outweighs seat choice by **3.6 : 1** |
| **Upper Transit Exposure (`moving_sec`)** | — | **35.2%–36.1%** | Irreducible baseline exposure while walking to amenities |

---

## Part II: Multi-Agent Group Coordination & Congestion Results (`v2.3`)

Extending the framework to multi-agent uncredentialed groups ($K \in \{1, 2, 3, 4, 6\}$) across four seat-allocation policies (`RAND`, table-aware constrained $k$-NN `CLUSTER_PREF`, asynchronous `SCOUT_RESERVE`, and exposed `WORST`), we evaluated **276,000 group episodes** ($N = 500$ independent CRN seeds per cell) across peak demand (`demand_scale = 1.0`), calibrated moderate demand (`0.08`), scout queue head-start ablations (`--no-scout-head-start`), and waiting patience horizons (`120 s`, `240 s`, `480 s`), with strictly non-overlapping trajectory segments, bounded attention spillover ($\gamma = 0.50$, cap `500.0`), and explicit `final_floor` tracking:

| Floor | Group Size ($K$) | `RAND` (Cross / Success) | `CLUSTER_PREF` (Cross / Success) | `SCOUT_RESERVE` (Cross / Success) | `WORST` (Cross / Success) | Seat Wait (`CLUSTER` $\rightarrow$ `SCOUT`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **UP** | **1** | 9.53% / 86.73% | 5.33% / 90.93% | — | 13.73% / 82.53% | 37.3 s |
| **UP** | **2** | 16.07% / 70.67% | 12.40% / 74.33% | **10.07% / 75.33%** | 19.60% / 67.13% | 63.3 s $\rightarrow$ 65.5 s |
| **UP** | **3** | 20.20% / 57.33% | 15.67% / 61.87% | **14.20% / 65.27%** | 23.27% / 54.27% | 81.6 s $\rightarrow$ **70.3 s** |
| **UP** | **4** | 23.07% / 44.27% | 18.60% / 48.73% | **19.13% / 52.67%** | 27.07% / 40.27% | 134.2 s $\rightarrow$ **82.7 s** |
| **UP** | **6** | 26.80% / 27.13% | 22.40% / 31.53% | **25.87% / 41.00%** | 28.93% / 25.00% | 165.5 s $\rightarrow$ **89.9 s** |
| **DOWN** | **1** | 1.40% / 92.53% | 0.80% / 93.13% | — | 1.60% / 92.33% | 52.9 s |
| **DOWN** | **2** | 3.53% / 76.20% | 3.00% / 76.73% | 2.20% / 73.33% | 3.53% / 76.20% | 75.0 s $\rightarrow$ 80.8 s |
| **DOWN** | **3** | 3.47% / 59.47% | 3.67% / 59.27% | 4.33% / 57.47% | 4.80% / 58.13% | 76.6 s $\rightarrow$ 88.1 s |
| **DOWN** | **4** | 4.67% / 47.47% | 4.73% / 47.40% | 5.07% / 47.87% | 5.60% / 46.53% | 75.5 s $\rightarrow$ 91.1 s |
| **DOWN** | **6** | 7.07% / 31.80% | 6.20% / 32.67% | 7.13% / 33.20% | 7.27% / 31.60% | 64.1 s $\rightarrow$ 95.6 s |

*(Note: **Cross** = threshold crossing rate $S \ge 100$; **Success** = composite `seated_and_undetected` rate where all $K$ members successfully seat within the `240 s` patience horizon and remain undetected, averaged over $N = 500$ independent CRN seeds across active patrol schedules.)*

### Key Group-Behavior Takeaways (`v2.3`)

- **Asynchronous Scout Reservation Unlocks Scarce Seats Upstairs:** On the open upper floor (`UP`), `SCOUT_RESERVE` raises composite success (`seated_and_undetected`) for $K=6$ groups from **27.13%** (`RAND`) and **31.53%** (`CLUSTER_PREF`) to **41.00%** (**+13.87 pp**, 95% CI `[+10.76, +16.97]` vs. `RAND`; **+9.47 pp**, 95% CI `[+6.52, +12.41]` vs. `CLUSTER_PREF`) by boosting full-group seating completion (`46.40%` $\rightarrow$ `56.20%`) and cutting open-aisle seat-waiting time from **165.5 s** to **89.9 s**.
- **Robust Across Queue Head-Start Ablations, Patience Horizons & Moderate Demand:**
  - Removing the scout's water-queue bypass (`--no-scout-head-start`) shifts $K=6$ upper-floor success by only **1.67 pp** (`41.00%` vs. `39.33%`, 95% CI `[-0.14, +3.48]`), leaving a **+7.80 pp** advantage over non-scout `CLUSTER_PREF`.
  - Across patience horizons (`120 s`, `240 s`, `480 s`), `SCOUT_RESERVE` maintains a consistent lead over `CLUSTER_PREF` at $K=6$ upstairs (`+7.46 pp`, `+9.47 pp`, and `+12.53 pp`, respectively).
  - Under calibrated moderate demand (`demand_scale = 0.08`, with `6–10` free seats typically available), $K=6$ upper-floor success preserves the exact ranking: `SCOUT_RESERVE` (**50.27%**) > `CLUSTER_PREF` (**45.47%**) > `RAND` (**37.47%**).
- **Low Patrol Frequency Neutralizes Policy Choice Downstairs:** On the lower level (`DOWN`), infrequent observer patrols keep threshold crossings between `0.80%` and `7.27%`, rendering policy differences for $K \ge 3$ statistically indistinguishable from zero (`±1.80 pp`). For pairs ($K=2$) downstairs, `SCOUT_RESERVE` underperforms `CLUSTER_PREF` by **-3.40 pp** (`[-5.60, -1.20]`) due to unnecessary staircase synchronization when intact 4-seat tables are already available.
- **Congestion-Driven Group Fragmentation:** Under peak throughput (`718.0 ± 4.1` served students), table cohesion (`max_same_table / K`) decays from `~0.96` ($K=1$) to `0.61–0.64` ($K=2$), `0.39` ($K=4$), and `0.24–0.32` ($K=6$).

![Group Joint Success Rate](visual_groups/figures/fig1_success_rate_v23.png)

---

## Core Behavioral Mechanics

- **Two-Level Spatial Topology & Bottlenecks:**
  - **Upper Level (`UP`, 70 seats):** Houses the narrow entrance door (`DOOR_UP`), perimeter queue (`QUEUE ->`), service counter (`FOOD TAKE`), water/drink dispenser (`WATER/DRINK`), waste drop-off (`GARB`), restrooms (`WC`), structural pillar (`WALL`), and 70 seats.
  - **External Staircase (`W = 2` per direction):** Narrow bidirectional priority-queued link connecting the upper and lower halls, generating realistic yield-and-pass bottlenecks for tray-carrying agents.
  - **Lower Level (`DOWN`, 86 seats):** Cooler secondary dining hall with 86 seats, three load-bearing pillars (`WALL`), high-occlusion corner clusters, and secondary exit.
- **Thermodynamic Crowd Feedback:**
  - Upper-hall ambient temperature rises dynamically with agent density (up to `31.5°C`), increasing the probability that background students migrate downstairs after receiving their trays.
- **Table-Aware Constrained $k$-NN Seat Clustering & Scout Reservation (`v2.3`):**
  - `CLUSTER_PREF` hierarchically matches intact tables of capacity $\ge K$ maximizing `seat_utility` (geometric occlusion + neighbor-tray camouflage + exit connectivity), falling back to a constrained Euclidean $k$-NN subset around high-occlusion anchor seats under peak saturation.
  - `SCOUT_RESERVE` detaches one group member to pre-book seats asynchronously while teammates traverse service queues.
- **Non-Overlapping Trajectory Accounting & Bounded Spillover (`v2.3`):**
  - Open-ended synchronization holds (`WAIT_TEAM`) are explicitly truncated upon teammate arrival (`mean 8.7 s`, `max 57.8 s`), decoupling team synchronization from seat-scarcity waiting (`WAIT_SEAT`), while simultaneous group visibility applies bounded attention spillover ($\gamma = 0.50$, capped at `500.0`).

---

## Quick Start

### Solo-Agent Simulation & `2x2` Sweep (`v1.6.1`)
```bash
# Interactive Pygame replay
python3 Simulation/fixed_ashana_simulation.py

# Full 28,000-episode CRN factorial sweep
python3 Simulation/fixed_ashana_simulation.py --sweep --runs 1000

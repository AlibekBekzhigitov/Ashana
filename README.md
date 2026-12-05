# ASHANA — Spatial Visibility, Seat Selection, Group Coordination, and Observer Patrol Schedules in a Multi-Level University Cafeteria

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Dataset: 256,000 Episodes](https://img.shields.io/badge/Dataset-256%2C000%20Episodes-orange.svg)](data/)

**ASHANA** is a hybrid discrete-event and continuous-geometry agent-based simulation of a two-level university cafeteria (`12:30 – 14:00`, 156 seats), modeling pedestrian queue dynamics, thermal discomfort migration, solo and multi-agent seat-reservation tactics, staff patrol attention cones, and low-exposure navigation under uncertainty.

> **Preprint (Paper 1 — Solo Behavior):** *Spatial Visibility, Seat Selection, and Observer Patrol Schedules in a Multi-Level University Cafeteria: A Factorial Agent-Based Simulation and Symmetric Ablation Study* — see [`paper/paper_v1.md`](paper/paper_v1.md).  
> **Paper 2 (Group Coordination & Congestion, `v2.2`):** *Asynchronous Scout Reservation vs. Spatial Congestion in Multi-Agent Covert Seating* — see [`group_behavior/`](group_behavior/) and [`visual_groups/`](visual_groups/).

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

## Part II: Multi-Agent Group Coordination & Congestion Results (`v2.2`)

Extending the framework to multi-agent uncredentialed groups ($K \in \{1, 2, 3, 4, 6\}$) across four seat-allocation policies (`RAND`, table-aware constrained $k$-NN `CLUSTER_PREF`, asynchronous `SCOUT_RESERVE`, and exposed `WORST`), we evaluated **228,000 episodes** across peak demand (`demand_scale = 1.0`), moderate demand (`0.65`), and scout head-start ablations (`--no-scout-head-start`), with bounded attention spillover ($\gamma = 0.5$, cap `500.0`), split wait metrics (`wait_seat_sec` vs. `wait_team_sec`), and finite waiting patience (`240 s`):

| Floor | Group Size ($K$) | `RAND` (Cross / Success) | `CLUSTER_PREF` (Cross / Success) | `SCOUT_RESERVE` (Cross / Success) | `WORST` (Cross / Success) | Seat Wait (`CLUSTER` $\rightarrow$ `SCOUT`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **UP** | **1** | 9.00% / 87.27% | 5.33% / 90.93% | — | 13.33% / 82.93% | 37.3 s |
| **UP** | **2** | 15.27% / 71.47% | 12.20% / 74.53% | **9.80% / 74.80%** | 18.80% / 67.93% | 63.3 s $\rightarrow$ 65.5 s |
| **UP** | **3** | 19.07% / 58.47% | 14.93% / 62.60% | **13.40% / 65.07%** | 22.13% / 55.40% | 81.6 s $\rightarrow$ **70.3 s** |
| **UP** | **4** | 21.53% / 47.67% | 17.47% / 51.73% | **19.53% / 55.40%** | 24.73% / 44.47% | 94.2 s $\rightarrow$ **72.9 s** |
| **UP** | **6** | 25.07% / 30.00% | 20.80% / 34.27% | **25.60% / 43.73%** | 26.80% / 28.27% | 116.3 s $\rightarrow$ **77.0 s** |
| **DOWN** | **1** | 1.40% / 92.53% | 0.80% / 93.13% | — | 1.60% / 92.33% | 52.9 s |
| **DOWN** | **2** | 3.53% / 76.20% | 3.00% / 76.73% | 2.20% / 73.40% | 3.53% / 76.20% | 75.0 s $\rightarrow$ 80.8 s |
| **DOWN** | **3** | 3.47% / 59.47% | 3.67% / 59.27% | 4.33% / 57.53% | 4.80% / 58.13% | 76.6 s $\rightarrow$ 88.1 s |
| **DOWN** | **4** | 4.67% / 47.47% | 4.73% / 47.40% | 5.07% / 47.53% | 5.60% / 46.53% | 75.5 s $\rightarrow$ 91.1 s |
| **DOWN** | **6** | 7.07% / 31.80% | 6.20% / 32.67% | 7.13% / 33.27% | 7.27% / 31.60% | 64.1 s $\rightarrow$ 95.6 s |

*(Note: **Cross** = threshold crossing rate $S \ge 100$; **Success** = composite `seated_and_undetected` rate where all $K$ members successfully seat within the 240 s patience limit and remain undetected.)*

### Key Group-Behavior Takeaways (`v2.2`)

- **Asynchronous Scout Reservation Rescues Large Groups Upstairs:** On the open upper floor (`UP`), `SCOUT_RESERVE` boosts composite success (`seated_and_undetected`) for $K=6$ groups from **30.00%** (`RAND`) and **34.27%** (`CLUSTER_PREF`) to **43.73% (+13.73 pp)** by cutting open-aisle seat-waiting time from **116.3 s** to **77.0 s**.
- **Scout Advantage Persists Even Without Queue Head-Start:** In the `--no-scout-head-start` ablation (where the scout queues for water with the group before racing ahead to reserve seats), $K=6$ upper-floor success remains **41.87%** vs. **34.27%** without a scout.
- **Architectural Occlusion Dominates Policy Choice Downstairs:** On the lower level (`DOWN`), stairwell occlusion keeps threshold crossings low (`0.80%–7.27%`) across all strategies; dispatching a separate scout downstairs adds staircase synchronization overhead (`95.6 s` vs. `64.1 s` at $K=6$) and yields no net advantage over `CLUSTER_PREF`.
- **Congestion-Driven Group Fragmentation:** Under peak throughput (`718.0 ± 4.1` served students), table cohesion (`max_same_table / K`) decays from `~0.96` ($K=1$) to `0.60–0.64` ($K=2$), `0.39` ($K=4$), and `0.24–0.32` ($K=6$), forcing larger groups to split across tables or fall back to alternative floors/exits.

![Group Joint Success Rate](visual_groups/figures/fig1_success_rate_v22.png)

---

## Core Behavioral Mechanics

- **Two-Level Spatial Topology & Bottlenecks:**
  - **Upper Level (`UP`, 70 seats):** Houses the narrow entrance door (`DOOR_UP`), perimeter queue (`QUEUE ->`), service counter (`FOOD TAKE`), water/drink dispenser (`WATER/DRINK`), waste drop-off (`GARB`), restrooms (`WC`), structural pillar (`WALL`), and 70 seats.
  - **External Staircase (`W = 2` per direction):** Narrow bidirectional priority-queued link connecting the upper and lower halls, generating realistic yield-and-pass bottlenecks for tray-carrying agents.
  - **Lower Level (`DOWN`, 86 seats):** Cooler secondary dining hall with 86 seats, three load-bearing pillars (`WALL`), high-occlusion corner clusters, and secondary exit.
- **Thermodynamic Crowd Feedback:**
  - Upper-hall ambient temperature rises dynamically with agent density (up to `31.5°C`), increasing the probability that background students migrate downstairs after receiving their trays.
- **Table-Aware Constrained $k$-NN Seat Clustering & Scout Reservation (`v2.2`):**
  - Instead of unconstrained unsupervised clustering, `CLUSTER_PREF` hierarchically matches intact tables of capacity $\ge K$ maximizing `seat_utility` (geometric occlusion + neighbor-tray camouflage + exit connectivity), falling back to a constrained Euclidean $k$-NN subset around high-occlusion anchor seats under peak saturation.
  - `SCOUT_RESERVE` detaches one group member to pre-book seats asynchronously while teammates traverse service queues.
- **Bounded Attention Spillover & Symmetric Shielding (`v2.2`):**
  - Both target members and background agents provide symmetric physical neighbor shielding, while simultaneous visibility of group members triggers bounded attention spillover ($\gamma = 0.5$, capped at `500.0`) alongside decoupled `WAIT_TEAM` and `WAIT_SEAT` exposure tracking.

---

## Quick Start

### Solo-Agent Simulation & `2x2` Sweep (`v1.6.1`)
```bash
# Interactive Pygame replay
python3 Simulation/fixed_ashana_simulation.py

# Full 28,000-episode CRN factorial sweep
python3 Simulation/fixed_ashana_simulation.py --sweep --runs 1000


Ashana/
├── README.md
├── paper/
│   └── paper_v1.md                                # Preprint manuscript (Paper 1: Solo-agent factorial & ablation study)
├── Simulation/
│   ├── fixed_ashana_simulation.py                 # ASHANA v1.6.1 engine (CRN 2x2 sweep + interactive Pygame replay)
│   └── First_simulation/ashana_demo.gif           # Visual simulation preview
├── data/
│   ├── matrix_2x2_results.csv                     # v1.4/v1.5 baseline summary (N = 1,000/cell)
│   ├── matrix_2x2_ablation_v16.csv                # v1.6.1 symmetric ablation summary with 95% CIs & Duty%
│   └── episodes_log_v16.csv                       # Full 28,000-episode solo CRN dataset
├── group_behavior/
│   ├── ashana_v2_groups.py                        # ASHANA v2.2 group coordination engine (K in {1,2,3,4,6})
│   └── data/
│       ├── group_matrix_v22_peak.csv              # Peak demand group summary matrix (demand_scale = 1.0)
│       ├── group_matrix_v22_mod.csv               # Moderate demand sensitivity summary (demand_scale = 0.65)
│       └── group_matrix_v22_nohead.csv            # Scout head-start ablation summary (--no-scout-head-start)
└── visual_groups/
    ├── group_behavior_analysis.py                 # Statistical summary & 300 dpi figure generator
    ├── data/
    │   └── paired_contrasts_v22_peak.csv          # Paired CRN policy contrasts with 95% CIs
    └── figures/
        ├── fig1_success_rate_v22.png              # Joint seated & undetected success rate (UP vs. DOWN)
        ├── fig2_mechanism_up_v22.png              # Seat-waiting time vs. threshold crossing decomposition
        └── fig3_ablation_cohesion_v22.png         # Scout head-start ablation & table cohesion decay

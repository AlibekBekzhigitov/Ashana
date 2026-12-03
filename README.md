# ASHANA — Spatial Visibility, Seat Selection, and Observer Patrol Schedules in a Multi-Level University Cafeteria

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Dataset: 28,000 Episodes](https://img.shields.io/badge/Dataset-28%2C000%20Episodes-orange.svg)](data/)

**ASHANA** is a hybrid discrete-event and continuous-geometry agent-based simulation of a two-level university cafeteria (`12:30 – 14:00`, 156 seats), modeling pedestrian queue dynamics, thermal discomfort migration, group seat-reservation tactics, staff patrol attention cones, and low-exposure navigation under uncertainty.

> **Preprint (Paper 1):** *Spatial Visibility, Seat Selection, and Observer Patrol Schedules in a Multi-Level University Cafeteria: A Factorial Agent-Based Simulation and Symmetric Ablation Study* — see [`paper/paper_v1.md`](paper/paper_v1.md).

![ASHANA 2D Canteen Simulation Demo](Simulation/ashana_demo.gif)

<video src="Simulation/ashana_v1_replay.mp4" autoplay loop muted playsinline width="100%"></video>

---

## Key Methodological & Experimental Results (`v1.6.1`)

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

## Core Behavioral Mechanics

- **Two-Level Spatial Topology & Bottlenecks:**
  - **Upper Level (`UP`, 70 seats):** Houses the narrow entrance door (`DOOR_UP`), perimeter queue (`QUEUE ->`), service counter (`FOOD TAKE`), water/drink dispenser (`WATER/DRINK`), waste drop-off (`GARB`), restrooms (`WC`), structural pillar (`WALL`), and 70 seats.
  - **External Staircase (`W = 2` per direction):** Narrow bidirectional priority-queued link connecting the upper and lower halls, generating realistic yield-and-pass bottlenecks for tray-carrying agents.
  - **Lower Level (`DOWN`, 86 seats):** Cooler secondary dining hall with 86 seats, three load-bearing pillars (`WALL`), high-occlusion corner clusters, and secondary exit.
- **Thermodynamic Crowd Feedback:**
  - Upper-hall ambient temperature rises dynamically with agent density (up to `31.5°C`), increasing the probability that background students migrate downstairs after receiving their trays.
- **Background Group Dynamics (`Scouts`):**
  - Multi-person background student groups dispatch **Scouts** downstairs ahead of time to pre-reserve contiguous seat clusters before rejoining the upper food queue.
- **Ray-Cast Occlusion & Symmetric Detection (`v1.6.1`):**
  - Static geometric occlusion $O_{\text{geom}}(c)$ is computed via ray-casting (`clipline`) against pillars and intervening table rows from primary observer vantage points.
  - Both `Random` and `Preference-Based` policies experience identical physical neighbor-tray shielding (`shield`) and bidirectional chair-orientation feedback (`facing` $\in [0.70\times, 1.30\times]$).
- **State-Decomposed Exposure & Observer Duty Ratio:**
  - Visual exposure is tracked separately while seated (`seated_exposure_sec`) versus in transit (`moving_exposure_sec`), alongside empirical observer off-counter duty ratio (`staff_patrol_duty_pct`, ranging from `0.00%` to `29.66%`).

---

## Repository Structure

```text
Ashana/
├── README.md
├── paper/
│   └── paper_v1.md                      # Preprint manuscript (Paper 1: Solo-agent factorial & ablation study)
├── Simulation/
│   ├── fixed_ashana_simulation.py       # ASHANA v1.6.1 engine (CRN 2x2 sweep + interactive Pygame replay)
│   └── ashana_demo.gif                  # Visual simulation preview
└── data/
    ├── matrix_2x2_results.csv           # v1.4/v1.5 baseline summary (N = 1,000/cell)
    ├── matrix_2x2_ablation_v16.csv      # v1.6.1 symmetric ablation summary with 95% CIs & Duty%
    └── episodes_log_v16.csv             # Full 28,000-episode CRN dataset (7,000 paired scenarios)

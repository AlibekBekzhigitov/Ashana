# ASHANA — As Simple Hesitation And No Attention

**ASHANA** is a 2D multi-agent behavioral simulation of a two-level university canteen (`12:30 – 14:00`), modeling pedestrian queue dynamics, thermal discomfort migration, group seat-reservation tactics, staff patrol attention cones, and low-exposure navigation under uncertainty.

<p align="center">
  <img src="ashana_demo.gif" alt="ASHANA 2D Canteen Simulation Demo" width="900"/>
</p>

---

## Core Behavioral Mechanics

- **Two-Level Spatial Topology & Bottlenecks:**
  - **Upper Level (Main Hall):** Houses the narrow entrance door, perimeter snake queue (`QUEUE ->`), service counter (`FOOD TAKE`), water/drink dispenser (`WATER/DRINK`), waste drop-off (`GARB`), restrooms (`WC`), and 70 seats.
  - **External Staircase (`W = 2 trays`):** Narrow bidirectional link connecting the upper and lower halls, generating realistic yield-and-pass bottlenecks for tray-carrying agents.
  - **Lower Level (Secondary Hall):** Cooler secondary dining hall with 86 seats, load-bearing pillars (`WALL`), high-occlusion corner clusters, and secondary `TO UPSTAIRS` exit.
- **Thermodynamic Crowd Feedback:**
  - Upper-hall ambient temperature rises dynamically with agent density (up to `33.5°C`), visually shifting the floor thermal overlay and increasing the probability that students migrate downstairs after receiving their trays.
- **Group Dynamics & Queue Cutting (`Scouts`):**
  - Multi-person student groups dispatch **Scouts** downstairs ahead of time to pre-reserve contiguous seat clusters (marked in yellow) and then cut back into the upper food queue next to their group members.
- **Staff Attention & Periodic Sweeps:**
  - Canteen staff remain stationed behind the `FOOD TAKE` counter with a narrow service vision cone, stepping out roughly every 20 minutes for a routine upper-hall sweep and only occasionally inspecting the lower hall.
- **Protagonist Tactical Policy (`ASHANA`):**
  - Enters mid-rush (`12:50`), blends into the `WATER/DRINK` dispenser micro-queue for behavioral legitimacy, evaluates candidate seats in the lower hall using a multi-criteria score (**structural occlusion**, **social camouflage**, **exit degrees of freedom**, and **distance from staff**), performs mid-meal bottle refills, and retreats to the `WC` if suspicion approaches threshold.

---

## Quick Start

### Requirements
- Python 3.10+
- `pygame`
- `pillow` *(optional, required for live GIF recording)*

### Installation & Run
```bash
git clone [https://github.com/](https://github.com/)<your-username>/ashana.git
cd ashana
pip install pygame pillow
python ashana_sim.py

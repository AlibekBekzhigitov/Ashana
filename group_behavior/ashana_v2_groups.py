import os
import sys
import csv
import math
import time
import heapq
import random
import argparse
from concurrent.futures import ProcessPoolExecutor
import pygame

try:
    import numpy as np
    import imageio.v2 as imageio
    HAS_VIDEO = True
except ImportError:
    HAS_VIDEO = False

# =====================================================================
# ASHANA v2.2 — Paper 2 Final Audit-Proof Release:
#   1. Split WAIT_TEAM (synchronization) vs WAIT_SEAT (seat scarcity)
#      with continuous trajectory segments (no sample_at holes)
#   2. Finite waiting patience (default 240s) -> floor switch / split seating,
#      plus explicit `all_seated` & `seated_and_undetected` outcome flags
#   3. Configurable `--scout-head-start` (True = scout skips water queue,
#      False = scout queues for water with group then races ahead to reserve)
#   4. Bounded saturating spillover (cap 500.0), K in {1, 2, 3, 4, 6},
#      and configurable `--demand-scale` (1.0 peak vs 0.65 moderate)
# =====================================================================

WIDTH, HEIGHT = 1440, 880
FPS = 60
GRID_CELL = 8

BG_COLOR = (24, 26, 32)
FLOOR_UP = (42, 44, 52)
FLOOR_DOWN = (36, 40, 48)
OUTDOOR_COLOR = (30, 35, 42)
WALL_COLOR = (18, 20, 24)
PILLAR_COLOR = (90, 95, 108)
TABLE_COLOR = (139, 105, 75)
CHAIR_FREE = (75, 85, 99)
STAIR_COLOR = (60, 68, 82)
DOOR_COLOR = (16, 185, 129)

ZONE_FOOD = (239, 68, 68)
ZONE_MACHINE = (56, 189, 248)
ZONE_GARBAGE = (168, 85, 247)
ZONE_WC = (100, 116, 139)

COLOR_STUDENT = (59, 130, 246)
COLOR_BG_SCOUT = (147, 197, 253)
COLOR_GROUP_PREF = (34, 197, 94)
COLOR_GROUP_SCOUT = (45, 212, 191)
COLOR_GROUP_RAND = (249, 115, 22)
COLOR_GROUP_WORST = (236, 72, 153)
COLOR_STAFF = (239, 68, 68)
TEXT_COLOR = (235, 238, 245)
MUTED_TEXT = (150, 158, 175)

UP_RECT = pygame.Rect(40, 165, 610, 545)
DOWN_RECT = pygame.Rect(790, 165, 610, 560)
OUTDOOR_UP_RECT = pygame.Rect(665, 290, 110, 75)
STAIR_RECT = pygame.Rect(665, 375, 110, 255)
OUTDOOR_DOWN_RECT = pygame.Rect(665, 640, 110, 75)

DOOR_UP = pygame.Rect(165, 702, 54, 16)
DOOR_DOWN = pygame.Rect(865, 717, 54, 16)

WC_UP_RECT = pygame.Rect(310, 82, 160, 83)
GARBAGE_RECT = pygame.Rect(48, 565, 42, 120)
MACHINE_RECT = pygame.Rect(340, 665, 85, 38)
FOOD_TAKE_RECT = pygame.Rect(435, 665, 175, 38)
WC_DOWN_RECT = pygame.Rect(1140, 82, 160, 83)

WALLS = [
    pygame.Rect(285, 530, 42, 42),
    pygame.Rect(985, 245, 68, 36),
    pygame.Rect(985, 595, 68, 36),
    pygame.Rect(1165, 360, 54, 38),
]

STAFF_STATION = (522.0, 684.0)
COUNTER_POINT = (522.0, 646.0)
MACHINE_POINT = (382.0, 646.0)
GARBAGE_POINT = (104.0, 625.0)
DOOR_UP_PT = (float(DOOR_UP.centerx), float(DOOR_UP.centery - 10))
DOOR_DOWN_PT = (float(DOOR_DOWN.centerx), float(DOOR_DOWN.centery - 10))
WC_UP_PT = (float(WC_UP_RECT.centerx), float(WC_UP_RECT.bottom + 14))
WC_DOWN_PT = (float(WC_DOWN_RECT.centerx), float(WC_DOWN_RECT.bottom + 14))

PATROL_WAYPOINTS_UP = [(256.0, 608.0), (256.0, 260.0), (145.0, 608.0), (480.0, 608.0)]
PATROL_WAYPOINTS_DOWN = [(955.0, 220.0), (955.0, 620.0), (1148.0, 440.0), (1148.0, 220.0)]

FACING_VECTORS = {
    'N': (0.0, -1.0),
    'S': (0.0, 1.0),
    'E': (1.0, 0.0),
    'W': (-1.0, 0.0),
}

COUNTER_CONE_LEN = 220.0
MAX_SUSPICION_CAP = 500.0
GROUP_POLICIES = ['RAND', 'CLUSTER_PREF', 'SCOUT_RESERVE', 'WORST']
GROUP_SIZES = [1, 2, 3, 4, 6]
FLOORS = ['UP', 'DOWN']


def dist2d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def normalize_angle(a):
    while a > math.pi:
        a -= 2.0 * math.pi
    while a < -math.pi:
        a += 2.0 * math.pi
    return a


class Chair:
    def __init__(self, id_num, table_id, floor, x, y, facing, exit_dir_count):
        self.id = id_num
        self.table_id = table_id
        self.floor = floor
        self.pos = (float(x), float(y))
        self.facing = facing
        self.exit_dir_count = exit_dir_count
        self.occlusion_score = 0.5
        self.state = 'FREE'
        self.occupant_id = None
        self.reserved_for_id = None
        self.occupant_has_tray = False

    def reset(self):
        self.state = 'FREE'
        self.occupant_id = None
        self.reserved_for_id = None
        self.occupant_has_tray = False

    def is_available_for(self, agent_id):
        if self.state == 'FREE' and self.occupant_id is None and self.reserved_for_id is None:
            return True
        if self.state == 'RESERVED' and self.reserved_for_id == agent_id and self.occupant_id is None:
            return True
        return False

    def reserve_for(self, agent_id):
        if self.state != 'FREE' or self.occupant_id is not None or self.reserved_for_id is not None:
            return False
        self.state = 'RESERVED'
        self.reserved_for_id = agent_id
        return True

    def claim_for(self, agent_id, has_tray=False):
        if not self.is_available_for(agent_id):
            return False
        self.state = 'OCCUPIED'
        self.occupant_id = agent_id
        self.reserved_for_id = None
        self.occupant_has_tray = has_tray
        return True

    def release(self, agent_id=None):
        if agent_id is not None:
            if self.occupant_id not in (None, agent_id) and self.reserved_for_id not in (None, agent_id):
                return
        self.state = 'FREE'
        self.occupant_id = None
        self.reserved_for_id = None
        self.occupant_has_tray = False


class Table:
    def __init__(self, table_id, floor, rect, orientation='H'):
        self.id = table_id
        self.floor = floor
        self.rect = rect
        self.orientation = orientation


def compute_geometric_occlusion(chairs, tables):
    vantage_up = [STAFF_STATION, COUNTER_POINT, (256.0, 608.0), (256.0, 350.0), (480.0, 608.0)]
    vantage_down = [DOOR_DOWN_PT, (955.0, 220.0), (955.0, 440.0), (955.0, 620.0), (1148.0, 440.0)]

    for c in chairs:
        vantage_pts = vantage_up if c.floor == 'UP' else vantage_down
        floor_tables = [t for t in tables if t.floor == c.floor and not t.rect.collidepoint(c.pos)]
        fv = FACING_VECTORS.get(c.facing, (0.0, 0.0))

        blocked_rays = 0.0
        facing_towards_sum = 0.0
        dist_sum = 0.0

        for vp in vantage_pts:
            dx = vp[0] - c.pos[0]
            dy = vp[1] - c.pos[1]
            d = math.hypot(dx, dy)
            dist_sum += min(d / 450.0, 1.0)

            if d > 1e-3:
                dot = (fv[0] * dx + fv[1] * dy) / d
                facing_towards_sum += max(0.0, (1.0 + dot) * 0.5)

            wall_hit = any(w.clipline(vp, c.pos) for w in WALLS)
            table_hits = sum(1 for t in floor_tables if t.rect.inflate(-4, -4).clipline(vp, c.pos))
            if wall_hit:
                blocked_rays += 1.0
            elif table_hits >= 2:
                blocked_rays += 0.85
            elif table_hits == 1:
                blocked_rays += 0.45

        n = len(vantage_pts)
        c.occlusion_score = min(1.0, max(0.05, 0.50 * (blocked_rays / n) + 0.30 * (facing_towards_sum / n) + 0.20 * (dist_sum / n)))


def build_canteen_layout():
    tables = []
    chairs = []
    cid = 0
    tid = 0

    for col in range(2):
        for row in range(3):
            tx = 115 + col * 96
            ty = 225 + row * 105
            r = pygame.Rect(tx, ty, 48, 38)
            tables.append(Table(tid, 'UP', r))
            chairs.append(Chair(cid, tid, 'UP', tx + 12, ty - 8, 'S', 4)); cid += 1
            chairs.append(Chair(cid, tid, 'UP', tx + 36, ty - 8, 'S', 4)); cid += 1
            chairs.append(Chair(cid, tid, 'UP', tx + 12, ty + 46, 'N', 4)); cid += 1
            chairs.append(Chair(cid, tid, 'UP', tx + 36, ty + 46, 'N', 4)); cid += 1
            tid += 1

    for col in range(4):
        tx = 295 + col * 80
        ty = 220
        length = 285 if col == 0 else 335
        r = pygame.Rect(tx, ty, 32, length)
        tables.append(Table(tid, 'UP', r, 'V'))
        num_pairs = 5 if col == 0 else 6
        for p in range(num_pairs):
            cy = ty + 24 + p * 49
            chairs.append(Chair(cid, tid, 'UP', tx - 8, cy, 'E', 1)); cid += 1
            chairs.append(Chair(cid, tid, 'UP', tx + 40, cy, 'W', 1)); cid += 1
        tid += 1

    for col in range(2):
        for row in range(5):
            tx = 835 + col * 76
            ty = 215 + row * 84
            r = pygame.Rect(tx, ty, 44, 36)
            tables.append(Table(tid, 'DOWN', r))
            chairs.append(Chair(cid, tid, 'DOWN', tx + 12, ty - 8, 'S', 4)); cid += 1
            chairs.append(Chair(cid, tid, 'DOWN', tx + 32, ty - 8, 'S', 4)); cid += 1
            chairs.append(Chair(cid, tid, 'DOWN', tx + 12, ty + 44, 'N', 4)); cid += 1
            chairs.append(Chair(cid, tid, 'DOWN', tx + 32, ty + 44, 'N', 4)); cid += 1
            tid += 1

    tx_mid = 1002
    ty_mid = 286
    r_mid = pygame.Rect(tx_mid, ty_mid, 34, 304)
    tables.append(Table(tid, 'DOWN', r_mid, 'V'))
    for p in range(5):
        cy = ty_mid + 26 + p * 56
        chairs.append(Chair(cid, tid, 'DOWN', tx_mid - 9, cy, 'E', 2)); cid += 1
        chairs.append(Chair(cid, tid, 'DOWN', tx_mid + 43, cy, 'W', 2)); cid += 1
    tid += 1

    for idx in range(2):
        tx = 975 + idx * 54
        ty = 675
        r = pygame.Rect(tx, ty, 42, 34)
        tables.append(Table(tid, 'DOWN', r))
        chairs.append(Chair(cid, tid, 'DOWN', tx + 12, ty - 8, 'S', 1)); cid += 1
        chairs.append(Chair(cid, tid, 'DOWN', tx + 30, ty - 8, 'S', 1)); cid += 1
        tid += 1

    right_tables = [
        (1085, 220),
        (1085, 305), (1170, 305),
        (1085, 410),
        (1085, 495), (1170, 495),
        (1085, 580), (1170, 580),
    ]
    for (tx, ty) in right_tables:
        r = pygame.Rect(tx, ty, 46, 36)
        tables.append(Table(tid, 'DOWN', r))
        chairs.append(Chair(cid, tid, 'DOWN', tx + 12, ty - 8, 'S', 3)); cid += 1
        chairs.append(Chair(cid, tid, 'DOWN', tx + 34, ty - 8, 'S', 3)); cid += 1
        chairs.append(Chair(cid, tid, 'DOWN', tx + 12, ty + 44, 'N', 3)); cid += 1
        chairs.append(Chair(cid, tid, 'DOWN', tx + 34, ty + 44, 'N', 3)); cid += 1
        tid += 1

    compute_geometric_occlusion(chairs, tables)
    return tables, chairs


class NavGrid:
    def __init__(self, hall_rect, floor, tables, walls, cell_size=GRID_CELL):
        self.hall = hall_rect
        self.floor = floor
        self.cell = cell_size
        self.cols = hall_rect.width // cell_size
        self.rows = hall_rect.height // cell_size
        self.blocked = [[False] * self.cols for _ in range(self.rows)]
        self._cache = {}

        obstacles = [w.inflate(6, 6) for w in walls if hall_rect.colliderect(w)]
        for t in tables:
            if t.floor == floor:
                obstacles.append(t.rect.inflate(2, 2))

        for r in range(self.rows):
            cy = hall_rect.top + (r + 0.5) * cell_size
            for c in range(self.cols):
                cx = hall_rect.left + (c + 0.5) * cell_size
                if any(ob.collidepoint(cx, cy) for ob in obstacles):
                    self.blocked[r][c] = True

    def world_to_grid(self, pt):
        c = int((pt[0] - self.hall.left) // self.cell)
        r = int((pt[1] - self.hall.top) // self.cell)
        c = max(0, min(self.cols - 1, c))
        r = max(0, min(self.rows - 1, r))
        if not self.blocked[r][c]:
            return (r, c)
        for rad in range(1, 6):
            for dr in range(-rad, rad + 1):
                for dc in range(-rad, rad + 1):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < self.rows and 0 <= nc < self.cols and not self.blocked[nr][nc]:
                        return (nr, nc)
        return (r, c)

    def grid_to_world(self, rc):
        return (
            self.hall.left + (rc[1] + 0.5) * self.cell,
            self.hall.top + (rc[0] + 0.5) * self.cell
        )

    def find_path(self, start_pt, end_pt):
        start_rc = self.world_to_grid(start_pt)
        end_rc = self.world_to_grid(end_pt)
        key = (start_rc, end_rc)
        if key in self._cache:
            pts = list(self._cache[key])
            pts[0] = start_pt
            pts[-1] = end_pt
            return pts

        if start_rc == end_rc:
            return [start_pt, end_pt]

        open_heap = [(0.0, start_rc)]
        came_from = {}
        g_score = {start_rc: 0.0}
        neighbors = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
                     (-1, -1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (1, 1, 1.414)]

        while open_heap:
            _, current = heapq.heappop(open_heap)
            if current == end_rc:
                path = [end_pt]
                cur = current
                while cur in came_from:
                    cur = came_from[cur]
                    path.append(self.grid_to_world(cur))
                path[-1] = start_pt
                path.reverse()
                self._cache[key] = tuple(path)
                return path

            cr, cc = current
            cur_g = g_score[current]
            for dr, dc, step_cost in neighbors:
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < self.rows and 0 <= nc < self.cols and not self.blocked[nr][nc]:
                    if dr != 0 and dc != 0:
                        if self.blocked[cr + dr][cc] or self.blocked[cr][cc + dc]:
                            continue
                    nxt = (nr, nc)
                    tentative_g = cur_g + step_cost
                    if tentative_g < g_score.get(nxt, 1e18):
                        came_from[nxt] = current
                        g_score[nxt] = tentative_g
                        h = math.hypot(end_rc[0] - nr, end_rc[1] - nc)
                        heapq.heappush(open_heap, (tentative_g + h, nxt))

        return [start_pt, end_pt]


_SHARED_CACHE = None


def get_shared_environment():
    global _SHARED_CACHE
    if _SHARED_CACHE is None:
        tables, chairs = build_canteen_layout()
        nav_up = NavGrid(UP_RECT, 'UP', tables, WALLS)
        nav_down = NavGrid(DOWN_RECT, 'DOWN', tables, WALLS)
        _SHARED_CACHE = (tables, chairs, nav_up, nav_down)
    tables, chairs, nav_up, nav_down = _SHARED_CACHE
    for c in chairs:
        c.reset()
    return tables, chairs, nav_up, nav_down


class PriorityResource:
    def __init__(self, engine, capacity=1):
        self.engine = engine
        self.capacity = capacity
        self.in_use = 0
        self.waiters = []
        self._seq = 0

    def request(self, priority, on_acquired):
        if self.in_use < self.capacity:
            self.in_use += 1
            self.engine.schedule(0.0, on_acquired)
        else:
            self._seq += 1
            heapq.heappush(self.waiters, (priority, self._seq, on_acquired))

    def release(self):
        if self.waiters:
            _, _, next_cb = heapq.heappop(self.waiters)
            self.engine.schedule(0.0, next_cb)
        else:
            self.in_use = max(0, self.in_use - 1)


class EventEngine:
    def __init__(self, end_time):
        self.now = 0.0
        self.end_time = end_time
        self._events = []
        self._seq = 0

    def schedule(self, delay, callback):
        t = self.now + max(0.0, delay)
        if t <= self.end_time:
            self._seq += 1
            heapq.heappush(self._events, (t, self._seq, callback))

    def run(self):
        while self._events:
            t, _, cb = heapq.heappop(self._events)
            if t > self.end_time:
                break
            self.now = t
            cb()


class AgentRecord:
    def __init__(self, agent_id, role, is_scout=False, member_idx=0):
        self.id = agent_id
        self.role = role
        self.is_scout = is_scout
        self.member_idx = member_idx
        self.floor = 'UP'
        self.pos = DOOR_UP_PT
        self.has_tray = False
        self.has_bottle = False
        self.state = 'INIT'
        self.chair = None
        self.reserved_chair = None
        self.segments = []

    def add_segment(self, t0, t1, floor, p0, p1, state):
        if t1 > t0:
            # Close any tiny floating-point gap cleanly if continuous at same pos
            if self.segments and t0 > self.segments[-1][1] and dist2d(self.segments[-1][4], p0) < 1e-3:
                prev = self.segments[-1]
                self.segments[-1] = (prev[0], t0, prev[2], prev[3], prev[4], prev[5], prev[6], prev[7])
            self.segments.append((t0, t1, floor, p0, p1, state, self.has_tray, self.has_bottle))
        self.floor = floor
        self.pos = p1
        self.state = state

    def extend_hold_until(self, t_end, state):
        if self.segments and t_end > self.segments[-1][1]:
            prev = self.segments[-1]
            if prev[5] == state and dist2d(prev[4], self.pos) < 1e-3:
                self.segments[-1] = (prev[0], t_end, prev[2], prev[3], prev[4], state, self.has_tray, self.has_bottle)
            else:
                self.segments.append((prev[1], t_end, self.floor, self.pos, self.pos, state, self.has_tray, self.has_bottle))
        self.state = state

    def sample_at(self, t):
        if not self.segments:
            return None
        if t < self.segments[0][0] or t > self.segments[-1][1]:
            return None
        lo, hi = 0, len(self.segments) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            seg = self.segments[mid]
            if t < seg[0]:
                hi = mid - 1
            elif t > seg[1]:
                lo = mid + 1
            else:
                t0, t1, floor, p0, p1, state, has_tray, has_bottle = seg
                alpha = (t - t0) / max(1e-6, (t1 - t0))
                x = p0[0] + (p1[0] - p0[0]) * alpha
                y = p0[1] + (p1[1] - p0[1]) * alpha
                return (floor, (x, y), state, has_tray, has_bottle)
        return None


class GroupCanteenSim:
    """
    ASHANA v2.2 — Paper 2 Final Audit-Proof Model:
    - Separates WAIT_TEAM (intra-group synchronization) from WAIT_SEAT (seat scarcity)
      with gapless trajectories
    - Enforces finite patience (default 240s) before fallback (floor switch / split seating / exit)
    - Explicit `seated_count`, `all_seated`, and `seated_and_undetected` outcomes
    - Configurable `scout_head_start` (True = scout skips water queue; False = scout queues with group)
    """
    def __init__(self, seed=42, patrol_interval=900.0, target_floor='DOWN',
                 group_size=4, policy='CLUSTER_PREF', spillover_gamma=0.50,
                 facing_mode='awareness', demand_scale=1.0,
                 scout_head_start=True, max_wait_sec=240.0,
                 thermo_online=True, hero_arrival_time=None, record_trajectories=True):
        self.seed = seed
        self.rng_world = random.Random(seed)
        self.rng_group = random.Random(seed + 1000003)

        self.patrol_interval = patrol_interval
        self.target_floor = target_floor
        self.group_size = group_size
        self.policy = 'CLUSTER_PREF' if (group_size == 1 and policy == 'SCOUT_RESERVE') else policy
        self.spillover_gamma = spillover_gamma
        self.facing_mode = facing_mode
        self.demand_scale = demand_scale
        self.scout_head_start = scout_head_start
        self.max_wait_sec = max_wait_sec
        self.thermo_online = thermo_online

        self.group_arrival_time = (
            hero_arrival_time
            if hero_arrival_time is not None
            else self.rng_group.triangular(10 * 60.0, 44 * 60.0, 26 * 60.0)
        )
        self.record_trajectories = record_trajectories

        self.tables, self.chairs, self.nav_up, self.nav_down = get_shared_environment()

        self.engine = EventEngine(end_time=90 * 60.0)
        self.counter_res = PriorityResource(self.engine, capacity=1)
        self.machine_res = PriorityResource(self.engine, capacity=1)
        self.stairs_down_res = PriorityResource(self.engine, capacity=2)
        self.stairs_up_res = PriorityResource(self.engine, capacity=2)

        self.agents = []
        self.bg_groups = {}
        self.next_agent_id = 1
        self.next_group_id = 1

        # Staff state & timeline
        self.staff = AgentRecord(0, 'STAFF')
        self.staff.floor = 'UP'
        self.staff.pos = STAFF_STATION
        self.staff.state = 'AT_COUNTER'
        self.staff_facing_timeline = [(0.0, 5400.0, 'UP', STAFF_STATION, -math.pi / 2, COUNTER_CONE_LEN)]
        self.staff_away_time = 0.0
        self._patrol_depart_time = None

        # Target Group state & metrics
        self.target_members = []
        self.group_status = "PENDING"
        self.group_outcome = f"K={group_size} [{self.policy}] enters at {self.format_time(self.group_arrival_time)}"
        self.member_max_susp = [0.0] * group_size
        self.member_cur_susp = [0.0] * group_size
        self.member_caught_time = [None] * group_size
        self.member_seat_timeline = [[] for _ in range(group_size)]
        self.member_ever_seated = [False] * group_size
        self.fallback_used = 'NONE'

        # Uncensored & split waiting exposure metrics
        self.group_uncensored_exp_sec = 0.0
        self.group_uncensored_seated_sec = 0.0
        self.group_uncensored_moving_sec = 0.0
        self.group_wait_seat_exp_sec = 0.0
        self.group_wait_team_exp_sec = 0.0
        self.group_wait_seat_agent_sec = 0.0
        self.group_wait_team_agent_sec = 0.0
        self.group_censored_exp_sec = 0.0

        # Saturation & spatial cohesion metrics
        self.free_seats_at_choice = -1
        self.free_clusters_at_choice = -1
        self.mean_initial_occlusion = 0.0
        self.cluster_cohesion = 0.0

        # Hall metrics & history
        self.total_served = 0
        self.temp_up = 22.0
        self.temp_down = 20.5
        self.telemetry_history = []

    def format_time(self, t_sec):
        total_min = 30 + int(t_sec // 60)
        hrs = 12 + total_min // 60
        mins = total_min % 60
        return f"{hrs:02d}:{mins:02d}"

    def schedule_thermo_updates(self):
        def update_thermo():
            if self.engine.now >= self.engine.end_time:
                return
            dt = 30.0
            up_occ = sum(1 for c in self.chairs if c.floor == 'UP' and c.state != 'FREE')
            down_occ = sum(1 for c in self.chairs if c.floor == 'DOWN' and c.state != 'FREE')
            q_up = 0.0042 + up_occ * 0.00018
            self.temp_up = max(21.5, min(32.5, self.temp_up + (q_up - (self.temp_up - 21.5) * 0.0014) * dt))
            q_down = 0.0008 + down_occ * 0.00012
            self.temp_down = max(20.2, min(27.0, self.temp_down + (q_down - (self.temp_down - 20.2) * 0.0022) * dt))
            self.engine.schedule(dt, update_thermo)

        if self.thermo_online:
            self.engine.schedule(30.0, update_thermo)

    def walk_to(self, agent, target_pt, speed=32.0, state_name='WALKING', force_record=False):
        if agent.floor == 'UP':
            pts = self.nav_up.find_path(agent.pos, target_pt)
        elif agent.floor == 'DOWN':
            pts = self.nav_down.find_path(agent.pos, target_pt)
        else:
            pts = [agent.pos, target_pt]

        t_cur = self.engine.now
        total_dur = 0.0
        do_rec = self.record_trajectories or force_record
        if do_rec:
            agent.extend_hold_until(t_cur, agent.state)
        for i in range(len(pts) - 1):
            p0, p1 = pts[i], pts[i + 1]
            seg_len = dist2d(p0, p1)
            dur = seg_len / max(1.0, speed)
            if do_rec:
                agent.add_segment(t_cur, t_cur + dur, agent.floor, p0, p1, state_name)
            t_cur += dur
            total_dur += dur

        agent.pos = target_pt
        agent.state = state_name
        return total_dur

    def hold_state(self, agent, duration, state_name, force_record=False):
        t0 = self.engine.now
        t1 = min(self.engine.end_time, t0 + duration)
        if self.record_trajectories or force_record:
            agent.extend_hold_until(t0, agent.state)
            agent.add_segment(t0, t1, agent.floor, agent.pos, agent.pos, state_name)
        agent.state = state_name

    def traverse_stairs(self, agent, direction, on_arrived, force_record=False):
        res = self.stairs_down_res if direction == 'DOWN' else self.stairs_up_res
        prio = 1 if agent.has_tray else 0
        do_rec = self.record_trajectories or force_record

        def on_acquired():
            t0 = self.engine.now
            if do_rec:
                agent.extend_hold_until(t0, agent.state)
            lane_x = float(STAIR_RECT.centerx - 24) if direction == 'DOWN' else float(STAIR_RECT.centerx + 24)
            if direction == 'DOWN':
                p_top = (lane_x, float(OUTDOOR_UP_RECT.top + 10))
                p_bot = (lane_x, float(OUTDOOR_DOWN_RECT.bottom - 10))
                dur = dist2d(p_top, p_bot) / 26.0
                if do_rec:
                    agent.add_segment(t0, t0 + dur, 'STAIRS', p_top, p_bot, 'STAIRS_DOWN')
                agent.floor = 'DOWN'
                agent.pos = DOOR_DOWN_PT
            else:
                p_bot = (lane_x, float(OUTDOOR_DOWN_RECT.bottom - 10))
                p_top = (lane_x, float(OUTDOOR_UP_RECT.top + 10))
                dur = dist2d(p_bot, p_top) / 26.0
                if do_rec:
                    agent.add_segment(t0, t0 + dur, 'STAIRS', p_bot, p_top, 'STAIRS_UP')
                agent.floor = 'UP'
                agent.pos = DOOR_UP_PT

            def finish_stairs():
                res.release()
                on_arrived()

            self.engine.schedule(dur, finish_stairs)

        res.request(prio, on_acquired)

    def seat_utility(self, chair):
        tray_neighbors = sum(
            1 for other in self.chairs
            if other.floor == chair.floor and other.state == 'OCCUPIED'
            and other.occupant_has_tray and dist2d(other.pos, chair.pos) < 85.0
        )
        camouflage = min(tray_neighbors / 4.0, 1.0)
        exits = chair.exit_dir_count / 4.0
        return 2.8 * chair.occlusion_score + 1.8 * camouflage + 0.9 * exits

    def count_available_clusters(self, floor, k):
        free = [c for c in self.chairs if c.floor == floor and c.state == 'FREE']
        if k <= 1:
            return len(free)
        by_table = {}
        for c in free:
            by_table.setdefault(c.table_id, []).append(c)
        return sum(1 for grp in by_table.values() if len(grp) >= k)

    def select_group_chairs(self, floor, k, policy, rng):
        free = [c for c in self.chairs if c.floor == floor and c.state == 'FREE']
        if len(free) < k:
            return []

        if policy == 'RAND':
            return rng.sample(free, k)

        by_table = {}
        for c in free:
            by_table.setdefault(c.table_id, []).append(c)

        candidate_sets = []
        for tid, t_chairs in by_table.items():
            if len(t_chairs) >= k:
                ranked = sorted(t_chairs, key=self.seat_utility, reverse=(policy != 'WORST'))
                subset = ranked[:k]
                mean_u = sum(self.seat_utility(x) for x in subset) / k
                candidate_sets.append((mean_u, subset))

        if candidate_sets:
            candidate_sets.sort(key=lambda item: item[0], reverse=(policy != 'WORST'))
            return candidate_sets[0][1]

        ranked_all = sorted(free, key=self.seat_utility, reverse=(policy != 'WORST'))
        best_subset = None
        best_score = -1e9 if policy != 'WORST' else 1e9
        for anchor in ranked_all[:min(14, len(ranked_all))]:
            near = sorted(free, key=lambda c: dist2d(c.pos, anchor.pos))[:k]
            spread_pen = dist2d(near[-1].pos, anchor.pos) / 250.0
            mean_u = sum(self.seat_utility(x) for x in near) / k
            if policy == 'WORST':
                sc = mean_u + spread_pen
                if sc < best_score:
                    best_score = sc
                    best_subset = near
            else:
                sc = mean_u - spread_pen
                if sc > best_score:
                    best_score = sc
                    best_subset = near
        return best_subset if best_subset else ranked_all[:k]

    def find_bg_chairs(self, floor, count=1):
        free = [c for c in self.chairs if c.floor == floor and c.state == 'FREE']
        if len(free) < count:
            return []
        if count == 1:
            return [self.rng_world.choice(free)]
        anchors = list(free)
        self.rng_world.shuffle(anchors)
        for anchor in anchors:
            cluster = sorted(free, key=lambda c: dist2d(c.pos, anchor.pos))[:count]
            if len(cluster) == count and dist2d(cluster[-1].pos, anchor.pos) < 120.0:
                return cluster
        return anchors[:count]

    # --- BACKGROUND STUDENT FLOW ---
    def schedule_student_arrivals(self):
        scale = max(0.1, self.demand_scale)

        def spawn_wave():
            if self.engine.now > 78 * 60.0:
                return
            peak = (1.3 + 2.2 * math.exp(-((self.engine.now - 28 * 60.0) ** 2) / (2 * (18 * 60.0) ** 2))) * scale
            next_dt = self.rng_world.uniform(3.2, 6.2) / peak
            self.engine.schedule(next_dt, spawn_wave)

            r = self.rng_world.random()
            size = 1 if r < 0.52 else (self.rng_world.randint(3, 4) if r < 0.82 else self.rng_world.randint(5, 7))
            gid = self.next_group_id
            self.next_group_id += 1
            eat_dur = self.rng_world.uniform(16 * 60.0, 26 * 60.0)

            down_res = sum(1 for c in self.chairs if c.floor == 'DOWN' and c.state == 'RESERVED')
            down_free = sum(1 for c in self.chairs if c.floor == 'DOWN' and c.state == 'FREE')
            use_scout = (size >= 3 and self.rng_world.random() < 0.38 and down_res + size <= 36 and down_free >= size + 8)
            num_scouts = (2 if size >= 5 else 1) if use_scout else 0

            members = []
            for i in range(size):
                ag = AgentRecord(self.next_agent_id, 'STUDENT', is_scout=(i < num_scouts))
                self.next_agent_id += 1
                self.agents.append(ag)
                members.append(ag)

            self.bg_groups[gid] = {'size': size, 'members': members, 'target_floor': None}

            for ag in members:
                if ag.is_scout:
                    self._run_bg_scout(ag, gid, eat_dur)
                else:
                    self._run_bg_regular(ag, gid, eat_dur, prio=1)

        self.engine.schedule(0.5, spawn_wave)

    def _run_bg_scout(self, ag, gid, eat_dur):
        def after_down():
            grp = self.bg_groups[gid]
            unassigned = [m for m in grp['members'] if m.reserved_chair is None and m.chair is None]
            if unassigned:
                chairs = self.find_bg_chairs('DOWN', count=len(unassigned))
                booked = 0
                for m, c in zip(unassigned, chairs):
                    if c.reserve_for(m.id):
                        m.reserved_chair = c
                        booked += 1
                if booked > 0:
                    grp['target_floor'] = 'DOWN'
            dur_back = self.walk_to(ag, DOOR_DOWN_PT, state_name='SCOUT_RETURN')
            self.engine.schedule(dur_back, lambda: self.traverse_stairs(ag, 'UP', lambda: self._run_bg_regular(ag, gid, eat_dur, prio=0)))

        self.traverse_stairs(ag, 'DOWN', after_down)

    def _run_bg_regular(self, ag, gid, eat_dur, prio=1):
        dur_q = self.walk_to(ag, COUNTER_POINT, state_name='TO_COUNTER')

        def arrive_counter():
            self.hold_state(ag, 300.0, 'IN_QUEUE')

            def on_counter():
                svc = self.rng_world.uniform(5.5, 9.5)
                self.hold_state(ag, svc, 'SERVING')

                def finish_counter():
                    self.counter_res.release()
                    ag.has_tray = True
                    self.total_served += 1
                    self._seat_bg_student(ag, gid, eat_dur)

                self.engine.schedule(svc, finish_counter)

            self.counter_res.request(prio, on_counter)

        self.engine.schedule(dur_q, arrive_counter)

    def _seat_bg_student(self, ag, gid, eat_dur):
        grp = self.bg_groups[gid]
        if ag.reserved_chair and ag.reserved_chair.is_available_for(ag.id):
            target_floor = ag.reserved_chair.floor
        elif grp['target_floor'] is not None:
            target_floor = grp['target_floor']
        else:
            up_free = sum(1 for c in self.chairs if c.floor == 'UP' and c.state == 'FREE')
            down_free = sum(1 for c in self.chairs if c.floor == 'DOWN' and c.state == 'FREE')
            if down_free < 2 and up_free > 0:
                target_floor = 'UP'
            elif up_free == 0 and down_free > 0:
                target_floor = 'DOWN'
            else:
                heat_shift = max(0.0, (self.temp_up - self.temp_down - 1.5) * 0.08) if self.thermo_online else 0.0
                target_floor = 'DOWN' if self.rng_world.random() < min(0.72, 0.36 + heat_shift) else 'UP'
            grp['target_floor'] = target_floor

        def claim_on_floor(floor):
            if ag.reserved_chair and ag.reserved_chair.floor == floor and ag.reserved_chair.claim_for(ag.id, has_tray=ag.has_tray):
                ag.chair = ag.reserved_chair
                ag.reserved_chair = None
                return True
            cand = self.find_bg_chairs(floor, 1)
            if cand and cand[0].claim_for(ag.id, has_tray=ag.has_tray):
                ag.chair = cand[0]
                return True
            return False

        def sit_and_eat():
            dur_chair = self.walk_to(ag, ag.chair.pos, state_name='TO_CHAIR')

            def start_eating():
                self.hold_state(ag, eat_dur, 'EATING')

                def finish_eating():
                    if ag.chair:
                        ag.chair.release(ag.id)
                        ag.chair = None
                    if ag.floor == 'DOWN':
                        dur_door = self.walk_to(ag, DOOR_DOWN_PT, state_name='TO_STAIRS')
                        self.engine.schedule(dur_door, lambda: self.traverse_stairs(ag, 'UP', drop_tray))
                    else:
                        drop_tray()

                self.engine.schedule(eat_dur, finish_eating)

            self.engine.schedule(dur_chair, start_eating)

        def drop_tray():
            dur_g = self.walk_to(ag, GARBAGE_POINT, state_name='TO_GARBAGE')

            def at_garbage():
                ag.has_tray = False
                self.hold_state(ag, 4.0, 'AT_GARBAGE')
                self.engine.schedule(4.0, lambda: self.walk_to(ag, DOOR_UP_PT, state_name='EXITING'))

            self.engine.schedule(dur_g, at_garbage)

        if target_floor == 'DOWN':
            dur_door = self.walk_to(ag, DOOR_UP_PT, state_name='TO_STAIRS')

            def go_down():
                def arrived_down():
                    if claim_on_floor('DOWN'):
                        sit_and_eat()
                    else:
                        self.hold_state(ag, 30.0, 'WAITING_SEAT')
                        self.engine.schedule(30.0, lambda: self._seat_bg_student(ag, gid, eat_dur))

                self.traverse_stairs(ag, 'DOWN', arrived_down)

            self.engine.schedule(dur_door, go_down)
        else:
            if claim_on_floor('UP'):
                sit_and_eat()
            elif claim_on_floor('DOWN'):
                ag.chair.release(ag.id)
                ag.chair = None
                grp['target_floor'] = 'DOWN'
                self._seat_bg_student(ag, gid, eat_dur)
            else:
                self.hold_state(ag, 30.0, 'WAITING_SEAT')
                self.engine.schedule(30.0, lambda: self._seat_bg_student(ag, gid, eat_dur))

    # --- TARGET GROUP PROCESS (PAPER 2 v2.2) ---
    def schedule_target_group(self):
        def spawn_group():
            self.group_status = "ACTIVE"
            total_dwell = self.rng_group.uniform(16 * 60.0, 24 * 60.0)
            use_scout = (self.policy == 'SCOUT_RESERVE' and self.group_size >= 2)

            for idx in range(self.group_size):
                is_sc = (idx == 0 and use_scout)
                ag = AgentRecord(900 + idx, 'HERO_GROUP', is_scout=is_sc, member_idx=idx)
                ag.has_bottle = True
                self.target_members.append(ag)
                self.agents.append(ag)

            self.group_outcome = f"K={self.group_size} [{self.policy}] navigating {self.target_floor}"

            if use_scout:
                scout = self.target_members[0]
                if self.scout_head_start:
                    # Scout skips water queue and immediately reserves table
                    self._dispatch_group_scout(scout, total_dwell)
                else:
                    # Scout queues for water with group, then races ahead to reserve before others
                    self._member_visit_water(
                        scout, total_dwell,
                        on_water_done=lambda: self._dispatch_group_scout(scout, total_dwell)
                    )
                for m in self.target_members[1:]:
                    self._member_visit_water(m, total_dwell)
            else:
                self._group_visit_water_and_seat(total_dwell)

        self.engine.schedule(self.group_arrival_time, spawn_group)

    def _dispatch_group_scout(self, scout, total_dwell, waited_sec=0.0):
        def reserve_on_floor(cur_wait=waited_sec):
            if self.free_seats_at_choice == -1:
                self.free_seats_at_choice = sum(1 for c in self.chairs if c.floor == self.target_floor and c.state == 'FREE')
                self.free_clusters_at_choice = self.count_available_clusters(self.target_floor, self.group_size)

            chosen = self.select_group_chairs(self.target_floor, self.group_size, 'CLUSTER_PREF', self.rng_group)
            if len(chosen) < self.group_size:
                if cur_wait >= self.max_wait_sec:
                    # Patience exhausted: reserve whatever seats exist (partial/split) or fallback
                    free_here = sorted(
                        [c for c in self.chairs if c.floor == self.target_floor and c.state == 'FREE'],
                        key=self.seat_utility, reverse=True
                    )
                    if free_here:
                        self.fallback_used = 'SPLIT_SEATS'
                        chosen = free_here[:self.group_size]
                    else:
                        self.fallback_used = 'ABANDONED'
                        self._member_leave(scout)
                        return
                else:
                    step = 15.0
                    self.hold_state(scout, step, 'WAIT_SEAT', force_record=True)
                    self.engine.schedule(step, lambda: reserve_on_floor(cur_wait + step))
                    return

            for m, c in zip(self.target_members, chosen):
                if c.reserve_for(m.id):
                    m.reserved_chair = c

            self._record_choice_stats(chosen)
            if scout.reserved_chair and scout.reserved_chair.claim_for(scout.id, has_tray=False):
                scout.chair = scout.reserved_chair
                scout.reserved_chair = None
                dur_c = self.walk_to(scout, scout.chair.pos, state_name='HERO_TO_CHAIR', force_record=True)
                self.engine.schedule(dur_c, lambda: self._seat_single_member(scout, total_dwell))
            else:
                self._claim_reserved_or_fallback(scout, self.target_floor, total_dwell, 0.0)

        if self.target_floor == 'UP':
            reserve_on_floor(0.0)
        else:
            dur_d = self.walk_to(scout, DOOR_UP_PT, state_name='TO_STAIRS', force_record=True)
            self.engine.schedule(dur_d, lambda: self.traverse_stairs(scout, 'DOWN', lambda: reserve_on_floor(0.0), force_record=True))

    def _member_visit_water(self, m, total_dwell, on_water_done=None):
        dur_m = self.walk_to(m, MACHINE_POINT, state_name='TO_MACHINE', force_record=True)

        def at_machine():
            self.hold_state(m, 120.0, 'IN_MACHINE_QUEUE', force_record=True)

            def on_machine():
                self.hold_state(m, 6.0, 'USING_MACHINE', force_record=True)

                def done_machine():
                    self.machine_res.release()
                    if on_water_done is not None:
                        on_water_done()
                        return
                    if self.target_floor == 'UP':
                        self._claim_reserved_or_fallback(m, 'UP', total_dwell, 0.0)
                    else:
                        dur_d = self.walk_to(m, DOOR_UP_PT, state_name='TO_STAIRS', force_record=True)
                        self.engine.schedule(dur_d, lambda: self.traverse_stairs(m, 'DOWN', lambda: self._claim_reserved_or_fallback(m, 'DOWN', total_dwell, 0.0), force_record=True))

                self.engine.schedule(6.0, done_machine)

            self.machine_res.request(1, on_machine)

        self.engine.schedule(dur_m, at_machine)

    def _claim_reserved_or_fallback(self, m, floor, total_dwell, waited_sec=0.0):
        if m.reserved_chair and m.reserved_chair.claim_for(m.id, has_tray=False):
            m.chair = m.reserved_chair
            m.reserved_chair = None
            dur_c = self.walk_to(m, m.chair.pos, state_name='HERO_TO_CHAIR', force_record=True)
            self.engine.schedule(dur_c, lambda: self._seat_single_member(m, total_dwell))
            return

        cand = self.select_group_chairs(floor, 1, 'CLUSTER_PREF', self.rng_group)
        if cand and cand[0].claim_for(m.id, has_tray=False):
            m.chair = cand[0]
            dur_c = self.walk_to(m, m.chair.pos, state_name='HERO_TO_CHAIR', force_record=True)
            self.engine.schedule(dur_c, lambda: self._seat_single_member(m, total_dwell))
        elif waited_sec >= self.max_wait_sec:
            # Try opposite floor once if patience runs out, otherwise exit
            alt_floor = 'UP' if floor == 'DOWN' else 'DOWN'
            alt_cand = self.select_group_chairs(alt_floor, 1, 'CLUSTER_PREF', self.rng_group)
            if alt_cand:
                self.fallback_used = 'SWITCH_FLOOR'
                exit_pt = DOOR_DOWN_PT if floor == 'DOWN' else DOOR_UP_PT
                dir_st = 'UP' if floor == 'DOWN' else 'DOWN'
                dur_s = self.walk_to(m, exit_pt, state_name='TO_STAIRS', force_record=True)
                self.engine.schedule(dur_s, lambda: self.traverse_stairs(m, dir_st, lambda: self._claim_reserved_or_fallback(m, alt_floor, total_dwell, 0.0), force_record=True))
            else:
                self.fallback_used = 'ABANDONED'
                self._member_leave(m)
        else:
            step = 15.0
            self.hold_state(m, step, 'WAIT_SEAT', force_record=True)
            self.engine.schedule(step, lambda: self._claim_reserved_or_fallback(m, floor, total_dwell, waited_sec + step))

    def _group_visit_water_and_seat(self, total_dwell):
        completed_water = [0]

        def one_done(m):
            completed_water[0] += 1
            if completed_water[0] < self.group_size:
                # Hold in WAIT_TEAM; extend_hold_until will cleanly close this segment when the last teammate finishes
                self.hold_state(m, 300.0, 'WAIT_TEAM', force_record=True)
                return

            if self.target_floor == 'UP':
                self._joint_choose_and_seat('UP', total_dwell, 0.0)
            else:
                moved_down = [0]
                for mem in self.target_members:
                    dur_d = self.walk_to(mem, DOOR_UP_PT, state_name='TO_STAIRS', force_record=True)

                    def go_down(agent_obj=mem):
                        def on_down():
                            moved_down[0] += 1
                            if moved_down[0] < self.group_size:
                                self.hold_state(agent_obj, 300.0, 'WAIT_TEAM', force_record=True)
                            else:
                                self._joint_choose_and_seat('DOWN', total_dwell, 0.0)

                        self.traverse_stairs(agent_obj, 'DOWN', on_down, force_record=True)

                    self.engine.schedule(dur_d, go_down)

        for mem in self.target_members:
            self._member_visit_water(mem, total_dwell, on_water_done=lambda a=mem: one_done(a))

    def _joint_choose_and_seat(self, floor, total_dwell, waited_sec=0.0):
        if self.free_seats_at_choice == -1:
            self.free_seats_at_choice = sum(1 for c in self.chairs if c.floor == floor and c.state == 'FREE')
            self.free_clusters_at_choice = self.count_available_clusters(floor, self.group_size)

        chosen = self.select_group_chairs(floor, self.group_size, self.policy, self.rng_group)
        if len(chosen) < self.group_size:
            if waited_sec >= self.max_wait_sec:
                # Patience exhausted: 1) try opposite floor if >= K seats exist; 2) split across available seats; 3) abandon
                alt_floor = 'UP' if floor == 'DOWN' else 'DOWN'
                alt_chosen = self.select_group_chairs(alt_floor, self.group_size, self.policy, self.rng_group)
                if len(alt_chosen) == self.group_size:
                    self.fallback_used = 'SWITCH_FLOOR'
                    moved = [0]
                    exit_pt = DOOR_DOWN_PT if floor == 'DOWN' else DOOR_UP_PT
                    dir_st = 'UP' if floor == 'DOWN' else 'DOWN'
                    for mem in self.target_members:
                        dur_s = self.walk_to(mem, exit_pt, state_name='TO_STAIRS', force_record=True)

                        def switch_cb(agent_obj=mem):
                            def on_sw():
                                moved[0] += 1
                                if moved[0] < self.group_size:
                                    self.hold_state(agent_obj, 300.0, 'WAIT_TEAM', force_record=True)
                                else:
                                    self._joint_choose_and_seat(alt_floor, total_dwell, 0.0)

                            self.traverse_stairs(agent_obj, dir_st, on_sw, force_record=True)

                        self.engine.schedule(dur_s, switch_cb)
                    return

                free_here = [c for c in self.chairs if c.floor == floor and c.state == 'FREE']
                if free_here:
                    self.fallback_used = 'SPLIT_SEATS'
                    ranked_free = sorted(free_here, key=self.seat_utility, reverse=(self.policy != 'WORST'))
                    chosen = ranked_free[:self.group_size]
                else:
                    self.fallback_used = 'ABANDONED'
                    for m in self.target_members:
                        self._member_leave(m)
                    return
            else:
                step = 15.0
                for m in self.target_members:
                    self.hold_state(m, step, 'WAIT_SEAT', force_record=True)
                self.engine.schedule(step, lambda: self._joint_choose_and_seat(floor, total_dwell, waited_sec + step))
                return

        self._record_choice_stats(chosen)

        for idx, m in enumerate(self.target_members):
            if idx < len(chosen) and chosen[idx].claim_for(m.id, has_tray=False):
                m.chair = chosen[idx]
                dur_c = self.walk_to(m, m.chair.pos, state_name='HERO_TO_CHAIR', force_record=True)
                self.engine.schedule(dur_c, lambda agent_obj=m: self._seat_single_member(agent_obj, total_dwell))
            else:
                self._member_leave(m)

    def _record_choice_stats(self, chosen):
        if not chosen:
            return
        self.mean_initial_occlusion = sum(c.occlusion_score for c in chosen) / len(chosen)
        table_counts = {}
        for c in chosen:
            table_counts[c.table_id] = table_counts.get(c.table_id, 0) + 1
        max_same_table = max(table_counts.values())
        self.cluster_cohesion = max_same_table / len(chosen)
        self.group_outcome = (
            f"K={self.group_size} [{self.policy}] {self.target_floor} "
            f"(occ {int(self.mean_initial_occlusion*100)}%, coh {int(self.cluster_cohesion*100)}%)"
        )

    def _compute_symmetric_shield(self, m):
        chair = m.chair
        tray_nb = sum(
            1 for other in self.chairs
            if other.floor == chair.floor and other.state == 'OCCUPIED'
            and other.occupant_has_tray and dist2d(other.pos, chair.pos) < 75.0
        )
        peer_nb = sum(
            1 for mem in self.target_members
            if mem.id != m.id and mem.chair is not None
            and mem.chair.table_id == chair.table_id and dist2d(mem.chair.pos, chair.pos) < 65.0
        )
        shield = 1.0 - 0.12 * tray_nb - 0.05 * peer_nb
        return max(0.50, shield)

    def _seat_single_member(self, m, total_dwell):
        t0 = self.engine.now
        self.member_ever_seated[m.member_idx] = True
        shield = self._compute_symmetric_shield(m)
        self.member_seat_timeline[m.member_idx].append((t0, t0 + total_dwell, shield, m.chair.facing))
        self.hold_state(m, total_dwell, 'HERO_EATING', force_record=True)
        self.engine.schedule(total_dwell, lambda: self._member_leave(m))

    def _member_leave(self, m):
        cur_floor = m.floor
        if m.chair:
            m.chair.release(m.id)
            m.chair = None
        exit_pt = DOOR_UP_PT if cur_floor == 'UP' else DOOR_DOWN_PT
        dur_exit = self.walk_to(m, exit_pt, state_name='HERO_EXIT', force_record=True)

        def done_exit():
            if all(mem.state == 'HERO_EXIT' for mem in self.target_members):
                if self.group_status != "DETECTED":
                    self.group_status = "UNDETECTED"

        self.engine.schedule(dur_exit, done_exit)

    # --- STAFF DISCRETE PATROL PROCESS ---
    def schedule_staff(self):
        if self.patrol_interval is None or self.patrol_interval <= 0:
            return

        def start_patrol():
            if self.engine.now >= self.engine.end_time:
                return
            self._patrol_depart_time = self.engine.now
            st = self.staff
            down_occ = sum(1 for c in self.chairs if c.floor == 'DOWN' and c.state == 'OCCUPIED')
            go_down = (down_occ >= 4 and self.rng_world.random() < 0.50)

            if not go_down:
                pts = list(PATROL_WAYPOINTS_UP)
                self.rng_world.shuffle(pts)
                self._run_patrol_leg(pts, on_done=return_counter_up)
            else:
                dur_d = self.walk_to(st, DOOR_UP_PT, speed=25.0, state_name='STAFF_TO_STAIRS', force_record=True)
                self.record_staff_cone(self.engine.now, self.engine.now + dur_d, 'UP', st.pos, DOOR_UP_PT, 165.0)

                def on_down():
                    pts = list(PATROL_WAYPOINTS_DOWN)
                    self.rng_world.shuffle(pts)
                    self._run_patrol_leg(pts, on_done=return_from_down)

                self.engine.schedule(dur_d, lambda: self.traverse_stairs(st, 'DOWN', on_down, force_record=True))

        def return_from_down():
            st = self.staff
            dur_u = self.walk_to(st, DOOR_DOWN_PT, speed=25.0, state_name='STAFF_TO_STAIRS', force_record=True)
            self.record_staff_cone(self.engine.now, self.engine.now + dur_u, 'DOWN', st.pos, DOOR_DOWN_PT, 165.0)
            self.engine.schedule(dur_u, lambda: self.traverse_stairs(st, 'UP', return_counter_up, force_record=True))

        def return_counter_up():
            st = self.staff
            p0 = st.pos
            dur_c = self.walk_to(st, STAFF_STATION, speed=25.0, state_name='STAFF_RETURN', force_record=True)
            self.record_staff_cone(self.engine.now, self.engine.now + dur_c, 'UP', p0, STAFF_STATION, 165.0)

            def back_at_counter():
                if self._patrol_depart_time is not None:
                    self.staff_away_time += max(0.0, self.engine.now - self._patrol_depart_time)
                    self._patrol_depart_time = None
                st.state = 'AT_COUNTER'
                nxt = self.rng_world.uniform(0.8 * self.patrol_interval, 1.2 * self.patrol_interval)
                self.staff_facing_timeline.append((self.engine.now, self.engine.now + nxt, 'UP', STAFF_STATION, -math.pi / 2, COUNTER_CONE_LEN))
                self.engine.schedule(nxt, start_patrol)

            self.engine.schedule(dur_c, back_at_counter)

        first_delay = self.rng_world.uniform(0.5 * self.patrol_interval, 1.1 * self.patrol_interval)
        self.staff_facing_timeline = [(0.0, first_delay, 'UP', STAFF_STATION, -math.pi / 2, COUNTER_CONE_LEN)]
        self.engine.schedule(first_delay, start_patrol)

    def _run_patrol_leg(self, waypoints, on_done):
        if not waypoints:
            on_done()
            return
        st = self.staff
        p0 = st.pos
        nxt = waypoints.pop(0)
        dur = self.walk_to(st, nxt, speed=25.0, state_name='STAFF_PATROL', force_record=True)
        self.record_staff_cone(self.engine.now, self.engine.now + dur, st.floor, p0, nxt, 165.0)
        self.engine.schedule(dur, lambda: self._run_patrol_leg(waypoints, on_done))

    def record_staff_cone(self, t0, t1, floor, p0, p1, cone_len):
        angle = math.atan2(p1[1] - p0[1], p1[0] - p0[0]) if dist2d(p0, p1) > 1e-3 else -math.pi / 2
        self.staff_facing_timeline.append((t0, t1, floor, p0, angle, cone_len))

    def get_staff_pose_at(self, t):
        seg = self.staff.sample_at(t)
        pos = seg[1] if seg else STAFF_STATION
        floor = seg[0] if seg else 'UP'
        angle = -math.pi / 2
        cone_len = COUNTER_CONE_LEN
        for (t0, t1, fl, _, ang, cl) in self.staff_facing_timeline:
            if t0 <= t <= t1:
                floor = fl
                angle = ang
                cone_len = cl
                break
        return floor, pos, angle, cone_len

    def get_member_seat_context(self, idx, t):
        for (t0, t1, sh, fc) in self.member_seat_timeline[idx]:
            if t0 <= t <= t1:
                return sh, fc
        return 1.0, None

    def evaluate_group_detection_post_hoc(self):
        if self._patrol_depart_time is not None:
            self.staff_away_time += max(0.0, self.engine.end_time - self._patrol_depart_time)
            self._patrol_depart_time = None

        if not self.target_members or not any(m.segments for m in self.target_members):
            return

        dt = 1.0
        safe_states = ('TO_MACHINE', 'IN_MACHINE_QUEUE', 'USING_MACHINE', 'HERO_IN_WC', 'HERO_EXIT')
        t_starts = [m.segments[0][0] for m in self.target_members if m.segments]
        t_ends = [m.segments[-1][1] for m in self.target_members if m.segments]
        t0_all = max(0.0, math.floor(min(t_starts)))
        t1_all = min(self.engine.end_time, math.ceil(max(t_ends)))

        t = 0.0 if self.record_trajectories else t0_all
        t_limit = self.engine.end_time if self.record_trajectories else t1_all

        while t <= t_limit:
            if t0_all <= t <= t1_all:
                s_floor, s_pos, s_ang, cone_len = self.get_staff_pose_at(t)
                visible_rates = {}
                visible_states = {}

                for idx, m in enumerate(self.target_members):
                    ms = m.sample_at(t)
                    if ms:
                        m_floor, m_pos, m_state, _, _ = ms
                        if m_state == 'WAIT_SEAT':
                            self.group_wait_seat_agent_sec += dt
                        elif m_state == 'WAIT_TEAM':
                            self.group_wait_team_agent_sec += dt

                        if m_state not in safe_states and s_floor == m_floor and s_floor in ('UP', 'DOWN'):
                            dx = m_pos[0] - s_pos[0]
                            dy = m_pos[1] - s_pos[1]
                            d = math.hypot(dx, dy)
                            if 1e-3 < d <= cone_len:
                                ang_diff = abs(normalize_angle(math.atan2(dy, dx) - s_ang))
                                if ang_diff <= 0.62:
                                    wall_hit = any(w.clipline(s_pos, m_pos) for w in WALLS)
                                    floor_tables = [tb for tb in self.tables if tb.floor == s_floor and not tb.rect.collidepoint(m_pos)]
                                    tbl_hits = sum(1 for tb in floor_tables if tb.rect.inflate(-6, -6).clipline(s_pos, m_pos))
                                    if not wall_hit and tbl_hits < 2:
                                        cover = 0.65 if tbl_hits == 1 else 1.0
                                        prox = max(0.20, (cone_len - d) / cone_len)
                                        tray_cue = 1.65 if d < 90.0 else 1.15
                                        shield, facing_code = self.get_member_seat_context(idx, t)

                                        facing_mult = 1.0
                                        if m_state == 'HERO_EATING' and facing_code in FACING_VECTORS:
                                            fv = FACING_VECTORS[facing_code]
                                            dot_to_staff = (fv[0] * (-dx) + fv[1] * (-dy)) / d
                                            if self.facing_mode == 'visibility':
                                                facing_mult = 1.0 + 0.30 * dot_to_staff
                                            else:
                                                facing_mult = 1.0 - 0.30 * dot_to_staff

                                        visible_rates[idx] = 22.0 * prox * cover * tray_cue * shield * facing_mult
                                        visible_states[idx] = m_state

                if visible_rates:
                    self.group_uncensored_exp_sec += dt
                    if any(st == 'HERO_EATING' for st in visible_states.values()):
                        self.group_uncensored_seated_sec += dt
                    else:
                        self.group_uncensored_moving_sec += dt
                    if any(st == 'WAIT_SEAT' for st in visible_states.values()):
                        self.group_wait_seat_exp_sec += dt
                    if any(st == 'WAIT_TEAM' for st in visible_states.values()):
                        self.group_wait_team_exp_sec += dt
                    if self.group_status != "DETECTED":
                        self.group_censored_exp_sec += dt

                for idx in range(self.group_size):
                    if idx in visible_rates:
                        peer_susps = [self.member_cur_susp[j] for j in visible_rates if j != idx]
                        max_peer = max(peer_susps) if peer_susps else 0.0
                        spill_mult = 1.0 + self.spillover_gamma * min(1.0, max_peer / 100.0)
                        self.member_cur_susp[idx] = min(MAX_SUSPICION_CAP, self.member_cur_susp[idx] + visible_rates[idx] * spill_mult * dt)
                    else:
                        self.member_cur_susp[idx] = max(0.0, self.member_cur_susp[idx] - 1.2 * dt)

                    self.member_max_susp[idx] = max(self.member_max_susp[idx], self.member_cur_susp[idx])
                    if self.member_cur_susp[idx] >= 100.0 and self.member_caught_time[idx] is None:
                        self.member_caught_time[idx] = t
                        if self.group_status != "DETECTED":
                            self.group_status = "DETECTED"
                            self.group_outcome = f"DETECTED (Member #{idx+1}) at {self.format_time(t)}"

            if self.record_trajectories:
                up_agents = 0
                down_agents = 0
                for a in self.agents:
                    s = a.sample_at(t)
                    if s:
                        if s[0] == 'UP':
                            up_agents += 1
                        elif s[0] == 'DOWN':
                            down_agents += 1
                self.telemetry_history.append((
                    t, self.temp_up, self.temp_down, up_agents, down_agents,
                    min(100.0, max(self.member_cur_susp)), self.group_status
                ))
            t += dt

    def run(self):
        self.schedule_thermo_updates()
        self.schedule_student_arrivals()
        self.schedule_target_group()
        self.schedule_staff()
        self.engine.run()
        self.evaluate_group_detection_post_hoc()
        return self


def _worker_run_group_scenario(args_tuple):
    scenario_id, ep_seed, iv, group_size, spillover_gamma, facing_mode, demand_scale, scout_head_start, max_wait_sec = args_tuple
    patrol_min = round(iv / 60.0, 1) if iv else 0.0
    ep_records = []
    policies_for_k = ['RAND', 'CLUSTER_PREF', 'WORST'] if group_size == 1 else GROUP_POLICIES

    for floor in FLOORS:
        for policy in policies_for_k:
            sim = GroupCanteenSim(
                seed=ep_seed,
                patrol_interval=iv,
                target_floor=floor,
                group_size=group_size,
                policy=policy,
                spillover_gamma=spillover_gamma,
                facing_mode=facing_mode,
                demand_scale=demand_scale,
                scout_head_start=scout_head_start,
                max_wait_sec=max_wait_sec,
                thermo_online=True,
                record_trajectories=False
            ).run()

            max_s = max(sim.member_max_susp) if sim.member_max_susp else 0.0
            caught_cnt = sum(1 for x in sim.member_max_susp if x >= 100.0)
            seated_cnt = sum(1 for x in sim.member_ever_seated if x)
            all_seated = 1 if seated_cnt == group_size else 0
            det_100 = 1 if max_s >= 100.0 else 0
            det_75 = 1 if max_s >= 75.0 else 0
            det_125 = 1 if max_s >= 125.0 else 0
            seated_and_undetected = 1 if (all_seated == 1 and det_100 == 0) else 0
            duty_pct = round(100.0 * sim.staff_away_time / sim.engine.end_time, 2)

            ep_records.append({
                'scenario_id': scenario_id,
                'seed': ep_seed,
                'demand_scale': demand_scale,
                'scout_head_start': int(scout_head_start),
                'max_wait_sec': max_wait_sec,
                'patrol_interval_min': patrol_min,
                'staff_patrol_duty_pct': duty_pct,
                'group_size': group_size,
                'floor': floor,
                'policy': policy,
                'spillover_gamma': spillover_gamma,
                'facing_mode': facing_mode,
                'free_seats_at_choice': sim.free_seats_at_choice,
                'free_clusters_at_choice': sim.free_clusters_at_choice,
                'cluster_cohesion': round(sim.cluster_cohesion, 4),
                'mean_initial_occlusion': round(sim.mean_initial_occlusion, 4),
                'wait_seat_sec_per_member': round(sim.group_wait_seat_agent_sec / group_size, 2),
                'wait_team_sec_per_member': round(sim.group_wait_team_agent_sec / group_size, 2),
                'wait_seat_exp_sec': round(sim.group_wait_seat_exp_sec, 2),
                'wait_team_exp_sec': round(sim.group_wait_team_exp_sec, 2),
                'uncensored_exp_sec': round(sim.group_uncensored_exp_sec, 2),
                'uncensored_seated_sec': round(sim.group_uncensored_seated_sec, 2),
                'uncensored_moving_sec': round(sim.group_uncensored_moving_sec, 2),
                'censored_exp_sec': round(sim.group_censored_exp_sec, 2),
                'max_group_suspicion': round(max_s, 2),
                'fraction_caught': round(caught_cnt / group_size, 4),
                'fraction_seated': round(seated_cnt / group_size, 4),
                'all_seated': all_seated,
                'fallback_used': sim.fallback_used,
                'det_thresh_75': det_75,
                'threshold_crossing_100': det_100,
                'det_thresh_125': det_125,
                'seated_and_undetected': seated_and_undetected,
                'served': sim.total_served,
            })
    return ep_records


def run_group_sweep(runs_per_point=500, base_seed=1, spillover_gamma=0.50,
                    facing_mode='awareness', demand_scale=1.0,
                    scout_head_start=True, max_wait_sec=240.0,
                    summary_csv="group_matrix_v22.csv",
                    episodes_csv="group_episodes_v22.csv"):
    t0 = time.perf_counter()
    intervals_sec = [0.0, 20 * 60.0, 10 * 60.0, 4 * 60.0]
    n_workers = max(1, (os.cpu_count() or 4) - 1)
    cells_per_iv = (3 + 4 * 4) * 2
    total_eps = len(intervals_sec) * cells_per_iv * runs_per_point

    print("=======================================================================================================================================================", flush=True)
    print(f"ASHANA v2.2 — Final Sweep ({n_workers} workers) | N={runs_per_point}/cell ({total_eps} eps) | demand={demand_scale}, head_start={scout_head_start}, patience={max_wait_sec}s", flush=True)
    print("=======================================================================================================================================================", flush=True)
    print(f"{'K':<3} | {'Patrol':<15} | {'Floor':<5} | {'RAND':<7} | {'CLUST':<7} | {'SCOUT':<7} | {'WORST':<7} | {'SeatOK(R/C/S)':<17} | {'WaitSeat(s)'} | {'WaitTeam(s)'}", flush=True)
    print("-" * 125, flush=True)

    all_episodes = []
    summary_rows = []
    scen_counter = 0

    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        for k in GROUP_SIZES:
            for iv in intervals_sec:
                patrol_min = iv / 60.0 if iv else 0.0
                lbl = "Never (Counter)" if iv == 0.0 else f"Mean {patrol_min:.0f} min"

                tasks = []
                for i in range(runs_per_point):
                    scen_counter += 1
                    tasks.append((scen_counter, base_seed + i, iv, k, spillover_gamma, facing_mode, demand_scale, scout_head_start, max_wait_sec))

                batch_recs = []
                for recs in pool.map(_worker_run_group_scenario, tasks, chunksize=20):
                    batch_recs.extend(recs)
                    all_episodes.extend(recs)

                for floor in FLOORS:
                    pols_here = ['RAND', 'CLUSTER_PREF', 'WORST'] if k == 1 else GROUP_POLICIES
                    by_pol = {p: [r for r in batch_recs if r['floor'] == floor and r['policy'] == p] for p in pols_here}
                    rates = {p: 100.0 * sum(r['threshold_crossing_100'] for r in by_pol[p]) / runs_per_point for p in pols_here}
                    succ = {p: 100.0 * sum(r['seated_and_undetected'] for r in by_pol[p]) / runs_per_point for p in pols_here}
                    cohs = {p: sum(r['cluster_cohesion'] for r in by_pol[p]) / runs_per_point for p in pols_here}
                    free_s = sum(r['free_seats_at_choice'] for r in by_pol['CLUSTER_PREF']) / runs_per_point
                    wait_seat = sum(r['wait_seat_sec_per_member'] for r in by_pol['CLUSTER_PREF']) / runs_per_point
                    wait_team = sum(r['wait_team_sec_per_member'] for r in by_pol['CLUSTER_PREF']) / runs_per_point

                    scout_str = "   N/A " if k == 1 else f"{rates['SCOUT_RESERVE']:>6.2f}%"
                    scout_succ = succ['CLUSTER_PREF'] if k == 1 else succ['SCOUT_RESERVE']

                    print(
                        f"{k:<3} | {lbl:<15} | {floor:<5} | {rates['RAND']:>6.2f}% | {rates['CLUSTER_PREF']:>6.2f}% | "
                        f"{scout_str} | {rates['WORST']:>6.2f}% | "
                        f"{succ['RAND']:>4.0f}/{succ['CLUSTER_PREF']:>4.0f}/{scout_succ:>4.0f}%   | {wait_seat:>11.1f} | {wait_team:>11.1f}",
                        flush=True
                    )

                    summary_rows.append({
                        'group_size': k,
                        'demand_scale': demand_scale,
                        'scout_head_start': int(scout_head_start),
                        'max_wait_sec': max_wait_sec,
                        'patrol_label': lbl,
                        'patrol_min': round(patrol_min, 1),
                        'floor': floor,
                        'spillover_gamma': spillover_gamma,
                        'facing_mode': facing_mode,
                        'runs': runs_per_point,
                        'RAND_det_pct': round(rates['RAND'], 2),
                        'CLUSTER_PREF_det_pct': round(rates['CLUSTER_PREF'], 2),
                        'SCOUT_RESERVE_det_pct': "" if k == 1 else round(rates['SCOUT_RESERVE'], 2),
                        'WORST_det_pct': round(rates['WORST'], 2),
                        'RAND_seated_undet_pct': round(succ['RAND'], 2),
                        'CLUSTER_PREF_seated_undet_pct': round(succ['CLUSTER_PREF'], 2),
                        'SCOUT_RESERVE_seated_undet_pct': "" if k == 1 else round(succ['SCOUT_RESERVE'], 2),
                        'RAND_cohesion': round(cohs['RAND'], 3),
                        'CLUSTER_PREF_cohesion': round(cohs['CLUSTER_PREF'], 3),
                        'SCOUT_RESERVE_cohesion': "" if k == 1 else round(cohs['SCOUT_RESERVE'], 3),
                        'mean_free_seats_at_choice': round(free_s, 1),
                        'mean_wait_seat_sec_CLUSTER_PREF': round(wait_seat, 2),
                        'mean_wait_team_sec_CLUSTER_PREF': round(wait_team, 2),
                    })

    elapsed = time.perf_counter() - t0
    print("=======================================================================================================================================================", flush=True)
    with open(summary_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)
    with open(episodes_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(all_episodes[0].keys()))
        writer.writeheader()
        writer.writerows(all_episodes)
    print(f"Done in {elapsed:.2f}s ({len(all_episodes)} episodes).", flush=True)
    print(f"Summary table -> {os.path.abspath(summary_csv)}", flush=True)
    print(f"Episode log   -> {os.path.abspath(episodes_csv)}", flush=True)


def draw_replay_frame(screen, sim, play_time, speed_mult, font, small_font, title_font, recording=False, video_sec=0.0):
    screen.fill(BG_COLOR)

    idx = min(len(sim.telemetry_history) - 1, max(0, int(play_time)))
    _, t_up, t_down, up_cnt, down_cnt, cur_susp, _ = sim.telemetry_history[idx]

    screen.blit(title_font.render(f"ASHANA v2.2 — Group K={sim.group_size} [{sim.target_floor}_{sim.policy}]", True, TEXT_COLOR), (40, 14))
    if recording:
        screen.blit(font.render(f"● REC MP4 ({video_sec:.1f}s) — press G to save", True, (239, 68, 68)), (730, 18))
    screen.blit(title_font.render(f"Time: {sim.format_time(play_time)} / 14:00 | {int(speed_mult)}x", True, (56, 189, 248)), (1120, 14))

    screen.blit(font.render(f"UPPER LEVEL | T = {t_up:.1f}°C | Active: {up_cnt}", True, (252, 165, 165)), (40, 52))
    screen.blit(font.render(f"LOWER LEVEL | T = {t_down:.1f}°C | Active: {down_cnt}", True, (147, 197, 253)), (790, 52))

    pygame.draw.rect(screen, FLOOR_UP, UP_RECT, border_radius=8)
    pygame.draw.rect(screen, FLOOR_DOWN, DOWN_RECT, border_radius=8)
    pygame.draw.rect(screen, OUTDOOR_COLOR, OUTDOOR_UP_RECT, border_radius=5)
    pygame.draw.rect(screen, STAIR_COLOR, STAIR_RECT, border_radius=6)
    pygame.draw.rect(screen, OUTDOOR_COLOR, OUTDOOR_DOWN_RECT, border_radius=5)

    pygame.draw.rect(screen, (120, 130, 150), UP_RECT, 3, border_radius=8)
    pygame.draw.rect(screen, (120, 130, 150), DOWN_RECT, 3, border_radius=8)
    pygame.draw.rect(screen, (120, 130, 150), STAIR_RECT, 2, border_radius=6)

    pygame.draw.rect(screen, ZONE_WC, WC_UP_RECT, 2, border_radius=4)
    screen.blit(small_font.render("WC (M | F)", True, TEXT_COLOR), (WC_UP_RECT.centerx - 32, WC_UP_RECT.centery - 8))
    pygame.draw.rect(screen, ZONE_WC, WC_DOWN_RECT, 2, border_radius=4)
    screen.blit(small_font.render("WC (F | M)", True, TEXT_COLOR), (WC_DOWN_RECT.centerx - 32, WC_DOWN_RECT.centery - 8))

    pygame.draw.rect(screen, ZONE_GARBAGE, GARBAGE_RECT, border_radius=4)
    screen.blit(small_font.render("GARB", True, TEXT_COLOR), (GARBAGE_RECT.left + 3, GARBAGE_RECT.centery - 8))
    pygame.draw.rect(screen, ZONE_MACHINE, MACHINE_RECT, border_radius=4)
    screen.blit(small_font.render("WATER/DRINK", True, (15, 23, 42)), (MACHINE_RECT.left + 4, MACHINE_RECT.centery - 7))
    pygame.draw.rect(screen, ZONE_FOOD, FOOD_TAKE_RECT, border_radius=4)
    screen.blit(small_font.render("FOOD TAKE", True, TEXT_COLOR), (FOOD_TAKE_RECT.left + 48, FOOD_TAKE_RECT.centery - 7))

    pygame.draw.rect(screen, DOOR_COLOR, DOOR_UP)
    pygame.draw.rect(screen, DOOR_COLOR, DOOR_DOWN)

    for w in WALLS:
        pygame.draw.rect(screen, PILLAR_COLOR, w, border_radius=3)
        screen.blit(small_font.render("WALL", True, WALL_COLOR), (w.centerx - 16, w.centery - 7))

    for t in sim.tables:
        pygame.draw.rect(screen, TABLE_COLOR, t.rect, border_radius=3)
        pygame.draw.rect(screen, (95, 70, 48), t.rect, 1, border_radius=3)

    for c in sim.chairs:
        box = pygame.Rect(int(c.pos[0]) - 5, int(c.pos[1]) - 5, 10, 10)
        pygame.draw.rect(screen, CHAIR_FREE, box, border_radius=2)

    for ag in sim.agents:
        if ag.role != 'STUDENT':
            continue
        samp = ag.sample_at(play_time)
        if not samp:
            continue
        _, pos, _, has_tray, _ = samp
        col = COLOR_BG_SCOUT if ag.is_scout else COLOR_STUDENT
        pygame.draw.circle(screen, col, (int(pos[0]), int(pos[1])), 6)
        if has_tray:
            pygame.draw.rect(screen, (250, 204, 21), (int(pos[0]) - 5, int(pos[1]) - 9, 10, 3))

    _, s_pos, s_ang, cone_len = sim.get_staff_pose_at(play_time)
    cone_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    p1 = s_pos
    p2 = (s_pos[0] + cone_len * math.cos(s_ang - 0.62), s_pos[1] + cone_len * math.sin(s_ang - 0.62))
    p3 = (s_pos[0] + cone_len * math.cos(s_ang + 0.62), s_pos[1] + cone_len * math.sin(s_ang + 0.62))
    pygame.draw.polygon(cone_surf, (239, 68, 68, 55), [p1, p2, p3])
    screen.blit(cone_surf, (0, 0))
    pygame.draw.circle(screen, COLOR_STAFF, (int(s_pos[0]), int(s_pos[1])), 8)
    pygame.draw.circle(screen, (255, 255, 255), (int(s_pos[0]), int(s_pos[1])), 8, 2)

    pol_colors = {
        'RAND': COLOR_GROUP_RAND,
        'CLUSTER_PREF': COLOR_GROUP_PREF,
        'SCOUT_RESERVE': COLOR_GROUP_SCOUT,
        'WORST': COLOR_GROUP_WORST,
    }
    g_col = pol_colors.get(sim.policy, COLOR_GROUP_PREF)
    for m in sim.target_members:
        ms = m.sample_at(play_time)
        if ms:
            _, m_pos, _, _, _ = ms
            ring_col = (250, 204, 21) if m.is_scout else g_col
            pygame.draw.circle(screen, ring_col, (int(m_pos[0]), int(m_pos[1])), 13, 2)
            pygame.draw.circle(screen, g_col, (int(m_pos[0]), int(m_pos[1])), 7)
            pygame.draw.circle(screen, (255, 255, 255), (int(m_pos[0]), int(m_pos[1])), 7, 2)

    panel_rect = pygame.Rect(40, 760, 1360, 108)
    pygame.draw.rect(screen, (18, 20, 26), panel_rect, border_radius=6)
    pygame.draw.rect(screen, (70, 78, 95), panel_rect, 1, border_radius=6)

    grp_txt = f"GROUP [{sim.target_floor}_{sim.policy}]: {sim.group_outcome} | MaxRisk: {int(cur_susp)}% | Patrol: {sim.patrol_interval/60:.0f}m"
    screen.blit(font.render(grp_txt, True, g_col), (55, 780))
    screen.blit(small_font.render("[SPACE] Pause | [1/2/3] Speed | [M] Policy | [K] Group Size (1/2/3/4/6) | [F] Floor | [G] MP4 | [R] New Seed", True, MUTED_TEXT), (55, 825))


def main():
    parser = argparse.ArgumentParser(description="ASHANA v2.2 — Final Group Coordination Experiment")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--sweep", action="store_true", help="Run final group factorial sweep and save CSVs")
    parser.add_argument("--runs", type=int, default=500, help="Scenarios per cell")
    parser.add_argument("--patrol-min", type=float, default=10.0)
    parser.add_argument("--floor", type=str, choices=FLOORS, default='DOWN')
    parser.add_argument("--group-size", type=int, choices=GROUP_SIZES, default=4)
    parser.add_argument("--policy", type=str, choices=GROUP_POLICIES, default='SCOUT_RESERVE')
    parser.add_argument("--spillover", type=float, default=0.50)
    parser.add_argument("--facing-mode", type=str, choices=['awareness', 'visibility'], default='awareness')
    parser.add_argument("--demand-scale", type=float, default=1.0, help="Arrival rate multiplier (1.0=peak ~718, 0.65=moderate ~470)")
    parser.add_argument("--no-scout-head-start", action="store_true", help="Force scout to queue for water with group before reserving")
    parser.add_argument("--max-wait-sec", type=float, default=240.0, help="Patience limit before floor switch / split seating")
    parser.add_argument("--csv", type=str, default="group_matrix_v22.csv")
    parser.add_argument("--episodes-csv", type=str, default="group_episodes_v22.csv")
    args = parser.parse_args()

    head_start = not args.no_scout_head_start

    if args.sweep:
        run_group_sweep(
            runs_per_point=args.runs,
            base_seed=args.seed,
            spillover_gamma=args.spillover,
            facing_mode=args.facing_mode,
            demand_scale=args.demand_scale,
            scout_head_start=head_start,
            max_wait_sec=args.max_wait_sec,
            summary_csv=args.csv,
            episodes_csv=args.episodes_csv
        )
        return

    cur_seed = args.seed
    pol_idx = GROUP_POLICIES.index(args.policy)
    size_idx = GROUP_SIZES.index(args.group_size)
    floor_idx = FLOORS.index(args.floor)

    def make_sim():
        return GroupCanteenSim(
            seed=cur_seed,
            patrol_interval=args.patrol_min * 60.0,
            target_floor=FLOORS[floor_idx],
            group_size=GROUP_SIZES[size_idx],
            policy=GROUP_POLICIES[pol_idx],
            spillover_gamma=args.spillover,
            facing_mode=args.facing_mode,
            demand_scale=args.demand_scale,
            scout_head_start=head_start,
            max_wait_sec=args.max_wait_sec,
            record_trajectories=True
        ).run()

    sim = make_sim()

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("ASHANA v2.2 — Group Behavior & Coordination Replay")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("Menlo", 14, bold=True)
    small_font = pygame.font.SysFont("Menlo", 12)
    title_font = pygame.font.SysFont("Menlo", 18, bold=True)

    play_time = 0.0
    speed_mult = 15.0
    paused = False
    recording = False
    video_writer = None
    written_frames = 0
    out_path = os.path.abspath("ashana_v22_group_replay.mp4")

    running = True
    while running:
        real_dt = min(clock.tick(FPS) / 1000.0, 0.05)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    paused = not paused
                elif event.key == pygame.K_1:
                    speed_mult = 5.0
                elif event.key == pygame.K_2:
                    speed_mult = 15.0
                elif event.key == pygame.K_3:
                    speed_mult = 30.0
                elif event.key == pygame.K_m:
                    pol_idx = (pol_idx + 1) % len(GROUP_POLICIES)
                    sim = make_sim(); play_time = 0.0
                elif event.key == pygame.K_k:
                    size_idx = (size_idx + 1) % len(GROUP_SIZES)
                    sim = make_sim(); play_time = 0.0
                elif event.key == pygame.K_f:
                    floor_idx = (floor_idx + 1) % len(FLOORS)
                    sim = make_sim(); play_time = 0.0
                elif event.key == pygame.K_r:
                    cur_seed += 1
                    sim = make_sim(); play_time = 0.0
                elif event.key == pygame.K_g and HAS_VIDEO:
                    if not recording:
                        video_writer = imageio.get_writer(out_path, fps=30, codec="libx264", quality=7, pixelformat="yuv420p")
                        recording = True
                        written_frames = 0
                    else:
                        recording = False
                        video_writer.close()
                        video_writer = None

        if not paused and play_time < sim.engine.end_time:
            play_time = min(sim.engine.end_time, play_time + real_dt * speed_mult)

        draw_replay_frame(screen, sim, play_time, speed_mult, font, small_font, title_font, recording, written_frames / 30.0)

        if recording and video_writer is not None:
            raw_str = pygame.image.tostring(screen, "RGB")
            frame = np.frombuffer(raw_str, dtype=np.uint8).reshape((HEIGHT, WIDTH, 3))
            video_writer.append_data(frame)
            written_frames += 1
            if play_time >= sim.engine.end_time:
                recording = False
                video_writer.close()
                video_writer = None

        pygame.display.flip()

    if video_writer is not None:
        video_writer.close()
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
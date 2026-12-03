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
# ASHANA v1.6.1 — Paper 1 Symmetric Ablation + State Exposure & Duty Ratio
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
COLOR_SCOUT = (147, 197, 253)
COLOR_HERO_TACTICAL = (34, 197, 94)
COLOR_HERO_RANDOM = (249, 115, 22)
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
MATRIX_CELLS = ['UP_RANDOM', 'UP_TACTICAL', 'DOWN_RANDOM', 'DOWN_TACTICAL']


def dist2d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def normalize_angle(a):
    while a > math.pi:
        a -= 2.0 * math.pi
    while a < -math.pi:
        a += 2.0 * math.pi
    return a


def wilson_ci_95(k, n):
    if n <= 0:
        return 0.0, 0.0
    z = 1.959963984540054
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return max(0.0, 100.0 * (center - half)), min(100.0, 100.0 * (center + half))


def paired_diff_ci_95(diffs):
    n = len(diffs)
    if n <= 1:
        m = diffs[0] * 100.0 if n == 1 else 0.0
        return m, m, m
    mean_d = sum(diffs) / n
    var_d = sum((x - mean_d) ** 2 for x in diffs) / (n - 1)
    se = math.sqrt(var_d / n)
    z = 1.959963984540054
    return 100.0 * mean_d, 100.0 * (mean_d - z * se), 100.0 * (mean_d + z * se)


class Chair:
    def __init__(self, id_num, floor, x, y, facing, exit_dir_count):
        self.id = id_num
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
    def __init__(self, floor, rect, orientation='H'):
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

    # UPPER LEVEL (70 seats)
    for col in range(2):
        for row in range(3):
            tx = 115 + col * 96
            ty = 225 + row * 105
            r = pygame.Rect(tx, ty, 48, 38)
            tables.append(Table('UP', r))
            chairs.append(Chair(cid, 'UP', tx + 12, ty - 8, 'S', 4)); cid += 1
            chairs.append(Chair(cid, 'UP', tx + 36, ty - 8, 'S', 4)); cid += 1
            chairs.append(Chair(cid, 'UP', tx + 12, ty + 46, 'N', 4)); cid += 1
            chairs.append(Chair(cid, 'UP', tx + 36, ty + 46, 'N', 4)); cid += 1

    for col in range(4):
        tx = 295 + col * 80
        ty = 220
        length = 285 if col == 0 else 335
        r = pygame.Rect(tx, ty, 32, length)
        tables.append(Table('UP', r, 'V'))
        num_pairs = 5 if col == 0 else 6
        for p in range(num_pairs):
            cy = ty + 24 + p * 49
            chairs.append(Chair(cid, 'UP', tx - 8, cy, 'E', 1)); cid += 1
            chairs.append(Chair(cid, 'UP', tx + 40, cy, 'W', 1)); cid += 1

    # LOWER LEVEL (86 seats)
    for col in range(2):
        for row in range(5):
            tx = 835 + col * 76
            ty = 215 + row * 84
            r = pygame.Rect(tx, ty, 44, 36)
            tables.append(Table('DOWN', r))
            chairs.append(Chair(cid, 'DOWN', tx + 12, ty - 8, 'S', 4)); cid += 1
            chairs.append(Chair(cid, 'DOWN', tx + 32, ty - 8, 'S', 4)); cid += 1
            chairs.append(Chair(cid, 'DOWN', tx + 12, ty + 44, 'N', 4)); cid += 1
            chairs.append(Chair(cid, 'DOWN', tx + 32, ty + 44, 'N', 4)); cid += 1

    tx_mid = 1002
    ty_mid = 286
    r_mid = pygame.Rect(tx_mid, ty_mid, 34, 304)
    tables.append(Table('DOWN', r_mid, 'V'))
    for p in range(5):
        cy = ty_mid + 26 + p * 56
        chairs.append(Chair(cid, 'DOWN', tx_mid - 9, cy, 'E', 2)); cid += 1
        chairs.append(Chair(cid, 'DOWN', tx_mid + 43, cy, 'W', 2)); cid += 1

    for idx in range(2):
        tx = 975 + idx * 54
        ty = 675
        r = pygame.Rect(tx, ty, 42, 34)
        tables.append(Table('DOWN', r))
        chairs.append(Chair(cid, 'DOWN', tx + 12, ty - 8, 'S', 1)); cid += 1
        chairs.append(Chair(cid, 'DOWN', tx + 30, ty - 8, 'S', 1)); cid += 1

    right_tables = [
        (1085, 220),
        (1085, 305), (1170, 305),
        (1085, 410),
        (1085, 495), (1170, 495),
        (1085, 580), (1170, 580),
    ]
    for (tx, ty) in right_tables:
        r = pygame.Rect(tx, ty, 46, 36)
        tables.append(Table('DOWN', r))
        chairs.append(Chair(cid, 'DOWN', tx + 12, ty - 8, 'S', 3)); cid += 1
        chairs.append(Chair(cid, 'DOWN', tx + 34, ty - 8, 'S', 3)); cid += 1
        chairs.append(Chair(cid, 'DOWN', tx + 12, ty + 44, 'N', 3)); cid += 1
        chairs.append(Chair(cid, 'DOWN', tx + 34, ty + 44, 'N', 3)); cid += 1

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
    def __init__(self, agent_id, role, is_scout=False):
        self.id = agent_id
        self.role = role
        self.is_scout = is_scout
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
            self.segments.append((t0, t1, floor, p0, p1, state, self.has_tray, self.has_bottle))
        self.floor = floor
        self.pos = p1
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


class DiscreteCanteenSim:
    """
    ASHANA v1.6.1 — Symmetric Ablation + State-Split Exposure & Staff Duty Ratio:
      - Symmetric shield & facing detection for BOTH RANDOM and TACTICAL.
      - Tracks seated_exposure_sec vs moving_exposure_sec separately.
      - Measures empirical staff_patrol_duty_pct (fraction of 90m spent away from counter).
    """
    def __init__(self, seed=42, patrol_interval=900.0, hero_arrival_time=None,
                 cell_mode='DOWN_TACTICAL', record_trajectories=True):
        self.seed = seed
        self.rng_world = random.Random(seed)
        self.rng_hero = random.Random(seed + 1000003)

        self.patrol_interval = patrol_interval
        self.cell_mode = cell_mode
        self.target_floor = 'UP' if cell_mode.startswith('UP_') else 'DOWN'
        self.is_tactical = cell_mode.endswith('_TACTICAL')

        self.hero_arrival_time = (
            hero_arrival_time
            if hero_arrival_time is not None
            else self.rng_hero.triangular(10 * 60.0, 44 * 60.0, 26 * 60.0)
        )
        self.record_trajectories = record_trajectories

        self.tables, self.chairs, self.nav_up, self.nav_down = get_shared_environment()

        self.engine = EventEngine(end_time=90 * 60.0)
        self.counter_res = PriorityResource(self.engine, capacity=1)
        self.machine_res = PriorityResource(self.engine, capacity=1)
        self.stairs_down_res = PriorityResource(self.engine, capacity=2)
        self.stairs_up_res = PriorityResource(self.engine, capacity=2)

        self.agents = []
        self.groups = {}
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

        # Hero metrics
        self.hero = None
        self.hero_status = "PENDING"
        self.hero_outcome = f"Enters at {self.format_time(self.hero_arrival_time)}"
        self.hero_suspicion = 0.0
        self.hero_max_suspicion = 0.0
        self.hero_exposure_seconds = 0.0
        self.hero_seated_exposure_sec = 0.0
        self.hero_moving_exposure_sec = 0.0
        self.hero_refills = 0
        self.hero_wc_visits = 0
        self.hero_seat_timeline = []
        self.hero_initial_seat_id = -1
        self.hero_initial_occlusion = 0.0

        # Hall metrics & history
        self.total_served = 0
        self.temp_up = 22.0
        self.temp_down = 20.5
        self.telemetry_history = []
        self.log_events = []

    def format_time(self, t_sec):
        total_min = 30 + int(t_sec // 60)
        hrs = 12 + total_min // 60
        mins = total_min % 60
        return f"{hrs:02d}:{mins:02d}"

    def log(self, msg):
        if self.record_trajectories and len(self.log_events) < 200:
            self.log_events.append((self.engine.now, f"{self.format_time(self.engine.now)} | {msg}"))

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
            agent.add_segment(t0, t1, agent.floor, agent.pos, agent.pos, state_name)
        agent.state = state_name

    def traverse_stairs(self, agent, direction, on_arrived, force_record=False):
        res = self.stairs_down_res if direction == 'DOWN' else self.stairs_up_res
        prio = 1 if agent.has_tray else 0
        do_rec = self.record_trajectories or force_record

        def on_acquired():
            t0 = self.engine.now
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

    def find_chairs(self, floor, count=1, tactical_hero=False, rng=None):
        rng = rng or self.rng_world
        if count <= 0:
            return []

        free = [c for c in self.chairs if c.floor == floor and c.state == 'FREE']
        if len(free) < count:
            return []

        if tactical_hero:
            best_c = None
            best_score = -999.0
            for c in free:
                tray_neighbors = sum(
                    1 for other in self.chairs
                    if other.floor == floor and other.state == 'OCCUPIED'
                    and other.occupant_has_tray and dist2d(other.pos, c.pos) < 85.0
                )
                camouflage = min(tray_neighbors / 4.0, 1.0)
                exits = c.exit_dir_count / 4.0
                score = 2.8 * c.occlusion_score + 1.8 * camouflage + 0.9 * exits
                if score > best_score:
                    best_score = score
                    best_c = c
            return [best_c] if best_c else []

        if count == 1:
            return [rng.choice(free)]

        anchors = list(free)
        rng.shuffle(anchors)
        for anchor in anchors:
            cluster = sorted(free, key=lambda c: dist2d(c.pos, anchor.pos))[:count]
            if len(cluster) == count and dist2d(cluster[-1].pos, anchor.pos) < 120.0:
                return cluster
        return anchors[:count]

    def schedule_student_arrivals(self):
        def spawn_wave():
            if self.engine.now > 78 * 60.0:
                return
            peak = 1.3 + 2.2 * math.exp(-((self.engine.now - 28 * 60.0) ** 2) / (2 * (18 * 60.0) ** 2))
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

            self.groups[gid] = {'size': size, 'members': members, 'target_floor': None}

            for ag in members:
                if ag.is_scout:
                    self._run_scout(ag, gid, eat_dur)
                else:
                    self._run_regular_student(ag, gid, eat_dur, prio=1)

        self.engine.schedule(0.5, spawn_wave)

    def _run_scout(self, ag, gid, eat_dur):
        def after_down():
            grp = self.groups[gid]
            unassigned = [m for m in grp['members'] if m.reserved_chair is None and m.chair is None]
            if unassigned:
                chairs = self.find_chairs('DOWN', count=len(unassigned), rng=self.rng_world)
                booked = 0
                for m, c in zip(unassigned, chairs):
                    if c.reserve_for(m.id):
                        m.reserved_chair = c
                        booked += 1
                if booked > 0:
                    grp['target_floor'] = 'DOWN'
            dur_back = self.walk_to(ag, DOOR_DOWN_PT, state_name='SCOUT_RETURN')
            self.engine.schedule(dur_back, lambda: self.traverse_stairs(ag, 'UP', lambda: self._run_regular_student(ag, gid, eat_dur, prio=0)))

        self.traverse_stairs(ag, 'DOWN', after_down)

    def _run_regular_student(self, ag, gid, eat_dur, prio=1):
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
                    self._seat_student(ag, gid, eat_dur)

                self.engine.schedule(svc, finish_counter)

            self.counter_res.request(prio, on_counter)

        self.engine.schedule(dur_q, arrive_counter)

    def _seat_student(self, ag, gid, eat_dur):
        grp = self.groups[gid]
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
                heat_shift = max(0.0, (self.temp_up - self.temp_down - 1.5) * 0.05)
                target_floor = 'DOWN' if self.rng_world.random() < min(0.68, 0.36 + heat_shift) else 'UP'
            grp['target_floor'] = target_floor

        def claim_on_floor(floor):
            if ag.reserved_chair and ag.reserved_chair.floor == floor and ag.reserved_chair.claim_for(ag.id, has_tray=ag.has_tray):
                ag.chair = ag.reserved_chair
                ag.reserved_chair = None
                return True
            cand = self.find_chairs(floor, 1, rng=self.rng_world)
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
                        self.engine.schedule(30.0, lambda: self._seat_student(ag, gid, eat_dur))

                self.traverse_stairs(ag, 'DOWN', arrived_down)

            self.engine.schedule(dur_door, go_down)
        else:
            if claim_on_floor('UP'):
                sit_and_eat()
            elif claim_on_floor('DOWN'):
                ag.chair.release(ag.id)
                ag.chair = None
                grp['target_floor'] = 'DOWN'
                self._seat_student(ag, gid, eat_dur)
            else:
                self.hold_state(ag, 30.0, 'WAITING_SEAT')
                self.engine.schedule(30.0, lambda: self._seat_student(ag, gid, eat_dur))

    def schedule_hero(self):
        def spawn_hero():
            h = AgentRecord(999, 'HERO')
            h.has_bottle = True
            self.hero = h
            self.hero_status = "ACTIVE"
            self.hero_outcome = "Queuing at water dispenser"
            self.agents.append(h)
            self._hero_visit_water(first_entry=True)

        self.engine.schedule(self.hero_arrival_time, spawn_hero)

    def _hero_visit_water(self, first_entry=False):
        h = self.hero
        dur_m = self.walk_to(h, MACHINE_POINT, state_name='TO_MACHINE', force_record=True)

        def at_machine():
            self.hold_state(h, 120.0, 'IN_MACHINE_QUEUE', force_record=True)

            def on_machine():
                self.hold_state(h, 8.0, 'USING_MACHINE', force_record=True)

                def done_machine():
                    self.machine_res.release()
                    self.hero_refills += 1
                    if self.target_floor == 'UP':
                        self._hero_choose_seat('UP')
                    else:
                        dur_d = self.walk_to(h, DOOR_UP_PT, state_name='TO_STAIRS', force_record=True)
                        self.engine.schedule(dur_d, lambda: self.traverse_stairs(h, 'DOWN', lambda: self._hero_choose_seat('DOWN'), force_record=True))

                self.engine.schedule(8.0, done_machine)

            self.machine_res.request(1, on_machine)

        self.engine.schedule(dur_m, at_machine)

    def _compute_symmetric_shield(self, chair):
        tray_nb = sum(
            1 for other in self.chairs
            if other.floor == chair.floor and other.state == 'OCCUPIED'
            and other.occupant_has_tray and dist2d(other.pos, chair.pos) < 75.0
        )
        return max(0.55, 1.0 - 0.12 * tray_nb)

    def _hero_choose_seat(self, floor):
        h = self.hero
        if self.hero_status == "DETECTED":
            return
        cand = self.find_chairs(floor, 1, tactical_hero=self.is_tactical, rng=self.rng_hero)
        if not cand or not cand[0].claim_for(h.id, has_tray=False):
            self.hold_state(h, 20.0, 'HERO_WAITING', force_record=True)
            self.engine.schedule(20.0, lambda: self._hero_choose_seat(floor))
            return

        h.chair = cand[0]
        if self.hero_initial_seat_id == -1:
            self.hero_initial_seat_id = h.chair.id
            self.hero_initial_occlusion = h.chair.occlusion_score

        self.hero_outcome = f"{h.chair.floor} Seat #{h.chair.id} (occ {int(h.chair.occlusion_score*100)}%, {h.chair.facing})"
        dur_c = self.walk_to(h, h.chair.pos, state_name='HERO_TO_CHAIR', force_record=True)

        def sit():
            total_dwell = self.rng_hero.uniform(16 * 60.0, 24 * 60.0)
            t0 = self.engine.now
            shield = self._compute_symmetric_shield(h.chair)
            self.hero_seat_timeline.append((t0, t0 + total_dwell, shield, h.chair.facing))

            roll = self.rng_hero.random()
            if self.hero_wc_visits == 0 and roll < 0.35:
                first_half = total_dwell * 0.45
                second_half = total_dwell * 0.55
                self.hold_state(h, first_half, 'HERO_EATING', force_record=True)
                self.engine.schedule(first_half, lambda: self._hero_wc_break(second_half))
            elif self.hero_refills < 2 and roll < 0.75:
                first_half = total_dwell * 0.50
                self.hold_state(h, first_half, 'HERO_EATING', force_record=True)
                self.engine.schedule(first_half, self._hero_mid_refill)
            else:
                self.hold_state(h, total_dwell, 'HERO_EATING', force_record=True)
                self.engine.schedule(total_dwell, self._hero_leave_canteen)

        self.engine.schedule(dur_c, sit)

    def _hero_wc_break(self, remaining_dwell):
        h = self.hero
        cur_floor = h.floor
        if h.chair:
            h.chair.release(h.id)
            h.chair = None
        self.hero_wc_visits += 1
        wc_pt = WC_UP_PT if cur_floor == 'UP' else WC_DOWN_PT
        dur_wc = self.walk_to(h, wc_pt, state_name='HERO_TO_WC', force_record=True)

        def in_wc():
            self.hold_state(h, 75.0, 'HERO_IN_WC', force_record=True)

            def out_wc():
                cand = self.find_chairs(cur_floor, 1, tactical_hero=self.is_tactical, rng=self.rng_hero)
                if cand and cand[0].claim_for(h.id, has_tray=False):
                    h.chair = cand[0]
                    dur_back = self.walk_to(h, h.chair.pos, state_name='HERO_TO_CHAIR', force_record=True)

                    def resume_sit():
                        t0 = self.engine.now
                        shield = self._compute_symmetric_shield(h.chair)
                        self.hero_seat_timeline.append((t0, t0 + remaining_dwell, shield, h.chair.facing))
                        self.hold_state(h, remaining_dwell, 'HERO_EATING', force_record=True)
                        self.engine.schedule(remaining_dwell, self._hero_leave_canteen)

                    self.engine.schedule(dur_back, resume_sit)
                else:
                    self._hero_leave_canteen()

            self.engine.schedule(75.0, out_wc)

        self.engine.schedule(dur_wc, in_wc)

    def _hero_mid_refill(self):
        h = self.hero
        cur_floor = h.floor
        if h.chair:
            h.chair.release(h.id)
            h.chair = None
        if cur_floor == 'UP':
            self._hero_visit_water(first_entry=False)
        else:
            dur_door = self.walk_to(h, DOOR_DOWN_PT, state_name='TO_STAIRS', force_record=True)
            self.engine.schedule(dur_door, lambda: self.traverse_stairs(h, 'UP', lambda: self._hero_visit_water(first_entry=False), force_record=True))

    def _hero_leave_canteen(self):
        h = self.hero
        if self.hero_status == "DETECTED":
            return
        cur_floor = h.floor
        if h.chair:
            h.chair.release(h.id)
            h.chair = None
        exit_pt = DOOR_UP_PT if cur_floor == 'UP' else DOOR_DOWN_PT
        dur_exit = self.walk_to(h, exit_pt, state_name='HERO_EXIT', force_record=True)

        def done_exit():
            if self.hero_status != "DETECTED":
                self.hero_status = "UNDETECTED"
                self.hero_outcome = "UNDETECTED (Exited safely)"

        self.engine.schedule(dur_exit, done_exit)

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

    def get_seat_context_at(self, t):
        for (t0, t1, sh, fc) in self.hero_seat_timeline:
            if t0 <= t <= t1:
                return sh, fc
        return 1.0, None

    def evaluate_detection_post_hoc(self):
        if self._patrol_depart_time is not None:
            self.staff_away_time += max(0.0, self.engine.end_time - self._patrol_depart_time)
            self._patrol_depart_time = None

        dt = 1.0
        susp = 0.0
        detected_time = None
        safe_states = ('TO_MACHINE', 'IN_MACHINE_QUEUE', 'USING_MACHINE', 'HERO_IN_WC', 'HERO_EXIT')

        def check_step(t):
            nonlocal susp, detected_time
            hs = self.hero.sample_at(t)
            if hs and hs[2] not in safe_states:
                h_floor, h_pos, h_state, _, _ = hs
                s_floor, s_pos, s_ang, cone_len = self.get_staff_pose_at(t)
                if s_floor == h_floor and s_floor in ('UP', 'DOWN'):
                    dx = h_pos[0] - s_pos[0]
                    dy = h_pos[1] - s_pos[1]
                    d = math.hypot(dx, dy)
                    if 1e-3 < d <= cone_len:
                        ang_diff = abs(normalize_angle(math.atan2(dy, dx) - s_ang))
                        if ang_diff <= 0.62:
                            wall_hit = any(w.clipline(s_pos, h_pos) for w in WALLS)
                            floor_tables = [tb for tb in self.tables if tb.floor == s_floor and not tb.rect.collidepoint(h_pos)]
                            tbl_hits = sum(1 for tb in floor_tables if tb.rect.inflate(-6, -6).clipline(s_pos, h_pos))
                            if not wall_hit and tbl_hits < 2:
                                self.hero_exposure_seconds += dt
                                if h_state == 'HERO_EATING':
                                    self.hero_seated_exposure_sec += dt
                                else:
                                    self.hero_moving_exposure_sec += dt

                                cover = 0.65 if tbl_hits == 1 else 1.0
                                prox = max(0.20, (cone_len - d) / cone_len)
                                tray_cue = 1.65 if d < 90.0 else 1.15
                                shield, facing_code = self.get_seat_context_at(t)

                                facing_mult = 1.0
                                if h_state == 'HERO_EATING' and facing_code in FACING_VECTORS:
                                    fv = FACING_VECTORS[facing_code]
                                    dot_to_staff = (fv[0] * (-dx) + fv[1] * (-dy)) / d
                                    facing_mult = 1.0 - 0.30 * dot_to_staff

                                susp += 22.0 * prox * cover * tray_cue * shield * facing_mult * dt
            else:
                susp = max(0.0, susp - 1.2 * dt)

            self.hero_max_suspicion = max(self.hero_max_suspicion, susp)
            if susp >= 100.0:
                susp = 100.0
                detected_time = t
                self.hero_status = "DETECTED"
                self.hero_outcome = f"DETECTED at {self.format_time(t)}"

        if not self.record_trajectories:
            if not self.hero or not self.hero.segments:
                return
            t_start = max(0.0, math.floor(self.hero.segments[0][0]))
            t_end = min(self.engine.end_time, math.ceil(self.hero.segments[-1][1]))
            t = t_start
            while t <= t_end and detected_time is None:
                check_step(t)
                t += dt
            self.hero_suspicion = susp
            return

        t = 0.0
        while t <= self.engine.end_time:
            up_agents = 0
            down_agents = 0
            for a in self.agents:
                s = a.sample_at(t)
                if s:
                    if s[0] == 'UP':
                        up_agents += 1
                    elif s[0] == 'DOWN':
                        down_agents += 1

            q_up = 0.0042 + up_agents * 0.00011
            self.temp_up = max(21.5, min(31.5, self.temp_up + (q_up - (self.temp_up - 21.5) * 0.0014) * dt))
            q_down = 0.0008 + down_agents * 0.00009
            self.temp_down = max(20.2, min(26.5, self.temp_down + (q_down - (self.temp_down - 20.2) * 0.0022) * dt))

            if self.hero and detected_time is None:
                check_step(t)

            self.telemetry_history.append((t, self.temp_up, self.temp_down, up_agents, down_agents, susp, self.hero_status))
            t += dt

        self.hero_suspicion = susp

    def run(self):
        self.schedule_student_arrivals()
        self.schedule_hero()
        self.schedule_staff()
        self.engine.run()
        self.evaluate_detection_post_hoc()
        return self


def _worker_run_scenario(args_tuple):
    scenario_id, ep_seed, iv = args_tuple
    patrol_min = round(iv / 60.0, 1) if iv else 0.0
    out = {}
    ep_records = []
    for cell in MATRIX_CELLS:
        sim = DiscreteCanteenSim(
            seed=ep_seed,
            patrol_interval=iv,
            cell_mode=cell,
            record_trajectories=False
        ).run()
        det = 1 if sim.hero_status == "DETECTED" else 0
        duty_pct = round(100.0 * sim.staff_away_time / sim.engine.end_time, 2)
        out[cell] = (det, sim.hero_exposure_seconds, sim.hero_seated_exposure_sec, sim.hero_moving_exposure_sec, duty_pct)
        ep_records.append({
            'scenario_id': scenario_id,
            'seed': ep_seed,
            'patrol_interval_min': patrol_min,
            'staff_patrol_duty_pct': duty_pct,
            'floor': sim.target_floor,
            'seat_policy': 'TACTICAL' if sim.is_tactical else 'RANDOM',
            'cell_mode': cell,
            'seat_id': sim.hero_initial_seat_id,
            'occlusion_score': round(sim.hero_initial_occlusion, 4),
            'exposure_seconds': round(sim.hero_exposure_seconds, 2),
            'seated_exposure_sec': round(sim.hero_seated_exposure_sec, 2),
            'moving_exposure_sec': round(sim.hero_moving_exposure_sec, 2),
            'max_suspicion': round(sim.hero_max_suspicion, 2),
            'detected': det,
            'served': sim.total_served,
        })
    return out, ep_records


def run_matrix_sweep(runs_per_point=1000, base_seed=1,
                     csv_path="matrix_2x2_ablation_v16.csv",
                     episodes_csv_path="episodes_log_v16.csv"):
    t0 = time.perf_counter()
    intervals_sec = [0.0, 30 * 60.0, 20 * 60.0, 15 * 60.0, 10 * 60.0, 6 * 60.0, 4 * 60.0]
    n_workers = max(1, (os.cpu_count() or 4) - 1)

    print("==========================================================================================================================================", flush=True)
    print(f"ASHANA v1.6.1 — Symmetric Ablation + State Exposure & Staff Duty ({n_workers} CPU workers) | N = {runs_per_point}/cell ({len(intervals_sec)*runs_per_point*4} episodes)", flush=True)
    print("==========================================================================================================================================", flush=True)
    print(f"{'Nominal Patrol':<15} | {'Duty%':<6} | {'UP_RAND':<7} | {'UP_TACT':<7} | {'DN_RAND':<7} | {'DN_TACT':<7} | {'Main Seat':<10} | {'Main Floor':<10} | {'Interact (95% CI)'}", flush=True)
    print("-" * 138, flush=True)

    summary_rows = []
    episode_rows = []

    with ProcessPoolExecutor(max_workers=n_workers) as pool:
        for iv_idx, iv in enumerate(intervals_sec):
            patrol_min = iv / 60.0 if iv else 0.0
            lbl = "Never (Counter)" if iv == 0.0 else f"Mean {patrol_min:.0f} min"

            tasks = [
                (iv_idx * runs_per_point + i + 1, base_seed + i, iv)
                for i in range(runs_per_point)
            ]

            cell_outcomes = {c: [] for c in MATRIX_CELLS}
            cell_exps = {c: [] for c in MATRIX_CELLS}
            cell_seat_exps = {c: [] for c in MATRIX_CELLS}
            cell_move_exps = {c: [] for c in MATRIX_CELLS}
            duties = []

            for out, ep_recs in pool.map(_worker_run_scenario, tasks, chunksize=25):
                for cell in MATRIX_CELLS:
                    det, exp_s, seat_s, move_s, duty_p = out[cell]
                    cell_outcomes[cell].append(det)
                    cell_exps[cell].append(exp_s)
                    cell_seat_exps[cell].append(seat_s)
                    cell_move_exps[cell].append(move_s)
                duties.append(out['UP_RANDOM'][4])
                episode_rows.extend(ep_recs)

            mean_duty = sum(duties) / len(duties)
            rates = {}
            cis = {}
            for cell in MATRIX_CELLS:
                k = sum(cell_outcomes[cell])
                rates[cell] = 100.0 * k / runs_per_point
                cis[cell] = wilson_ci_95(k, runs_per_point)

            seat_diffs_all = [
                0.5 * ((cell_outcomes['UP_RANDOM'][i] - cell_outcomes['UP_TACTICAL'][i]) +
                       (cell_outcomes['DOWN_RANDOM'][i] - cell_outcomes['DOWN_TACTICAL'][i]))
                for i in range(runs_per_point)
            ]
            floor_diffs_all = [
                0.5 * ((cell_outcomes['UP_RANDOM'][i] - cell_outcomes['DOWN_RANDOM'][i]) +
                       (cell_outcomes['UP_TACTICAL'][i] - cell_outcomes['DOWN_TACTICAL'][i]))
                for i in range(runs_per_point)
            ]
            inter_diffs = [
                (cell_outcomes['DOWN_RANDOM'][i] - cell_outcomes['DOWN_TACTICAL'][i]) -
                (cell_outcomes['UP_RANDOM'][i] - cell_outcomes['UP_TACTICAL'][i])
                for i in range(runs_per_point)
            ]

            ms_mean, ms_lo, ms_hi = paired_diff_ci_95(seat_diffs_all)
            mf_mean, mf_lo, mf_hi = paired_diff_ci_95(floor_diffs_all)
            in_mean, in_lo, in_hi = paired_diff_ci_95(inter_diffs)

            print(
                f"{lbl:<15} | {mean_duty:>5.1f}% | {rates['UP_RANDOM']:>6.2f}% | {rates['UP_TACTICAL']:>6.2f}% | "
                f"{rates['DOWN_RANDOM']:>6.2f}% | {rates['DOWN_TACTICAL']:>6.2f}% | "
                f"{ms_mean:>+7.2f} pp | {mf_mean:>+7.2f} pp | {in_mean:>+6.2f} pp [{in_lo:+.2f}, {in_hi:+.2f}]",
                flush=True
            )

            summary_rows.append({
                'nominal_patrol_label': lbl,
                'nominal_patrol_min': round(patrol_min, 1),
                'staff_patrol_duty_pct': round(mean_duty, 2),
                'runs_per_cell': runs_per_point,
                'UP_RANDOM_pct': round(rates['UP_RANDOM'], 2),
                'UP_RANDOM_ci95_lo': round(cis['UP_RANDOM'][0], 2),
                'UP_RANDOM_ci95_hi': round(cis['UP_RANDOM'][1], 2),
                'UP_TACTICAL_pct': round(rates['UP_TACTICAL'], 2),
                'UP_TACTICAL_ci95_lo': round(cis['UP_TACTICAL'][0], 2),
                'UP_TACTICAL_ci95_hi': round(cis['UP_TACTICAL'][1], 2),
                'DOWN_RANDOM_pct': round(rates['DOWN_RANDOM'], 2),
                'DOWN_RANDOM_ci95_lo': round(cis['DOWN_RANDOM'][0], 2),
                'DOWN_RANDOM_ci95_hi': round(cis['DOWN_RANDOM'][1], 2),
                'DOWN_TACTICAL_pct': round(rates['DOWN_TACTICAL'], 2),
                'DOWN_TACTICAL_ci95_lo': round(cis['DOWN_TACTICAL'][0], 2),
                'DOWN_TACTICAL_ci95_hi': round(cis['DOWN_TACTICAL'][1], 2),
                'main_seat_effect_pp': round(ms_mean, 2),
                'main_seat_ci95_lo': round(ms_lo, 2),
                'main_seat_ci95_hi': round(ms_hi, 2),
                'main_floor_effect_pp': round(mf_mean, 2),
                'main_floor_ci95_lo': round(mf_lo, 2),
                'main_floor_ci95_hi': round(mf_hi, 2),
                'interaction_pp': round(in_mean, 2),
                'interaction_ci95_lo': round(in_lo, 2),
                'interaction_ci95_hi': round(in_hi, 2),
                'UP_RANDOM_exp_sec': round(sum(cell_exps['UP_RANDOM']) / runs_per_point, 2),
                'UP_TACTICAL_exp_sec': round(sum(cell_exps['UP_TACTICAL']) / runs_per_point, 2),
                'DOWN_RANDOM_exp_sec': round(sum(cell_exps['DOWN_RANDOM']) / runs_per_point, 2),
                'DOWN_TACTICAL_exp_sec': round(sum(cell_exps['DOWN_TACTICAL']) / runs_per_point, 2),
                'UP_RANDOM_seated_sec': round(sum(cell_seat_exps['UP_RANDOM']) / runs_per_point, 2),
                'UP_TACTICAL_seated_sec': round(sum(cell_seat_exps['UP_TACTICAL']) / runs_per_point, 2),
                'DOWN_RANDOM_seated_sec': round(sum(cell_seat_exps['DOWN_RANDOM']) / runs_per_point, 2),
                'DOWN_TACTICAL_seated_sec': round(sum(cell_seat_exps['DOWN_TACTICAL']) / runs_per_point, 2),
                'UP_RANDOM_moving_sec': round(sum(cell_move_exps['UP_RANDOM']) / runs_per_point, 2),
                'UP_TACTICAL_moving_sec': round(sum(cell_move_exps['UP_TACTICAL']) / runs_per_point, 2),
                'DOWN_RANDOM_moving_sec': round(sum(cell_move_exps['DOWN_RANDOM']) / runs_per_point, 2),
                'DOWN_TACTICAL_moving_sec': round(sum(cell_move_exps['DOWN_TACTICAL']) / runs_per_point, 2),
            })

    elapsed = time.perf_counter() - t0
    print("==========================================================================================================================================", flush=True)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)
    with open(episodes_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(episode_rows[0].keys()))
        writer.writeheader()
        writer.writerows(episode_rows)
    print(f"Done in {elapsed:.2f}s ({len(episode_rows)} episodes).", flush=True)
    print(f"Summary table -> {os.path.abspath(csv_path)}", flush=True)
    print(f"Episode log   -> {os.path.abspath(episodes_csv_path)}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ASHANA v1.6.1 — Symmetric Ablation")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--sweep", action="store_true")
    parser.add_argument("--runs", type=int, default=1000)
    parser.add_argument("--csv", type=str, default="matrix_2x2_ablation_v16.csv")
    parser.add_argument("--episodes-csv", type=str, default="episodes_log_v16.csv")
    args = parser.parse_args()

    if args.sweep:
        run_matrix_sweep(
            runs_per_point=args.runs,
            base_seed=args.seed,
            csv_path=args.csv,
            episodes_csv_path=args.episodes_csv
        )
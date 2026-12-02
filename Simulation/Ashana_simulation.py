import os
import sys
import math
import random
import pygame

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# =====================================================================
# ASHANA: As Simple Hesitation And No Attention
# 2D Multi-Agent Canteen Simulation (Upper Level + Lower Level)
# =====================================================================

WIDTH, HEIGHT = 1440, 880
FPS = 60

# Color palette
BG_COLOR = (24, 26, 32)
FLOOR_UP = (42, 44, 52)
FLOOR_DOWN = (36, 40, 48)
WALL_COLOR = (18, 20, 24)
PILLAR_COLOR = (90, 95, 108)
TABLE_COLOR = (139, 105, 75)
CHAIR_FREE = (75, 85, 99)
CHAIR_RESERVED = (234, 179, 8)    # Yellow - backpack / item reservation
CHAIR_OCCUPIED = (59, 130, 246)   # Blue - occupied by agent
STAIR_COLOR = (60, 68, 82)
DOOR_COLOR = (16, 185, 129)

ZONE_FOOD = (239, 68, 68)
ZONE_MACHINE = (56, 189, 248)
ZONE_GARBAGE = (168, 85, 247)
ZONE_WC = (100, 116, 139)

COLOR_STUDENT = (59, 130, 246)       # Regular student
COLOR_SCOUT = (147, 197, 253)        # Group scout (pre-emptive seat reserver / queue cutter)
COLOR_HERO = (34, 197, 94)           # Protagonist (ASHANA)
COLOR_STAFF = (239, 68, 68)          # Canteen staff member
TEXT_COLOR = (235, 238, 245)
MUTED_TEXT = (150, 158, 175)

# Spatial geometry — shifted down slightly to give clean headroom for titles, WCs, and TO UPSTAIRS
UP_RECT = pygame.Rect(40, 165, 610, 545)
DOWN_RECT = pygame.Rect(790, 165, 610, 560)
STAIR_RECT = pygame.Rect(665, 375, 110, 255)

# Narrow bottleneck doors
DOOR_UP = pygame.Rect(165, 702, 54, 16)         # Upper level ENTRANCE
DOOR_DOWN = pygame.Rect(865, 717, 54, 16)       # Lower level ENTRANCE
DOOR_DOWN_TOP = pygame.Rect(1040, 157, 54, 16)  # TO UPSTAIRS (secondary exit)

# Functional zones on Upper Level
WC_UP_RECT = pygame.Rect(310, 82, 160, 83)
GARBAGE_RECT = pygame.Rect(48, 565, 42, 120)
MACHINE_RECT = pygame.Rect(340, 665, 85, 38)
FOOD_TAKE_RECT = pygame.Rect(435, 665, 175, 38)

# Functional zones on Lower Level
WC_DOWN_RECT = pygame.Rect(1140, 82, 160, 83)

# Load-bearing pillars / walls (WALL markers from sketch)
WALLS = [
    pygame.Rect(285, 530, 42, 42),   # Upper hall: WALL at bottom end of 1st long table row
    pygame.Rect(985, 245, 68, 36),   # Lower hall: top WALL of central table spine
    pygame.Rect(985, 595, 68, 36),   # Lower hall: bottom WALL of central table spine
    pygame.Rect(1165, 360, 54, 38),  # Lower hall: WALL in right tactical sector
]

# =====================================================================
# PERIMETER QUEUE SLOTS (matching user's dashed line around upper hall):
# Head (slot 0) at FOOD TAKE -> right wall going up -> top wall going left
# -> left wall going down towards GARBAGE!
# =====================================================================
QUEUE_SLOTS = []
for x in range(465, 615, 28):
    QUEUE_SLOTS.append(pygame.Vector2(x, 646))
for y in range(630, 178, -24):
    QUEUE_SLOTS.append(pygame.Vector2(632, y))
for x in range(612, 58, -26):
    QUEUE_SLOTS.append(pygame.Vector2(x, 182))
for y in range(204, 550, 24):
    QUEUE_SLOTS.append(pygame.Vector2(62, y))

# Micro-queue slots in front of WATER/DRINK MACHINE
MACHINE_SLOTS = [
    pygame.Vector2(382, 648),
    pygame.Vector2(360, 648),
    pygame.Vector2(338, 648),
    pygame.Vector2(318, 634),
]

# Staff stationary workstation behind FOOD TAKE counter
STAFF_STATION = pygame.Vector2(522, 684)


class Chair:
    def __init__(self, id_num, floor, x, y, facing, exit_dir_count, occlusion_score):
        self.id = id_num
        self.floor = floor  # 'UP' or 'DOWN'
        self.pos = pygame.Vector2(x, y)
        self.facing = facing
        self.exit_dir_count = exit_dir_count
        self.occlusion_score = occlusion_score
        self.state = 'FREE'  # FREE, RESERVED, OCCUPIED
        self.occupant = None
        self.reserved_by_group = None


class Table:
    def __init__(self, floor, rect, orientation='H'):
        self.floor = floor
        self.rect = rect
        self.orientation = orientation


def build_canteen_layout():
    tables = []
    chairs = []
    cid = 0

    # --- UPPER LEVEL (UP) ---
    for col in range(2):
        for row in range(3):
            tx = 115 + col * 96
            ty = 225 + row * 105
            r = pygame.Rect(tx, ty, 48, 38)
            tables.append(Table('UP', r))
            chairs.append(Chair(cid, 'UP', tx + 12, ty - 10, 'S', 4, 0.2)); cid += 1
            chairs.append(Chair(cid, 'UP', tx + 36, ty - 10, 'S', 4, 0.2)); cid += 1
            chairs.append(Chair(cid, 'UP', tx + 12, ty + 48, 'N', 4, 0.25)); cid += 1
            chairs.append(Chair(cid, 'UP', tx + 36, ty + 48, 'N', 4, 0.25)); cid += 1

    # Right sector upstairs: 4 long double rows
    for col in range(4):
        tx = 295 + col * 80
        ty = 220
        length = 285 if col == 0 else 335
        r = pygame.Rect(tx, ty, 32, length)
        tables.append(Table('UP', r, 'V'))
        num_pairs = 5 if col == 0 else 6
        for p in range(num_pairs):
            cy = ty + 24 + p * 49
            occ = 0.55 if col == 3 else 0.35
            chairs.append(Chair(cid, 'UP', tx - 10, cy, 'E', 1, occ)); cid += 1
            occ_r = 0.85 if col == 3 else 0.35
            chairs.append(Chair(cid, 'UP', tx + 42, cy, 'W', 1, occ_r)); cid += 1

    # --- LOWER LEVEL (DOWN) ---
    for col in range(2):
        for row in range(5):
            tx = 835 + col * 76
            ty = 215 + row * 84
            r = pygame.Rect(tx, ty, 44, 36)
            tables.append(Table('DOWN', r))
            chairs.append(Chair(cid, 'DOWN', tx + 12, ty - 10, 'S', 4, 0.3)); cid += 1
            chairs.append(Chair(cid, 'DOWN', tx + 32, ty - 10, 'S', 4, 0.3)); cid += 1
            chairs.append(Chair(cid, 'DOWN', tx + 12, ty + 46, 'N', 4, 0.35)); cid += 1
            chairs.append(Chair(cid, 'DOWN', tx + 32, ty + 46, 'N', 4, 0.35)); cid += 1

    tx_mid = 1002
    ty_mid = 286
    r_mid = pygame.Rect(tx_mid, ty_mid, 34, 304)
    tables.append(Table('DOWN', r_mid, 'V'))
    for p in range(5):
        cy = ty_mid + 26 + p * 56
        chairs.append(Chair(cid, 'DOWN', tx_mid - 11, cy, 'E', 2, 0.55)); cid += 1
        chairs.append(Chair(cid, 'DOWN', tx_mid + 45, cy, 'W', 2, 0.75)); cid += 1

    for idx in range(2):
        tx = 975 + idx * 54
        ty = 675
        r = pygame.Rect(tx, ty, 42, 34)
        tables.append(Table('DOWN', r))
        chairs.append(Chair(cid, 'DOWN', tx + 12, ty - 10, 'S', 1, 0.80)); cid += 1
        chairs.append(Chair(cid, 'DOWN', tx + 30, ty - 10, 'S', 1, 0.80)); cid += 1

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
        is_wall_side = (tx >= 1170)
        occ_top = 0.92 if is_wall_side else 0.65
        occ_bot = 0.95 if is_wall_side else 0.70
        chairs.append(Chair(cid, 'DOWN', tx + 12, ty - 10, 'S', 3, occ_top)); cid += 1
        chairs.append(Chair(cid, 'DOWN', tx + 34, ty - 10, 'S', 3, occ_top)); cid += 1
        chairs.append(Chair(cid, 'DOWN', tx + 12, ty + 46, 'N', 3, occ_bot)); cid += 1
        chairs.append(Chair(cid, 'DOWN', tx + 34, ty + 46, 'N', 3, occ_bot)); cid += 1

    return tables, chairs


def build_queue_entry_path(start_pos, target_slot_idx):
    wps = []
    if start_pos.y > 590 and start_pos.x < 250:
        wps.append(pygame.Vector2(115, 620))
        wps.append(pygame.Vector2(62, 555))

    total = len(QUEUE_SLOTS)
    start_idx = total - 1
    if target_slot_idx < start_idx:
        for idx in range(start_idx, target_slot_idx, -3):
            wps.append(QUEUE_SLOTS[idx])
    wps.append(QUEUE_SLOTS[target_slot_idx])
    return wps


def compute_corridor_waypoints(floor, start_pos, end_pos):
    wps = []
    if floor == 'UP':
        if abs(start_pos.y - end_pos.y) > 70 or abs(start_pos.x - end_pos.x) > 120:
            if start_pos.y < 580 and start_pos.x > 270:
                wps.append(pygame.Vector2(start_pos.x, 608))
            elif start_pos.y < 580 and start_pos.x <= 270:
                wps.append(pygame.Vector2(262, start_pos.y))
            if end_pos.y < 580 and end_pos.x > 270:
                wps.append(pygame.Vector2(end_pos.x, 608))
            elif end_pos.y < 580 and end_pos.x <= 270:
                wps.append(pygame.Vector2(262, 608))
                wps.append(pygame.Vector2(262, end_pos.y))
            else:
                wps.append(pygame.Vector2(end_pos.x, 616))
    elif floor == 'DOWN':
        if abs(start_pos.x - end_pos.x) > 90 or abs(start_pos.y - end_pos.y) > 90:
            if start_pos.x > 1055:
                corridor_y = 190 if end_pos.y < 410 else 642
                wps.append(pygame.Vector2(start_pos.x, corridor_y))
                wps.append(pygame.Vector2(955, corridor_y))
            else:
                wps.append(pygame.Vector2(955, start_pos.y))
            if end_pos.x > 1055:
                corridor_y = 190 if end_pos.y < 410 else 642
                wps.append(pygame.Vector2(955, corridor_y))
                wps.append(pygame.Vector2(end_pos.x, corridor_y))
            else:
                wps.append(pygame.Vector2(955, end_pos.y))
    wps.append(pygame.Vector2(end_pos))
    return wps


class Agent:
    def __init__(self, agent_id, role, group_id=None, is_scout=False):
        self.id = agent_id
        self.role = role  # 'STUDENT', 'HERO', 'STAFF'
        self.group_id = group_id
        self.is_scout = is_scout
        self.floor = 'UP'
        self.pos = pygame.Vector2(DOOR_UP.centerx + random.uniform(-8, 8), DOOR_UP.centery)
        self.vel = pygame.Vector2(0, 0)
        self.has_tray = False
        self.has_bottle = False
        self.state = 'ENTER'
        self.waypoints = []
        self.chair = None
        self.eat_timer = random.uniform(15 * 60, 30 * 60)
        self.wait_timer = 0.0
        self.speed = 28.0 if role != 'STAFF' else 20.0
        self.facing_angle = -math.pi / 2
        self.suspicion = 0.0
        self.machine_purpose = None
        self.return_floor_after_water = None
        self.already_got_water = False

    def set_destination(self, target_pos, use_corridors=True):
        if use_corridors and self.floor in ('UP', 'DOWN'):
            self.waypoints = compute_corridor_waypoints(self.floor, self.pos, target_pos)
        else:
            self.waypoints = [pygame.Vector2(target_pos)]

    def follow_path(self, dt, door_congestion=False):
        if not self.waypoints:
            return True
        target = self.waypoints[0]
        diff = target - self.pos
        dist = diff.length()
        if dist < 5.0:
            self.waypoints.pop(0)
            if not self.waypoints:
                self.vel = pygame.Vector2(0, 0)
                return True
            return False
        dir_vec = diff.normalize()
        self.facing_angle = math.atan2(dir_vec.y, dir_vec.x)
        eff_speed = self.speed * (0.35 if door_congestion else 1.0)
        self.vel = dir_vec * eff_speed
        self.pos += self.vel * dt
        return False


class CanteenSimulation:
    def __init__(self):
        self.tables, self.chairs = build_canteen_layout()
        self.agents = []
        self.groups = {}
        self.food_queue = []     # Ordered FIFO list of agents in the main perimeter food queue
        self.machine_queue = []  # Short FIFO micro-queue at WATER/DRINK machine
        self.next_agent_id = 1
        self.next_group_id = 1

        self.sim_time = 0.0
        self.end_time = 90 * 60.0  # 12:30 -> 14:00
        self.time_scale = 4.0
        self.paused = False

        self.temp_up = 22.5
        self.temp_down = 20.5

        # Staff member: stays at FOOD TAKE counter by default; patrols upper hall every ~20 min
        # and only rarely goes downstairs on random checks
        self.staff = Agent(0, 'STAFF')
        self.staff.floor = 'UP'
        self.staff.pos = pygame.Vector2(STAFF_STATION)
        self.staff.state = 'AT_COUNTER'
        self.staff.facing_angle = -math.pi / 2
        self.staff_patrol_timer = 20 * 60.0  # First patrol at ~20 minutes (12:50)
        self.staff_patrol_stops = []

        # Protagonist (ASHANA)
        self.hero = None
        self.hero_spawn_time = 20 * 60.0  # Enters at 12:50
        self.hero_outcome = "Waiting to enter (12:50)"
        self.hero_refills_done = 0

        self.spawn_timer = 1.0
        self.log_messages = ["12:30 | Canteen opens. Staff stationed at food counter."]

    def add_log(self, msg):
        t_str = self.format_time()
        self.log_messages.append(f"{t_str} | {msg}")
        if len(self.log_messages) > 6:
            self.log_messages.pop(0)

    def format_time(self):
        total_min = 30 + int(self.sim_time // 60)
        hrs = 12 + total_min // 60
        mins = total_min % 60
        return f"{hrs:02d}:{mins:02d}"

    def enqueue_for_machine(self, agent, purpose, return_floor=None):
        agent.machine_purpose = purpose
        agent.return_floor_after_water = return_floor
        if agent not in self.machine_queue:
            self.machine_queue.append(agent)
        slot_idx = min(self.machine_queue.index(agent), len(MACHINE_SLOTS) - 1)
        agent.state = 'WALK_TO_MACHINE'
        agent.set_destination(MACHINE_SLOTS[slot_idx], use_corridors=True)

    def spawn_students(self, dt):
        if self.sim_time > 75 * 60:
            return
        self.spawn_timer -= dt
        if self.spawn_timer <= 0:
            peak_factor = 1.0 + 1.6 * math.exp(-((self.sim_time - 30 * 60) ** 2) / (2 * (15 * 60) ** 2))
            self.spawn_timer = random.uniform(4.5, 9.0) / peak_factor

            if len(self.food_queue) >= len(QUEUE_SLOTS) - 4:
                return

            r = random.random()
            if r < 0.58:
                size = 1
            elif r < 0.84:
                size = random.randint(3, 4)
            else:
                size = random.randint(5, 7)

            gid = self.next_group_id
            self.next_group_id += 1
            group_eat_time = random.uniform(16 * 60, 28 * 60)
            members = []

            num_scouts = 2 if size >= 4 else (1 if size == 3 else 0)

            for i in range(size):
                is_scout = (i < num_scouts)
                ag = Agent(self.next_agent_id, 'STUDENT', group_id=gid, is_scout=is_scout)
                self.next_agent_id += 1
                ag.eat_timer = group_eat_time + random.uniform(-45, 45)

                if is_scout:
                    ag.state = 'SCOUT_DOWN'
                    ag.set_destination(pygame.Vector2(DOOR_UP.center), use_corridors=False)
                else:
                    if size == 1 and len(self.machine_queue) < 3 and random.random() < 0.22:
                        purpose = 'WATER_ONLY' if random.random() < 0.35 else 'PRE_QUEUE'
                        self.enqueue_for_machine(ag, purpose)
                    else:
                        ag.state = 'WALK_TO_QUEUE'
                        slot_idx = min(len(self.food_queue), len(QUEUE_SLOTS) - 1)
                        self.food_queue.append(ag)
                        ag.waypoints = build_queue_entry_path(ag.pos, slot_idx)
                self.agents.append(ag)
                members.append(ag)

            self.groups[gid] = {
                'size': size,
                'members': members,
                'reserved_chairs': [],
                'departing': False
            }

    def update_queue_positions(self):
        for idx, ag in enumerate(self.food_queue):
            slot_pos = QUEUE_SLOTS[min(idx, len(QUEUE_SLOTS) - 1)]
            if ag.state == 'IN_QUEUE':
                curr_nearest = min(
                    range(len(QUEUE_SLOTS)),
                    key=lambda k: ag.pos.distance_to(QUEUE_SLOTS[k])
                )
                if curr_nearest > idx:
                    next_step = max(idx, curr_nearest - 1)
                    ag.waypoints = [QUEUE_SLOTS[next_step]]
                else:
                    ag.waypoints = [slot_pos]

        for idx, ag in enumerate(self.machine_queue):
            slot_pos = MACHINE_SLOTS[min(idx, len(MACHINE_SLOTS) - 1)]
            if ag.state == 'IN_MACHINE_QUEUE':
                ag.waypoints = [slot_pos]

    def update_thermodynamics(self, dt):
        up_count = sum(1 for a in self.agents if a.floor == 'UP') + 1
        heat_gain = 0.016 + up_count * 0.0020
        cooling = (self.temp_up - 21.0) * 0.0045
        self.temp_up += (heat_gain - cooling) * dt
        self.temp_up = max(21.5, min(33.5, self.temp_up))

        down_count = sum(1 for a in self.agents if a.floor == 'DOWN')
        self.temp_down = 20.0 + down_count * 0.035

    def find_best_chairs(self, floor, count=1, group_id=None, is_hero=False):
        free_chairs = [c for c in self.chairs if c.floor == floor and c.state == 'FREE']
        if len(free_chairs) < count:
            return []

        if is_hero:
            best_c = None
            best_score = -999.0
            for c in free_chairs:
                neighbors = sum(
                    1 for other in self.chairs
                    if other.floor == floor and other.state == 'OCCUPIED'
                    and other.pos.distance_to(c.pos) < 95
                )
                camouflage = min(neighbors / 5.0, 1.0)
                exits = c.exit_dir_count / 4.0
                staff_dist = c.pos.distance_to(self.staff.pos) if self.staff.floor == floor else 500.0
                safe_dist = min(staff_dist / 300.0, 1.0)

                score = (
                    2.4 * c.occlusion_score +
                    1.8 * camouflage +
                    1.1 * exits +
                    1.5 * safe_dist
                )
                if score > best_score:
                    best_score = score
                    best_c = c
            return [best_c] if best_c else []

        if count == 1:
            style = random.choice(['RANDOM', 'NEAR_EXIT', 'DEEP_CORNER', 'SOCIAL'])
            if style == 'NEAR_EXIT':
                door_pt = pygame.Vector2(DOOR_UP.center if floor == 'UP' else DOOR_DOWN.center)
                candidates = sorted(free_chairs, key=lambda c: c.pos.distance_to(door_pt))[:8]
                return [random.choice(candidates)]
            elif style == 'DEEP_CORNER':
                candidates = sorted(free_chairs, key=lambda c: -c.occlusion_score)[:10]
                return [random.choice(candidates)]
            elif style == 'SOCIAL':
                occupied = [c for c in self.chairs if c.floor == floor and c.state == 'OCCUPIED']
                if occupied:
                    anchor = random.choice(occupied)
                    candidates = sorted(free_chairs, key=lambda c: c.pos.distance_to(anchor.pos))[:6]
                    return [random.choice(candidates)]
            return [random.choice(free_chairs)]

        anchors = list(free_chairs)
        random.shuffle(anchors)
        for anchor in anchors:
            cluster = sorted(free_chairs, key=lambda c: c.pos.distance_to(anchor.pos))[:count]
            if len(cluster) == count and cluster[-1].pos.distance_to(anchor.pos) < 135:
                return cluster
        return anchors[:count]

    def check_door_yield(self, agent):
        door = DOOR_UP if agent.floor == 'UP' else DOOR_DOWN
        if agent.pos.distance_to(pygame.Vector2(door.center)) > 26:
            return False
        for other in self.agents:
            if other.id == agent.id or other.floor != agent.floor:
                continue
            if other.pos.distance_to(agent.pos) < 22:
                if agent.has_tray or other.has_tray:
                    if not agent.has_tray and other.has_tray:
                        return random.random() < 0.70
                    elif agent.has_tray and other.has_tray:
                        return agent.id > other.id
        return False

    def insert_scout_into_group_queue(self, scout):
        friend_positions = [
            idx for idx, queued_ag in enumerate(self.food_queue)
            if queued_ag.group_id == scout.group_id
        ]
        if friend_positions and len(self.food_queue) < len(QUEUE_SLOTS) - 1:
            insert_idx = min(max(friend_positions) + 1, len(self.food_queue))
            self.food_queue.insert(insert_idx, scout)
            scout.state = 'IN_QUEUE'
            scout.waypoints = [QUEUE_SLOTS[min(insert_idx, len(QUEUE_SLOTS) - 1)]]
            return True, insert_idx
        else:
            slot_idx = min(len(self.food_queue), len(QUEUE_SLOTS) - 1)
            self.food_queue.append(scout)
            scout.state = 'WALK_TO_QUEUE'
            scout.waypoints = build_queue_entry_path(scout.pos, slot_idx)
            return False, slot_idx

    def update_agents(self, dt):
        # Spawn protagonist (ASHANA)
        if self.hero is None and self.sim_time >= self.hero_spawn_time:
            self.hero = Agent(999, 'HERO')
            self.hero.has_bottle = True
            self.enqueue_for_machine(self.hero, 'HERO_INITIAL')
            self.hero_outcome = "Entered -> queuing at water dispenser (blending in)"
            self.add_log("ASHANA entered upper hall and lined up at water dispenser.")

        self.update_queue_positions()
        to_remove = []

        for ag in self.agents:
            if ag.wait_timer > 0:
                ag.wait_timer -= dt

                if ag.wait_timer <= 0 and ag.state == 'SERVING_AT_COUNTER':
                    if ag in self.food_queue:
                        self.food_queue.remove(ag)
                    ag.has_tray = True
                    heat_discomfort = (self.temp_up - 23.0) / 8.0
                    go_down_prob = min(0.92, max(0.35, 0.45 + heat_discomfort))
                    grp = self.groups.get(ag.group_id)
                    if grp and grp['reserved_chairs']:
                        go_down_prob = 1.0

                    if random.random() < go_down_prob:
                        ag.state = 'GO_DOWN'
                        ag.set_destination(pygame.Vector2(DOOR_UP.center), use_corridors=True)
                    else:
                        c_list = self.find_best_chairs('UP', 1)
                        if c_list:
                            ag.chair = c_list[0]
                            ag.chair.state = 'OCCUPIED'
                            ag.chair.occupant = ag
                            ag.state = 'TO_CHAIR'
                            ag.set_destination(ag.chair.pos, use_corridors=True)
                        else:
                            ag.state = 'GO_DOWN'
                            ag.set_destination(pygame.Vector2(DOOR_UP.center), use_corridors=True)

                elif ag.wait_timer <= 0 and ag.state == 'USING_MACHINE':
                    if ag in self.machine_queue:
                        self.machine_queue.remove(ag)
                    ag.has_bottle = True
                    ag.already_got_water = True

                    if ag.role == 'HERO':
                        self.hero_refills_done += 1
                        ag.state = 'HERO_GO_DOWN'
                        ag.set_destination(pygame.Vector2(DOOR_UP.center), use_corridors=True)
                        if ag.machine_purpose == 'HERO_REFILL':
                            self.hero_outcome = f"Refilled water (#{self.hero_refills_done}) -> returning downstairs"
                        else:
                            self.hero_outcome = "Filled bottle -> heading downstairs"
                    else:
                        if ag.machine_purpose == 'PRE_QUEUE':
                            slot_idx = min(len(self.food_queue), len(QUEUE_SLOTS) - 1)
                            self.food_queue.append(ag)
                            ag.state = 'WALK_TO_QUEUE'
                            ag.waypoints = build_queue_entry_path(ag.pos, slot_idx)
                        elif ag.machine_purpose in ('WATER_ONLY', 'POST_MEAL'):
                            ag.state = 'EXITING'
                            ag.set_destination(pygame.Vector2(DOOR_UP.center), use_corridors=True)
                        elif ag.machine_purpose == 'MID_MEAL':
                            if ag.return_floor_after_water == 'DOWN':
                                ag.state = 'RETURN_TO_SEAT_DOWN'
                                ag.set_destination(pygame.Vector2(DOOR_UP.center), use_corridors=True)
                            elif ag.chair:
                                ag.state = 'TO_CHAIR'
                                ag.set_destination(ag.chair.pos, use_corridors=True)
                            else:
                                ag.state = 'EXITING'
                                ag.set_destination(pygame.Vector2(DOOR_UP.center), use_corridors=False)
                continue

            congestion = self.check_door_yield(ag)

            # --- WATER/DRINK MACHINE QUEUE STATES ---
            if ag.state == 'WALK_TO_MACHINE':
                if ag.follow_path(dt):
                    ag.state = 'IN_MACHINE_QUEUE'

            elif ag.state == 'IN_MACHINE_QUEUE':
                ag.follow_path(dt)
                if self.machine_queue and self.machine_queue[0].id == ag.id:
                    if ag.pos.distance_to(MACHINE_SLOTS[0]) < 8.0:
                        ag.state = 'USING_MACHINE'
                        ag.wait_timer = random.uniform(10, 22) if ag.role != 'HERO' else 12.0

            # --- REGULAR STUDENT / SCOUT BEHAVIOR ---
            elif ag.role == 'STUDENT':
                grp = self.groups.get(ag.group_id)

                if ag.state == 'SCOUT_DOWN':
                    if ag.floor == 'UP':
                        if ag.follow_path(dt, congestion):
                            ag.floor = 'STAIRS'
                            ag.pos = pygame.Vector2(STAIR_RECT.centerx - 15, STAIR_RECT.top + 15)
                            ag.set_destination(pygame.Vector2(STAIR_RECT.centerx - 15, STAIR_RECT.bottom - 15), use_corridors=False)
                    elif ag.floor == 'STAIRS':
                        if ag.follow_path(dt):
                            ag.floor = 'DOWN'
                            ag.pos = pygame.Vector2(DOOR_DOWN.center)
                            remaining_needed = grp['size'] - len(grp['reserved_chairs'])
                            if remaining_needed > 0:
                                chairs = self.find_best_chairs('DOWN', count=remaining_needed, group_id=ag.group_id)
                                if chairs:
                                    for c in chairs:
                                        c.state = 'RESERVED'
                                        c.reserved_by_group = ag.group_id
                                    grp['reserved_chairs'].extend(chairs)
                                    self.add_log(f"Scout ({grp['size']}p grp) reserved {len(chairs)} seats downstairs.")
                            ag.state = 'SCOUT_RETURN'
                            ag.set_destination(pygame.Vector2(DOOR_DOWN.center), use_corridors=False)

                elif ag.state == 'SCOUT_RETURN':
                    if ag.floor == 'DOWN':
                        if ag.follow_path(dt, congestion):
                            ag.floor = 'STAIRS'
                            ag.pos = pygame.Vector2(STAIR_RECT.centerx + 15, STAIR_RECT.bottom - 15)
                            ag.set_destination(pygame.Vector2(STAIR_RECT.centerx + 15, STAIR_RECT.top + 15), use_corridors=False)
                    elif ag.floor == 'STAIRS':
                        if ag.follow_path(dt):
                            ag.floor = 'UP'
                            ag.pos = pygame.Vector2(DOOR_UP.center)
                            cut_ok, idx = self.insert_scout_into_group_queue(ag)
                            if cut_ok:
                                self.add_log(f"Group cunning! Scout cut into line at slot #{idx+1}.")

                elif ag.state == 'WALK_TO_QUEUE':
                    if ag.follow_path(dt):
                        ag.state = 'IN_QUEUE'

                elif ag.state == 'IN_QUEUE':
                    ag.follow_path(dt)
                    if self.food_queue and self.food_queue[0].id == ag.id:
                        if ag.pos.distance_to(QUEUE_SLOTS[0]) < 8.0:
                            ag.state = 'SERVING_AT_COUNTER'
                            ag.wait_timer = random.uniform(22, 48)

                elif ag.state == 'GO_DOWN':
                    if ag.floor == 'UP':
                        if ag.follow_path(dt, congestion):
                            ag.floor = 'STAIRS'
                            ag.pos = pygame.Vector2(STAIR_RECT.centerx - 16, STAIR_RECT.top + 15)
                            ag.set_destination(pygame.Vector2(STAIR_RECT.centerx - 16, STAIR_RECT.bottom - 15), use_corridors=False)
                    elif ag.floor == 'STAIRS':
                        if ag.follow_path(dt):
                            ag.floor = 'DOWN'
                            ag.pos = pygame.Vector2(DOOR_DOWN.center)
                    elif ag.floor == 'DOWN':
                        chosen = None
                        if grp and grp['reserved_chairs']:
                            for rc in grp['reserved_chairs']:
                                if rc.state == 'RESERVED':
                                    chosen = rc
                                    break
                        if not chosen:
                            c_list = self.find_best_chairs('DOWN', 1)
                            if c_list:
                                chosen = c_list[0]
                        if chosen:
                            chosen.state = 'OCCUPIED'
                            chosen.occupant = ag
                            ag.chair = chosen
                            ag.state = 'TO_CHAIR'
                            ag.set_destination(ag.chair.pos, use_corridors=True)
                        else:
                            ag.state = 'RETURN_UP_SEAT'
                            ag.set_destination(pygame.Vector2(DOOR_DOWN.center), use_corridors=False)

                elif ag.state == 'RETURN_UP_SEAT':
                    if ag.floor == 'DOWN':
                        if ag.follow_path(dt, congestion):
                            ag.floor = 'STAIRS'
                            ag.pos = pygame.Vector2(STAIR_RECT.centerx + 16, STAIR_RECT.bottom - 15)
                            ag.set_destination(pygame.Vector2(STAIR_RECT.centerx + 16, STAIR_RECT.top + 15), use_corridors=False)
                    elif ag.floor == 'STAIRS':
                        if ag.follow_path(dt):
                            ag.floor = 'UP'
                            ag.pos = pygame.Vector2(DOOR_UP.center)
                    elif ag.floor == 'UP':
                        c_list = self.find_best_chairs('UP', 1)
                        if c_list:
                            ag.chair = c_list[0]
                            ag.chair.state = 'OCCUPIED'
                            ag.chair.occupant = ag
                            ag.state = 'TO_CHAIR'
                            ag.set_destination(ag.chair.pos, use_corridors=True)
                        else:
                            ag.wait_timer = 15.0

                elif ag.state == 'RETURN_TO_SEAT_DOWN':
                    if ag.floor == 'UP':
                        if ag.follow_path(dt, congestion):
                            ag.floor = 'STAIRS'
                            ag.pos = pygame.Vector2(STAIR_RECT.centerx - 16, STAIR_RECT.top + 15)
                            ag.set_destination(pygame.Vector2(STAIR_RECT.centerx - 16, STAIR_RECT.bottom - 15), use_corridors=False)
                    elif ag.floor == 'STAIRS':
                        if ag.follow_path(dt):
                            ag.floor = 'DOWN'
                            ag.pos = pygame.Vector2(DOOR_DOWN.center)
                            if ag.chair:
                                ag.state = 'TO_CHAIR'
                                ag.set_destination(ag.chair.pos, use_corridors=True)
                            else:
                                ag.state = 'EXITING'
                                ag.set_destination(pygame.Vector2(DOOR_DOWN.center), use_corridors=False)

                elif ag.state == 'TO_CHAIR':
                    if ag.follow_path(dt):
                        ag.state = 'EATING'

                elif ag.state == 'EATING':
                    ag.eat_timer -= dt
                    if not ag.already_got_water and ag.eat_timer > 300 and len(self.machine_queue) < 3:
                        if random.random() < 0.00045 * dt:
                            ag.already_got_water = True
                            if ag.floor == 'UP':
                                self.enqueue_for_machine(ag, 'MID_MEAL', return_floor='UP')
                            else:
                                ag.state = 'GO_UP_FOR_WATER'
                                ag.set_destination(pygame.Vector2(DOOR_DOWN.center), use_corridors=True)

                    if ag.eat_timer <= 0 and ag.state == 'EATING':
                        if grp and grp['size'] >= 3 and not grp['departing']:
                            grp['departing'] = True
                            self.add_log(f"Group ({grp['size']} ppl) finished simultaneously -> exit wave.")
                            for m in grp['members']:
                                if m.state == 'EATING':
                                    m.eat_timer = 0
                        if ag.chair:
                            ag.chair.state = 'FREE'
                            ag.chair.occupant = None
                            ag.chair = None
                        ag.state = 'TO_GARBAGE'
                        if ag.floor == 'DOWN':
                            ag.set_destination(pygame.Vector2(DOOR_DOWN.center), use_corridors=True)
                        else:
                            ag.set_destination(pygame.Vector2(GARBAGE_RECT.right + 14, GARBAGE_RECT.centery), use_corridors=True)

                elif ag.state == 'GO_UP_FOR_WATER':
                    if ag.floor == 'DOWN':
                        if ag.follow_path(dt, congestion):
                            ag.floor = 'STAIRS'
                            ag.pos = pygame.Vector2(STAIR_RECT.centerx + 16, STAIR_RECT.bottom - 15)
                            ag.set_destination(pygame.Vector2(STAIR_RECT.centerx + 16, STAIR_RECT.top + 15), use_corridors=False)
                    elif ag.floor == 'STAIRS':
                        if ag.follow_path(dt):
                            ag.floor = 'UP'
                            ag.pos = pygame.Vector2(DOOR_UP.center)
                            self.enqueue_for_machine(ag, 'MID_MEAL', return_floor='DOWN')

                elif ag.state == 'TO_GARBAGE':
                    if ag.floor == 'DOWN':
                        if ag.follow_path(dt, congestion):
                            ag.floor = 'STAIRS'
                            ag.pos = pygame.Vector2(STAIR_RECT.centerx + 16, STAIR_RECT.bottom - 15)
                            ag.set_destination(pygame.Vector2(STAIR_RECT.centerx + 16, STAIR_RECT.top + 15), use_corridors=False)
                    elif ag.floor == 'STAIRS':
                        if ag.follow_path(dt):
                            ag.floor = 'UP'
                            ag.pos = pygame.Vector2(DOOR_UP.center)
                            ag.set_destination(pygame.Vector2(GARBAGE_RECT.right + 14, GARBAGE_RECT.centery), use_corridors=True)
                    elif ag.floor == 'UP':
                        if ag.follow_path(dt):
                            ag.has_tray = False
                            ag.wait_timer = random.uniform(5, 12)
                            if not ag.already_got_water and len(self.machine_queue) < 3 and random.random() < 0.25:
                                self.enqueue_for_machine(ag, 'POST_MEAL')
                            else:
                                ag.state = 'EXITING'
                                ag.set_destination(pygame.Vector2(DOOR_UP.center), use_corridors=False)

                elif ag.state == 'EXITING':
                    if ag.follow_path(dt, congestion):
                        to_remove.append(ag)

            # --- PROTAGONIST BEHAVIOR (ASHANA) ---
            elif ag.role == 'HERO':
                if ag.state == 'HERO_GO_DOWN':
                    if ag.floor == 'UP':
                        if ag.follow_path(dt, congestion):
                            ag.floor = 'STAIRS'
                            ag.pos = pygame.Vector2(STAIR_RECT.centerx - 10, STAIR_RECT.top + 15)
                            ag.set_destination(pygame.Vector2(STAIR_RECT.centerx - 10, STAIR_RECT.bottom - 15), use_corridors=False)
                    elif ag.floor == 'STAIRS':
                        if ag.follow_path(dt):
                            ag.floor = 'DOWN'
                            ag.pos = pygame.Vector2(DOOR_DOWN.center)
                            if ag.chair is not None:
                                ag.state = 'HERO_TO_CHAIR'
                                ag.set_destination(ag.chair.pos, use_corridors=True)
                            else:
                                ag.state = 'HERO_HESITATION'
                                ag.wait_timer = 14.0
                                self.hero_outcome = "HESITATION phase: evaluating corners & camouflage..."

                elif ag.state == 'HERO_HESITATION':
                    c_list = self.find_best_chairs('DOWN', 1, is_hero=True)
                    if c_list:
                        ag.chair = c_list[0]
                        ag.chair.state = 'OCCUPIED'
                        ag.chair.occupant = ag
                        ag.state = 'HERO_TO_CHAIR'
                        ag.set_destination(ag.chair.pos, use_corridors=True)
                        self.hero_outcome = f"Selected seat #{ag.chair.id} (occlusion {int(ag.chair.occlusion_score*100)}%)"
                        self.add_log(f"ASHANA claimed low-exposure seat #{ag.chair.id} downstairs.")
                    else:
                        ag.wait_timer = 15.0
                        self.hero_outcome = "Lower hall full — waiting for departure wave..."

                elif ag.state == 'HERO_TO_CHAIR':
                    if ag.follow_path(dt):
                        ag.state = 'HERO_EATING'
                        if ag.eat_timer <= 0:
                            ag.eat_timer = 20 * 60.0

                elif ag.state == 'HERO_EATING':
                    ag.eat_timer -= dt

                    if self.hero_refills_done < 2 and 450 < ag.eat_timer < 850 and self.staff.floor == 'UP':
                        if len(self.machine_queue) < 3 and random.random() < 0.004 * dt:
                            ag.state = 'HERO_GO_UP_WATER'
                            ag.set_destination(pygame.Vector2(DOOR_DOWN.center), use_corridors=True)
                            self.hero_outcome = "Cunning cover: going upstairs to refill water bottle"
                            self.add_log("ASHANA walked upstairs mid-meal to refill water for legitimacy.")

                    if self.staff.floor == 'DOWN' and ag.state == 'HERO_EATING':
                        dist = ag.pos.distance_to(self.staff.pos)
                        neighbors = sum(
                            1 for other in self.chairs
                            if other.floor == 'DOWN' and other.state == 'OCCUPIED'
                            and other.pos.distance_to(ag.pos) < 95
                        )
                        exposure = max(0.05, (1.0 - ag.chair.occlusion_score) * (1.0 / (1.0 + 0.4 * neighbors)))
                        if dist < 135:
                            ag.suspicion += (140.0 - dist) * 0.14 * exposure * dt
                        else:
                            ag.suspicion = max(0.0, ag.suspicion - 1.5 * dt)

                        if ag.suspicion > 75.0:
                            ag.chair.state = 'FREE'
                            ag.chair.occupant = None
                            ag.chair = None
                            ag.state = 'HERO_EVADE_WC'
                            ag.set_destination(pygame.Vector2(WC_DOWN_RECT.centerx, WC_DOWN_RECT.bottom + 14), use_corridors=True)
                            self.hero_outcome = "Alert! Evading to WC until patrol clears"
                            self.add_log("ASHANA spotted staff nearby and retreated to WC.")
                    else:
                        ag.suspicion = max(0.0, ag.suspicion - 2.0 * dt)

                    if ag.eat_timer <= 0 and ag.state == 'HERO_EATING':
                        ag.chair.state = 'FREE'
                        ag.chair.occupant = None
                        ag.chair = None
                        ag.state = 'HERO_EXIT'
                        ag.set_destination(pygame.Vector2(DOOR_DOWN.center), use_corridors=True)
                        self.hero_outcome = "Meal finished undetected -> exiting"
                        self.add_log("ASHANA finished meal with zero attention and is exiting.")

                elif ag.state == 'HERO_GO_UP_WATER':
                    if ag.floor == 'DOWN':
                        if ag.follow_path(dt, congestion):
                            ag.floor = 'STAIRS'
                            ag.pos = pygame.Vector2(STAIR_RECT.centerx + 10, STAIR_RECT.bottom - 15)
                            ag.set_destination(pygame.Vector2(STAIR_RECT.centerx + 10, STAIR_RECT.top + 15), use_corridors=False)
                    elif ag.floor == 'STAIRS':
                        if ag.follow_path(dt):
                            ag.floor = 'UP'
                            ag.pos = pygame.Vector2(DOOR_UP.center)
                            self.enqueue_for_machine(ag, 'HERO_REFILL')

                elif ag.state == 'HERO_EVADE_WC':
                    if ag.follow_path(dt):
                        ag.wait_timer = 140.0
                        ag.state = 'HERO_HESITATION'
                        ag.suspicion = 25.0

                elif ag.state == 'HERO_EXIT':
                    if ag.follow_path(dt, congestion):
                        self.hero_outcome = "MISSION COMPLETE (0 detections)"
                        to_remove.append(ag)

        for r in to_remove:
            if r in self.agents:
                self.agents.remove(r)

    def update_staff(self, dt):
        """
        Realistic staff behavior:
        - Works at FOOD TAKE counter by default (AT_COUNTER).
        - Every ~20 minutes (with slight randomness), does a brief sweep of the upper hall.
        - Only rarely (~22% chance during a 20-min sweep) goes downstairs to wipe/check tables.
        """
        st = self.staff
        if st.state == 'AT_COUNTER':
            st.facing_angle = -math.pi / 2  # Facing the food queue
            self.staff_patrol_timer -= dt
            if self.staff_patrol_timer <= 0:
                # Decide whether this 20-min sweep stays upstairs or rarely goes downstairs
                down_occ = sum(1 for c in self.chairs if c.floor == 'DOWN' and c.state == 'OCCUPIED')
                if down_occ >= 6 and random.random() < 0.22:
                    st.state = 'GO_RAID_DOWN'
                    st.set_destination(pygame.Vector2(DOOR_UP.center), use_corridors=True)
                    self.add_log("Staff stepped away from counter for a rare check downstairs.")
                else:
                    st.state = 'PATROL_UP'
                    st.staff_patrol_stops = [
                        pygame.Vector2(262, 608),
                        pygame.Vector2(262, 260),
                        pygame.Vector2(140, 608),
                    ]
                    random.shuffle(st.staff_patrol_stops)
                    st.set_destination(st.staff_patrol_stops.pop(0), use_corridors=True)
                    self.add_log("Staff doing routine 20-min table check in upper hall.")

        elif st.state == 'PATROL_UP':
            if st.follow_path(dt):
                if st.staff_patrol_stops:
                    st.set_destination(st.staff_patrol_stops.pop(0), use_corridors=True)
                else:
                    st.state = 'RETURN_TO_COUNTER'
                    st.set_destination(STAFF_STATION, use_corridors=True)

        elif st.state == 'RETURN_TO_COUNTER':
            if st.follow_path(dt):
                st.state = 'AT_COUNTER'
                st.facing_angle = -math.pi / 2
                self.staff_patrol_timer = random.uniform(18 * 60.0, 23 * 60.0)

        elif st.state == 'GO_RAID_DOWN':
            if st.floor == 'UP':
                if st.follow_path(dt):
                    st.floor = 'STAIRS'
                    st.pos = pygame.Vector2(STAIR_RECT.centerx, STAIR_RECT.top + 15)
                    st.set_destination(pygame.Vector2(STAIR_RECT.centerx, STAIR_RECT.bottom - 15), use_corridors=False)
            elif st.floor == 'STAIRS':
                if st.follow_path(dt):
                    st.floor = 'DOWN'
                    st.pos = pygame.Vector2(DOOR_DOWN.center)
                    st.state = 'PATROL_DOWN'
                    st.staff_patrol_stops = [
                        pygame.Vector2(955, 220),
                        pygame.Vector2(955, 620),
                        pygame.Vector2(1135, 420),
                    ]
                    st.set_destination(st.staff_patrol_stops.pop(0), use_corridors=True)

        elif st.state == 'PATROL_DOWN':
            if st.follow_path(dt):
                if st.staff_patrol_stops:
                    st.set_destination(st.staff_patrol_stops.pop(0), use_corridors=True)
                else:
                    st.state = 'RETURN_UP'
                    st.set_destination(pygame.Vector2(DOOR_DOWN.center), use_corridors=True)

        elif st.state == 'RETURN_UP':
            if st.floor == 'DOWN':
                if st.follow_path(dt):
                    st.floor = 'STAIRS'
                    st.pos = pygame.Vector2(STAIR_RECT.centerx, STAIR_RECT.bottom - 15)
                    st.set_destination(pygame.Vector2(STAIR_RECT.centerx, STAIR_RECT.top + 15), use_corridors=False)
            elif st.floor == 'STAIRS':
                if st.follow_path(dt):
                    st.floor = 'UP'
                    st.pos = pygame.Vector2(DOOR_UP.center)
                    st.state = 'RETURN_TO_COUNTER'
                    st.set_destination(STAFF_STATION, use_corridors=True)

    def step(self, real_dt):
        if self.paused or self.sim_time >= self.end_time:
            return
        dt = real_dt * self.time_scale
        self.sim_time += dt
        self.spawn_students(dt)
        self.update_thermodynamics(dt)
        self.update_staff(dt)
        self.update_agents(dt)


def save_gif_frames(frames, sim=None):
    if not frames:
        return None
    out_path = os.path.abspath("ashana_demo.gif")
    tmp_path = out_path + ".tmp.gif"

    # Explicit 256-color palette quantization + atomic write so Pillow creates a valid GIF89a
    quantized = [
        f.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        for f in frames
    ]
    quantized[0].save(
        tmp_path,
        format="GIF",
        save_all=True,
        append_images=quantized[1:],
        duration=70,
        loop=0,
        disposal=2,
        optimize=False
    )
    os.replace(tmp_path, out_path)
    size_kb = os.path.getsize(out_path) // 1024
    print(f"[ASHANA] GIF SAVED -> {out_path} ({len(quantized)} frames, {size_kb} KB)")
    if sim:
        sim.add_log(f"SAVED: ashana_demo.gif ({len(quantized)}f, {size_kb}KB)")
    return out_path


def draw_dashed_perimeter_queue(screen):
    for i in range(len(QUEUE_SLOTS) - 1):
        p1 = QUEUE_SLOTS[i]
        p2 = QUEUE_SLOTS[i + 1]
        pygame.draw.line(screen, (110, 120, 140), (int(p1.x), int(p1.y)), (int(p2.x), int(p2.y)), 2)
    for mp in MACHINE_SLOTS:
        pygame.draw.circle(screen, (56, 189, 248), (int(mp.x), int(mp.y)), 3, 1)


def draw_canteen(screen, sim, font, small_font, title_font, recording=False, frame_count=0, last_saved_path=""):
    screen.fill(BG_COLOR)

    # Top bar: Title + Recording Status + Time
    title_surf = title_font.render("ASHANA — As Simple Hesitation And No Attention (2D Simulation)", True, TEXT_COLOR)
    screen.blit(title_surf, (40, 14))

    if recording:
        rec_surf = font.render(f"● REC GIF ({frame_count}f) — press G to save", True, (239, 68, 68))
        screen.blit(rec_surf, (720, 18))
    elif last_saved_path:
        saved_surf = small_font.render(f"Saved: {last_saved_path}", True, (74, 222, 128))
        screen.blit(saved_surf, (660, 20))

    time_surf = title_font.render(f"Time: {sim.format_time()} / 14:00 | {int(sim.time_scale)}x", True, (56, 189, 248))
    screen.blit(time_surf, (1120, 14))

    # Clean non-overlapping level headers above everything (y = 50)
    up_occ = sum(1 for c in sim.chairs if c.floor == 'UP' and c.state != 'FREE')
    up_tot = sum(1 for c in sim.chairs if c.floor == 'UP')
    down_occ = sum(1 for c in sim.chairs if c.floor == 'DOWN' and c.state != 'FREE')
    down_tot = sum(1 for c in sim.chairs if c.floor == 'DOWN')

    screen.blit(font.render(f"UPPER LEVEL (Main Hall) | T = {sim.temp_up:.1f}°C | Seats: {up_occ}/{up_tot}", True, (252, 165, 165)), (40, 52))
    screen.blit(font.render(f"LOWER LEVEL (Secondary Hall) | T = {sim.temp_down:.1f}°C | Seats: {down_occ}/{down_tot}", True, (147, 197, 253)), (790, 52))

    # Floor surfaces + thermal overlay on upper hall
    pygame.draw.rect(screen, FLOOR_UP, UP_RECT, border_radius=8)
    heat_alpha = int(min(130, max(0, (sim.temp_up - 22.5) * 14)))
    if heat_alpha > 0:
        heat_surf = pygame.Surface((UP_RECT.width, UP_RECT.height), pygame.SRCALPHA)
        heat_surf.fill((239, 68, 68, heat_alpha))
        screen.blit(heat_surf, UP_RECT.topleft)

    pygame.draw.rect(screen, FLOOR_DOWN, DOWN_RECT, border_radius=8)
    pygame.draw.rect(screen, STAIR_COLOR, STAIR_RECT, border_radius=6)

    # Outer walls
    pygame.draw.rect(screen, (120, 130, 150), UP_RECT, 3, border_radius=8)
    pygame.draw.rect(screen, (120, 130, 150), DOWN_RECT, 3, border_radius=8)
    pygame.draw.rect(screen, (120, 130, 150), STAIR_RECT, 2, border_radius=6)

    # External staircase steps
    for y in range(STAIR_RECT.top + 16, STAIR_RECT.bottom - 10, 16):
        pygame.draw.line(screen, (95, 105, 125), (STAIR_RECT.left + 8, y), (STAIR_RECT.right - 8, y), 2)
    screen.blit(small_font.render("EXTERNAL", True, TEXT_COLOR), (STAIR_RECT.left + 22, STAIR_RECT.top - 36))
    screen.blit(small_font.render("STAIRS", True, TEXT_COLOR), (STAIR_RECT.left + 30, STAIR_RECT.top - 20))
    screen.blit(small_font.render("(W = 2 trays)", True, MUTED_TEXT), (STAIR_RECT.left + 12, STAIR_RECT.bottom + 8))

    # Restrooms (WC) — cleanly positioned below level headers without overlap
    pygame.draw.rect(screen, ZONE_WC, WC_UP_RECT, 2, border_radius=4)
    screen.blit(small_font.render("WC (M | F)", True, TEXT_COLOR), (WC_UP_RECT.centerx - 32, WC_UP_RECT.centery - 8))
    pygame.draw.rect(screen, ZONE_WC, WC_DOWN_RECT, 2, border_radius=4)
    screen.blit(small_font.render("WC (F | M)", True, TEXT_COLOR), (WC_DOWN_RECT.centerx - 32, WC_DOWN_RECT.centery - 8))

    # Upper level service zones & dashed perimeter queue line
    pygame.draw.rect(screen, ZONE_GARBAGE, GARBAGE_RECT, border_radius=4)
    screen.blit(small_font.render("GARB", True, TEXT_COLOR), (GARBAGE_RECT.left + 3, GARBAGE_RECT.centery - 8))

    pygame.draw.rect(screen, ZONE_MACHINE, MACHINE_RECT, border_radius=4)
    screen.blit(small_font.render("WATER/DRINK", True, (15, 23, 42)), (MACHINE_RECT.left + 4, MACHINE_RECT.centery - 7))

    pygame.draw.rect(screen, ZONE_FOOD, FOOD_TAKE_RECT, border_radius=4)
    screen.blit(small_font.render("FOOD TAKE (Counter)", True, TEXT_COLOR), (FOOD_TAKE_RECT.left + 18, FOOD_TAKE_RECT.centery - 7))

    draw_dashed_perimeter_queue(screen)
    screen.blit(small_font.render("QUEUE ->", True, (248, 113, 113)), (585, 626))

    # Doors
    pygame.draw.rect(screen, DOOR_COLOR, DOOR_UP)
    screen.blit(small_font.render("ENTRANCE (Narrow Door)", True, DOOR_COLOR), (DOOR_UP.left - 42, DOOR_UP.bottom + 4))

    pygame.draw.rect(screen, DOOR_COLOR, DOOR_DOWN)
    screen.blit(small_font.render("ENTRANCE (Narrow Door)", True, DOOR_COLOR), (DOOR_DOWN.left - 42, DOOR_DOWN.bottom + 4))

    pygame.draw.rect(screen, (100, 116, 139), DOOR_DOWN_TOP)
    screen.blit(small_font.render("TO UPSTAIRS", True, MUTED_TEXT), (DOOR_DOWN_TOP.left - 14, DOOR_DOWN_TOP.top - 18))

    # Load-bearing pillars (WALL)
    for w in WALLS:
        pygame.draw.rect(screen, PILLAR_COLOR, w, border_radius=3)
        pygame.draw.rect(screen, (200, 205, 215), w, 1, border_radius=3)
        screen.blit(small_font.render("WALL", True, WALL_COLOR), (w.centerx - 16, w.centery - 7))

    # Tables
    for t in sim.tables:
        pygame.draw.rect(screen, TABLE_COLOR, t.rect, border_radius=3)
        pygame.draw.rect(screen, (95, 70, 48), t.rect, 1, border_radius=3)

    # Chairs
    for c in sim.chairs:
        chair_box = pygame.Rect(int(c.pos.x) - 5, int(c.pos.y) - 5, 10, 10)
        if c.state == 'FREE':
            pygame.draw.rect(screen, CHAIR_FREE, chair_box, border_radius=2)
        elif c.state == 'RESERVED':
            pygame.draw.rect(screen, CHAIR_FREE, chair_box, border_radius=2)
            pygame.draw.rect(screen, CHAIR_RESERVED, (int(c.pos.x) - 4, int(c.pos.y) - 4, 8, 8), border_radius=2)
        elif c.state == 'OCCUPIED':
            pygame.draw.rect(screen, (55, 65, 81), chair_box, border_radius=2)

    # Student agents
    for ag in sim.agents:
        if ag.role == 'STUDENT':
            color = COLOR_SCOUT if ag.is_scout else COLOR_STUDENT
            pygame.draw.circle(screen, color, (int(ag.pos.x), int(ag.pos.y)), 6)
            if ag.has_tray:
                pygame.draw.rect(screen, (250, 204, 21), (int(ag.pos.x) - 5, int(ag.pos.y) - 9, 10, 3))
            elif ag.has_bottle:
                pygame.draw.circle(screen, (56, 189, 248), (int(ag.pos.x) + 5, int(ag.pos.y) - 5), 2)

    # Staff member + Vision Cone (smaller cone when serving at counter, wider when patrolling)
    st = sim.staff
    cone_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    cone_len = 65 if st.state == 'AT_COUNTER' else 135
    spread = 0.50
    p1 = (st.pos.x, st.pos.y)
    p2 = (st.pos.x + cone_len * math.cos(st.facing_angle - spread), st.pos.y + cone_len * math.sin(st.facing_angle - spread))
    p3 = (st.pos.x + cone_len * math.cos(st.facing_angle + spread), st.pos.y + cone_len * math.sin(st.facing_angle + spread))
    pygame.draw.polygon(cone_surf, (239, 68, 68, 55), [p1, p2, p3])
    screen.blit(cone_surf, (0, 0))
    pygame.draw.circle(screen, COLOR_STAFF, (int(st.pos.x), int(st.pos.y)), 8)
    pygame.draw.circle(screen, (255, 255, 255), (int(st.pos.x), int(st.pos.y)), 8, 2)

    # Protagonist (ASHANA)
    if sim.hero and sim.hero in sim.agents:
        h = sim.hero
        pygame.draw.circle(screen, (34, 197, 94, 90), (int(h.pos.x), int(h.pos.y)), 14, 2)
        pygame.draw.circle(screen, COLOR_HERO, (int(h.pos.x), int(h.pos.y)), 7)
        pygame.draw.circle(screen, (255, 255, 255), (int(h.pos.x), int(h.pos.y)), 7, 2)
        if h.has_bottle:
            pygame.draw.circle(screen, (56, 189, 248), (int(h.pos.x) + 6, int(h.pos.y) - 6), 3)

    # Bottom telemetry & event log panel — split cleanly into Left (Legend/Controls) and Right (Event Log)
    panel_rect = pygame.Rect(40, 760, 1360, 108)
    pygame.draw.rect(screen, (18, 20, 26), panel_rect, border_radius=6)
    pygame.draw.rect(screen, (70, 78, 95), panel_rect, 1, border_radius=6)

    # Vertical divider between Left Telemetry (40..845) and Right Event Log (845..1400)
    pygame.draw.line(screen, (55, 62, 78), (845, 768), (845, 860), 1)

    # Compact 5-item legend strictly inside x = 55..835 (no overlap with right log!)
    legend_items = [
        (COLOR_HERO, "ASHANA"),
        (COLOR_STUDENT, "Student"),
        (COLOR_SCOUT, "Scout (Cut)"),
        (CHAIR_RESERVED, "Reserved"),
        (COLOR_STAFF, "Staff")
    ]
    lx = 55
    for col, label in legend_items:
        pygame.draw.circle(screen, col, (lx, 778), 5)
        lbl_surf = small_font.render(label, True, TEXT_COLOR)
        screen.blit(lbl_surf, (lx + 9, 770))
        lx += lbl_surf.get_width() + 26

    # Hero status bar & staff status on left side
    susp = int(sim.hero.suspicion) if sim.hero else 0
    staff_lbl = "Counter" if sim.staff.state == 'AT_COUNTER' else ("Patrol UP" if sim.staff.floor == 'UP' else "Check DOWN")
    hero_txt = f"ASHANA: {sim.hero_outcome} | Risk: {susp}% | Staff: {staff_lbl}"
    screen.blit(font.render(hero_txt, True, (74, 222, 128)), (55, 800))
    controls_txt = "[SPACE] Pause | [1/2/3] Speed (2x/4x/10x) | [G] Start/Save GIF | [R] Restart"
    screen.blit(small_font.render(controls_txt, True, MUTED_TEXT), (55, 834))

    # Event log strictly inside x = 858..1390
    ly = 770
    for msg in sim.log_messages[-4:]:
        trimmed = msg[:68] + ("..." if len(msg) > 68 else "")
        screen.blit(small_font.render(trimmed, True, (203, 213, 225)), (858, ly))
        ly += 22


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("ASHANA — Canteen Behavioral Simulation")
    clock = pygame.time.Clock()

    font = pygame.font.SysFont("Menlo", 14, bold=True)
    small_font = pygame.font.SysFont("Menlo", 12)
    title_font = pygame.font.SysFont("Menlo", 18, bold=True)

    sim = CanteenSimulation()
    recording = False
    gif_frames = []
    frame_counter = 0
    last_saved_path = ""

    print(f"[ASHANA] Running from directory: {os.getcwd()}")
    print(f"[ASHANA] Pillow (GIF support) available: {HAS_PIL}")

    running = True
    while running:
        real_dt = clock.tick(FPS) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE:
                    sim.paused = not sim.paused
                elif event.key == pygame.K_1:
                    sim.time_scale = 2.0
                elif event.key == pygame.K_2:
                    sim.time_scale = 4.0
                elif event.key == pygame.K_3:
                    sim.time_scale = 10.0
                elif event.key == pygame.K_r:
                    sim = CanteenSimulation()
                elif event.key == pygame.K_g:
                    if not HAS_PIL:
                        sim.add_log("Pillow missing in active venv! Run: pip install pillow")
                    elif not recording:
                        recording = True
                        gif_frames = []
                        sim.add_log("Recording GIF... press G again or close window to save.")
                    else:
                        recording = False
                        saved = save_gif_frames(gif_frames, sim)
                        if saved:
                            last_saved_path = saved
                        gif_frames = []

        sim.step(real_dt)
        draw_canteen(
            screen, sim, font, small_font, title_font,
            recording=recording, frame_count=len(gif_frames), last_saved_path=last_saved_path
        )

        if recording and HAS_PIL:
            frame_counter += 1
            if frame_counter % 4 == 0:
                raw_str = pygame.image.tostring(screen, "RGB")
                img = Image.frombytes("RGB", (WIDTH, HEIGHT), raw_str)
                img = img.resize((960, 586), Image.Resampling.LANCZOS)
                gif_frames.append(img)
                if len(gif_frames) >= 240:
                    recording = False
                    saved = save_gif_frames(gif_frames, sim)
                    if saved:
                        last_saved_path = saved
                    gif_frames = []

        pygame.display.flip()

    if recording and gif_frames and HAS_PIL:
        save_gif_frames(gif_frames)

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()

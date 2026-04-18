"""simulation.py – Core simulation engine."""

import random
import math
from collections import defaultdict

from nargle import Nargle
from food import Food


def _pt_seg_dist(px: float, py: float,
                  ax: float, ay: float,
                  bx: float, by: float) -> float:
    """Minimum distance from point (px,py) to segment (ax,ay)-(bx,by)."""
    dx, dy = bx - ax, by - ay
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _seg_seg_min_dist(a1x: float, a1y: float, a2x: float, a2y: float,
                      b1x: float, b1y: float, b2x: float, b2y: float) -> float:
    """Minimum distance between segment a1->a2 and segment b1->b2.
    Checks all 4 endpoint-to-opposite-segment distances, which is exact
    for non-crossing segments; crossing segments have distance 0 (caught below).
    """
    # Quick check: do the segments cross? (distance 0)
    def _cross(ox, oy, dx, dy, px, py):
        return dx * (py - oy) - dy * (px - ox)
    dax, day = a2x - a1x, a2y - a1y
    d1 = _cross(a1x, a1y, dax, day, b1x, b1y)
    d2 = _cross(a1x, a1y, dax, day, b2x, b2y)
    d3 = _cross(b1x, b1y, b2x - b1x, b2y - b1y, a1x, a1y)
    d4 = _cross(b1x, b1y, b2x - b1x, b2y - b1y, a2x, a2y)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(
        _pt_seg_dist(b1x, b1y, a1x, a1y, a2x, a2y),
        _pt_seg_dist(b2x, b2y, a1x, a1y, a2x, a2y),
        _pt_seg_dist(a1x, a1y, b1x, b1y, b2x, b2y),
        _pt_seg_dist(a2x, a2y, b1x, b1y, b2x, b2y),
    )


class Simulation:
    """Manages one complete run of the Nargle population simulation.

    Fixed world parameters
    ----------------------
    GRID_SIZE     = 50   (cells)
    SEASON_LENGTH = 400  (time steps)
    FOOD_PER_SEASON = 75
    INITIAL_NARGLES = 25
    INITIAL_ENERGY  = 1000
    MATING_RADIUS   = 3.0
    FOOD_RADIUS     = 5.0
    FOOD_ENERGY     = 200
    CHILDREN_PER_PAIR = 4
    SPEED_MIN / MAX   = 1.0 / 5.0

    User-configured parameters (passed to __init__)
    ------------------------------------------------
    base_energy_rate  – X: energy burned per step at speed-multiplier 1
    initial_speed     – average speed for first generation
    speed_mult_max    – Y: metabolism multiplier at maximum speed (5)
    num_seasons       – K: total seasons to simulate
    food_per_season   – food items spawned at the start of each season
    """

    # ── World constants ──────────────────────────────────────────────────────
    GRID_SIZE       = 50
    SEASON_LENGTH   = 400
    FOOD_PER_SEASON = 75   # default; overridden by user input
    INITIAL_NARGLES = 25
    INITIAL_ENERGY  = 1000.0
    MATING_RADIUS   = 1.0
    FOOD_RADIUS     = 1.0
    FOOD_ENERGY     = 200.0   # default; overridden by user input
    CHILDREN_PER_PAIR = 4
    SPEED_MIN       = 1.0
    SPEED_MAX       = 5.0
    SMELL_MIN       = 2.0
    SMELL_MAX       = 15.0
    COURT_PCT_MIN   = 10.0
    COURT_PCT_MAX   = 100.0
    STRENGTH_MIN    = 1.0
    STRENGTH_MAX    = 10.0
    SELECTIVITY_MIN = 0.0
    SELECTIVITY_MAX = 150.0
    BLUFF_THRESHOLD_MIN = 0.0
    BLUFF_THRESHOLD_MAX = 100.0
    BLUFF_PENALTY_MIN = 0.0
    BLUFF_PENALTY_MAX = 100.0
    DETECT_BLUFF_MIN = 0.0
    DETECT_BLUFF_MAX = 80.0
    FIGHT_RADIUS    = 2.0

    def __init__(
        self,
        base_energy_rate: float,
        initial_speed: float,
        speed_mult_max: float,
        num_seasons: int,
        food_per_season: int = 75,
        food_energy: float = 200.0,
        smell_range: float = 6.0,
        smell_energy_cost: float = 0.0,
        court_range_pct: float = 50.0,
        initial_strength: float = 5.0,
        strength_mult_max: float = 2.0,
        initial_mate_selectivity: float = 50.0,
        initial_bluff_threshold: float = 50.0,
        initial_detect_bluff: float = 40.0,
        detect_bluff_mult_max: float = 1.5,
        bluff_penalty_pct: float = 20.0,
        stand_down_energy_pct: float = 25.0,
        breeding_season_pct: float = 50.0,
        inheritance_sigma_pct: float = 10.0,
        inheritance_mode: str = "Gaussian",
        litter_size: int = 4,
        grid_size: int = 50,
        season_length: int = 400,
        initial_population: int = 25,
        starting_energy: float = 1000.0,
    ) -> None:
        self.base_energy_rate = base_energy_rate
        self.initial_speed    = initial_speed
        self.speed_mult_max   = speed_mult_max
        self.num_seasons      = num_seasons
        self.FOOD_PER_SEASON  = food_per_season
        self.FOOD_ENERGY      = food_energy
        self.smell_range = max(self.SMELL_MIN, min(self.SMELL_MAX, smell_range))
        self.smell_energy_cost   = smell_energy_cost
        self.court_range_pct = max(self.COURT_PCT_MIN, min(self.COURT_PCT_MAX, court_range_pct))
        self.initial_strength    = initial_strength
        self.strength_mult_max   = strength_mult_max
        self.detect_bluff_mult_max = detect_bluff_mult_max
        self.initial_mate_selectivity = initial_mate_selectivity
        self.initial_bluff_threshold = initial_bluff_threshold
        self.initial_detect_bluff = initial_detect_bluff
        self.bluff_penalty_pct = max(0.0, min(100.0, bluff_penalty_pct))
        self.stand_down_energy_pct = stand_down_energy_pct
        self.children_per_pair   = litter_size
        self.inheritance_sigma_pct = max(0.1, inheritance_sigma_pct)
        self.inheritance_mode = inheritance_mode if inheritance_mode in ("Uniform", "Gaussian") else "Gaussian"
        self.GRID_SIZE          = grid_size
        self.SEASON_LENGTH      = season_length
        self.INITIAL_NARGLES    = initial_population
        self.starting_energy    = starting_energy
        self.breeding_season_pct = max(0.0, min(100.0, breeding_season_pct))
        self.breeding_start_step = max(0, self.SEASON_LENGTH - int(math.ceil(self.SEASON_LENGTH * self.breeding_season_pct / 100.0)))
        self.breeding_transition_steps = 0

        self.season    = 1
        self.time_step = 0
        self.finished  = False

        self.nargles: list[Nargle] = []
        self.food:    list[Food]   = []
        self.season_history: list[dict] = []
        self.recent_visual_events: list[dict] = []
        self.encountered_male_pairs: set[tuple[int, int]] = set()
        self.season_encounters = 0
        self.season_fights = 0
        self.season_fight_deaths = 0
        self.season_starvation_deaths = 0

        self._spawn_nargles(
            self.INITIAL_NARGLES,
            initial_speed,
            initial_strength,
            initial_mate_selectivity,
            initial_bluff_threshold,
            initial_detect_bluff,
        )
        self._spawn_food()

    # ── Spawning ─────────────────────────────────────────────────────────────

    @staticmethod
    def _sample_initial_trait(avg: float, lo: float, hi: float) -> float:
        """Sample around avg using a 20% total range of full trait span, clamped."""
        half_band = 0.10 * (hi - lo)  # half of total 20% span
        v = avg + random.uniform(-half_band, half_band)
        return max(lo, min(hi, v))

    def _spawn_nargles(
        self,
        count: int,
        speed: float,
        strength: float,
        mate_selectivity: float,
        bluff_threshold: float,
        detect_bluff: float,
    ) -> None:
        limit = float(self.GRID_SIZE - 1)
        for _ in range(count):
            x = random.uniform(0.0, limit)
            y = random.uniform(0.0, limit)
            sex = random.choice(("M", "F"))
            speed_i = self._sample_initial_trait(speed, self.SPEED_MIN, self.SPEED_MAX)
            strength_i = self._sample_initial_trait(strength, self.STRENGTH_MIN, self.STRENGTH_MAX)
            selectivity_i = self._sample_initial_trait(mate_selectivity, self.SELECTIVITY_MIN, self.SELECTIVITY_MAX)
            bluff_i = self._sample_initial_trait(bluff_threshold, self.BLUFF_THRESHOLD_MIN, self.BLUFF_THRESHOLD_MAX)
            detect_i = self._sample_initial_trait(detect_bluff, self.DETECT_BLUFF_MIN, self.DETECT_BLUFF_MAX)
            start_energy = max(0.0, self.starting_energy - self.smell_energy_cost * self.smell_range)
            self.nargles.append(
                Nargle(x, y, sex, speed_i, self.smell_range, strength_i, selectivity_i, bluff_i, detect_i, start_energy)
            )

    def court_range_units(self) -> float:
        return (self.court_range_pct / 100.0) * float(self.GRID_SIZE)

    def is_breeding_season(self, step: int | None = None) -> bool:
        t = self.time_step if step is None else step
        return t >= self.breeding_start_step

    def _spawn_food(self) -> None:
        limit = float(self.GRID_SIZE - 1)
        self.food = [
            Food(random.uniform(0.0, limit), random.uniform(0.0, limit))
            for _ in range(self.FOOD_PER_SEASON)
        ]

    @staticmethod
    def _male_pair_key(a: Nargle, b: Nargle) -> tuple[int, int]:
        return (a.id, b.id) if a.id < b.id else (b.id, a.id)

    def _record_visual_event(self, kind: str, x: float, y: float) -> None:
        self.recent_visual_events.append({"kind": kind, "x": x, "y": y})

    def pop_visual_events(self) -> list[dict]:
        events = list(self.recent_visual_events)
        self.recent_visual_events.clear()
        return events

    def _move_apart(self, a: Nargle, b: Nargle) -> None:
        dx = a.x - b.x
        dy = a.y - b.y
        dist = math.hypot(dx, dy)
        if dist == 0.0:
            dx, dy, dist = random.uniform(-1.0, 1.0), random.uniform(-1.0, 1.0), 1.0
        ux = dx / dist
        uy = dy / dist
        push = 0.75
        limit = float(self.GRID_SIZE - 1)
        a.x = min(limit, max(0.0, a.x + ux * push))
        a.y = min(limit, max(0.0, a.y + uy * push))
        b.x = min(limit, max(0.0, b.x - ux * push))
        b.y = min(limit, max(0.0, b.y - uy * push))

    @staticmethod
    def _iter_cells_in_radius(x: float, y: float, radius: float, cell_size: float):
        min_cx = int(math.floor((x - radius) / cell_size))
        max_cx = int(math.floor((x + radius) / cell_size))
        min_cy = int(math.floor((y - radius) / cell_size))
        max_cy = int(math.floor((y + radius) / cell_size))
        for cx in range(min_cx, max_cx + 1):
            for cy in range(min_cy, max_cy + 1):
                yield (cx, cy)

    @staticmethod
    def _iter_cells_in_box(min_x: float, min_y: float, max_x: float, max_y: float, cell_size: float):
        min_cx = int(math.floor(min_x / cell_size))
        max_cx = int(math.floor(max_x / cell_size))
        min_cy = int(math.floor(min_y / cell_size))
        max_cy = int(math.floor(max_y / cell_size))
        for cx in range(min_cx, max_cx + 1):
            for cy in range(min_cy, max_cy + 1):
                yield (cx, cy)

    def _resolve_male_encounters(self) -> None:
        males = [n for n in self.nargles if n.alive and n.sex == "M"]
        if len(males) < 2:
            return

        cell_size = max(1.0, self.FIGHT_RADIUS)
        male_index: dict[tuple[int, int], list[Nargle]] = defaultdict(list)
        for male in males:
            min_x = min(male.prev_x, male.x) - self.FIGHT_RADIUS
            max_x = max(male.prev_x, male.x) + self.FIGHT_RADIUS
            min_y = min(male.prev_y, male.y) - self.FIGHT_RADIUS
            max_y = max(male.prev_y, male.y) + self.FIGHT_RADIUS
            for cell in self._iter_cells_in_box(min_x, min_y, max_x, max_y, cell_size):
                male_index[cell].append(male)

        for male_a in males:
            if not male_a.alive:
                continue

            min_x = min(male_a.prev_x, male_a.x) - self.FIGHT_RADIUS
            max_x = max(male_a.prev_x, male_a.x) + self.FIGHT_RADIUS
            min_y = min(male_a.prev_y, male_a.y) - self.FIGHT_RADIUS
            max_y = max(male_a.prev_y, male_a.y) + self.FIGHT_RADIUS
            candidate_males: list[Nargle] = []
            seen_ids: set[int] = set()
            for cell in self._iter_cells_in_box(min_x, min_y, max_x, max_y, cell_size):
                for male_b in male_index.get(cell, []):
                    if male_b.id in seen_ids or male_b.id <= male_a.id:
                        continue
                    seen_ids.add(male_b.id)
                    candidate_males.append(male_b)

            for male_b in candidate_males:
                if not male_b.alive:
                    continue
                pair_key = self._male_pair_key(male_a, male_b)
                if pair_key in self.encountered_male_pairs:
                    continue
                if _seg_seg_min_dist(
                    male_a.prev_x, male_a.prev_y, male_a.x, male_a.y,
                    male_b.prev_x, male_b.prev_y, male_b.x, male_b.y,
                ) > self.FIGHT_RADIUS:
                    continue

                self.encountered_male_pairs.add(pair_key)
                self.season_encounters += 1
                a_fights = random.random() < (male_a.strength / self.STRENGTH_MAX)
                b_fights = random.random() < (male_b.strength / self.STRENGTH_MAX)

                if not a_fights and not b_fights:
                    self._move_apart(male_a, male_b)
                    continue

                if a_fights and b_fights:
                    self.season_fights += 1
                    self._record_visual_event("fight", (male_a.x + male_b.x) / 2.0, (male_a.y + male_b.y) / 2.0)
                    if male_a.strength == male_b.strength:
                        winner, loser = random.choice(((male_a, male_b), (male_b, male_a)))
                    elif male_a.strength > male_b.strength:
                        winner, loser = male_a, male_b
                    else:
                        winner, loser = male_b, male_a
                    winner.energy += max(0.0, loser.energy)
                    loser.energy = 0.0
                    loser.alive = False
                    self.season_fight_deaths += 1
                    continue

                fighter = male_a if a_fights else male_b
                surrendering = male_b if a_fights else male_a
                transfer = max(0.0, surrendering.energy) * (self.stand_down_energy_pct / 100.0)
                surrendering.energy = max(0.0, surrendering.energy - transfer)
                fighter.energy += transfer
                self._move_apart(fighter, surrendering)

    # ── Per-step logic ────────────────────────────────────────────────────────

    def step(self) -> bool:
        """Advance the simulation by one time step.

        Order of operations each step:
          1. Move         – all Nargles take a Brownian step
          2. Eat food     – Nargles within FOOD_RADIUS of unconsumed food gain energy
          3. Burn energy  – metabolism cost (may kill Nargles)
          4. Mate         – eligible pairs within MATING_RADIUS couple
          5. Cull dead    – remove dead Nargles from population

        Returns True when a season boundary is crossed.
        """
        if self.finished:
            return False

        if self.breeding_transition_steps > 0:
            self.breeding_transition_steps -= 1
        breeding_now = self.is_breeding_season()
        if (not breeding_now) and self.is_breeding_season(self.time_step + 1):
            self.breeding_transition_steps = 75

        # Spatial indices reduce nearest-target and proximity checks from full scans
        # to local candidate checks.
        query_cell_size = max(1.0, self.FOOD_RADIUS, self.MATING_RADIUS, self.FIGHT_RADIUS)
        active_food = [f for f in self.food if not f.consumed]
        food_index: dict[tuple[int, int], list[Food]] = defaultdict(list)
        for f in active_food:
            cx = int(math.floor(f.x / query_cell_size))
            cy = int(math.floor(f.y / query_cell_size))
            food_index[(cx, cy)].append(f)

        male_index: dict[tuple[int, int], list[Nargle]] = defaultdict(list)
        female_unmated_index: dict[tuple[int, int], list[Nargle]] = defaultdict(list)
        if breeding_now:
            for other in self.nargles:
                if not other.alive:
                    continue
                cx = int(math.floor(other.x / query_cell_size))
                cy = int(math.floor(other.y / query_cell_size))
                if other.sex == "M":
                    male_index[(cx, cy)].append(other)
                elif not other.mated:
                    female_unmated_index[(cx, cy)].append(other)

        def _nearest_food_in_smell(n: Nargle) -> tuple[float, float] | None:
            target = None
            nearest_d2 = float("inf")
            smell_r2 = n.smell_range * n.smell_range
            for cell in self._iter_cells_in_radius(n.x, n.y, n.smell_range, query_cell_size):
                for f in food_index.get(cell, []):
                    if f.consumed:
                        continue
                    dx = f.x - n.x
                    dy = f.y - n.y
                    d2 = dx * dx + dy * dy
                    if d2 <= smell_r2 and d2 < nearest_d2:
                        nearest_d2 = d2
                        target = (f.x, f.y)
            return target

        def _nearest_mate_in_court(n: Nargle) -> tuple[float, float] | None:
            if not breeding_now:
                return None
            if n.sex == "F" and n.mated:
                return None
            court_limit = self.court_range_units()
            target = None
            nearest_d2 = float("inf")
            court_limit2 = court_limit * court_limit
            candidate_index = female_unmated_index if n.sex == "M" else male_index
            for cell in self._iter_cells_in_radius(n.x, n.y, court_limit, query_cell_size):
                for other in candidate_index.get(cell, []):
                    if other is n:
                        continue
                    dx = other.x - n.x
                    dy = other.y - n.y
                    d2 = dx * dx + dy * dy
                    if d2 <= court_limit2 and d2 < nearest_d2:
                        nearest_d2 = d2
                        target = (other.x, other.y)
            return target

        # 1. Movement
        for n in self.nargles:
            food_target = _nearest_food_in_smell(n)
            mate_target = _nearest_mate_in_court(n)

            # Priority rule when both are available:
            # male -> mate first, female -> food first.
            if n.sex == "M":
                target = mate_target if mate_target is not None else food_target
            else:
                target = food_target if food_target is not None else mate_target

            n.move(self.GRID_SIZE, target)

        # 2. Food consumption – continuous: check the path each Nargle swept
        #    this step (prev_pos → pos) against each food item's position.
        #    This ensures fast Nargles can't skip over food.
        for n in self.nargles:
            min_x = min(n.prev_x, n.x) - self.FOOD_RADIUS
            max_x = max(n.prev_x, n.x) + self.FOOD_RADIUS
            min_y = min(n.prev_y, n.y) - self.FOOD_RADIUS
            max_y = max(n.prev_y, n.y) + self.FOOD_RADIUS
            seen_food: set[int] = set()
            for cell in self._iter_cells_in_box(min_x, min_y, max_x, max_y, query_cell_size):
                for f in food_index.get(cell, []):
                    fid = id(f)
                    if fid in seen_food or f.consumed:
                        continue
                    seen_food.add(fid)
                    if _pt_seg_dist(f.x, f.y,
                                    n.prev_x, n.prev_y,
                                    n.x, n.y) <= self.FOOD_RADIUS:
                        f.consumed = True
                        n.energy += self.FOOD_ENERGY

        # 3. Metabolism
        for n in self.nargles:
            was_alive = n.alive
            n.consume_energy(self.base_energy_rate, self.speed_mult_max, self.strength_mult_max, self.detect_bluff_mult_max)
            if was_alive and not n.alive:
                self.season_starvation_deaths += 1

        # 4. Male encounters and fights (not allowed during breeding season).
        if not breeding_now:
            self._resolve_male_encounters()

        # 5. Mating – continuous: check whether the swept paths of the female
        #    and male came within MATING_RADIUS at any point this step.
        #    Bluff Threshold: male bluffs when energy falls below threshold% of starting energy.
        #    When bluffing, male presents 100x starting energy (an absurd, constant value).
        #    Detect Bluff: female has a % chance to detect the bluff.
        #    If detected, male is blacklisted and loses Bluff Penalty energy.
        if breeding_now:
            males = [n for n in self.nargles if n.alive and n.sex == "M"]
            mate_cell_size = max(1.0, self.MATING_RADIUS)
            male_segment_index: dict[tuple[int, int], list[Nargle]] = defaultdict(list)
            for male in males:
                min_x = min(male.prev_x, male.x) - self.MATING_RADIUS
                max_x = max(male.prev_x, male.x) + self.MATING_RADIUS
                min_y = min(male.prev_y, male.y) - self.MATING_RADIUS
                max_y = max(male.prev_y, male.y) + self.MATING_RADIUS
                for cell in self._iter_cells_in_box(min_x, min_y, max_x, max_y, mate_cell_size):
                    male_segment_index[cell].append(male)

            for female in self.nargles:
                if not female.alive or female.sex != "F" or female.mated:
                    continue
                threshold = (female.mate_selectivity / 100.0) * self.starting_energy

                min_x = min(female.prev_x, female.x) - self.MATING_RADIUS
                max_x = max(female.prev_x, female.x) + self.MATING_RADIUS
                min_y = min(female.prev_y, female.y) - self.MATING_RADIUS
                max_y = max(female.prev_y, female.y) + self.MATING_RADIUS
                candidate_males: list[Nargle] = []
                seen_males: set[int] = set()
                for cell in self._iter_cells_in_box(min_x, min_y, max_x, max_y, mate_cell_size):
                    for male in male_segment_index.get(cell, []):
                        if male.id in seen_males:
                            continue
                        seen_males.add(male.id)
                        candidate_males.append(male)

                for male in candidate_males:
                    # Skip if female has blacklisted this male
                    if male.id in female.blacklisted_males:
                        continue
                    # Proximity check first
                    if _seg_seg_min_dist(
                        female.prev_x, female.prev_y, female.x, female.y,
                        male.prev_x,   male.prev_y,   male.x,   male.y,
                    ) > self.MATING_RADIUS:
                        continue
                    # Determine if male is bluffing
                    bluff_trigger_energy = (male.bluff_threshold / 100.0) * self.starting_energy
                    is_bluffing = male.energy < bluff_trigger_energy
                    if is_bluffing:
                        presented_energy = 100.0 * self.starting_energy
                    else:
                        presented_energy = male.energy
                    # Check against selectivity threshold
                    if presented_energy <= threshold:
                        continue
                    # If bluffing, female attempts to detect
                    if is_bluffing:
                        if random.random() < (female.detect_bluff / 100.0):
                            # Bluff detected – blacklist male and apply penalty
                            female.blacklisted_males.add(male.id)
                            penalty_energy = (self.bluff_penalty_pct / 100.0) * male.energy
                            male.energy = max(0.0, male.energy - penalty_energy)
                            continue
                    # Mate
                    female.mated = True
                    female.mate  = male
                    male.mated = True
                    male.mates_count += 1
                    self._record_visual_event("mate", (female.x + male.x) / 2.0, (female.y + male.y) / 2.0)
                    break

        # 6. Cull dead
        self.nargles = [n for n in self.nargles if n.alive]

        self.time_step += 1
        if self.time_step >= self.SEASON_LENGTH:
            self._end_season()
            return True
        return False

    # ── Season transition ─────────────────────────────────────────────────────

    def _end_season(self) -> None:
        """Record stats, breed next generation, reset for next season."""
        pop     = len(self.nargles)
        males   = [n for n in self.nargles if n.sex == "M"]
        females = [n for n in self.nargles if n.sex == "F"]
        mated   = [n for n in females if n.mated]
        speeds  = [n.speed for n in self.nargles]
        strengths = [n.strength for n in self.nargles]
        selectivities = [n.mate_selectivity for n in self.nargles]
        bluff_thresholds = [n.bluff_threshold for n in self.nargles]
        detect_bluffs = [n.detect_bluff for n in self.nargles]
        multi_mated_males = sum(1 for n in males if getattr(n, "mates_count", 0) > 1)
        unmated_males = sum(1 for n in males if getattr(n, "mates_count", 0) == 0)
        unmated_males_pct = 100.0 * unmated_males / len(males) if males else 0.0

        avg_speed = sum(speeds) / len(speeds) if speeds else 0.0
        avg_strength = sum(strengths) / len(strengths) if strengths else 0.0
        avg_selectivity = sum(selectivities) / len(selectivities) if selectivities else 0.0
        avg_smell = self.smell_range if self.nargles else 0.0
        avg_bluff_threshold = sum(bluff_thresholds) / len(bluff_thresholds) if bluff_thresholds else 0.0
        avg_detect_bluff = sum(detect_bluffs) / len(detect_bluffs) if detect_bluffs else 0.0

        self.season_history.append({
            "season":        self.season,
            "population":    pop,
            "males":         len(males),
            "females":       len(females),
            "mated_females": len(mated),
            "multi_mated_males": multi_mated_males,
            "unmated_males_pct": unmated_males_pct,
            "avg_bluff_threshold": avg_bluff_threshold,
            "avg_detect_bluff": avg_detect_bluff,
            "avg_speed":     avg_speed,
            "avg_smell_range": avg_smell,
            "avg_strength": avg_strength,
            "avg_mate_selectivity": avg_selectivity,
            "speed_norm":   ((avg_speed - self.SPEED_MIN) / (self.SPEED_MAX - self.SPEED_MIN)) if speeds else 0.0,
            "smell_norm":   ((avg_smell - self.SMELL_MIN) / (self.SMELL_MAX - self.SMELL_MIN)) if self.nargles else 0.0,
            "strength_norm": ((avg_strength - self.STRENGTH_MIN) / (self.STRENGTH_MAX - self.STRENGTH_MIN)) if strengths else 0.0,
            "mate_selectivity_norm": (avg_selectivity / self.SELECTIVITY_MAX) if selectivities else 0.0,
            "bluff_threshold_norm": (avg_bluff_threshold / 100.0) if bluff_thresholds else 0.0,
            "detect_bluff_norm": (avg_detect_bluff / self.DETECT_BLUFF_MAX) if detect_bluffs else 0.0,
            "min_speed":     min(speeds) if speeds else 0.0,
            "max_speed":     max(speeds) if speeds else 0.0,
            "food_consumed": sum(1 for f in self.food if f.consumed),
            "encounters": self.season_encounters,
            "fights": self.season_fights,
            "fight_deaths": self.season_fight_deaths,
            "starvation_deaths": self.season_starvation_deaths,
        })

        # Breed children
        children: list[Nargle] = []
        for female in mated:
            if female.mate is None:
                continue
            for _ in range(self.children_per_pair):
                children.append(self._breed(female, female.mate))

        self.nargles = children
        self.season   += 1
        self.time_step = 0
        self.breeding_transition_steps = 0
        self.encountered_male_pairs.clear()
        self.season_encounters = 0
        self.season_fights = 0
        self.season_fight_deaths = 0
        self.season_starvation_deaths = 0

        if self.season > self.num_seasons or not self.nargles:
            self.finished = True
        else:
            self._spawn_food()

    def _breed(self, mother: Nargle, father: Nargle) -> Nargle:
        """Produce one child inheriting traits from both parents.
        
        Inheritance model:
        - Pick one parent at random
        - Inherit their trait value
        - Add noise: Normal(mean=0, σ=inheritance_sigma_pct% of trait range)
        - Clamp to trait bounds
        """
        sex = random.choice((mother.sex, father.sex))

        def _inherit_trait(parent1_val: float, parent2_val: float, lo: float, hi: float) -> float:
            """Inherit from one random parent + Gaussian noise."""
            parent_val = random.choice((parent1_val, parent2_val))
            span = hi - lo
            sigma = (self.inheritance_sigma_pct / 100.0) * span
            noise = random.gauss(0.0, sigma)
            sampled = parent_val + noise
            return max(lo, min(hi, sampled))

        speed = _inherit_trait(mother.speed, father.speed, self.SPEED_MIN, self.SPEED_MAX)

        strength = _inherit_trait(mother.strength, father.strength, self.STRENGTH_MIN, self.STRENGTH_MAX)

        mate_selectivity = _inherit_trait(mother.mate_selectivity, father.mate_selectivity, self.SELECTIVITY_MIN, self.SELECTIVITY_MAX)

        bluff_threshold = _inherit_trait(mother.bluff_threshold, father.bluff_threshold, self.BLUFF_THRESHOLD_MIN, self.BLUFF_THRESHOLD_MAX)

        detect_bluff = _inherit_trait(mother.detect_bluff, father.detect_bluff, self.DETECT_BLUFF_MIN, self.DETECT_BLUFF_MAX)

        limit = float(self.GRID_SIZE - 1)
        start_energy = max(0.0, self.starting_energy - self.smell_energy_cost * self.smell_range)
        return Nargle(
            random.uniform(0.0, limit),
            random.uniform(0.0, limit),
            sex,
            speed,
            self.smell_range,
            strength,
            mate_selectivity,
            bluff_threshold,
            detect_bluff,
            start_energy,
        )

    # ── Live stats snapshot ───────────────────────────────────────────────────

    def get_current_stats(self) -> dict:
        ns = self.nargles
        food_left = sum(1 for f in self.food if not f.consumed)
        if not ns:
            return {
                "season": self.season, "time_step": self.time_step,
                "population": 0, "males": 0, "females": 0,
                "mated_females": 0, "avg_speed": 0.0,
                "avg_smell_range": 0.0,
                "avg_strength": 0.0,
                "avg_mate_selectivity": 0.0,
                "avg_bluff_threshold": 0.0,
                "avg_detect_bluff": 0.0,
                "multi_mated_males": 0,
                "encounters": self.season_encounters,
                "fights": self.season_fights,
                "fight_deaths": self.season_fight_deaths,
                "starvation_deaths": self.season_starvation_deaths,
                "breeding_season": self.is_breeding_season(),
                "breeding_transition_steps": self.breeding_transition_steps,
                "food_remaining": food_left,
            }
        males  = sum(1 for n in ns if n.sex == "M")
        females = sum(1 for n in ns if n.sex == "F")
        mated  = sum(1 for n in ns if n.sex == "F" and n.mated)
        multi_mated_males = sum(1 for n in ns if n.sex == "M" and getattr(n, "mates_count", 0) > 1)
        return {
            "season":        self.season,
            "time_step":     self.time_step,
            "population":    len(ns),
            "males":         males,
            "females":       females,
            "mated_females": mated,
            "multi_mated_males": multi_mated_males,
            "avg_speed":     sum(n.speed for n in ns) / len(ns),
            "avg_smell_range": self.smell_range,
            "avg_strength": sum(n.strength for n in ns) / len(ns),
            "avg_mate_selectivity": sum(n.mate_selectivity for n in ns) / len(ns),
            "avg_bluff_threshold": sum(n.bluff_threshold for n in ns) / len(ns),
            "avg_detect_bluff": sum(n.detect_bluff for n in ns) / len(ns),
            "encounters": self.season_encounters,
            "fights": self.season_fights,
            "fight_deaths": self.season_fight_deaths,
            "starvation_deaths": self.season_starvation_deaths,
            "breeding_season": self.is_breeding_season(),
            "breeding_transition_steps": self.breeding_transition_steps,
            "food_remaining": food_left,
        }

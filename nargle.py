"""nargle.py – Individual Nargle entity."""

import random
import math


class Nargle:
    """A single Nargle creature.

    Traits
    ------
    sex        : Binary   – 'M' or 'F'
    speed      : Spectrum – 1.0–5.0 units per time step
    smell      : Spectrum – 2.0–15.0 detection radius
    strength   : Spectrum – 1.0–10.0 metabolism and combat trait
    mate_selectivity : Spectrum – 0.0–150.0 female mate threshold (% of start energy)
    bluff_threshold  : Spectrum – 0.0–100.0 male bluff trigger (% of start energy)
    detect_bluff     : Spectrum – 0.0–80.0  female chance (%) to detect a bluff
    """

    _next_id: int = 0
    DIRECTIONS = ("up", "down", "left", "right", "stay")

    def __init__(
        self,
        x: float,
        y: float,
        sex: str,
        speed: float,
        smell_range: float,
        strength: float,
        mate_selectivity: float,
        bluff_threshold: float = 50.0,
        detect_bluff: float = 40.0,
        energy: float = 1000.0,
    ) -> None:
        Nargle._next_id += 1
        self.id = Nargle._next_id

        # Position (continuous, 0 .. GRID_SIZE-1)
        self.x = x
        self.y = y
        self.prev_x = x
        self.prev_y = y

        # Traits
        self.sex = sex        # 'M' or 'F'
        self.speed = speed    # 1.0–5.0
        self.smell_range = smell_range  # 2.0–15.0
        self.strength = strength        # 1.0–10.0
        self.mate_selectivity = mate_selectivity  # 0.0–150.0
        self.bluff_threshold = bluff_threshold    # 0.0–100.0
        self.detect_bluff = detect_bluff          # 0.0–80.0

        # State
        self.energy = energy
        self.alive = True

        # Mating state (females only)
        self.mated = False
        self.mate: "Nargle | None" = None   # the male she mated with
        self.mates_count = 0                 # useful for male multi-mating stats
        self.blacklisted_males: set[int] = set()  # male IDs this female has blacklisted (caught bluffing)

    # ── Movement ────────────────────────────────────────────────────────────

    def move(self, grid_size: int = 50, target: tuple[float, float] | None = None) -> None:
        """Move one step.

        If target is provided, move directly toward it by up to self.speed units.
        Otherwise, take a Brownian random-direction step.
        """
        self.prev_x = self.x
        self.prev_y = self.y
        limit = float(grid_size - 1)

        if target is not None:
            tx, ty = target
            dx = tx - self.x
            dy = ty - self.y
            dist = math.hypot(dx, dy)
            if dist > 0.0:
                step = min(self.speed, dist)
                self.x += (dx / dist) * step
                self.y += (dy / dist) * step
                self.x = min(limit, max(0.0, self.x))
                self.y = min(limit, max(0.0, self.y))
            return

        direction = random.choice(self.DIRECTIONS)
        if direction == "up":
            self.y = max(0.0, self.y - self.speed)
        elif direction == "down":
            self.y = min(limit, self.y + self.speed)
        elif direction == "left":
            self.x = max(0.0, self.x - self.speed)
        elif direction == "right":
            self.x = min(limit, self.x + self.speed)
        # "stay" → no change

    # ── Energy ──────────────────────────────────────────────────────────────

    def speed_multiplier(self, speed_mult_max: float) -> float:
        """Linear interpolation: 1.0 at speed=1, speed_mult_max at speed=5."""
        t = (self.speed - 1.0) / 4.0
        return 1.0 + t * (speed_mult_max - 1.0)

    def strength_multiplier(self, strength_mult_max: float) -> float:
        """Linear interpolation: 1.0 at strength=1, strength_mult_max at strength=10."""
        t = (self.strength - 1.0) / 9.0
        return 1.0 + t * (strength_mult_max - 1.0)

    def metabolism_multiplier(self, speed_mult_max: float, strength_mult_max: float, detect_bluff_mult_max: float = 1.0) -> float:
        speed_scale = self.speed_multiplier(speed_mult_max)
        strength_scale = self.strength_multiplier(strength_mult_max)
        if self.sex == "F":
            strength_scale = 1.0 + (strength_scale - 1.0) / 2.0
        # Detect bluff cost: linear from 1.0 at 0% to detect_bluff_mult_max at 80%
        detect_scale = 1.0 + (self.detect_bluff / 80.0) * (detect_bluff_mult_max - 1.0)
        return speed_scale * strength_scale * detect_scale

    def consume_energy(self, base_rate: float, speed_mult_max: float, strength_mult_max: float, detect_bluff_mult_max: float = 1.0) -> None:
        self.energy -= base_rate * self.metabolism_multiplier(speed_mult_max, strength_mult_max, detect_bluff_mult_max)
        if self.energy <= 0.0:
            self.energy = 0.0
            self.alive = False

    # ── Geometry ─────────────────────────────────────────────────────────────

    def distance_to(self, other: "Nargle") -> float:
        return math.hypot(self.x - other.x, self.y - other.y)

    def __repr__(self) -> str:
        return (
            f"Nargle(id={self.id}, sex={self.sex}, speed={self.speed:.2f},"
            f" smell={self.smell_range:.2f},"
            f" strength={self.strength:.2f},"
            f" mate_selectivity={self.mate_selectivity:.1f},"
            f" energy={self.energy:.0f}, alive={self.alive})"
        )

# -*- coding: utf-8 -*-
"""Independent Python oracle for the #10154 "星港防线 / Starport Defense" task.

Implements GAME_SPEC.md v1.0 from scratch (no code shared with the JS reference).
Used by the verifier for zero-tolerance comparison against the browser engine
snapshots (`window.__game.snapshot()`), and to build fixtures/goldens.

Pure standard library. Deterministic: no wall clock, no random module, no I/O.
"""
from __future__ import annotations

import math

WIDTH = 960
HEIGHT = 540
DT = 1.0 / 60.0

# player
PLAYER_R = 14
PLAYER_SPEED = 5.0
PLAYER_START_X = 480.0
PLAYER_START_Y = 480.0
X_MIN, X_MAX = 14.0, 946.0
Y_MIN, Y_MAX = 14.0, 526.0
FIRE_Y_OFFSET = 16.0
BULLET_R = 4
BULLET_OFFSCREEN_Y = -20.0
BULLET_OFFSCREEN_X = 20.0

# combo
COMBO_WINDOW = 180
COMBO_STEP = 4          # every 4 kills raises multiplier by 1
COMBO_MAX_MULT = 4

# powerups
POWERUP_R = 12
POWERUP_VY = 1.5
POWERUP_DROP_EVERY = 5

# invulnerability ticks
INVULN_HIT = 90
INVULN_SHIELD = 60

# waves
TOTAL_WAVES = 5
WAVE_FIRST_SPAWN_DELAY = 30
WAVE_SPAWN_SPACING = 30
WAVE_CLEAR_DELAY = 60
WAVE_KINDS = {
    1: ["dart"],
    2: ["dart", "weaver"],
    3: ["dart", "weaver", "splitter"],
    4: ["dart", "weaver", "splitter"],
}
WAVE_COUNT = {1: 6, 2: 8, 3: 10, 4: 12}
SPAWN_X_MIN = 80
SPAWN_X_SPAN = 801  # floor(next()*801) -> 0..800

BOSS_HOVER_Y = 110.0
BOSS_AMP = 240.0
BOSS_FREQ = 0.003
BOSS_FIRE_PERIOD = 40
BOSS_BULLET_OFFSET_Y = 50.0
BOSS_BULLET_VX = (-1.2, 0.0, 1.2)
BOSS_BULLET_VY = 3.0
EBULLET_R = 6
EBULLET_Y_MAX = 560.0

DIFFS = {
    "casual":   {"hp": 5, "enemySpeed": 0.85, "fireInterval": 10, "bulletSpeed": 0.85},
    "standard": {"hp": 3, "enemySpeed": 1.0,  "fireInterval": 12, "bulletSpeed": 1.0},
    "expert":   {"hp": 2, "enemySpeed": 1.25, "fireInterval": 14, "bulletSpeed": 1.25},
}

ENEMY_STATS = {
    "dart":     {"hp": 2,  "r": 16, "vy": 1.6, "score": 100},
    "weaver":   {"hp": 3,  "r": 18, "vy": 1.4, "score": 150, "amp": 70.0, "freq": 0.01},
    "splitter": {"hp": 4,  "r": 20, "vy": 1.2, "score": 200},
    "shard":    {"hp": 1,  "r": 10, "vy": 2.0, "score": 50, "vx": 1.4},
    "boss":     {"hp": 60, "r": 56, "vy": 1.0, "score": 2000},
}

SPREAD_BULLETS = {
    1: [(0.0, -10.0)],
    2: [(0.0, -10.0), (-2.2, -9.6), (2.2, -9.6)],
    3: [(0.0, -10.5), (-1.8, -10.2), (1.8, -10.2), (-3.6, -9.0), (3.6, -9.0)],
}

MASK32 = 0xFFFFFFFF


def _u32(v: int) -> int:
    return v & MASK32


def r3(v: float) -> float:
    """Round to 3 decimals using floor(x*1000+0.5)/1000 on both sides."""
    return math.floor(v * 1000.0 + 0.5) / 1000.0


def wave_fn(p: float) -> float:
    frac = p - math.floor(p)
    return 4.0 * abs(frac - 0.5) - 1.0


def _overlap(ax, ay, ar, bx, by, br) -> bool:
    dx = ax - bx
    dy = ay - by
    rr = ar + br
    return dx * dx + dy * dy <= rr * rr


class Engine:
    def __init__(self, seed: int = 20260227, difficulty: str = "standard"):
        self.reset(seed, difficulty)

    # ---------------------------------------------------------------- lifecycle
    def reset(self, seed=None, difficulty=None):
        if seed is not None:
            self.seed = int(seed) & MASK32
        if difficulty is not None:
            self.difficulty = difficulty
        if getattr(self, "seed", None) is None:
            self.seed = 20260227
        if getattr(self, "difficulty", None) is None:
            self.difficulty = "standard"
        d = DIFFS[self.difficulty]
        self.rng_state = self.seed
        self.tick = 0
        self.phase = "ready"
        self.wave = 0
        self.score = 0
        self.combo = 0
        self.combo_timer = 0
        self.kills = 0
        self.next_id = 1
        self.player = {
            "x": PLAYER_START_X, "y": PLAYER_START_Y,
            "hp": d["hp"], "maxHp": d["hp"], "invuln": 0, "shield": 0, "spread": 1,
        }
        self.keys = {}
        self.bullets = []
        self.enemies = []
        self.ebullets = []
        self.powerups = []
        self.queue = []
        self.wave_clear_at = None

    def restart(self):
        self.reset(self.seed, self.difficulty)
        self.start()

    def start(self):
        if self.phase != "ready":
            return False
        self.phase = "playing"
        self.tick = 0
        self.wave = 1
        self._start_wave(1)
        return True

    # --------------------------------------------------------------------- rng
    def next_rand(self) -> float:
        s = _u32(self.rng_state + 0x6D2B79F5)
        self.rng_state = s
        t = _u32(s ^ (s >> 15))
        t = _u32(t * (s | 1))
        a = _u32(t ^ (t >> 7))
        b = _u32(t | 61)
        t = _u32(t + _u32(a * b))
        r = _u32(t ^ (t >> 14))
        return r / 4294967296.0

    # ------------------------------------------------------------------- input
    def key(self, code: str, down: bool):
        down = bool(down)
        if down:
            if code in ("Enter", "Space"):
                if self.phase == "ready":
                    self.start()
                elif self.phase in ("gameover", "victory"):
                    self.restart()
                return
            if code == "KeyP":
                if self.phase == "playing":
                    self.phase = "paused"
                elif self.phase == "paused":
                    self.phase = "playing"
                return
            if code == "KeyR":
                self.restart()
                return
        self.keys[code] = down

    def pointer(self, x, y):
        if self.phase == "playing":
            p = self.player
            p["x"] = clamp(float(x), X_MIN, X_MAX)
            p["y"] = clamp(float(y), Y_MIN, Y_MAX)

    # ------------------------------------------------------------------ waves
    def _start_wave(self, w: int):
        self.wave = w
        self.wave_clear_at = None
        base = self.tick
        if w <= 4:
            kinds = WAVE_KINDS[w]
            count = WAVE_COUNT[w]
            for i in range(count):
                kind = kinds[math.floor(self.next_rand() * len(kinds))]
                bx = SPAWN_X_MIN + math.floor(self.next_rand() * SPAWN_X_SPAN)
                self.queue.append({
                    "atTick": base + WAVE_FIRST_SPAWN_DELAY + i * WAVE_SPAWN_SPACING,
                    "kind": kind, "x": float(bx),
                })
        else:
            self.queue.append({"atTick": base + 30, "kind": "boss", "x": 480.0})
            self.queue.append({"atTick": base + 90, "kind": "dart", "x": 200.0})
            self.queue.append({"atTick": base + 120, "kind": "dart", "x": 760.0})

    def _spawn_enemy(self, ev):
        kind = ev["kind"]
        st = ENEMY_STATS[kind]
        self.enemies.append({
            "id": self.next_id, "kind": kind, "x": float(ev["x"]), "y": -float(st["r"]),
            "hp": st["hp"], "maxHp": st["hp"], "r": st["r"], "age": 0,
            "baseX": float(ev["x"]), "vx": 0.0, "vy": float(st["vy"]),
        })
        self.next_id += 1

    def _spawn_shard(self, x, y, vx):
        st = ENEMY_STATS["shard"]
        self.enemies.append({
            "id": self.next_id, "kind": "shard", "x": float(x), "y": float(y),
            "hp": st["hp"], "maxHp": st["hp"], "r": st["r"], "age": 0,
            "baseX": float(x), "vx": float(vx), "vy": float(st["vy"]),
        })
        self.next_id += 1

    # --------------------------------------------------------------- simulation
    def hit_player(self):
        if self.phase != "playing":
            return
        p = self.player
        if p["invuln"] > 0:
            return
        if p["shield"] > 0:
            p["shield"] = 0
            p["invuln"] = INVULN_SHIELD
            return
        p["hp"] -= 1
        p["invuln"] = INVULN_HIT
        if p["hp"] <= 0:
            p["hp"] = 0
            self.phase = "gameover"

    def step(self, n: int = 1):
        for _ in range(int(n)):
            if self.phase != "playing":
                break
            self._tick()

    def _tick(self):
        d = DIFFS[self.difficulty]
        p = self.player
        keys = self.keys

        # A. clock
        self.tick += 1
        # B. invulnerability countdown
        if p["invuln"] > 0:
            p["invuln"] -= 1
        # C. keyboard movement (no diagonal normalisation)
        dx = (1.0 if (keys.get("ArrowRight") or keys.get("KeyD")) else 0.0) - \
             (1.0 if (keys.get("ArrowLeft") or keys.get("KeyA")) else 0.0)
        dy = (1.0 if (keys.get("ArrowDown") or keys.get("KeyS")) else 0.0) - \
             (1.0 if (keys.get("ArrowUp") or keys.get("KeyW")) else 0.0)
        p["x"] = clamp(p["x"] + dx * PLAYER_SPEED, X_MIN, X_MAX)
        p["y"] = clamp(p["y"] + dy * PLAYER_SPEED, Y_MIN, Y_MAX)
        # D. auto fire
        if self.tick % d["fireInterval"] == 0:
            for (vx, vy) in SPREAD_BULLETS[p["spread"]]:
                self.bullets.append({
                    "id": self.next_id, "x": p["x"], "y": p["y"] - FIRE_Y_OFFSET,
                    "vx": vx, "vy": vy,
                })
                self.next_id += 1
        # E. spawn due wave events
        while self.queue and self.queue[0]["atTick"] <= self.tick:
            ev = self.queue.pop(0)
            self._spawn_enemy(ev)
        # F. move player bullets and drop off-screen
        for b in self.bullets:
            b["x"] += b["vx"]
            b["y"] += b["vy"]
        self.bullets = [b for b in self.bullets
                        if not (b["y"] < BULLET_OFFSCREEN_Y or b["x"] < -BULLET_OFFSCREEN_X or b["x"] > WIDTH + BULLET_OFFSCREEN_X)]
        # G. move enemies
        spd = d["enemySpeed"]
        for e in self.enemies:
            e["age"] += 1
            k = e["kind"]
            if k == "dart":
                e["y"] += 1.6 * spd
            elif k == "weaver":
                e["y"] += 1.4 * spd
                e["x"] = e["baseX"] + 70.0 * wave_fn(e["age"] * 0.01)
            elif k == "splitter":
                e["y"] += 1.2 * spd
            elif k == "shard":
                e["x"] += e["vx"] * spd
                e["y"] += e["vy"] * spd
            elif k == "boss":
                if e["y"] < BOSS_HOVER_Y:
                    e["y"] = min(BOSS_HOVER_Y, e["y"] + 1.0 * spd)
                    e["x"] = e["baseX"]
                else:
                    e["y"] = BOSS_HOVER_Y
                    e["x"] = 480.0 + BOSS_AMP * wave_fn(e["age"] * BOSS_FREQ)
        kept = []
        for e in self.enemies:
            if e["y"] - e["r"] > HEIGHT or e["x"] + e["r"] < 0 or e["x"] - e["r"] > WIDTH:
                self.combo = 0
                self.combo_timer = 0
            else:
                kept.append(e)
        self.enemies = kept
        # H. boss firing
        for e in self.enemies:
            if e["kind"] == "boss" and e["y"] >= BOSS_HOVER_Y and e["age"] % BOSS_FIRE_PERIOD == 0:
                for vx in BOSS_BULLET_VX:
                    self.ebullets.append({
                        "id": self.next_id, "x": e["x"], "y": e["y"] + BOSS_BULLET_OFFSET_Y,
                        "vx": vx * d["bulletSpeed"], "vy": BOSS_BULLET_VY * d["bulletSpeed"],
                    })
                    self.next_id += 1
        # I. move enemy bullets
        for b in self.ebullets:
            b["x"] += b["vx"]
            b["y"] += b["vy"]
        self.ebullets = [b for b in self.ebullets
                         if not (b["y"] > EBULLET_Y_MAX or b["x"] < -20.0 or b["x"] > WIDTH + 20.0)]
        # J. player bullets vs enemies
        surviving = []
        for b in self.bullets:
            hit = False
            for e in self.enemies:
                if e["hp"] > 0 and _overlap(b["x"], b["y"], BULLET_R, e["x"], e["y"], e["r"]):
                    e["hp"] -= 1
                    hit = True
                    break
            if not hit:
                surviving.append(b)
        self.bullets = surviving
        # J2. deaths
        alive = []
        for e in self.enemies:
            if e["hp"] > 0:
                alive.append(e)
                continue
            self.kills += 1
            self.combo += 1
            self.combo_timer = COMBO_WINDOW
            mult = 1 + min(COMBO_MAX_MULT - 1, (self.combo - 1) // COMBO_STEP)
            self.score += ENEMY_STATS[e["kind"]]["score"] * mult
            if self.kills % POWERUP_DROP_EVERY == 0:
                kind = None
                if p["spread"] < 3:
                    kind = "spread"
                elif p["shield"] == 0:
                    kind = "shield"
                if kind is not None:
                    self.powerups.append({
                        "id": self.next_id, "kind": kind, "x": e["x"], "y": e["y"],
                        "vy": POWERUP_VY,
                    })
                    self.next_id += 1
            if e["kind"] == "splitter":
                self._spawn_shard(e["x"] - 12.0, e["y"], -1.4)
                self._spawn_shard(e["x"] + 12.0, e["y"], 1.4)
        self.enemies = alive
        # K. enemies vs player (ram) -- enemy is destroyed, player is hit
        kept = []
        for e in self.enemies:
            if _overlap(e["x"], e["y"], e["r"], p["x"], p["y"], PLAYER_R):
                self.hit_player()
            else:
                kept.append(e)
        self.enemies = kept
        # L. enemy bullets vs player
        kept = []
        for b in self.ebullets:
            if _overlap(b["x"], b["y"], EBULLET_R, p["x"], p["y"], PLAYER_R):
                self.hit_player()
            else:
                kept.append(b)
        self.ebullets = kept
        # M. powerups
        for pu in self.powerups:
            pu["y"] += POWERUP_VY
        kept = []
        for pu in self.powerups:
            if pu["y"] > HEIGHT + 20.0:
                continue
            if _overlap(pu["x"], pu["y"], POWERUP_R, p["x"], p["y"], PLAYER_R):
                if pu["kind"] == "spread":
                    p["spread"] = min(3, p["spread"] + 1)
                elif pu["kind"] == "shield":
                    p["shield"] = 1
                continue
            kept.append(pu)
        self.powerups = kept
        # N. combo timer
        if self.combo_timer > 0:
            self.combo_timer -= 1
            if self.combo_timer == 0:
                self.combo = 0
        # O. wave progression
        if self.phase == "playing":
            if self.wave_clear_at is None and not self.queue and not self.enemies:
                if self.wave == TOTAL_WAVES:
                    self.phase = "victory"
                else:
                    self.wave_clear_at = self.tick + WAVE_CLEAR_DELAY
            elif self.wave_clear_at is not None and self.tick >= self.wave_clear_at:
                self._start_wave(self.wave + 1)

    # ---------------------------------------------------------------- snapshot
    def snapshot(self):
        p = self.player
        return {
            "tick": self.tick,
            "phase": self.phase,
            "wave": self.wave,
            "seed": self.seed,
            "difficulty": self.difficulty,
            "rngState": self.rng_state,
            "nextId": self.next_id,
            "score": self.score,
            "combo": self.combo,
            "comboTimer": self.combo_timer,
            "kills": self.kills,
            "waveClearAt": self.wave_clear_at,
            "queueRemaining": len(self.queue),
            "player": {
                "x": r3(p["x"]), "y": r3(p["y"]), "hp": p["hp"], "maxHp": p["maxHp"],
                "invuln": p["invuln"], "shield": p["shield"], "spread": p["spread"],
            },
            "bullets": [{"id": b["id"], "x": r3(b["x"]), "y": r3(b["y"])} for b in self.bullets],
            "enemies": [{"id": e["id"], "kind": e["kind"], "x": r3(e["x"]), "y": r3(e["y"]), "hp": e["hp"]}
                        for e in self.enemies],
            "ebullets": [{"id": b["id"], "x": r3(b["x"]), "y": r3(b["y"])} for b in self.ebullets],
            "powerups": [{"id": u["id"], "kind": u["kind"], "x": r3(u["x"]), "y": r3(u["y"])}
                         for u in self.powerups],
        }


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def replay_to_ops(rep):
    """Translate an sf-replay-v1 document into generic ops for run_ops().

    Semantics: reset(seed,difficulty); start(); for t in 0..final_tick-1:
    apply events whose tick == t, then step 1 tick.  Returns (ops, capture_indices).
    """
    events = rep.get("events", [])
    final_tick = int(rep["final_tick"])
    by_tick = {}
    for ev in events:
        tk = int(ev["tick"])
        if 0 <= tk < final_tick:
            by_tick.setdefault(tk, []).append(ev)
    checkpoints = set(int(c) for c in rep.get("checkpoints", []))
    ops = [["start"]]
    caps = set()
    t = 0
    while t < final_tick:
        pending = 0
        while t < final_tick and not by_tick.get(t) and (t + 1) not in checkpoints:
            pending += 1
            t += 1
        if pending:
            ops.append(["step", pending])
        if t >= final_tick:
            break
        for ev in by_tick.get(t, []):
            if ev["type"] == "key":
                ops.append(["key", ev["code"], bool(ev["down"])])
            elif ev["type"] == "pointer":
                ops.append(["pointer", ev["x"], ev["y"]])
        ops.append(["step", 1])
        t += 1
        if t in checkpoints:
            caps.add(len(ops) - 1)
    return ops, caps


def run_ops(seed, difficulty, ops, captures=None):
    """Execute a scripted op list on a fresh Engine.

    ops: list of [name, ...]:
        ["reset", seed, difficulty] | ["start"] | ["step", n] | ["key", code, down]
        | ["pointer", x, y]
    captures: set of op indices after which to record snapshot()
    Returns list of snapshots (after the listed op indices).
    """
    eng = Engine(seed, difficulty)
    snaps = []
    for i, op in enumerate(ops):
        name = op[0]
        if name == "reset":
            eng.reset(op[1], op[2])
        elif name == "start":
            eng.start()
        elif name == "step":
            eng.step(op[1])
        elif name == "key":
            eng.key(op[1], bool(op[2]))
        elif name == "pointer":
            eng.pointer(op[1], op[2])
        else:
            raise ValueError("unknown op " + name)
        if captures is not None and i in captures:
            snaps.append(eng.snapshot())
    return snaps, eng.snapshot()


if __name__ == "__main__":
    e = Engine(20260227, "standard")
    e.start()
    e.step(600)
    s = e.snapshot()
    print("tick", s["tick"], "phase", s["phase"], "wave", s["wave"], "score", s["score"],
          "kills", s["kills"], "enemies", len(s["enemies"]), "bullets", len(s["bullets"]))

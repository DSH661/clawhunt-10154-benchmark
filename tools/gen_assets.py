#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic generator for the #10154 input assets:
  task/data/spawns.json          wave composition for seed 20260227 (recorded from the oracle)
  task/data/inputs/replay-01..03.json  short scripted input replays
  task/data/inputs/replay-victory.json scripted keyboard-only playthrough to victory (casual, seed 20260227)
  task/docs/wireframes/{hud,battle,result}.{svg,png}  original mockups (Pillow drawing, no external assets)

Usage:  python tools/gen_assets.py            # write files
        python tools/gen_assets.py --check    # regenerate in memory and compare with files on disk
"""
from __future__ import annotations

import io
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "verifier"))
import oracle  # noqa: E402

CODES = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"]
VICTORY_SEED = 20260227
VICTORY_DIFFICULTY = "casual"


# --------------------------------------------------------------------------- bot
def _danger(e, p):
    out = []
    for b in e.ebullets:
        if p["y"] - 100 < b["y"] < p["y"] + 30 and abs(b["x"] - p["x"]) < 55:
            out.append(("eb", b))
    for en in e.enemies:
        if en["y"] > 360 and abs(en["x"] - p["x"]) < en["r"] + 46:
            out.append(("en", en))
    return out


def _decide(e):
    p = e.player
    en = e.enemies
    threats = _danger(e, p)
    targets = [x for x in en if x["kind"] != "boss"] or en
    if en and any(x["kind"] == "boss" for x in en) and len(en) == 1:
        targets = en
    target = max(targets, key=lambda x: (x["y"], -x["id"])) if targets else None
    cands = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            nx = min(max(p["x"] + dx * 5, 14), 946)
            ny = min(max(p["y"] + dy * 5, 14), 526)
            cost = 0.0
            for kind, obj in threats:
                if kind == "eb":
                    bx = obj["x"] + obj["vx"] * 25
                    d = math.hypot(nx - bx, ny - (obj["y"] + obj["vy"] * 25))
                    if d < 70:
                        cost += (70 - d) * 4
                    d2 = math.hypot(nx - (obj["x"] + obj["vx"] * 10), ny - (obj["y"] + obj["vy"] * 10))
                    if d2 < 45:
                        cost += (45 - d2) * 8
                else:
                    d = math.hypot(nx - obj["x"], ny - obj["y"])
                    r = obj["r"] + 14
                    if d < r + 50:
                        cost += (r + 50 - d) * 3
                    if d < r + 12:
                        cost += 500
            if target is not None:
                cost += abs(nx - target["x"]) * 0.15 + abs(ny - 500) * 0.05
            cands.append((cost, dx, dy, nx, ny))
    cands.sort(key=lambda c: (c[0], abs(c[1]) + abs(c[2]), c[1], c[2]))
    _, dx, dy, nx, ny = cands[0]
    return dx, dy


class _RecEngine(oracle.Engine):
    """Oracle engine that records every wave queue when a wave starts."""

    def __init__(self, seed, difficulty):
        self.waves = []
        super().__init__(seed, difficulty)

    def _start_wave(self, w):
        super()._start_wave(w)
        self.waves.append((w, self.tick, [dict(q) for q in self.queue]))


def _simulate_victory(seed, difficulty, max_ticks=9000):
    e = _RecEngine(seed, difficulty)
    e.start()
    events = []
    cur = {c: False for c in CODES}

    def setk(code, down, tick):
        if cur[code] != down:
            cur[code] = down
            events.append({"tick": tick, "type": "key", "code": code, "down": down})

    while e.phase == "playing" and e.tick < max_ticks:
        dx, dy = _decide(e)
        t = e.tick
        setk("ArrowLeft", dx < 0, t)
        setk("ArrowRight", dx > 0, t)
        setk("ArrowUp", dy < 0, t)
        setk("ArrowDown", dy > 0, t)
        for c in CODES:
            e.key(c, cur[c])
        e.step(1)
    for c in CODES:
        if cur[c]:
            events.append({"tick": e.tick, "type": "key", "code": c, "down": False})
    return e, events


# ------------------------------------------------------------------ replay utils
def run_replay(rep):
    """Reference semantics of sf-replay-v1 (same as verifier/oracle)."""
    eng = oracle.Engine(rep["seed"], rep["difficulty"])
    eng.start()
    idx = {}
    for pos, ev in sorted(enumerate(rep["events"]), key=lambda p: (p[1]["tick"], p[0])):
        idx.setdefault(ev["tick"], []).append(ev)
    checkpoints = set(rep.get("checkpoints", []))
    snaps = {}
    for t in range(rep["final_tick"]):
        for ev in idx.get(t, []):
            if ev["type"] == "key":
                eng.key(ev["code"], bool(ev["down"]))
            elif ev["type"] == "pointer":
                eng.pointer(ev["x"], ev["y"])
        eng.step(1)
        if (t + 1) in checkpoints:
            snaps[t + 1] = eng.snapshot()
    return {"checkpoints": snaps, "final": eng.snapshot()}


def _replay(seed, difficulty, events, final_tick, checkpoints):
    return {
        "format": "sf-replay-v1",
        "seed": seed,
        "difficulty": difficulty,
        "final_tick": final_tick,
        "events": events,
        "checkpoints": checkpoints,
    }


def build_replays():
    # replay-01: keyboard movement + pointer + pause/resume on standard
    ev = [
        {"tick": 0, "type": "key", "code": "ArrowLeft", "down": True},
        {"tick": 40, "type": "key", "code": "ArrowLeft", "down": False},
        {"tick": 40, "type": "key", "code": "ArrowRight", "down": True},
        {"tick": 70, "type": "key", "code": "ArrowRight", "down": False},
        {"tick": 80, "type": "pointer", "x": 300.5, "y": 420.25},
        {"tick": 100, "type": "key", "code": "KeyP", "down": True},
        {"tick": 140, "type": "key", "code": "KeyP", "down": True},
        {"tick": 150, "type": "key", "code": "ArrowUp", "down": True},
        {"tick": 180, "type": "key", "code": "ArrowUp", "down": False},
        {"tick": 200, "type": "pointer", "x": 520, "y": 470},
    ]
    r1 = _replay(20260227, "standard", ev, 300, [60, 120, 180, 240, 300])

    # replay-02: zigzag on expert
    ev = []
    for k in range(12):
        t = k * 30
        code = "ArrowLeft" if k % 2 == 0 else "ArrowRight"
        ev.append({"tick": t, "type": "key", "code": code, "down": True})
        ev.append({"tick": t + 25, "type": "key", "code": code, "down": False})
        if k % 3 == 0:
            ev.append({"tick": t + 5, "type": "key", "code": "ArrowDown", "down": True})
            ev.append({"tick": t + 15, "type": "key", "code": "ArrowDown", "down": False})
    r2 = _replay(20260227, "expert", ev, 360, [90, 180, 270, 360])

    # replay-03: pointer drags + short key burst on casual, other seed
    ev = [
        {"tick": 0, "type": "pointer", "x": 150, "y": 500},
        {"tick": 30, "type": "pointer", "x": 810, "y": 500},
        {"tick": 60, "type": "key", "code": "ArrowUp", "down": True},
        {"tick": 66, "type": "key", "code": "ArrowUp", "down": False},
        {"tick": 120, "type": "pointer", "x": 480, "y": 480},
        {"tick": 121, "type": "key", "code": "KeyD", "down": True},
        {"tick": 141, "type": "key", "code": "KeyD", "down": False},
        {"tick": 200, "type": "pointer", "x": 2000, "y": -50},
    ]
    r3 = _replay(10154, "casual", ev, 600, [60, 120, 200, 400, 600])
    return r1, r2, r3


def build_spawns(recorded_waves):
    waves = []
    for w, start, queue in recorded_waves:
        evs = [{"atTick": q["atTick"], "kind": q["kind"], "x": int(q["x"]) if float(q["x"]).is_integer() else q["x"]}
               for q in queue]
        waves.append({"wave": w, "startTick": start, "events": evs})
    return {
        "format": "sf-spawns-v1",
        "seed": VICTORY_SEED,
        "recordedOn": {"difficulty": VICTORY_DIFFICULTY, "replay": "inputs/replay-victory.json"},
        "totalWaves": oracle.TOTAL_WAVES,
        "note": "Wave composition (kinds, spawn ticks, base x) depends only on the PRNG seed, not on difficulty or player input.",
        "waves": waves,
    }


# ------------------------------------------------------------------ mockups
def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def _png_mockup(kind):
    from PIL import Image, ImageDraw
    W, H = 960, 540
    img = Image.new("RGB", (W, H), (5, 9, 20))
    d = ImageDraw.Draw(img)
    # starfield
    for i in range(70):
        x = (i * 97 + (i * i % 53) * 7) % W
        y = (i * 53) % H
        d.rectangle([x, y, x + 1, y + 1], fill=(90, 110, 150))
    if kind == "hud":
        d.rectangle([20, 16, 940, 78], outline=(56, 214, 255), width=2, fill=(11, 18, 32))
        d.text((36, 30), "STARPORT DEFENSE", font=_font(22), fill=(143, 227, 255))
        labels = [("SCORE", "01250"), ("HP", "3"), ("WAVE", "3/5"), ("COMBO", "7"), ("HIGH", "04500")]
        x = 420
        for lab, val in labels:
            d.rectangle([x, 26, x + 94, 68], outline=(47, 79, 134), width=1, fill=(17, 29, 52))
            d.text((x + 6, 30), lab, font=_font(12), fill=(203, 213, 225))
            d.text((x + 6, 46), val, font=_font(16), fill=(248, 250, 252))
            x += 102
        d.text((36, 100), "WIREFRAME A - HUD BAR (score / hp / wave / combo / high)", font=_font(14), fill=(148, 163, 184))
    elif kind == "battle":
        d.text((24, 14), "WIREFRAME B - BATTLE SCENE (16:9 playfield 960x540)", font=_font(16), fill=(148, 163, 184))
        # player
        px, py = 480, 470
        d.polygon([(px, py - 18), (px + 14, py + 14), (px, py + 8), (px - 14, py + 14)], fill=(232, 244, 255))
        d.rectangle([px - 2, py - 10, px + 2, py + 6], fill=(56, 214, 255))
        # bullets
        for bx, by in [(480, 430), (480, 400), (480, 370)]:
            d.rectangle([bx - 3, by - 9, bx + 3, by + 7], fill=(255, 224, 102))
        # enemies: dart triangle, weaver diamond, splitter hexagon, shard square
        d.polygon([(240, 150 + 16), (240 + 16, 150 - 16), (240, 150 - 7), (240 - 16, 150 - 16)], fill=(255, 93, 115))
        d.polygon([(700, 110), (718, 130), (700, 150), (682, 130)], fill=(179, 136, 255))
        hexpts = [(360 + 20 * math.cos(math.pi / 3 * i + math.pi / 6), 190 + 20 * math.sin(math.pi / 3 * i + math.pi / 6)) for i in range(6)]
        d.polygon(hexpts, fill=(255, 179, 71))
        d.rectangle([590, 230, 610, 250], fill=(255, 138, 101))
        # boss
        d.rounded_rectangle([420, 70, 540, 130], radius=14, fill=(255, 77, 109))
        d.rectangle([400, 54, 560, 62], fill=(42, 15, 24))
        d.rectangle([400, 54, 520, 62], fill=(255, 77, 109))
        # enemy bullets
        for bx, by in [(300, 320), (480, 300), (640, 340)]:
            d.ellipse([bx - 7, by - 7, bx + 7, by + 7], fill=(255, 77, 141))
        # powerups
        d.ellipse([140, 330, 164, 354], fill=(61, 220, 151))
        d.text((146, 334), "S", font=_font(14), fill=(4, 18, 31))
        d.ellipse([800, 380, 824, 404], fill=(77, 184, 255))
        d.text((806, 384), "D", font=_font(14), fill=(4, 18, 31))
        # bottom hint strip
        d.rectangle([0, 506, 960, 540], fill=(11, 18, 32))
        d.text((24, 516), "MOVE: Arrows / WASD    PAUSE: P    RESTART: R    POINTER: drag on canvas", font=_font(14), fill=(148, 163, 184))
    else:  # result
        d.rectangle([0, 0, 960, 540], fill=(3, 7, 18))
        d.rounded_rectangle([230, 110, 730, 430], radius=18, outline=(56, 214, 255), width=2, fill=(8, 14, 30))
        d.text((360, 140), "GAME OVER", font=_font(40), fill=(143, 227, 255))
        d.text((340, 210), "FINAL SCORE: 01250", font=_font(20), fill=(219, 231, 255))
        d.text((340, 244), "HIGH SCORE : 04500", font=_font(20), fill=(219, 231, 255))
        d.rounded_rectangle([300, 300, 420, 344], radius=8, outline=(47, 79, 134), width=1, fill=(18, 32, 58))
        d.text((318, 314), "CASUAL", font=_font(15), fill=(241, 245, 255))
        d.rounded_rectangle([430, 300, 550, 344], radius=8, outline=(56, 214, 255), width=2, fill=(14, 116, 144))
        d.text((440, 314), "STANDARD", font=_font(15), fill=(241, 245, 255))
        d.rounded_rectangle([560, 300, 680, 344], radius=8, outline=(47, 79, 134), width=1, fill=(18, 32, 58))
        d.text((590, 314), "EXPERT", font=_font(15), fill=(241, 245, 255))
        d.rounded_rectangle([390, 366, 570, 410], radius=8, outline=(56, 214, 255), width=2, fill=(8, 145, 178))
        d.text((442, 380), "PLAY AGAIN", font=_font(17), fill=(241, 245, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def _svg_mockup(kind):
    head = ('<svg xmlns="http://www.w3.org/2000/svg" width="960" height="540" viewBox="0 0 960 540" '
            'font-family="Arial, Helvetica, sans-serif">\n'
            '<rect width="960" height="540" fill="#050914"/>\n')
    tail = '</svg>\n'
    if kind == "hud":
        body = ('<rect x="20" y="16" width="920" height="62" rx="10" fill="#0b1220" stroke="#38d6ff" stroke-width="2"/>\n'
                '<text x="36" y="56" fill="#8fe3ff" font-size="22">STARPORT DEFENSE</text>\n'
                '<text x="430" y="44" fill="#cbd5e1" font-size="12">SCORE</text><text x="430" y="66" fill="#f8fafc" font-size="18">01250</text>\n'
                '<text x="540" y="44" fill="#cbd5e1" font-size="12">HP</text><text x="540" y="66" fill="#f8fafc" font-size="18">3</text>\n'
                '<text x="620" y="44" fill="#cbd5e1" font-size="12">WAVE</text><text x="620" y="66" fill="#f8fafc" font-size="18">3/5</text>\n'
                '<text x="710" y="44" fill="#cbd5e1" font-size="12">COMBO</text><text x="710" y="66" fill="#f8fafc" font-size="18">7</text>\n'
                '<text x="800" y="44" fill="#cbd5e1" font-size="12">HIGH</text><text x="800" y="66" fill="#f8fafc" font-size="18">04500</text>\n'
                '<text x="36" y="110" fill="#94a3b8" font-size="14">WIREFRAME A - HUD BAR (score / hp / wave / combo / high)</text>\n')
    elif kind == "battle":
        body = ('<text x="24" y="28" fill="#94a3b8" font-size="16">WIREFRAME B - BATTLE SCENE (16:9 playfield 960x540)</text>\n'
                '<polygon points="480,452 494,484 480,478 466,484" fill="#e8f4ff"/><rect x="478" y="460" width="4" height="16" fill="#38d6ff"/>\n'
                '<rect x="477" y="421" width="6" height="16" fill="#ffe066"/><rect x="477" y="391" width="6" height="16" fill="#ffe066"/>\n'
                '<polygon points="240,166 256,134 240,143 224,134" fill="#ff5d73"/>\n'
                '<polygon points="700,110 718,130 700,150 682,130" fill="#b388ff"/>\n'
                '<polygon points="360,170 377,180 377,200 360,210 343,200 343,180" fill="#ffb347"/>\n'
                '<rect x="590" y="230" width="20" height="20" fill="#ff8a65"/>\n'
                '<rect x="420" y="70" width="120" height="60" rx="14" fill="#ff4d6d"/><rect x="400" y="54" width="160" height="8" fill="#2a0f18"/><rect x="400" y="54" width="120" height="8" fill="#ff4d6d"/>\n'
                '<circle cx="300" cy="320" r="7" fill="#ff4d8d"/><circle cx="480" cy="300" r="7" fill="#ff4d8d"/><circle cx="640" cy="340" r="7" fill="#ff4d8d"/>\n'
                '<circle cx="152" cy="342" r="12" fill="#3ddc97"/><text x="148" y="347" fill="#04121f" font-size="14">S</text>\n'
                '<circle cx="812" cy="392" r="12" fill="#4db8ff"/><text x="808" y="397" fill="#04121f" font-size="14">D</text>\n'
                '<rect x="0" y="506" width="960" height="34" fill="#0b1220"/>\n'
                '<text x="24" y="528" fill="#94a3b8" font-size="14">MOVE: Arrows / WASD    PAUSE: P    RESTART: R    POINTER: drag on canvas</text>\n')
    else:
        body = ('<rect x="0" y="0" width="960" height="540" fill="#030712"/>\n'
                '<rect x="230" y="110" width="500" height="320" rx="18" fill="#080e1e" stroke="#38d6ff" stroke-width="2"/>\n'
                '<text x="360" y="176" fill="#8fe3ff" font-size="40">GAME OVER</text>\n'
                '<text x="340" y="222" fill="#dbe7ff" font-size="20">FINAL SCORE: 01250</text>\n'
                '<text x="340" y="256" fill="#dbe7ff" font-size="20">HIGH SCORE : 04500</text>\n'
                '<rect x="300" y="300" width="120" height="44" rx="8" fill="#12203a" stroke="#2f4f86"/><text x="318" y="328" fill="#f1f5ff" font-size="15">CASUAL</text>\n'
                '<rect x="430" y="300" width="120" height="44" rx="8" fill="#0e7490" stroke="#38d6ff" stroke-width="2"/><text x="440" y="328" fill="#f1f5ff" font-size="15">STANDARD</text>\n'
                '<rect x="560" y="300" width="120" height="44" rx="8" fill="#12203a" stroke="#2f4f86"/><text x="590" y="328" fill="#f1f5ff" font-size="15">EXPERT</text>\n'
                '<rect x="390" y="366" width="180" height="44" rx="8" fill="#0891b2" stroke="#38d6ff" stroke-width="2"/><text x="442" y="394" fill="#f1f5ff" font-size="17">PLAY AGAIN</text>\n')
    return (head + body + tail).encode("utf-8")


# ------------------------------------------------------------------ assembly
def build_all():
    e, ev = _simulate_victory(VICTORY_SEED, VICTORY_DIFFICULTY)
    assert e.phase == "victory", "bot did not win: %s tick %s" % (e.phase, e.tick)
    victory = _replay(VICTORY_SEED, VICTORY_DIFFICULTY, ev, e.tick, [600, 1800, 3600, e.tick])
    r1, r2, r3 = build_replays()
    spawns = build_spawns(e.waves)
    files = {
        "task/data/spawns.json": (json.dumps(spawns, ensure_ascii=False, indent=1) + "\n").encode("utf-8"),
        "task/data/inputs/replay-01.json": (json.dumps(r1, ensure_ascii=False, indent=1) + "\n").encode("utf-8"),
        "task/data/inputs/replay-02.json": (json.dumps(r2, ensure_ascii=False, indent=1) + "\n").encode("utf-8"),
        "task/data/inputs/replay-03.json": (json.dumps(r3, ensure_ascii=False, indent=1) + "\n").encode("utf-8"),
        "task/data/inputs/replay-victory.json": (json.dumps(victory, ensure_ascii=False, indent=1) + "\n").encode("utf-8"),
    }
    for kind in ("hud", "battle", "result"):
        files["task/docs/wireframes/%s.svg" % kind] = _svg_mockup(kind)
        files["task/docs/wireframes/%s.png" % kind] = _png_mockup(kind)
    return files


def main():
    check = "--check" in sys.argv
    files = build_all()
    bad = 0
    for rel, data in sorted(files.items()):
        p = ROOT / rel
        if check:
            ok = p.is_file() and p.read_bytes() == data
            if not ok:
                bad += 1
                print("MISMATCH", rel)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            print("wrote", rel, len(data), "bytes")
    if check:
        print("gen_assets --check:", "OK (%d files)" % len(files) if bad == 0 else "FAILED (%d mismatched)" % bad)
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent verifier for #10154「星港防线 · 太空射击 Visual Coding 网页游戏」.

Groups (56 checks):
  V01-V12  visual / layout / contrast / pixel-content checks (real headless Chrome screenshots + canvas pixels)
  F01-F14  functional UI behaviour (buttons, keyboard, pointer, HUD sync, difficulty select, overlays, high score)
  Q01-Q24  quantitative zero-tolerance comparisons against verifier/goldens.json (independent Python oracle)
  S01-S06  smoke / runtime robustness (console errors, external requests, realtime loop, no-AudioContext, persistence)

All scripted scenarios are executed inside ONE page.evaluate() call (synchronous), starting from an
explicit reset(seed, difficulty), so the realtime requestAnimationFrame loop cannot interleave.
After capturing snapshots the helper either freezes the engine (reset to ready) or pauses it, so no
background ticks leak into the next check.

Usage:
  python verifier/run_verifier.py --target solution/reference --out verifier/report.json
  python verifier/run_verifier.py --target task/starter     --out verifier/starter-report.json
Exit code 0 iff every check passes.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import sys
import threading
import time
import traceback
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import oracle  # noqa: E402

EXPECTED_IDS = (
    ["V%02d" % i for i in range(1, 13)]
    + ["F%02d" % i for i in range(1, 15)]
    + ["Q%02d" % i for i in range(1, 25)]
    + ["S%02d" % i for i in range(1, 7)]
)
GROUP_TITLES = {"V": "视觉", "F": "功能", "Q": "定量", "S": "冒烟"}

CHROME_CANDIDATES = [
    os.environ.get("CHROME_PATH") or "",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def find_chrome():
    for c in CHROME_CANDIDATES:
        if c and os.path.isfile(c):
            return c
    for name in ("chrome", "google-chrome", "chromium", "msedge"):
        p = shutil.which(name)
        if p:
            return p
    return None


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class Server:
    def __init__(self, directory: Path):
        self.directory = str(directory)
        handler = partial(QuietHandler, directory=self.directory)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def origin(self):
        return "http://127.0.0.1:%d" % self.port

    @property
    def url(self):
        return self.origin + "/index.html"

    def close(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass


# ------------------------------------------------------------------ helpers
def snap_diff(js_snap, py_snap, path="snap"):
    """Return None if equal (zero tolerance), else a short description of the first difference."""
    if isinstance(js_snap, dict) and isinstance(py_snap, dict):
        ka, kb = set(js_snap.keys()), set(py_snap.keys())
        if ka != kb:
            return "%s keys differ: extra=%s missing=%s" % (path, sorted(ka - kb), sorted(kb - ka))
        for k in sorted(ka):
            d = snap_diff(js_snap[k], py_snap[k], path + "." + k)
            if d:
                return d
        return None
    if isinstance(js_snap, list) and isinstance(py_snap, list):
        if len(js_snap) != len(py_snap):
            return "%s length %d != %d" % (path, len(js_snap), len(py_snap))
        for i in range(len(js_snap)):
            d = snap_diff(js_snap[i], py_snap[i], "%s[%d]" % (path, i))
            if d:
                return d
        return None
    if isinstance(js_snap, bool) or isinstance(py_snap, bool):
        return None if js_snap is py_snap else "%s: js=%r py=%r" % (path, js_snap, py_snap)
    if isinstance(js_snap, (int, float)) and isinstance(py_snap, (int, float)):
        return None if float(js_snap) == float(py_snap) else "%s: js=%r py=%r" % (path, js_snap, py_snap)
    if js_snap != py_snap:
        return "%s: js=%r py=%r" % (path, js_snap, py_snap)
    return None


OPS_JS = """(arg) => {
  const ops = arg.reset_to ? [['reset', arg.reset_to[0], arg.reset_to[1]]].concat(arg.ops) : arg.ops;
  const shift = arg.reset_to ? 1 : 0;
  const caps = new Set((arg.captures || []).map(c => c + shift));
  const g = window.__game;
  if (!g) return { error: 'window.__game is missing' };
  if (typeof g.reset !== 'function' || typeof g.start !== 'function' || typeof g.step !== 'function'
      || typeof g.snapshot !== 'function' || typeof g.key !== 'function' || typeof g.pointer !== 'function') {
    return { error: 'window.__game API incomplete' };
  }
  const out = [];
  let final = null;
  try {
    for (let i = 0; i < ops.length; i++) {
      const op = ops[i];
      if (op[0] === 'reset') g.reset(op[1], op[2]);
      else if (op[0] === 'start') g.start();
      else if (op[0] === 'step') g.step(op[1]);
      else if (op[0] === 'key') g.key(op[1], !!op[2]);
      else if (op[0] === 'pointer') g.pointer(op[1], op[2]);
      else return { error: 'unknown op ' + op[0] };
      if (caps.has(i)) out.push(g.snapshot());
    }
    final = g.snapshot();
  } catch (e) {
    return { error: 'exception: ' + (e && e.message ? e.message : String(e)) };
  }
  const probes = {};
  const kind = arg.probe || null;
  if (kind) {
    const c = document.getElementById('game-canvas');
    if (!c || !c.getContext) { probes.error = 'no canvas'; }
    else {
      const ctx = c.getContext('2d');
      const W = c.width, H = c.height;
      const region = (x0, y0, x1, y1) => {
        x0 = Math.max(0, Math.round(x0)); y0 = Math.max(0, Math.round(y0));
        x1 = Math.min(W, Math.round(x1)); y1 = Math.min(H, Math.round(y1));
        if (x1 <= x0 || y1 <= y0) return { total: 0, bright: 0, bright140: 0, colors: 0 };
        const d = ctx.getImageData(x0, y0, x1 - x0, y1 - y0).data;
        let bright = 0, b140 = 0, total = 0; const colors = new Set();
        for (let i = 0; i < d.length; i += 4) {
          const r = d[i], gg = d[i + 1], b = d[i + 2];
          const l = 0.2126 * r + 0.7152 * gg + 0.0722 * b;
          total++;
          if (l > 45) bright++;
          if (l >= 140) b140++;
          if (colors.size < 5000) colors.add(((r >> 3) << 10) | ((gg >> 3) << 5) | (b >> 3));
        }
        return { total, bright, bright140: b140, colors: colors.size };
      };
      const s = final;
      if (kind === 'battle') probes.battle = region(0, 0, W, H);
      else if (kind === 'player') { const p = s.player; probes.player = region(p.x - 22, p.y - 22, p.x + 22, p.y + 22); }
      else if (kind === 'enemy') {
        if (s.enemies.length) { const e = s.enemies[0]; const r = (arg.radius && arg.radius[e.kind]) || 16; probes.enemy = region(e.x - r, e.y - r, e.x + r, e.y + r); probes.enemyKind = e.kind; }
        else probes.enemy = null;
      }
      else if (kind === 'bullet') {
        if (s.bullets.length) { const b = s.bullets[0]; probes.bullet = region(b.x - 6, b.y - 12, b.x + 6, b.y + 12); } else probes.bullet = null;
      }
      else if (kind === 'ebullet') {
        if (s.ebullets.length) { const b = s.ebullets[0]; probes.ebullet = region(b.x - 10, b.y - 10, b.x + 10, b.y + 10); } else probes.ebullet = null;
      }
      else if (kind === 'powerup') {
        if (s.powerups.length) { const u = s.powerups[0]; probes.powerup = region(u.x - 15, u.y - 15, u.x + 15, u.y + 15); } else probes.powerup = null;
      }
    }
  }
  const post = arg.post || 'freeze';
  try {
    if (post === 'freeze') g.reset(20260227, 'standard');
    else if (post === 'pause' && final && final.phase === 'playing') g.key('KeyP', true);
  } catch (e) { /* ignore */ }
  return { snaps: out, final: final, probes: probes, error: null };
}"""


def pil_image_stats(path):
    from PIL import Image, ImageStat
    img = Image.open(path).convert("RGB")
    gray = img.convert("L")
    std = ImageStat.Stat(gray).stddev[0]
    small = img.resize((160, 100))
    cols = small.getcolors(maxcolors=20000) or []
    return {"std": round(std, 2), "colors": len(cols), "size": os.path.getsize(path)}


ENEMY_RADIUS = {k: v["r"] for k, v in oracle.ENEMY_STATS.items()}


class Runner:
    def __init__(self, page, url, origin, evidence: Path, goldens):
        self.page = page
        self.url = url
        self.origin = origin
        self.evidence = evidence
        self.goldens = goldens
        self.results = {}
        self.errs = []
        self.reqs = []
        page.on("console", lambda m: self.errs.append("console:" + m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: self.errs.append("pageerror:" + str(e)))
        page.on("requestfailed", lambda r: self.errs.append("requestfailed:" + r.url))
        page.on("request", lambda r: self.reqs.append(r.url))

    def record(self, cid, group, title, ok, detail=""):
        self.results[cid] = {"id": cid, "group": group, "title": title, "ok": bool(ok), "detail": str(detail)[:300]}

    def ops(self, ops, captures=(), reset_to=None, post="freeze", probe=None, radius=None):
        arg = {"ops": ops, "captures": list(captures), "post": post}
        if reset_to is not None:
            arg["reset_to"] = list(reset_to)
        if probe:
            arg["probe"] = probe
            if radius:
                arg["radius"] = radius
        return self.page.evaluate(OPS_JS, arg)

    def snap(self):
        try:
            return self.page.evaluate("() => window.__game ? window.__game.snapshot() : null")
        except Exception:
            return None

    def reload(self, clear_errors=True):
        if clear_errors:
            self.errs.clear()
            self.reqs.clear()
        self.page.goto(self.url, wait_until="load")
        self.page.wait_for_timeout(150)

    @staticmethod
    def prefix_rep(vic, tick):
        r = copy.deepcopy(vic)
        r["final_tick"] = tick
        r["checkpoints"] = [tick]
        return r

    # ================================================================ Q group
    def run_Q(self):
        goldens = self.goldens
        for chk in goldens["checks"]:
            cid = chk["id"]
            title = chk["title"]
            try:
                # 1) goldens.json must equal the live independent oracle (integrity)
                py_snaps, py_final = oracle.run_ops(chk["seed"], chk["difficulty"], chk["ops"], set(chk["captures"]))
                d0 = snap_diff(py_snaps, chk["expected_snaps"], "golden.snaps") or snap_diff(py_final, chk["expected_final"], "golden.final")
                if d0:
                    self.record(cid, "Q", title, False, "goldens.json out of sync with oracle: " + d0)
                    continue
                res = self.ops(chk["ops"], chk["captures"], reset_to=(chk["seed"], chk["difficulty"]), post="freeze")
                if not isinstance(res, dict) or res.get("error"):
                    self.record(cid, "Q", title, False, (res or {}).get("error", "no result"))
                    continue
                diff = snap_diff(res.get("snaps"), py_snaps, "snaps") or snap_diff(res.get("final"), py_final, "final")
                if diff is None and cid == "Q13":
                    s = res["snaps"]
                    if not (s[0] == s[2] and s[0] != s[1]):
                        diff = "repeatability assertion failed (same seed equal=%s, different seed differs=%s)" % (s[0] == s[2], s[0] != s[1])
                if diff is None and cid == "Q20":
                    s = res["final"]
                    if not (s["phase"] == "victory" and s["wave"] == 5 and s["tick"] == 3077 and s["score"] == 14200):
                        diff = "victory summary mismatch: %s" % json.dumps({k: s[k] for k in ("phase", "wave", "tick", "score")})
                if diff:
                    self.record(cid, "Q", title, False, diff)
                else:
                    s = res["final"]
                    self.record(cid, "Q", title, True,
                                "tick=%d phase=%s wave=%d score=%d kills=%d (zero-tolerance match, %d captured)" % (
                                    s["tick"], s["phase"], s["wave"], s["score"], s["kills"], len(py_snaps)))
            except Exception as exc:
                self.record(cid, "Q", title, False, "exception: %s" % str(exc)[:200])

    # ================================================================ V group
    def run_V(self):
        pg = self.page
        title = "画布 960×540 且 16:9 比例"
        try:
            pg.set_viewport_size({"width": 1440, "height": 900})
            self.reload()
            info = pg.evaluate("""() => { const c = document.getElementById('game-canvas'); if (!c) return null;
                const r = c.getBoundingClientRect();
                return {w: c.width, h: c.height, cw: r.width, ch: r.height, top: r.top, left: r.left}; }""")
            ok = bool(info) and info["w"] == 960 and info["h"] == 540 and info["cw"] >= 480 and abs(info["cw"] / max(1.0, info["ch"]) - 16 / 9) <= 0.03
            self.record("V01", "V", title, ok, json.dumps(info))
        except Exception as exc:
            self.record("V01", "V", title, False, "exception: " + str(exc)[:150])

        title = "1440×900 无页面溢出"
        try:
            pg.set_viewport_size({"width": 1440, "height": 900})
            d = pg.evaluate("() => ({sw: document.documentElement.scrollWidth, sh: document.documentElement.scrollHeight, iw: window.innerWidth, ih: window.innerHeight})")
            ok = d["sw"] <= d["iw"] + 1 and d["sh"] <= d["ih"] + 1
            self.record("V02", "V", title, ok, json.dumps(d))
        except Exception as exc:
            self.record("V02", "V", title, False, "exception: " + str(exc)[:150])

        title = "1280×720 无页面溢出且画布完整可见"
        try:
            pg.set_viewport_size({"width": 1280, "height": 720})
            pg.wait_for_timeout(120)
            d = pg.evaluate("""() => { const c = document.getElementById('game-canvas'); const r = c ? c.getBoundingClientRect() : null;
                return {sw: document.documentElement.scrollWidth, sh: document.documentElement.scrollHeight, iw: innerWidth, ih: innerHeight,
                        rect: r ? {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height} : null}; }""")
            rect = d.get("rect")
            ok = (d["sw"] <= d["iw"] + 1 and d["sh"] <= d["ih"] + 1 and rect is not None and rect["l"] >= -1 and rect["t"] >= -1
                  and rect["r"] <= d["iw"] + 1 and rect["b"] <= d["ih"] + 1 and rect["w"] > 500)
            self.record("V03", "V", title, ok, json.dumps(d)[:280])
            pg.screenshot(path=str(self.evidence / "v03-1280x720.png"))
            pg.set_viewport_size({"width": 1440, "height": 900})
            pg.wait_for_timeout(120)
        except Exception as exc:
            self.record("V03", "V", title, False, "exception: " + str(exc)[:150])

        title = "HUD 5 项（得分/生命/波次/连击/最高分）可见"
        try:
            pg.set_viewport_size({"width": 1440, "height": 900})
            self.reload()
            d = pg.evaluate("""() => { const ids = ['hud-score','hud-hp','hud-wave','hud-combo','hud-high']; const out = {};
                for (const id of ids) { const el = document.getElementById(id); if (!el) { out[id] = null; continue; }
                  const r = el.getBoundingClientRect(); out[id] = {w: r.width, h: r.height, t: r.top, l: r.left, txt: el.textContent,
                    vis: getComputedStyle(el).visibility !== 'hidden' && getComputedStyle(el).display !== 'none'}; }
                return out; }""")
            ok = all(d.get(k) and d[k]["w"] > 0 and d[k]["h"] > 0 and d[k]["txt"].strip() != "" and d[k]["vis"] and d[k]["t"] >= 0 and d[k]["l"] >= 0 for k in ["hud-score", "hud-hp", "hud-wave", "hud-combo", "hud-high"])
            self.record("V04", "V", title, ok, json.dumps(d, ensure_ascii=False)[:280])
        except Exception as exc:
            self.record("V04", "V", title, False, "exception: " + str(exc)[:150])

        title = "HUD/标题文本对比度 ≥ 4.5:1"
        try:
            d = pg.evaluate("""() => {
                function parseColor(s) { const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const p = m[1].split(',').map(x => parseFloat(x)); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; }
                function lumc(c) { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); }
                function bgOf(el) { let e = el; while (e) { const c = parseColor(getComputedStyle(e).backgroundColor); if (c && c.a > 0.5) return c; e = e.parentElement; } return {r: 3, g: 5, b: 12, a: 1}; }
                function contrast(el) { const fg = parseColor(getComputedStyle(el).color); const bg = bgOf(el); const L1 = lumc(fg), L2 = lumc(bg); const hi = Math.max(L1, L2), lo = Math.min(L1, L2); return (hi + 0.05) / (lo + 0.05); }
                const sels = ['.hud-label', '.hud-value', '#game-title', '#overlay-text'];
                const out = {};
                for (const s of sels) { const el = document.querySelector(s); out[s] = el ? Math.round(contrast(el) * 100) / 100 : null; }
                return out; }""")
            ok = all(d.get(s) is not None and d[s] >= 4.5 for s in [".hud-label", ".hud-value", "#game-title", "#overlay-text"])
            self.record("V05", "V", title, ok, json.dumps(d))
        except Exception as exc:
            self.record("V05", "V", title, False, "exception: " + str(exc)[:150])

        title = "初始界面（就绪态）截图非纯色且标题/开始按钮可见"
        try:
            self.reload()
            d = pg.evaluate("""() => { const t = document.getElementById('overlay-title'), b = document.getElementById('btn-start'), o = document.getElementById('overlay');
                const vis = el => { if (!el) return false; const r = el.getBoundingClientRect(); const cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.display !== 'none' && cs.visibility !== 'hidden'; };
                return {title: t ? t.textContent : null, titleVis: vis(t), btnVis: vis(b), btnText: b ? b.textContent : null, overlayVis: vis(o)}; }""")
            shot = self.evidence / "v06-ready-1440.png"
            pg.screenshot(path=str(shot))
            st = pil_image_stats(str(shot))
            ok = d.get("titleVis") and "星港防线" in (d.get("title") or "") and d.get("btnVis") and d.get("overlayVis") and st["std"] > 5 and st["colors"] > 15
            self.record("V06", "V", title, ok, "dom=%s shot=%s" % (json.dumps(d, ensure_ascii=False)[:150], st))
        except Exception as exc:
            self.record("V06", "V", title, False, "exception: " + str(exc)[:150])

        title = "战斗画面像素统计：非背景像素 ≥ 0.4% 且颜色 ≥ 12 种"
        try:
            res = self.ops([["start"], ["step", 200]], [], reset_to=(20260227, "standard"), post="none", probe="battle")
            pr = (res.get("probes") or {}).get("battle") or {}
            frac = pr.get("bright", 0) / max(1, pr.get("total", 1))
            pg.screenshot(path=str(self.evidence / "v07-battle-1440.png"))
            pg.evaluate("() => window.__game && window.__game.reset(20260227, 'standard')")
            ok = frac >= 0.004 and pr.get("colors", 0) >= 12
            self.record("V07", "V", title, ok, "bright=%.4f colors=%d" % (frac, pr.get("colors", 0)))
        except Exception as exc:
            self.record("V07", "V", title, False, "exception: " + str(exc)[:150])

        title = "玩家飞船绘制在 (player.x, player.y)"
        try:
            res = self.ops([["start"], ["step", 200]], [], reset_to=(20260227, "standard"), probe="player")
            pr = (res.get("probes") or {}).get("player") or {}
            ok = pr.get("bright140", 0) >= 8
            self.record("V08", "V", title, ok, "bright140=%s bright=%s" % (pr.get("bright140"), pr.get("bright")))
        except Exception as exc:
            self.record("V08", "V", title, False, "exception: " + str(exc)[:150])

        title = "敌机绘制在敌人位置（包围盒非空）"
        try:
            res = self.ops([["start"], ["step", 200]], [], reset_to=(20260227, "standard"), probe="enemy", radius=ENEMY_RADIUS)
            pr = (res.get("probes") or {}).get("enemy") or {}
            frac = pr.get("bright", 0) / max(1, pr.get("total", 1))
            ok = pr.get("total", 0) > 0 and frac >= 0.02 and pr.get("colors", 0) >= 2
            self.record("V09", "V", title, ok, "kind=%s frac=%.3f colors=%s" % ((res.get("probes") or {}).get("enemyKind"), frac, pr.get("colors")))
        except Exception as exc:
            self.record("V09", "V", title, False, "exception: " + str(exc)[:150])

        title = "子弹 / 敌弹 / 道具在画布上可见"
        try:
            vic = self.goldens["replay_victory"]
            r1 = self.ops(oracle.replay_to_ops(self.prefix_rep(vic, 600))[0], [], reset_to=(vic["seed"], vic["difficulty"]), probe="bullet")
            r2 = self.ops(oracle.replay_to_ops(self.prefix_rep(vic, 2720))[0], [], reset_to=(vic["seed"], vic["difficulty"]), probe="ebullet")
            r3 = self.ops(oracle.replay_to_ops(self.prefix_rep(vic, 470))[0], [], reset_to=(vic["seed"], vic["difficulty"]), probe="powerup")
            pb = (r1.get("probes") or {}).get("bullet") or {}
            pe = (r2.get("probes") or {}).get("ebullet") or {}
            pp = (r3.get("probes") or {}).get("powerup") or {}
            ok = pb.get("bright140", 0) >= 4 and pe.get("bright140", 0) >= 6 and pp.get("bright", 0) >= 10
            self.record("V10", "V", title, ok, "bullet=%s ebullet=%s powerup=%s" % (pb.get("bright140"), pe.get("bright140"), pp.get("bright")))
        except Exception as exc:
            self.record("V10", "V", title, False, "exception: " + str(exc)[:150])

        title = "1280×720 下 HUD 可见、无溢出且画布完整"
        try:
            pg.set_viewport_size({"width": 1280, "height": 720})
            pg.wait_for_timeout(120)
            d = pg.evaluate("""() => { const c = document.getElementById('game-canvas'); const r = c.getBoundingClientRect();
                const hs = document.getElementById('hud-score'); const hr = hs ? hs.getBoundingClientRect() : null;
                return {sw: document.documentElement.scrollWidth, iw: innerWidth, sh: document.documentElement.scrollHeight, ih: innerHeight,
                        canvasInside: r.left >= -1 && r.top >= -1 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1,
                        hudVis: !!hr && hr.width > 0 && hr.height > 0 && hr.top >= 0 && hr.bottom <= innerHeight}; }""")
            ok = d["sw"] <= d["iw"] + 1 and d["sh"] <= d["ih"] + 1 and d["canvasInside"] and d["hudVis"]
            self.record("V11", "V", title, ok, json.dumps(d))
            pg.set_viewport_size({"width": 1440, "height": 900})
            pg.wait_for_timeout(120)
        except Exception as exc:
            self.record("V11", "V", title, False, "exception: " + str(exc)[:150])

        title = "中文 HUD 标签存在且截图证据非空"
        try:
            body = pg.evaluate("() => document.body ? document.body.innerText : ''")
            labels = ["得分", "生命", "波次", "连击"]
            have = all(l in body for l in labels)
            files = [self.evidence / "v06-ready-1440.png", self.evidence / "v07-battle-1440.png"]
            stats = [pil_image_stats(str(f)) for f in files if f.is_file()]
            ok = have and len(stats) == 2 and all(s["std"] > 5 and s["size"] > 5000 for s in stats)
            self.record("V12", "V", title, ok, "labels=%s stats=%s" % (have, stats))
        except Exception as exc:
            self.record("V12", "V", title, False, "exception: " + str(exc)[:150])

    # ================================================================ F group
    def run_F(self):
        pg = self.page
        pg.set_viewport_size({"width": 1440, "height": 900})

        title = "页面加载：标题含「星港防线」且 canvas/__game 就绪"
        try:
            self.reload()
            d = pg.evaluate("() => ({title: document.title, canvas: !!document.getElementById('game-canvas'), game: typeof window.__game})")
            ok = "星港防线" in d["title"] and d["canvas"] and d["game"] == "object"
            self.record("F01", "F", title, ok, json.dumps(d, ensure_ascii=False))
        except Exception as exc:
            self.record("F01", "F", title, False, "exception: " + str(exc)[:150])

        title = "window.__game 六方法齐全，reset 返回初始快照"
        try:
            d = pg.evaluate("""() => { const g = window.__game; if (!g) return {missing: 'all'};
                const need = ['reset','start','step','snapshot','key','pointer']; const types = {};
                for (const k of need) types[k] = typeof g[k];
                let r = null; try { r = g.reset(20260227, 'standard'); } catch (e) { r = {err: String(e)}; }
                return {types, ret: r ? {tick: r.tick, phase: r.phase, hp: r.player && r.player.hp} : null}; }""")
            ok = all(d.get("types", {}).get(k) == "function" for k in ["reset", "start", "step", "snapshot", "key", "pointer"]) and (d.get("ret") or {}).get("tick") == 0 and (d.get("ret") or {}).get("phase") == "ready"
            self.record("F02", "F", title, ok, json.dumps(d, ensure_ascii=False)[:250])
        except Exception as exc:
            self.record("F02", "F", title, False, "exception: " + str(exc)[:150])

        title = "reset 初始状态：三档生命 5/3/2，玩家 (480,480)"
        try:
            d = pg.evaluate("""() => { const g = window.__game; const out = {};
                for (const diff of ['casual','standard','expert']) { const s = g.reset(20260227, diff); out[diff] = {hp: s.player.hp, maxHp: s.player.maxHp, x: s.player.x, y: s.player.y, wave: s.wave, phase: s.phase, spread: s.player.spread, shield: s.player.shield}; }
                return out; }""")
            ok = (d.get("casual", {}).get("hp") == 5 and d.get("standard", {}).get("hp") == 3 and d.get("expert", {}).get("hp") == 2
                  and all(d[k]["x"] == 480 and d[k]["y"] == 480 and d[k]["wave"] == 0 and d[k]["phase"] == "ready" for k in d))
            self.record("F03", "F", title, ok, json.dumps(d)[:250])
        except Exception as exc:
            self.record("F03", "F", title, False, "exception: " + str(exc)[:150])

        title = "点击「开始游戏」启动并隐藏遮罩，实时主循环推进"
        try:
            self.reload()
            pg.click("#btn-start")
            pg.wait_for_timeout(350)
            d = pg.evaluate("""() => { const g = window.__game; const s = g.snapshot(); const o = document.getElementById('overlay');
                return {phase: s.phase, tick: s.tick, overlayHidden: !o || getComputedStyle(o).display === 'none' || o.classList.contains('hidden')}; }""")
            ok = d["phase"] == "playing" and d["tick"] >= 3 and d["overlayHidden"]
            self.record("F04", "F", title, ok, json.dumps(d))
        except Exception as exc:
            self.record("F04", "F", title, False, "exception: " + str(exc)[:150])

        title = "「暂停」按钮：文案 暂停/继续 切换，暂停期间 tick 冻结"
        try:
            pg.click("#btn-pause")
            pg.wait_for_timeout(60)
            d1 = pg.evaluate("() => ({phase: window.__game.snapshot().phase, tick: window.__game.snapshot().tick, txt: document.getElementById('btn-pause').textContent})")
            pg.wait_for_timeout(250)
            d2 = pg.evaluate("() => ({phase: window.__game.snapshot().phase, tick: window.__game.snapshot().tick})")
            pg.click("#btn-pause")
            pg.wait_for_timeout(120)
            d3 = pg.evaluate("() => ({phase: window.__game.snapshot().phase, tick: window.__game.snapshot().tick, txt: document.getElementById('btn-pause').textContent})")
            ok = d1["phase"] == "paused" and "继续" in d1["txt"] and d2["tick"] == d1["tick"] and d3["phase"] == "playing" and "暂停" in d3["txt"]
            self.record("F05", "F", title, ok, "d1=%s d2=%s d3=%s" % (json.dumps(d1, ensure_ascii=False), json.dumps(d2, ensure_ascii=False), json.dumps(d3, ensure_ascii=False)))
        except Exception as exc:
            self.record("F05", "F", title, False, "exception: " + str(exc)[:150])

        title = "真实键盘方向键移动飞船（实时循环）"
        try:
            pg.evaluate("() => { window.__game.reset(20260227, 'standard'); window.__game.start(); }")
            pg.wait_for_timeout(80)
            x0 = pg.evaluate("() => window.__game.snapshot().player.x")
            pg.keyboard.down("ArrowLeft")
            pg.wait_for_timeout(300)
            pg.keyboard.up("ArrowLeft")
            x1 = pg.evaluate("() => window.__game.snapshot().player.x")
            pg.keyboard.down("ArrowRight")
            pg.wait_for_timeout(200)
            pg.keyboard.up("ArrowRight")
            x2 = pg.evaluate("() => window.__game.snapshot().player.x")
            ok = x1 < x0 - 5 and x2 > x1 + 5
            self.record("F06", "F", title, ok, "x0=%.1f x1=%.1f x2=%.1f" % (x0, x1, x2))
        except Exception as exc:
            self.record("F06", "F", title, False, "exception: " + str(exc)[:150])

        title = "鼠标/触控拖动映射到画布逻辑坐标"
        try:
            pg.evaluate("() => { window.__game.reset(20260227, 'standard'); window.__game.start(); }")
            pg.wait_for_timeout(60)
            rect = pg.evaluate("() => { const r = document.getElementById('game-canvas').getBoundingClientRect(); return {l: r.left, t: r.top, w: r.width, h: r.height}; }")
            tx, ty = rect["l"] + rect["w"] * 0.25, rect["t"] + rect["h"] * 0.25
            pg.mouse.move(rect["l"] + rect["w"] * 0.8, rect["t"] + rect["h"] * 0.8)
            pg.mouse.down()
            pg.mouse.move(tx, ty, steps=4)
            pg.mouse.up()
            pg.wait_for_timeout(60)
            p = pg.evaluate("() => window.__game.snapshot().player")
            ok = abs(p["x"] - 240) <= 8 and abs(p["y"] - 135) <= 8
            self.record("F07", "F", title, ok, "player=(%.1f, %.1f) expected≈(240,135)" % (p["x"], p["y"]))
        except Exception as exc:
            self.record("F07", "F", title, False, "exception: " + str(exc)[:150])

        title = "HUD 与引擎同步（600 tick：得分 800 / 连击 6 / 波次 2/5 / 生命 5）"
        try:
            vic = self.goldens["replay_victory"]
            ops = oracle.replay_to_ops(self.prefix_rep(vic, 600))[0]
            res = self.ops(ops, [], reset_to=(vic["seed"], vic["difficulty"]), post="pause")
            s = res.get("final") or {}
            d = pg.evaluate("""() => ({score: document.getElementById('hud-score').textContent, hp: document.getElementById('hud-hp').textContent,
                wave: document.getElementById('hud-wave').textContent, combo: document.getElementById('hud-combo').textContent})""")
            ok = (d["score"] == str(s.get("score")) and d["combo"] == str(s.get("combo")) and d["wave"] == "%d/5" % s.get("wave", 0)
                  and d["hp"] == str((s.get("player") or {}).get("hp")) and s.get("score") == 800 and s.get("combo") == 6)
            self.record("F08", "F", title, ok, "dom=%s snap.score=%s combo=%s wave=%s hp=%s" % (json.dumps(d), s.get("score"), s.get("combo"), s.get("wave"), (s.get("player") or {}).get("hp")))
        except Exception as exc:
            self.record("F08", "F", title, False, "exception: " + str(exc)[:150])

        title = "难度选择：选项含 休闲/标准/专家，选 expert 开局 hp=2"
        try:
            self.reload()
            opts = pg.evaluate("() => Array.from(document.querySelectorAll('#difficulty-select option')).map(o => [o.value, o.textContent])")
            pg.select_option("#difficulty-select", "expert")
            pg.click("#btn-start")
            pg.wait_for_timeout(150)
            s = pg.evaluate("() => { const s = window.__game.snapshot(); window.__game.pause(); return s; }")
            texts = "".join(o[1] for o in opts)
            ok = ("休闲" in texts and "标准" in texts and "专家" in texts and s.get("difficulty") == "expert" and (s.get("player") or {}).get("hp") == 2 and s.get("phase") == "playing")
            self.record("F09", "F", title, ok, "opts=%s snap.diff=%s hp=%s phase=%s" % (json.dumps(opts, ensure_ascii=False), s.get("difficulty"), (s.get("player") or {}).get("hp"), s.get("phase")))
        except Exception as exc:
            self.record("F09", "F", title, False, "exception: " + str(exc)[:150])

        title = "最高分写入 localStorage(sf_highscore) 并显示 #hud-high"
        try:
            self.reload()
            pg.evaluate("() => localStorage.removeItem('sf_highscore')")
            self.reload()  # reload AFTER clearing so the page starts with high score 0
            vic = self.goldens["replay_victory"]
            ops = oracle.replay_to_ops(self.prefix_rep(vic, 600))[0]
            res = self.ops(ops, [], reset_to=(vic["seed"], vic["difficulty"]), post="freeze")
            s = res.get("final") or {}
            d = pg.evaluate("() => ({ls: localStorage.getItem('sf_highscore'), high: document.getElementById('hud-high').textContent, sc: document.getElementById('hud-score').textContent})")
            ok = s.get("score", 0) > 0 and d["ls"] == str(s.get("score")) and d["high"] == str(s.get("score"))
            self.record("F10", "F", title, ok, "snap.score=%s " % s.get("score") + json.dumps(d))
        except Exception as exc:
            self.record("F10", "F", title, False, "exception: " + str(exc)[:150])

        title = "游戏结束：遮罩显示且标题含「结束」、正文含最终得分"
        try:
            res = self.ops([["start"], ["step", 3315]], [], reset_to=(20260227, "standard"), post="none")
            s = res.get("final") or {}
            d = pg.evaluate("""() => { const o = document.getElementById('overlay'); const t = document.getElementById('overlay-title'); const x = document.getElementById('overlay-text');
                const vis = o && getComputedStyle(o).display !== 'none' && !o.classList.contains('hidden');
                return {vis, title: t ? t.textContent : '', text: x ? x.textContent : ''}; }""")
            ok = s.get("phase") == "gameover" and d["vis"] and "结束" in d["title"] and "550" in d["text"]
            self.record("F11", "F", title, ok, "phase=%s overlay=%s title=%s text=%s" % (s.get("phase"), d["vis"], d["title"], d["text"][:90]))
        except Exception as exc:
            self.record("F11", "F", title, False, "exception: " + str(exc)[:150])

        title = "KeyR 从游戏结束重开：phase=playing, tick 复位, score=0"
        try:
            d = pg.evaluate("""() => { const g = window.__game; const out = {};
                try { g.key('KeyR', true); } catch (e) { out.err = String(e); }
                const s1 = g.snapshot(); out.s1 = {phase: s1.phase, tick: s1.tick, score: s1.score, wave: s1.wave};
                g.step(5); const s2 = g.snapshot(); out.s2tick = s2.tick;
                try { g.pause(); } catch (e) {}
                return out; }""")
            s1 = d.get("s1") or {}
            ok = s1.get("phase") == "playing" and s1.get("tick") == 0 and s1.get("score") == 0 and s1.get("wave") == 1 and d.get("s2tick") == 5
            self.record("F12", "F", title, ok, "s1=%s s2.tick=%s" % (json.dumps(s1), d.get("s2tick")))
        except Exception as exc:
            self.record("F12", "F", title, False, "exception: " + str(exc)[:150])

        title = "完整通关回放：phase=victory，胜利遮罩含「胜利」，HUD 得分=14200"
        try:
            vic = self.goldens["replay_victory"]
            ops = oracle.replay_to_ops(vic)[0]
            res = self.ops(ops, [], reset_to=(vic["seed"], vic["difficulty"]), post="none")
            s = res.get("final") or {}
            d = pg.evaluate("""() => { const o = document.getElementById('overlay'); const t = document.getElementById('overlay-title'); const sc = document.getElementById('hud-score');
                const vis = o && getComputedStyle(o).display !== 'none' && !o.classList.contains('hidden');
                return {vis, title: t ? t.textContent : '', score: sc ? sc.textContent : ''}; }""")
            ok = s.get("phase") == "victory" and d["vis"] and "胜利" in d["title"] and d["score"] == "14200"
            self.record("F13", "F", title, ok, "phase=%s overlay=%s title=%s hud=%s" % (s.get("phase"), d["vis"], d["title"], d["score"]))
        except Exception as exc:
            self.record("F13", "F", title, False, "exception: " + str(exc)[:150])

        title = "实时主循环：点击开始 500ms 后 tick 在 15–45，HUD 同步"
        try:
            self.reload()
            pg.click("#btn-start")
            pg.wait_for_timeout(500)
            d = pg.evaluate("""() => { const s = window.__game.snapshot(); const out = {tick: s.tick, phase: s.phase, domScore: document.getElementById('hud-score').textContent,
                domWave: document.getElementById('hud-wave').textContent, score: s.score, wave: s.wave};
                window.__game.key('KeyP', true); return out; }""")
            ok = d["phase"] == "playing" and 15 <= d["tick"] <= 45 and d["domScore"] == str(d["score"]) and d["domWave"] == "%d/5" % d["wave"]
            self.record("F14", "F", title, ok, json.dumps(d))
        except Exception as exc:
            self.record("F14", "F", title, False, "exception: " + str(exc)[:150])

    # ================================================================ S group
    def run_S(self):
        pg = self.page
        pg.set_viewport_size({"width": 1440, "height": 900})

        title = "首次加载零 console 错误 / 零 pageerror / 零失败请求"
        try:
            self.reload()
            pg.wait_for_timeout(250)
            d = pg.evaluate("() => ({game: typeof window.__game, canvas: !!document.getElementById('game-canvas')})")
            errs = [e for e in self.errs if not ("favicon" in e)]
            ok = len(errs) == 0 and d["game"] == "object"
            self.record("S01", "S", title, ok, "errs=%s dom=%s" % (json.dumps(errs[:3], ensure_ascii=False)[:200], json.dumps(d)))
        except Exception as exc:
            self.record("S01", "S", title, False, "exception: " + str(exc)[:150])

        title = "无外部网络请求（全部同源本机静态文件）"
        try:
            ext = [u for u in self.reqs if not (u.startswith(self.origin) or u.startswith("data:") or u.startswith("blob:"))]
            ok = len(ext) == 0 and len(self.reqs) > 0
            self.record("S02", "S", title, ok, "requests=%d external=%s" % (len(self.reqs), json.dumps(ext[:3])))
        except Exception as exc:
            self.record("S02", "S", title, False, "exception: " + str(exc)[:150])

        title = "实时运行 600ms 截图证据 + tick 推进 + 零错误"
        try:
            self.reload()
            pg.click("#btn-start")
            pg.wait_for_timeout(600)
            d = pg.evaluate("() => { const s = window.__game.snapshot(); return {tick: s.tick, phase: s.phase}; }")
            shot = self.evidence / "s03-realtime-1440.png"
            pg.screenshot(path=str(shot))
            st = pil_image_stats(str(shot))
            errs = [e for e in self.errs if not ("favicon" in e)]
            ok = 12 <= d["tick"] <= 70 and d["phase"] == "playing" and len(errs) == 0 and st["std"] > 5
            self.record("S03", "S", title, ok, "tick=%s errors=%d shot=%s" % (d["tick"], len(errs), st))
        except Exception as exc:
            self.record("S03", "S", title, False, "exception: " + str(exc)[:150])

        title = "AudioContext 不可用时仍可运行（音效全保护）"
        try:
            ctx2 = pg.context.browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
            ctx2.add_init_script("try { Object.defineProperty(window, 'AudioContext', {value: undefined, configurable: true}); Object.defineProperty(window, 'webkitAudioContext', {value: undefined, configurable: true}); } catch (e) {}")
            ctx2.set_default_timeout(4000)
            p2 = ctx2.new_page()
            errs2 = []
            p2.on("pageerror", lambda e: errs2.append(str(e)))
            p2.on("console", lambda m: errs2.append(m.text) if m.type == "error" else None)
            p2.goto(self.url, wait_until="load")
            p2.wait_for_timeout(150)
            p2.click("#btn-start")
            p2.wait_for_timeout(300)
            p2.keyboard.down("ArrowLeft")
            p2.wait_for_timeout(120)
            p2.keyboard.up("ArrowLeft")
            s = p2.evaluate("() => window.__game ? window.__game.snapshot() : null")
            ok = s is not None and s["phase"] == "playing" and s["tick"] >= 3 and len(errs2) == 0
            self.record("S04", "S", title, ok, "tick=%s errs=%s" % ((s or {}).get("tick"), json.dumps(errs2[:2], ensure_ascii=False)[:160]))
            ctx2.close()
        except Exception as exc:
            self.record("S04", "S", title, False, "exception: " + str(exc)[:150])

        title = "最高分跨页面刷新持久保留（localStorage）"
        try:
            pg.goto(self.url, wait_until="load")
            pg.wait_for_timeout(150)
            pg.evaluate("() => localStorage.removeItem('sf_highscore')")
            pg.goto(self.url, wait_until="load")
            pg.wait_for_timeout(150)
            vic = self.goldens["replay_victory"]
            ops = oracle.replay_to_ops(self.prefix_rep(vic, 600))[0]
            res = self.ops(ops, [], reset_to=(vic["seed"], vic["difficulty"]), post="freeze")
            s = res.get("final") or {}
            pg.goto(self.url, wait_until="load")
            pg.wait_for_timeout(200)
            d = pg.evaluate("() => ({ls: localStorage.getItem('sf_highscore'), high: document.getElementById('hud-high').textContent, score: document.getElementById('hud-score').textContent})")
            ok = s.get("score") == 800 and d["ls"] == "800" and d["high"] == "800" and d["score"] == "0"
            self.record("S05", "S", title, ok, json.dumps(d))
        except Exception as exc:
            self.record("S05", "S", title, False, "exception: " + str(exc)[:150])

        title = "暂停期间实时循环停止（300ms 内 tick 不变）"
        try:
            self.reload()
            pg.click("#btn-start")
            pg.wait_for_timeout(250)
            pg.click("#btn-pause")
            pg.wait_for_timeout(60)
            t1 = pg.evaluate("() => window.__game.snapshot().tick")
            ph1 = pg.evaluate("() => window.__game.snapshot().phase")
            pg.wait_for_timeout(300)
            t2 = pg.evaluate("() => window.__game.snapshot().tick")
            ok = ph1 == "paused" and t1 == t2 and t1 > 0
            self.record("S06", "S", title, ok, "phase=%s t1=%s t2=%s" % (ph1, t1, t2))
        except Exception as exc:
            self.record("S06", "S", title, False, "exception: " + str(exc)[:150])


def ensure_all(runner: Runner):
    for cid in EXPECTED_IDS:
        if cid not in runner.results:
            grp = cid[0]
            runner.results[cid] = {"id": cid, "group": grp, "title": "(not executed)", "ok": False, "detail": "check did not run"}


def build_report(target, results, elapsed):
    checks = [results[cid] for cid in EXPECTED_IDS]
    passed = sum(1 for c in checks if c["ok"])
    groups = {}
    for g in ("V", "F", "Q", "S"):
        gc = [c for c in checks if c["group"] == g]
        groups[g] = {"title": GROUP_TITLES[g], "passed": sum(1 for c in gc if c["ok"]), "total": len(gc)}
    return {
        "format": "sf-verifier-report-v1",
        "target": str(target),
        "task": "10154 星港防线 · 太空射击 Visual Coding 网页游戏",
        "summary": {
            "total": len(checks), "passed": passed, "failed": len(checks) - passed,
            "overall": "PASS" if passed == len(checks) else "FAIL",
            "groups": groups, "elapsed_seconds": round(elapsed, 1),
        },
        "checks": checks,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=str(HERE.parent / "solution" / "reference"))
    ap.add_argument("--out", default="")
    ap.add_argument("--evidence", default=str(HERE / "evidence"))
    ap.add_argument("--goldens", default=str(HERE / "goldens.json"))
    args = ap.parse_args()

    target = Path(args.target).resolve()
    if not (target / "index.html").is_file():
        print("ERROR: target has no index.html:", target)
        sys.exit(2)
    goldens = json.loads(Path(args.goldens).read_text(encoding="utf-8"))
    vic_path = HERE.parent / "task" / "data" / "inputs" / "replay-victory.json"
    goldens["replay_victory"] = json.loads(vic_path.read_text(encoding="utf-8"))
    evidence = Path(args.evidence)
    evidence.mkdir(parents=True, exist_ok=True)

    chrome = find_chrome()
    if not chrome:
        print("ERROR: no Chrome/Edge executable found (set CHROME_PATH)")
        sys.exit(2)

    server = Server(target)
    t0 = time.time()
    runner = None
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=chrome, headless=True,
                                         args=["--no-sandbox", "--disable-dev-shm-usage", "--hide-scrollbars", "--mute-audio"])
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
            ctx.set_default_timeout(4000)
            page = ctx.new_page()
            page.goto(server.url, wait_until="load")
            page.wait_for_timeout(200)
            runner = Runner(page, server.url, server.origin, evidence, goldens)
            for name, fn in (("Q", runner.run_Q), ("V", runner.run_V), ("F", runner.run_F), ("S", runner.run_S)):
                try:
                    fn()
                except Exception:
                    traceback.print_exc()
            ensure_all(runner)
            browser.close()
    finally:
        server.close()

    if runner is None:
        print("ERROR: runner failed to start")
        sys.exit(2)
    report = build_report(target, runner.results, time.time() - t0)
    if args.out:
        out = Path(args.out)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    s = report["summary"]
    print("target: %s" % target)
    for c in report["checks"]:
        mark = "PASS" if c["ok"] else "FAIL"
        print("  %s %s %s | %s" % (mark, c["id"], c["title"], c["detail"][:140]))
    for g in ("V", "F", "Q", "S"):
        gg = s["groups"][g]
        print("group %s: %d/%d" % (g, gg["passed"], gg["total"]))
    print("SUMMARY: %d/%d PASS -> %s (%.1fs)" % (s["passed"], s["total"], s["overall"], s["elapsed_seconds"]))
    sys.exit(0 if s["overall"] == "PASS" else 1)


if __name__ == "__main__":
    main()

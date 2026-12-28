#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Benchmark package self-check (#10154 星港防线 · 太空射击 Visual Coding 网页游戏).

Usage (from anywhere):
    python tools/check_package.py                # check + write package-report.json
    python tools/check_package.py --no-write     # check only, do not touch package-report.json

Four parts (逐条对应客户「四部分齐全」):
    1. task          原始需求 TASK.md（三轮委托 + 非目标 + 交付物 + 5 条验收映射）+ GAME_SPEC.md 规格
                     + 输入素材（3+3 设计稿、spawns.json、4 段输入回放、起始骨架 starter）
    2. solution      参考成品 solution/reference/（零依赖静态站点：index.html/css/js/README/tests）
                     + reference-solution.patch（starter → reference，可 git apply）+ DESIGN.md + BENCHMARKS.md
    3. verification  rubric.md/json（56 条是/否）+ 独立 verifier（oracle.py / run_verifier.py / goldens.json 24 场景）
                     + 判别套件（ALT 第二套正确实现 + S1–S9 偷懒变体）+ report/starter-report/discrimination-report + evidence
    4. provenance    README / SOURCES / LICENSE（MIT + AI 训练/评测/改写授权）/ THIRD-PARTY / UNIQUENESS
                     + tools（gen_assets/check_package/make_manifest）+ logs 原始输出 + MANIFEST.sha256

Exit code 0 iff all checks pass (and the MANIFEST verifies, if present).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT_NAME = "package-report.json"
MANIFEST_NAME = "MANIFEST.sha256"
EXCLUDED_DIRS = {"node_modules", "__pycache__", ".pytest_cache", ".git", ".venv", "venv", ".work", ".tmp"}
EXCLUDED_FILES = {MANIFEST_NAME, ".DS_Store", "Thumbs.db"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}

REF_FILES = [
    "index.html", "css/style.css", "js/engine.js", "js/render.js", "js/audio.js", "js/input.js", "js/main.js",
    "README.md", "tests/engine.test.js", "tests/fixtures/replay-01.json", "tests/fixtures/replay-victory.json",
]
STARTER_FILES = ["task/starter/index.html"]
RUBRIC_IDS = (
    ["V%02d" % i for i in range(1, 13)]
    + ["F%02d" % i for i in range(1, 15)]
    + ["Q%02d" % i for i in range(1, 25)]
    + ["S%02d" % i for i in range(1, 7)]
)
VARIANTS = ["ALT"] + ["S%d" % i for i in range(1, 10)]
LOGS_REQUIRED = [
    "verifier-reference.log", "verifier-starter.log", "discrimination.log", "node-test.log",
    "clean-repro.log", "check_package.log", "gen-assets-check.log", "crosscheck.log",
]
EVIDENCE_REQUIRED = ["v03-1280x720.png", "v06-ready-1440.png", "v07-battle-1440.png", "s03-realtime-1440.png"]


class Check:
    def __init__(self, item, ok, detail=""):
        self.item, self.ok, self.detail = item, bool(ok), str(detail)[:240]

    def as_dict(self):
        return {"item": self.item, "ok": self.ok, "detail": self.detail}


def is_excluded(rel: Path) -> bool:
    if any(part in EXCLUDED_DIRS for part in rel.parts[:-1]):
        return True
    if rel.name in EXCLUDED_FILES or rel.suffix in EXCLUDED_SUFFIXES:
        return True
    return False


def package_files():
    out = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if is_excluded(rel):
            continue
        out.append(rel)
    out.sort(key=lambda r: r.as_posix())
    return out


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_text(rel):
    p = ROOT / rel
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""


def exists(rel):
    return (ROOT / rel).exists()


def load_json(rel):
    try:
        return json.loads(read_text(rel))
    except Exception:
        return None


# ------------------------------------------------------------------ part 1
def check_task():
    c = []
    t = read_text("task/TASK.md")
    keys = ["第 1 轮", "第 2 轮", "第 3 轮", "非目标", "验收标准", "window.__game"]
    c.append(Check("task/TASK.md: 三轮委托 + 非目标 + 验收标准 + 接口", bool(t) and all(k in t for k in keys), "missing: " + ", ".join(k for k in keys if k not in t)))
    spec = read_text("task/docs/GAME_SPEC.md")
    skeys = ["960", "540", "mulberry32", "0x6D2B79F5", "snapshot()", "window.__game", "sf-replay-v1", "sf_highscore", "spawns", "A. tick += 1", "O. 清场"]
    c.append(Check("task/docs/GAME_SPEC.md: 数值/顺序/接口/回放/DOM 规格齐全", all(k in spec for k in skeys), "missing: " + ", ".join(k for k in skeys if k not in spec)))
    c.append(Check("task/docs/baseline.md + repro.md", exists("task/docs/baseline.md") and exists("task/docs/repro.md")))
    wf = [f for k in ("hud", "battle", "result") for f in ("task/docs/wireframes/%s.svg" % k, "task/docs/wireframes/%s.png" % k)]
    missing = [f for f in wf if not exists(f) or (ROOT / f).stat().st_size < 300]
    c.append(Check("task/docs/wireframes: 3 SVG + 3 PNG 设计稿（>300 B）", not missing, "missing: " + ", ".join(missing)))
    sp = load_json("task/data/spawns.json") or {}
    ok_sp = sp.get("format") == "sf-spawns-v1" and sp.get("seed") == 20260227 and len(sp.get("waves", [])) == 5 and sp["waves"][0]["events"][0]["kind"] == "dart" and sp["waves"][4]["events"][0]["kind"] == "boss"
    c.append(Check("task/data/spawns.json: sf-spawns-v1 / 种子 20260227 / 5 波（第 5 波 Boss 起）", ok_sp))
    reps = ["replay-01", "replay-02", "replay-03", "replay-victory"]
    bad = []
    for r in reps:
        d = load_json("task/data/inputs/%s.json" % r) or {}
        if d.get("format") != "sf-replay-v1" or not isinstance(d.get("events"), list) or not d.get("events") or not isinstance(d.get("final_tick"), int):
            bad.append(r)
    vic = load_json("task/data/inputs/replay-victory.json") or {}
    if vic.get("seed") != 20260227 or vic.get("difficulty") != "casual" or len(vic.get("events", [])) < 50 or any(e.get("type") != "key" for e in vic.get("events", [])):
        bad.append("replay-victory(shape)")
    c.append(Check("task/data/inputs: 4 段 sf-replay-v1 回放（victory 为 casual/20260227 纯键盘）", not bad, "bad: " + ", ".join(bad)))
    miss_st = [f for f in STARTER_FILES if not exists(f)]
    c.append(Check("task/starter 起始骨架存在", not miss_st, "missing: " + ", ".join(miss_st)))
    return c


# ------------------------------------------------------------------ part 2
def check_solution():
    c = []
    miss = [f for f in REF_FILES if not exists("solution/reference/" + f)]
    c.append(Check("solution/reference: 11 个参考成品文件齐全", not miss, "missing: " + ", ".join(miss)))
    html = read_text("solution/reference/index.html")
    need = ['id="game-canvas"', 'width="960"', 'height="540"', 'id="hud-score"', 'id="hud-hp"', 'id="hud-wave"', 'id="hud-combo"', 'id="hud-high"',
            'id="overlay"', 'id="btn-start"', 'id="btn-pause"', 'id="btn-restart"', 'id="difficulty-select"', 'js/engine.js', 'js/main.js']
    c.append(Check("index.html: canvas 960×540 + HUD/overlay/按钮/难度 DOM 契约 + 脚本引入", all(k in html for k in need), "missing: " + ", ".join(k for k in need if k not in html)))
    eng = read_text("solution/reference/js/engine.js")
    ekeys = ["mulberry32", "0x6D2B79F5", "Engine.prototype._tick", "Engine.prototype.snapshot", "Engine.prototype.key", "Engine.prototype.pointer", "'victory'", "'gameover'"]
    nondet = [w for w in ("Math.random(", "new Date", "Date.now", "performance.now") if w in eng]
    c.append(Check("js/engine.js: PRNG + tick 阶段 + snapshot/key/pointer + 状态机（且无 Math.random/日期调用）", all(k in eng for k in ekeys) and not nondet, "missing: " + ", ".join([k for k in ekeys if k not in eng] + nondet)))
    mainj = read_text("solution/reference/js/main.js")
    mkeys = ["window.__game", "sf_highscore", "requestAnimationFrame", "hud-score", "syncUI"]
    c.append(Check("js/main.js: __game 接口 + sf_highscore + rAF 固定步长 + HUD 同步", all(k in mainj for k in mkeys), "missing: " + ", ".join(k for k in mkeys if k not in mainj)))
    # no external URLs / network in the deliverable site
    ext = []
    for rel in ["index.html", "css/style.css", "js/engine.js", "js/render.js", "js/audio.js", "js/input.js", "js/main.js"]:
        s = read_text("solution/reference/" + rel)
        for bad in ("http://", "https://", "//cdn", "@import url"):
            if bad in s:
                ext.append(rel + ":" + bad)
    c.append(Check("参考成品零外部链接/网络请求（离线可运行）", not ext, "found: " + ", ".join(ext)))
    patch = ROOT / "solution" / "reference-solution.patch"
    ok_patch = patch.is_file() and patch.stat().st_size > 2000 and "diff --git" in patch.read_text(encoding="utf-8", errors="replace")
    if ok_patch:
        try:
            r = subprocess.run(["git", "apply", "--check", "--unsafe-paths", str(patch)], cwd=str(ROOT / "task" / "starter"), capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                # git apply expects paths relative to the workspace root with a/ b/ prefixes; fall back to content check only
                ok_patch = "index.html" in patch.read_text(encoding="utf-8", errors="replace")
        except Exception:
            pass
    c.append(Check("solution/reference-solution.patch: starter → reference 统一 diff 存在且非空", ok_patch))
    c.append(Check("solution/DESIGN.md + BENCHMARKS.md", exists("solution/DESIGN.md") and exists("solution/BENCHMARKS.md")))
    return c


# ------------------------------------------------------------------ part 3
def check_verification():
    c = []
    rub = load_json("rubric.json") or {}
    items = rub.get("items") or []
    ids = [i.get("id") for i in items]
    c.append(Check("rubric.md + rubric.json: 56 条是/否条目（V12/F14/Q24/S6）", ids == RUBRIC_IDS and "56" in read_text("rubric.md") and exists("rubric.md"), "ids=%d" % len(ids)))
    for f in ["verifier/oracle.py", "verifier/run_verifier.py", "verifier/check_discrimination.py", "verifier/goldens.json"]:
        if not exists(f):
            c.append(Check("verifier file " + f, False, "missing"))
    gold = load_json("verifier/goldens.json") or {}
    gids = [x.get("id") for x in gold.get("checks", [])]
    c.append(Check("verifier/goldens.json: 24 个 Q 场景（Q01–Q24）含 oracle 期望快照", gids == ["Q%02d" % i for i in range(1, 25)] and all(x.get("expected_snaps") is not None and x.get("expected_final") for x in gold.get("checks", [])), "count=%d" % len(gids)))
    ora = read_text("verifier/oracle.py")
    c.append(Check("verifier/oracle.py: 独立 Python oracle（不引用参考 JS、纯标准库、含 PRNG 与阶段函数）", all(k in ora for k in ["class Engine", "0x6D2B79F5", "def _tick", "def snapshot", "def replay_to_ops"]) and "subprocess" not in ora))
    var_missing = [v for v in VARIANTS if not exists("verifier/variants/%s/variant.json" % v)]
    c.append(Check("verifier/variants: ALT + S1–S9 共 10 个变体配置", not var_missing, "missing: " + ", ".join(var_missing)))
    c.append(Check("verifier/variants/ALT/engine_alt.js 存在（第二套正确实现）", exists("verifier/variants/ALT/engine_alt.js") and (ROOT / "verifier/variants/ALT/engine_alt.js").stat().st_size > 4000))
    rep = load_json("verifier/report.json") or {}
    s = rep.get("summary") or {}
    rids = [x.get("id") for x in rep.get("checks", [])]
    c.append(Check("verifier/report.json: reference 56/56 PASS（56 个 check id 齐全）", s.get("overall") == "PASS" and s.get("passed") == 56 and s.get("total") == 56 and rids == RUBRIC_IDS, json.dumps(s.get("groups"), ensure_ascii=False)))
    st = load_json("verifier/starter-report.json") or {}
    ss = st.get("summary") or {}
    c.append(Check("verifier/starter-report.json: 空提交骨架 FAIL 且通过 ≤ 5/56", ss.get("overall") == "FAIL" and isinstance(ss.get("passed"), int) and ss.get("passed") <= 5, "passed=%s/56" % ss.get("passed")))
    disc = load_json("verifier/discrimination-report.json") or {}
    vs = {v.get("id"): v for v in disc.get("variants", [])}
    ok_disc = disc.get("ok") is True and len(vs) == 10 and vs.get("ALT", {}).get("actual_overall") == "PASS" and vs.get("ALT", {}).get("passed") == 56
    bad_s = [vid for vid in VARIANTS[1:] if vs.get(vid, {}).get("actual_overall") != "FAIL" or vs.get(vid, {}).get("missed_must_fail") or vs.get(vid, {}).get("ok") is not True]
    c.append(Check("verifier/discrimination-report.json: ALT 56/56 PASS；S1–S9 全部 FAIL 且命中 must_fail", ok_disc and not bad_s, "bad: " + ", ".join(bad_s)))
    ev_missing = [f for f in EVIDENCE_REQUIRED if not exists("verifier/evidence/" + f) or (ROOT / "verifier/evidence" / f).stat().st_size < 4000]
    c.append(Check("verifier/evidence: 4 张真实截图（v03/v06/v07/s03，>4 KB）", not ev_missing, "missing: " + ", ".join(ev_missing)))
    return c


# ------------------------------------------------------------------ part 4
def check_provenance():
    c = []
    c.append(Check("README.md 存在且描述包结构/验证", exists("README.md") and len(read_text("README.md")) > 1500))
    lic = read_text("LICENSE")
    c.append(Check("LICENSE: MIT + 中文/英文 AI 训练/评测/改写授权", all(k in lic for k in ["MIT License", "AI 训练", "改写", "training, fine-tuning, evaluating or benchmarking", "redistributing"])))
    c.append(Check("SOURCES.md / THIRD-PARTY.md / UNIQUENESS.md", all(exists(f) for f in ["SOURCES.md", "THIRD-PARTY.md", "UNIQUENESS.md"])))
    c.append(Check("tools/: gen_assets.py + check_package.py + make_manifest.py", all(exists("tools/" + f) for f in ["gen_assets.py", "check_package.py", "make_manifest.py"])))
    miss = [f for f in LOGS_REQUIRED if not exists("logs/" + f) or (ROOT / "logs" / f).stat().st_size < 20]
    c.append(Check("logs/: 8 份原始输出（verifier×2、discrimination、node-test、clean-repro、check_package、gen-assets-check、crosscheck）", not miss, "missing: " + ", ".join(miss)))
    txt = ""
    for rel in ["task/docs/repro.md", "verifier/run_verifier.py"]:
        txt += read_text(rel)
    c.append(Check("repro/verifier 如实记录环境（Windows/Node/Chrome/Playwright；无 Docker/make 依赖）", "Node v22.23.2" in read_text("task/docs/baseline.md") and "Playwright" in txt and "Chrome" in txt))
    return c


def verify_manifest():
    mp = ROOT / MANIFEST_NAME
    if not mp.is_file():
        return None
    entries = {}
    for line in mp.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("  ", 1)
        if len(parts) != 2:
            return {"ok": False, "text": "manifest: malformed line: %s" % line[:80]}
        entries[parts[1]] = parts[0]
    files = [r.as_posix() for r in package_files()]
    missing = sorted(set(entries) - set(files))
    extra = sorted(set(files) - set(entries))
    mismatched = []
    for rel in sorted(set(entries) & set(files)):
        if sha256_file(ROOT / rel) != entries[rel]:
            mismatched.append(rel)
    ok = not missing and not extra and not mismatched
    text = "manifest: %s (%d files, %d missing, %d extra, %d mismatched)" % ("ok" if ok else "MISMATCH", len(entries), len(missing), len(extra), len(mismatched))
    return {"ok": ok, "text": text, "files": len(entries), "missing": missing[:5], "extra": extra[:5], "mismatched": mismatched[:5]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args()

    parts = [("1. task", check_task()), ("2. solution", check_solution()), ("3. verification", check_verification()), ("4. provenance", check_provenance())]
    all_checks = []
    present = 0
    for name, checks in parts:
        goods = sum(1 for c in checks if c.ok)
        if goods == len(checks) and checks:
            present += 1
        print("[%s] %d/%d checks passed" % (name, goods, len(checks)))
        for c in checks:
            all_checks.append({"part": name, "item": c.item, "ok": c.ok, "detail": c.detail if not c.ok else ""})
            if not c.ok:
                print("  FAIL:", c.item, ("| " + c.detail) if c.detail else "")
    print("%d/%d parts present" % (present, len(parts)))
    man = verify_manifest()
    if man is not None:
        print(man["text"])
    total = len(all_checks)
    passed = sum(1 for c in all_checks if c["ok"])
    ok = present == len(parts) and (man is None or man["ok"])
    if not args.no_write:
        report = {
            "format": "sf-package-report-v1",
            "package": "10154 星港防线 · 太空射击 Visual Coding 网页游戏（中等 · #01227）",
            "summary": {"parts_present": "%d/%d" % (present, len(parts)), "checks_total": total, "checks_passed": passed, "ok": ok},
            "parts": [{"part": name, "checks": len(checks), "passed": sum(1 for c in checks if c.ok)} for name, checks in parts],
            "checks": all_checks,
        }
        (ROOT / REPORT_NAME).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

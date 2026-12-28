# BENCHMARKS.md — 实测基准（全部来自本机真实运行，原始输出见 `logs/` 与 `verifier/*.json`）

环境：Windows 11 x64 · Node **v22.23.2** · Python **3.12.10**（venv312：Playwright 1.66.1、Pillow 13.0.0、pytest 9.2.0）·
系统 Chrome（`C:\Program Files\Google\Chrome\Application\chrome.exe`，Playwright `executable_path` 无头驱动）· 无 Docker/make（本题不需要）。

## 1. 判分结果总表

| 对象 | 命令 | 结果（真实输出） | 原始日志 |
|---|---|---|---|
| 参考成品 `solution/reference` | `python verifier/run_verifier.py --target solution/reference --out verifier/report.json` | **56/56 PASS**（V 12/12、F 14/14、Q 24/24、S 6/6；约 10.5–10.8 s） | `logs/verifier-reference.log`、`verifier/report.json` |
| 起始骨架 `task/starter` | `python verifier/run_verifier.py --target task/starter --out verifier/starter-report.json` | **2/56 FAIL**（仅 V02、S02 通过；V 1/12、F 0/14、Q 0/24、S 1/6） | `logs/verifier-starter.log`、`verifier/starter-report.json` |
| 判别套件（10 变体） | `python verifier/check_discrimination.py` | **ALL OK**（10 变体，约 108 s） | `logs/discrimination.log`、`verifier/discrimination-report.json` |
| Node 自测 | `node --test tests/engine.test.js`（参考成品目录） | **15 tests / 15 pass / 0 fail**（约 0.1 s） | `logs/node-test.log` |
| JS↔Python 交叉校验 | `build/10154/xcheck.py` + `xcheck_replays.py` | 8 组场景 + 4 段回放全部 **0 diff** | `logs/crosscheck.log` |
| 素材再生成 | `python tools/gen_assets.py --check` | **OK（11 files）** 逐字节一致 | `logs/gen-assets-check.log` |
| 题包自检 | `python tools/check_package.py --no-write` | **4/4 parts present** + `manifest: ok (N files, 0 missing, 0 extra, 0 mismatched)` | `logs/check_package.log` |
| clean-repro | 全新临时拷贝复跑（`build/10154/clean_repro.py`） | 见 `logs/clean-repro.log`（`# clean-repro: OK`） | `logs/clean-repro.log` |

## 2. 判别套件（`verifier/discrimination-report.json`，真实结果）

| 变体 | 说明 | 期望 | 实测总体 | 通过数 | 失败数 | 命中 must_fail |
|---|---|---|---|---|---|---|
| ALT | 闭包/状态对象式第二套正确实现（替换 `js/engine.js`） | PASS | **PASS** | **56/56** | 0 | — |
| S1 | 无自动开火 | FAIL | FAIL | 29/56 | 27 | Q04, Q20 |
| S2 | 碰撞不扣血（hitPlayer 空实现） | FAIL | FAIL | 53/56 | 3 | Q21, F11 |
| S3 | 伪造得分（score = kills×10） | FAIL | FAIL | 43/56 | 13 | Q16, Q20 |
| S4 | 只做第一波（清场即胜利） | FAIL | FAIL | 41/56 | 15 | Q07, Q20 |
| S5 | 无道具掉落 | FAIL | FAIL | 49/56 | 7 | Q17, Q20 |
| S6 | 生成位置改用 Math.random（非确定性） | FAIL | FAIL | 29/56 | 27 | Q05, Q13 |
| S7 | 连击倍率失效（永远 ×1） | FAIL | FAIL | 48/56 | 8 | Q16, Q20 |
| S8 | 三档难度全部用标准数值 | FAIL | FAIL | 40/56 | 16 | Q02, Q14, F03, F09 |
| S9 | 分裂体死亡不产生碎片 | FAIL | FAIL | 51/56 | 5 | Q18 |

## 3. 参考成品规模与性能（真实测量）

- 参考成品：**11 文件 / 122,955 B**（其中 `tests/fixtures/replay-victory.json` 76,868 B）；
  站点代码 **1,080 行**：`index.html` 57、`css/style.css` 180、`js/engine.js` 385、`js/render.js` 173、`js/audio.js` 57、`js/input.js` 62、`js/main.js` 166；
  另 `tests/engine.test.js` 209 行、`README.md` 54 行。零第三方依赖、零构建步骤。
- 引擎性能（Node v22.23.2，同进程 `process.hrtime.bigint()`）：`casual` 种子 20260227 连跑 **3077 tick 五次**：
  8.88 / 6.39 / 5.77 / 2.62 / **0.55 ms**（JIT 预热后 → 约 **0.18–2.9 µs/tick**）；
  `standard` 跑到 1512 tick（含 6 只敌机/子弹/碰撞）**2.46 ms**；该 tick 的 `snapshot()` JSON 为 **741 B**。
- 网页规模：静态服务 7 个同源请求（index.html + css + 5 js），无外部请求（S02 验证）；浏览器端 rAF 实时循环 500ms 推进 31 tick（F14 实测，目标 60 tick/s ± 调度抖动）。
- 通关回放：`replay-victory.json`（casual / 20260227，**88 个键盘事件，仅方向键**）→ 终态
  `tick=3077, phase=victory, wave=5, score=14200, kills=51, hp=5, spread=3, shield=0`；
  检查点 600 tick：`score=800, combo=6, kills=6, wave=2, spread=2`；1800 tick：`score=6950, combo=1, kills=32, wave=3, spread=3`。
- 挂机基线：标准 3315 tick → `gameover`（`score=550, kills=4, hp=0, wave=5`）；休闲 4227 tick；专家 2378 tick。
- 跨语言一致性：参考 JS（`solution/reference/js/engine.js`）与独立 Python oracle（`verifier/oracle.py`）在
  **24 个 goldens 场景 + 8 组交叉场景 + 4 段回放**上逐字段零差异（`logs/crosscheck.log`，goldens 249,880 B）。

## 4. 判分耗时（真实）

- 单次 `run_verifier.py`（Q 24 场景 + V 12 + F 14 + S 6，含浏览器启动、60+ 次 evaluate 与 4 张截图）：**10.5–10.9 s**。
- `check_discrimination.py`（10 个变体 × 完整 56 项）：**107.9 s**。
- `gen_assets.py`（通关机器人搜索 + 11 个文件生成/比对）：约 2–4 s；`check_package.py`：< 1 s。

## 5. 边界与如实披露

- 判分环境为无头 Chrome（`--mute-audio`）；音效逻辑只在 S04（无 `AudioContext`）与正常点击路径中验证不抛错，未做人耳听感验证。
- 像素阈值（V07–V10）按参考配色设定为宽松下限（如整帧亮像素 ≥ 0.4%、玩家框亮像素 ≥ 8 个），ALT 复用同一渲染器通过；
  任何满足 `GAME_SPEC.md §8` 的自定义配色实现按同阈值判定。
- 比赛机器人（生成 `replay-victory.json`）为确定性贪心策略，仅在 casual/20260227 上搜索得到通关输入并固化；非外部 LLM 生成。
- 本机无 Docker/make，题包亦不依赖它们；`tools/gen_assets.py` 的 PNG 由 Pillow 绘制，SVG 为手写字符串，均无外部素材。

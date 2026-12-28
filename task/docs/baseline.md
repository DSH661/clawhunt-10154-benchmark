# baseline.md — 初始状态与基线（真实实测）

## 1. 题包提供的两种基线目录

| 目录 | 内容 | verifier 结果（真实运行） |
|---|---|---|
| `task/starter/` | 起始骨架：单个 `index.html` 占位页（无画布、无引擎、无 `window.__game`） | **2/56**（V 1/12、F 0/14、Q 0/24、S 1/6；仅 V02「无溢出」与 S02「无外部请求」通过）→ `verifier/starter-report.json` |
| `solution/reference/` | 完整参考成品（11 文件，122,955 B；站点代码 1,080 行 = index 57 + css 180 + engine 385 + render 173 + audio 57 + input 62 + main 166；另 tests 209 行 + README 54 行） | **56/56 PASS**（V 12/12、F 14/14、Q 24/24、S 6/6，约 10.7 s）→ `verifier/report.json` |

结论：空提交（骨架）显著失败，参考成品全部通过 → 判分有区分度。

## 2. 参考成品基线数字（来自 `verifier/goldens.json` 与 `logs/`，均由独立 Python oracle 复算并交叉校验）

- 初始 `reset(20260227, "standard")`：`phase=ready, tick=0, wave=0, hp=3, player=(480,480), spread=1, shield=0, nextId=1`。
- 首发射击：标准难度第 **12** tick 生成第 1 颗子弹（休闲第 10、专家第 14）。
- 标准难度挂机（不做任何输入）：**3315 tick** 时 `phase=gameover, hp=0, score=550, kills=4, wave=5`；之后 `step` 冻结。
- 休闲挂机：4227 tick 游戏结束（`hp=5` 起步）；专家挂机：2378 tick 游戏结束（`hp=2` 起步）。
- 通关回放 `task/data/inputs/replay-victory.json`（casual / 种子 20260227 / 仅方向键，88 个按键事件）：
  最终 **tick=3077, phase=victory, wave=5, score=14200, kills=51, hp=5, spread=3, shield=0**；
  检查点 600 tick：`score=800, combo=6, kills=6, wave=2, spread=2`；1800 tick：`score=6950, combo=1, kills=32, wave=3, spread=3`。
- 回放 `replay-01`（standard/20260227，300 tick，含指针与暂停）：最终 `tick=260, score=100, kills=1, hp=3`。
- `replay-03`（casual/种子 10154，600 tick，指针+按键）：最终 `tick=600, score=200, kills=2`。

## 3. 已知边界（如实披露）

- 全部实测在 **Windows 11 + Node v22.23.2 + Python 3.12.10 + 系统 Chrome（Playwright 1.66.1 驱动无头）** 完成；
  页面为纯静态站点，不依赖数据库/Docker/make（本题亦无此类验收环境要求）。
- 判分器在无头 Chrome 中运行；`AudioContext` 被静音参数 `--mute-audio` 关闭（S04 另测「AudioContext 不可用」降级路径）。
- 像素检查（V07–V10）基于参考实现的配色；ALT 第二套实现复用同一渲染器（仅替换引擎），
  其他解题者只要满足 `GAME_SPEC.md` §8 的亮度/占比阈值即可通过。
- `task/data/spawns.json` 记录的是种子 20260227 的波次配置（绝对 tick 取自通关回放运行）；种类与 x 只取决于种子，
  与难度/玩家输入无关（判分直接以 oracle 的队列为准）。

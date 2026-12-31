# #10154 星港防线 · 太空射击 — Visual Coding 网页游戏 · 中等（基准题包）

ClawHunt 订单 **#10154** 的交付题包：题号 **#01227**（`[客户代发] B1 Visual Coding 网页游戏·太空射击·中等·#01227`）。
一单交一题：一道完整的「太空射击 · Visual Coding 网页游戏 · 中等」题，含**原始需求、输入素材、参考成品、验收 rubric** 四部分，
外加独立判分器（Python oracle 零容差 + 真实无头 Chrome 黑盒）与判别套件。

**选题**：《星港防线 / Starport Defense》—— 纯 HTML/CSS/原生 JS + Canvas 2D 的 2D 纵向太空射击网页游戏：
三轮委托演进（核心玩法 → 敌机/Boss/道具/连击/难度/音效 → 固定种子确定性模拟、`window.__game` 接口、脚本化输入回放、指针/触控、最高分持久化）。
零第三方依赖、零构建步骤、离线可运行。

> **V2 修订（rework）**：在授权隔离沙箱中完成一次**真实独立模型试做**（新会话 `ses_d33683313ffewKClVsDbBoVbGs`，`opencode-go/deepseek-v4.1-flash#max`，51 消息 / 77 次工具调用，tokens 实测 input 74,603 / output 51,625）；模型离场后官方判分器判分 **54/56 FAIL**（11.4 s；失败项 V05, F09 如实保留）。完整原始过程/反作弊扫描见 `trial/model-trial/`、`audit/ANTI_CHEAT.md`、`records/`。

## 1. 包结构与四部分

```
task/                         ① 原始需求 + 输入素材
  TASK.md                       三轮委托原文（v1 核心 / v2 内容与成长 / v3 确定性与自动化验收）+ 非目标 + 交付物 + 5 条验收映射
  docs/GAME_SPEC.md             数值/顺序/接口规格 v1.0（判分唯一依据：PRNG、实体表、波次表、tick 阶段 A–O、snapshot、DOM 契约、回放格式）
  docs/wireframes/              原创参考设计稿：hud / battle / result 的 SVG + PNG（tools/gen_assets.py 程序化生成）
  docs/baseline.md              基线与真实实测数字（starter 2/56、reference 56/56、关键 tick/分数）
  docs/repro.md                 环境/运行/判分/判别/clean-repro 复现步骤
  data/spawns.json              种子 20260227 的 5 波生成配置（sf-spawns-v1）
  data/inputs/replay-01..03.json  短输入回放（键盘 + 指针 + 暂停，sf-replay-v1）
  data/inputs/replay-victory.json 仅方向键的完整通关回放（casual / 20260227，88 个按键事件）
  starter/index.html            起始骨架占位页（空提交基线 2/56）
solution/                     ② 参考成品
  reference/                    完整可运行站点（11 文件 / 122,955 B；站点代码 1,080 行）
    index.html  css/style.css  js/{engine,render,audio,input,main}.js  README.md  tests/engine.test.js + fixtures
  reference-solution.patch      starter → reference 统一 diff（git apply -p1 实测可打，11 文件逐字节一致）
  DESIGN.md                     设计说明（引擎/渲染/DOM 契约/输入/音效/判分器/防作弊）
  BENCHMARKS.md                 实测基准（判分结果、判别表、性能、规模，均来自真实日志）
verifier/                     ③ 独立验收
  oracle.py                     按 GAME_SPEC 从零实现的 Python 引擎（纯标准库，不共享参考 JS 代码）
  goldens.json                  24 个 Q 场景的 ops + oracle 期望快照（249,880 B）
  run_verifier.py               独立判分器：Q01–Q24 零容差 + V01–V12 视觉像素 + F01–F14 功能 + S01–S06 冒烟 = 56 项
  check_discrimination.py       判别套件（ALT 必过；S1–S9 必失败且命中 must_fail）
  variants/                     ALT（闭包式第二套正确实现 engine_alt.js）+ S1–S9（定点偷懒变体 variant.json）
  report.json                   reference 56/56 PASS
  starter-report.json           starter 2/56 FAIL
  discrimination-report.json    10 变体判别结果（ALL OK）
  evidence/                     真实截图：v03-1280x720 / v06-ready-1440 / v07-battle-1440 / s03-realtime-1440
tools/                        自检与生成
  gen_assets.py                 固定种子生成 spawns/replays（含通关机器人）+ 设计稿 SVG/PNG；--check 逐字节校验
  check_package.py              四部分自检（4/4 parts present + MANIFEST 校验 + package-report.json）
  make_manifest.py              MANIFEST.sha256 生成/校验
logs/                         真实原始输出（verifier×2、discrimination、node-test、crosscheck、gen-assets-check、clean-repro、check_package）
rubric.md / rubric.json       验收 rubric：56 条是/否判定（视觉 12 / 功能 14 / 定量 24 / 冒烟 6），逐条对应 verifier check id
LICENSE                       MIT + 中英双语 AI 训练/评测/改写授权
SOURCES.md / THIRD-PARTY.md / UNIQUENESS.md   来源授权、零第三方清单、不重复声明
MANIFEST.sha256 / package-report.json         全包文件清单与自检报告
```

## 2. 一分钟验证（真实命令，均在包根执行）

```powershell
$py = 'C:\Users\17893\AppData\Local\Temp\opencode\venv312\Scripts\python.exe'   # 任意带 playwright + pillow 的 Python 3.12 亦可

# ① 题包自检
& $py -X utf8 tools\check_package.py --no-write        # -> 4/4 parts present + manifest: ok (N files, 0 missing, 0 extra, 0 mismatched)
& $py -X utf8 tools\gen_assets.py --check              # -> gen_assets --check: OK (11 files)

# ② 参考成品自测（Node 22）
cd solution\reference; node --test tests\engine.test.js; cd ..\..     # -> # tests 15 / # pass 15 / # fail 0

# ③ 独立判分
& $py -X utf8 verifier\run_verifier.py --target solution\reference --out verifier\report.json   # -> SUMMARY: 56/56 PASS -> PASS
& $py -X utf8 verifier\run_verifier.py --target task\starter --out verifier\starter-report.json --evidence verifier\.work\starter-evidence
                                                                                               # -> SUMMARY: 2/56 PASS -> FAIL

# ④ 判别套件（ALT 必过 / S1–S9 必失败）
& $py -X utf8 verifier\check_discrimination.py         # -> discrimination: ALL OK (10 variants, ~108s)
```

运行参考成品：

```powershell
cd solution\reference
& $py -m http.server 8080      # 浏览器打开 http://127.0.0.1:8080/ ；或直接双击 index.html
```

控制台核对：`__game.reset(20260227,'standard'); __game.start(); __game.step(300); __game.snapshot()`。

## 3. 关键实测数字（全部来自 `logs/` 与 `verifier/*.json`）

| 项 | 数字 |
|---|---|
| reference verifier | **56/56 PASS**（V 12/12、F 14/14、Q 24/24、S 6/6；约 10.5–10.8 s） |
| starter（空提交）verifier | **2/56 FAIL**（仅 V02、S02 通过） |
| 判别套件 | ALT **56/56 PASS**；S1 29、S2 53、S3 43、S4 41、S5 49、S6 29、S7 48、S8 40、S9 51（全部 FAIL 且命中 must_fail；107.9 s） |
| Node 自测 | 15/15 pass |
| 通关回放 | tick 3077 · victory · wave 5 · score 14200 · kills 51 · spread 3（88 按键，仅方向键） |
| 标准挂机基线 | 3315 tick → gameover（score 550、kills 4） |
| 引擎速度 | 3077 tick 约 0.55–8.9 ms（Node 22，预热后 ~0.18–2.9 µs/tick） |
| 参考成品规模 | 11 文件 / 122,955 B；站点代码 1,080 行；零第三方依赖 |
| 题包文件数 | 见 `MANIFEST.sha256`（`package-report.json` 内含四部分检查明细） |

## 4. 如实披露的边界

- 实测环境为 Windows 11 + Node v22.23.2 + Python 3.12.10 + 系统 Chrome（Playwright 1.66.1 无头驱动）；本题不需要 Docker/make/数据库，未使用亦未声称。
- 音效由 WebAudio 合成（`verifier` 以 `--mute-audio` 运行，S04 验证 `AudioContext` 不可用时零报错降级）；未做人耳听感验证。
- 通关回放由确定性贪心机器人经 Python oracle 搜索得到并固化（非外部 LLM）；参考成品为原创合成作品，无真实数据/PII/凭证/第三方素材。
- 完整规格以 `task/docs/GAME_SPEC.md` 为准；本 README 的数字均可在 `logs/` 与 `verifier/report.json` 中复核。


## V2 修订（rework）— 真实独立模型试做

- `trial/model-trial/`：独立模型试做完整证据（README、prompt.txt、transcript.json sha256 `16099281ccf56420de8c8d2630c238841c1a60b58b158fb1b693da3c9e709b6e`、process.md、session-meta.json、changed-files.json、diff.patch、workspace-final.sha256、verifier-report.json、safety-scan.json、scan_transcript.py）。
- 结果：**54/56 FAIL**（官方 verifier/run_verifier.py（Python oracle + 真实无头 Chrome 黑盒，56 项：V12/F14/Q24/S6），11.4 s）；失败记录：V05（HUD/标题文本对比度检测 #game-title 为 null）与 F09（难度选择检查中 `window.__game.pause` 未实现导致异常）。
- 反作弊：`audit/ANTI_CHEAT.md`（沙箱外路径 0 / 禁用路径 0 / 联网 0 / 非允许依赖 0，frozen_ok=True）；`records/` 记录 token 实测与时间戳；`logs/model-trial.log` 为原始判分输出。

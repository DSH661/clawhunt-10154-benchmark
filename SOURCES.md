# SOURCES.md — 来源与授权说明

> 题包 #10154「星港防线 / Starport Defense」的每一项素材与代码均为**原创或固定种子合成**，
> 授权覆盖 AI 模型训练与评测并允许改写加工（见 `LICENSE`）。

## 1. 逐项来源

| 内容 | 路径 | 来源 | 授权 |
|---|---|---|---|
| 三轮原始需求（委托口吻） | `task/TASK.md` | 本 agent 原创撰写（委托方「星港互动」为虚构合成） | MIT + AI 训练/评测/改写授权 |
| 数值与接口规格 | `task/docs/GAME_SPEC.md` | 原创（由 `verifier/oracle.py` 与 `solution/reference/js/engine.js` 两套独立实现交叉校验） | 同上 |
| 参考设计稿 SVG/PNG（HUD / 战斗 / 结算） | `task/docs/wireframes/*` | 由 `tools/gen_assets.py`（Pillow 绘图 + 手写 SVG）程序化生成，无外部图片/字体 | 同上 |
| 波次配置 `spawns.json` | `task/data/spawns.json` | 由 PRNG（种子 20260227）经 `tools/gen_assets.py` 生成，无人工数据 | 同上 |
| 输入回放 `replay-01..03 / replay-victory` | `task/data/inputs/*.json` | 脚本化事件（键盘/指针），由 `tools/gen_assets.py` 生成（通关回放由确定性贪心机器人经 oracle 搜索得到，仅方向键 88 个事件） | 同上 |
| 参考成品代码（HTML/CSS/JS，12 文件） | `solution/reference/` | 本 agent 原创；无第三方代码、无 npm 依赖、无外部素材 | MIT + AI 训练/评测/改写授权 |
| 参考成品补丁 | `solution/reference-solution.patch` | `git diff --no-index task/starter solution/reference` 生成 | 同上 |
| 独立判分器 oracle（Python） | `verifier/oracle.py` | 本 agent 原创（按 GAME_SPEC 独立重写，不共享参考 JS 代码） | MIT |
| 浏览器判分器 / 判别套件 / 变体 | `verifier/run_verifier.py`、`check_discrimination.py`、`variants/*` | 本 agent 原创；变体为对参考引擎的定点修改/重写（ALT） | MIT |
| 判分器依赖 | Playwright 1.66.1（驱动系统 Chrome）、Pillow 13.0.0 | 仅判分环境使用，不随包分发、不进入交付站点 | 各自开源许可（Apache-2.0 / HPND） |
| 日志与报告 | `logs/*`、`verifier/*.json`、`verifier/evidence/*` | 本机真实运行的原始输出 | MIT |

## 2. 合成数据声明

- 所有数据均为程序生成的合成数据：种子 `20260227` / `10154` / `777` 等为固定测试种子；数值表（敌机 HP、速度、得分、波次数量）
  为本项目原创设计并写入 `GAME_SPEC.md`。
- **不含**真实生产数据、用户数据、个人隐私（PII）、有效凭证、API key、cookie、真实公司/人物信息。
- `task/starter/index.html` 为占位骨架；`solution/reference` 为完整参考成品；两者均为原创。

## 3. 可复现性

- `python tools/gen_assets.py --check` → 5 个数据/回放 JSON + 6 张设计稿逐字节一致（固定种子/固定绘图参数，无时间戳）。
- `solution/reference/js/engine.js` 与 `verifier/oracle.py` 在 24 个场景（含完整通关回放、3 段输入回放、三档难度、
  暂停/重开/指针/边界等）上零容差一致（`logs/crosscheck.log`、`verifier/goldens.json`）。
- 全部实测数字来自 `logs/` 与 `verifier/report.json`（原始输出，非「预期输出」）。

## 4. 授权覆盖

`LICENSE`（MIT + 中英双语声明）明确允许：用于训练、微调、评测、基准测试任何 AI 模型；复制、修改、改编、翻译、
重写与再分发（含商业用途），只需保留版权与许可声明。无任何限制性第三方条款。

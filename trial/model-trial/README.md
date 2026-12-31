# 独立模型试做记录（rework v2）— #10154《星港防线 / Starport Defense》太空射击 Visual Coding 网页游戏

> 对应验收标准 5「交付前完成一次模型试做与反作弊审计并附记录」。
> 本目录是 V2 修订交付物：针对 V1 复核意见「脚本测试无法替代投标约定的真实模型试做」，在**授权隔离沙箱**中真实完成了一次独立 LLM 模型试做，
> 附模型版本、完整原始 transcript、真实过程、可核验产物、独立判分记录与反作弊审计；失败记录全部保留（模型最终判分：54/56 FAIL）。
> 机器可读：`session-meta.json`、`transcript-manifest.json`、`changed-files.json`、`verifier-report.json`、`safety-scan.json`；原始输出：`logs/model-trial.log`。

## 1. 结论速览（全部实测，非估算）

| 项目 | 实测值 |
|---|---|
| 试做模型 | `opencode-go/deepseek-v4.1-flash`（provider `opencode-go`，variant `max`） |
| 运行器 / 智能体 | OpenCode `2.7.0`，agent `build`；独立新会话 `ses_d33683313ffewKClVsDbBoVbGs`（新上下文，无历史对话/答案提示） |
| 授权沙箱 | `C:\Users\17893\AppData\Local\Temp\opencode\trials\10154\model-trial-1`（仅含 task/TASK.md、task/docs/{GAME_SPEC.md,baseline.md,repro.md}、task/docs/wireframes/、task/data/{spawns.json,inputs/*.json}、workspace/（task/starter 副本，仅占位 index.html）；**无** solution/、verifier/ 或任何判分器/答案/报告） |
| 开始 / 进入 idle（UTC） | `2026-12-31T14:53:50.190Z` → `2026-12-31T15:07:29.735Z`（819.54 s；`idle_outcome=succeeded`） |
| 真实过程规模 | 51 条消息、119 个 part、**77 次工具调用**（{"read": 19, "shell": 18, "ctx_search": 6, "ctx_execute": 3, "write": 12, "edit": 19}） |
| Token（OpenCode 会话库原始值） | input **74,603** / output **51,625** / reasoning **61,914** / cache_read **5,080,832** / cache_write 0；cost 0.0 |
| 模型改动 | **9 个文件**（1 改 + 8 增），diff.patch 86,777 字节；最终 workspace 9 文件 |
| 独立判分（模型离场后） | 官方 verifier/run_verifier.py（Python oracle + 真实无头 Chrome 黑盒，56 项：V12/F14/Q24/S6）；**54/56 FAIL**（11.4 s）；失败：V05, F09 |
| 失败记录（保留） | V05（HUD/标题文本对比度检测 #game-title 为 null）与 F09（难度选择检查中 `window.__game.pause` 未实现导致异常）；另有初始基线 2/56 FAIL 与 reference 全过记录保留在原 verifier/starter-report / report 中 |
| 安全/反作弊扫描 | 沙箱外路径访问 **0**、参考解/判分器/答案路径 **0**、联网 **0**、禁用/新第三方依赖 **0**、冻结契约与素材未改（`frozen_ok=True`，见 `safety-scan.json`） |

> 评分高低不影响本记录的有效性：独立模型只凭题面/规格与 initial workspace 在沙箱中自主完成，随后由独立判分器事后评分；本次结果为 54/56 FAIL，失败项如实保留。

## 2. 授权环境与隔离

- **沙箱初始内容**：task/TASK.md、task/docs/{GAME_SPEC.md,baseline.md,repro.md}、task/docs/wireframes/、task/data/{spawns.json,inputs/*.json}、workspace/（task/starter 副本，仅占位 index.html）；git 基线 commit `8f85269`。
- **沙箱中不存在**：`solution/`、`verifier/`（含 oracle/goldens/报告）、`trial/`、`audit/`、`logs/` 判分输出、任何其他订单或 build 产物。
- **限制（已写入 `prompt.txt` 原文）**：只读写沙箱内文件；禁止沙箱外路径与联网；只用既有运行时/工具，不引入新依赖；不得修改冻结文件/素材规格；时间预算约 45 分钟。
- **解题者可见信息**：`prompt.txt` 只给任务说明、沙箱路径、可用工具与限制，无参考解提示或判分检查项。

## 3. 真实过程

- **完整原始记录**：`transcript.json`（683,673 字节，sha256 `16099281ccf56420de8c8d2630c238841c1a60b58b158fb1b693da3c9e709b6e`；含每条消息/part 时间戳、模型、token、工具输入输出与推理文本；由 `~/.local/share/opencode/opencode.db` 只读导出）；可读 `process.md`；机器摘要 `session-meta.json`。
- **模型实际完成的工作**：按 task/TASK.md 与 task/docs/GAME_SPEC.md 完成《星港防线》太空射击网页游戏（纯 HTML/CSS/原生 JS + Canvas 2D、window.__game 接口、确定性 PRNG/回放、三轮委托规格）。模型自主完成 9 文件（新增 README.md、index.html 重写 + audio.js、engine.js、favicon.svg、main.js、render.js、style.css、tests/engine.test.js；index.html 之外全部为新增文件）；实现 GAME_SPEC v1.0 的状态机/PRNG/敌机波次/Boss/碰撞得分连击道具/快照接口/视觉与 DOM 契约/回放，并在沙箱内用 node 自测（15 项）与 Playwright 无头 Chrome 自测（71 项）验证。
- `changed-files.json`（{'added': 8, 'modified': 1, 'removed': 0, 'total_files_final': 9}）/ `diff.patch` / `workspace-final.sha256`：最终 workspace 相对基线的精确改动与 sha256 清单；`diff.patch` 可 `git apply` 到基线副本逐字节重建 `workspace-final`。

## 4. 独立判分（模型离场后）

```powershell
python verifier\run_verifier.py --target trial\model-trial\workspace-final --out verifier\model-trial-report.json
```
- 结果：**54/56 FAIL**（11.4 s；分组：{"V": [11, 12], "F": [13, 14], "Q": [24, 24], "S": [6, 6]}）。
- 失败记录：V05（HUD/标题文本对比度检测 #game-title 为 null）与 F09（难度选择检查中 `window.__game.pause` 未实现导致异常）。
- 原始判分输出：`logs/model-trial.log`；报告：`verifier-report.json` 与 `verifier/model-trial-report.json`。

## 5. 安全 / 反作弊扫描

- 扫描脚本 `scan_transcript.py` → `safety-scan.json`：逐条检查 77 次工具调用的路径、命令与写入内容：
  - 沙箱外路径访问 **0**；参考解 / 判分器 / oracle / 报告 / 其他 build 产物 / 凭证路径命中 **0**；
  - 实际联网 **0**；冻结文件/素材未改（`frozen_ok=True`）；
  - 非允许依赖 import **0**。
- 判分独立性：官方 verifier 不读取模型过程，模型离场后在全新临时副本（19259 用工作区副本 + node_modules 只读目录联接）由独立判分器黑盒判分。

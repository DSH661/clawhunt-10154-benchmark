# TRIAL.md — 模型试做记录（#10154《星港防线 / Starport Defense》太空射击 Visual Coding 网页游戏，rework v2）

> 对应验收标准 5「交付前完成一次模型试做与反作弊审计并附记录」。
> **V2 修订（回应 V1 复核意见「脚本测试无法替代投标约定的真实模型试做」）**：在授权隔离沙箱中完成了一次**真实、独立、可核验的 LLM 模型试做**，并保留失败记录与安全限制。
> 机器可读：`trial/trial.json`；完整证据：`trial/model-trial/`（README、prompt、transcript、process.md、session-meta、changed-files、diff.patch、workspace-final.sha256、verifier-report、safety-scan）；
> 原始判分输出：`logs/model-trial.log`。

## 0. 真实模型试做结论速览（全部实测，非估算）

| 项目 | 实测值 |
|---|---|
| 试做模型 | `opencode-go/deepseek-v4.1-flash`（provider `opencode-go`，variant `max`） |
| 运行器 / agent | OpenCode `2.7.0`，agent `build`；独立新会话 `ses_d33683313ffewKClVsDbBoVbGs`（新上下文，无历史对话/答案提示） |
| 授权沙箱 | `trials\10154\model-trial-1`（task/TASK.md、task/docs/{GAME_SPEC.md,baseline.md,repro.md}、task/docs/wireframes/、task/data/{spawns.json,inputs/*.json}、workspace/（task/starter 副本，仅占位 index.html）；无参考解/判分器） |
| 开始 / 进入 idle（UTC） | `2026-12-31T14:53:50.190Z` → `2026-12-31T15:07:29.735Z`（819.54 s；`idle_outcome=succeeded`） |
| 真实过程规模 | 51 条消息、119 parts、**77 次工具调用**（{"read": 19, "shell": 18, "ctx_search": 6, "ctx_execute": 3, "write": 12, "edit": 19}） |
| Token（OpenCode 会话数据库原始字段） | input **74,603** / output **51,625** / reasoning **61,914** / cache_read **5,080,832** / cache_write 0 |
| 模型改动 | 9 文件（1 改 + 8 增），diff.patch 86,777 字节；最终 workspace 9 文件 |
| 独立判分（模型离场后） | 官方 verifier/run_verifier.py（Python oracle + 真实无头 Chrome 黑盒，56 项：V12/F14/Q24/S6）：**54/56 FAIL**（11.4 s）；失败：V05, F09 |
| 失败记录 | V05（HUD/标题文本对比度检测 #game-title 为 null）与 F09（难度选择检查中 `window.__game.pause` 未实现导致异常）；初始基线空提交 FAIL 记录保留在原 verifier/starter-report / initial-report 中 |

## 1. 真实过程与可核验产物

- 完整原始 `transcript.json`（683,673 字节，sha256 `16099281ccf56420de8c8d2630c238841c1a60b58b158fb1b693da3c9e709b6e`，与 `transcript-manifest.json` 一致）、`process.md`、`session-meta.json`、`changed-files.json`、`diff.patch`、`workspace-final.sha256`。
- 模型在沙箱内自测后自行收尾；模型离场后由官方 verifier 在独立环境黑盒判分：54/56 FAIL（11.4 s）。
- 反作弊扫描：沙箱外路径 0 / 禁用路径 0 / 联网 0 / 非允许依赖 0；`frozen_ok=True`（详见 `trial/model-trial/safety-scan.json`）。
- 原 V1 交付的 starter/reference 实测记录（`verifier/starter-report.json`/`initial-report.json`、`verifier/report.json`、判别与变异报告、原始日志）保持不变，作为题包质量基线。

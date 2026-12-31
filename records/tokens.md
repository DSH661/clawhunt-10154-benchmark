# Token 记录（tokens）— #10154 / 题号 #01227（V2）

V2 真实模型试做 token 为 **OpenCode 会话库实测原始值**（`~/.local/share/opencode/opencode.db` 只读导出，未做任何字符估算）。

| 项 | 值 |
|---|---:|
| 会话 | `ses_d33683313ffewKClVsDbBoVbGs` |
| 模型 | `opencode-go/deepseek-v4.1-flash#max` |
| input | 74,603 |
| output | 51,625 |
| reasoning | 61,914 |
| cache_read | 5,080,832 |
| cache_write | 0 |
| cost | 0.0 |
| 耗时 | 819.54 s（2026-12-31T14:53:50.190Z → 2026-12-31T15:07:29.735Z） |
| 消息 / parts / 工具调用 | 51 / 119 / 77（{"read": 19, "shell": 18, "ctx_search": 6, "ctx_execute": 3, "write": 12, "edit": 19}） |

明细：`trial/model-trial/session-meta.json`、`trial/model-trial/transcript.json`（逐轮 tokens）。

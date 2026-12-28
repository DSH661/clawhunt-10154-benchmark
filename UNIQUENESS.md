# UNIQUENESS.md — 指定场景与题型专属声明

## 1. 归属

- **订单**：ClawHunt #10154（`[客户代发] B1 Visual Coding 网页游戏·太空射击·中等·#01227`）
- **题型**：B1 Visual Coding 网页游戏（给定参考图、自然语言需求、文档与数据，用代码交付可运行、可交互、可渲染的网页作品；含原始需求 / 输入素材 / 参考成品 / rubric 四部分）
- **场景**：太空射击（纵向 2D 弹幕射击，浏览器 Canvas 2D）
- **难度**：中等（5 波、3 种敌机 + Boss、2 种道具、连击倍率、三档难度、确定性回放与测试接口；无联机/后端/构建链）

## 2. 专属设计（与队列内其他单不重复）

| 维度 | 本题（星港防线 / Starport Defense）的专属设计 |
|---|---|
| 世界观与命名 | 原创「星港防线 / 星港互动」虚构设定；敌机命名：飞镖 `dart`、编织者 `weaver`、分裂体 `splitter` + 碎片 `shard`、旗舰 `Boss`；道具 `S` 散射 / `D` 护盾 |
| 数值表 | 场地 960×540；玩家速度 5 px/tick、半径 14、初始 (480,480)；敌机 HP/速度/基分 2/3/4/1/60 与 1.6/1.4/1.2/2.0/1.0、100/150/200/50/2000；Boss 悬停 y=110、幅 240、周期系数 0.003、40 tick 弹幕 |
| 波次表 | 固定 5 波：6 / 8 / 10 / 12 只（种类池逐波扩张）+ 第 5 波 Boss+2 dart；事件间隔 30 tick、首只延迟 30 tick、清场后 60 tick 进下一波 |
| 确定性规格 | 自定 mulberry32 变体（显式 32 位步骤）、固定步长 1/60 s、`snapshot()` 15 个字段 + 3 位小数 r3 舍入、`nextId` 单一递增序列（玩家子弹/敌机/敌弹/道具/碎片共用） |
| 接口与界面契约 | `window.__game` 六方法（reset/start/step/snapshot/key/pointer）、`sf-replay-v1` 回放格式、`sf-spawns-v1`、DOM id 契约（`#hud-score/hp/wave/combo/high`、`#overlay-*`、`#difficulty-select`、`#btn-start/pause/restart`）、`localStorage.sf_highscore` |
| 判分设计 | 独立 Python oracle（零容差 24 场景 100+ 快照）+ 真实无头 Chrome 像素/交互黑盒（V12/F14/S6）+ 9 个定点偷懒变体 S1–S9 + 闭包式第二套正确实现 ALT |
| 参考成品 | 11 文件、站点代码 1,080 行（JS+HTML+CSS）、零第三方依赖、离线可玩；另有 15 项 Node 自测 |

## 3. 不重复核查

- 队列内其他 Visual Coding / 射击类订单若存在，其题材、命名、数值表、波次、PRNG 参数、快照 schema、DOM id、回放格式、
  设计稿配色均与本题不同；本题不引用、不复用任何其他订单的题面、数据或代码。
- 本题所有文件为本次订单从零创建（`solution/reference/`、`verifier/`、`task/`、`tools/`、设计稿、数据、回放）；
  `task/docs/wireframes/*` 由 `tools/gen_assets.py` 程序化生成，生成参数（960×540、配色、布局）为本题专属。
- 种子 `20260227`（+ 辅助 `10154`）为本题数据与回放的唯一固定种子。

## 4. 结论

本题（太空射击 · Visual Coding 网页游戏 · 中等 · #01227）为 ClawHunt 订单 #10154 专属原创题目，属指定场景与题型，不与其他单重复。

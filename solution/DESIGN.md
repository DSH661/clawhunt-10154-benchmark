# DESIGN.md — 参考成品设计说明（星港防线 / Starport Defense）

## 1. 目标与取舍

- **纯静态、零依赖、离线可玩**：经典 `<script>` 标签（非 ES Module），`file://` 双击也能跑；每个 JS 文件用 UMD
  包装（浏览器挂到 `window.SF*`，Node 可直接 `require`）。无 npm、无构建、无 CDN、无字体/图片/音频外链（favicon 用 `data:`）。
- **确定性内核与渲染/输入解耦**：`js/engine.js` 不碰 DOM、不读时钟、不调用 `Math.random`；所有状态变化只在
  `step()`（及 `key/pointer/reset/start`）内发生。`render.js` 只读引擎状态画图；`audio.js` 全 `try/catch` 降级；
  `input.js` 只做事件到 `engine.key/pointer` 的映射；`main.js` 负责 HUD、`localStorage`、rAF 固定步长循环与 `window.__game`。
- **与独立 Python oracle 逐字段对齐**：数值全部用 `+ - * / floor abs min max` 与 32 位整数运算，避免 `sin/cos/sqrt`
  等跨语言实现差异；PRNG 用显式 32 位 `Math.imul` 语义；快照位置统一 `floor(v*1000+0.5)/1000`。
  `js/engine.js` 与 `verifier/oracle.py` 是两套从 `GAME_SPEC.md` 独立写出的实现，24 个场景零容差一致。

## 2. 引擎（js/engine.js，原型式 `Engine`）

- 状态：`tick/phase/wave/seed/difficulty/rngState/nextId/score/combo/comboTimer/kills/waveClearAt/queueRemaining`、
  `player`、`bullets`、`enemies`、`ebullets`、`powerups`、`queue`、`keys`。
- 严格按 `GAME_SPEC.md §6` 的阶段顺序 A–O 执行单个 tick；每步用普通 `for`/`filter` 保持列表相对顺序；
  分裂体死亡时把 shard 追加到「存活列表」末尾（与 oracle 迭代追加语义一致）。
- 实体 id 由单一 `nextId` 递增（玩家子弹、敌机、敌弹、道具、shard 共用），保证快照可比。
- `key(code, down)`：`Enter/Space` 开始/结束后重开、`KeyP` 暂停切换、`KeyR` 任意时刻重开、移动键写按键表（含 WASD 别名）。
- 公开辅助导出：`DIFFS / ENEMY_STATS / SPREAD_BULLETS / WIDTH / HEIGHT / DT / TOTAL_WAVES / r3`，供渲染器与测试使用。

## 3. 渲染（js/render.js）

- 960×540 画布；渐变深空背景 + 90 颗由 `tick` 推进的确定性视差星点（无状态）。
- 玩家三角飞船（白色船体 + 青色舷线 + 脉动尾焰；无敌期闪烁；护盾蓝色圆环）；dart 红色下三角、weaver 紫色菱形、
  splitter 橙色六边形、shard 小方块、Boss 圆角矩形机身 + 核心 + 顶部血条（按 `hp/maxHp`）；玩家子弹黄色矩形、
  敌弹粉红圆点、道具绿/蓝圆形带 `S`/`D` 字母；暂停时画布半透明压暗。
- 全部颜色为高亮色 → 满足 `GAME_SPEC.md §8` 的像素阈值（整帧亮像素占比、玩家/敌机/子弹/敌弹/道具包围盒亮度）。

## 4. 页面与 HUD（index.html + css/style.css + js/main.js）

- 布局：`#topbar`（标题 `#game-title` + `#hud` 五项）→ `#stage`（`#game-canvas` + `#overlay`）→ `#controls`（提示 + `#btn-pause` + `#btn-restart`）。
- 响应式：`#stage` 宽度 `min(96vw, calc((100vh - 130px) * 16 / 9), 960px)` + `aspect-ratio: 16/9`；
  `html,body{overflow:hidden}` 且 `#app{height:100vh;width:100vw}` → 1440×900、1280×720 均无滚动条且画布完整可见。
- 对比度：HUD 标签 `#cbd5e1`、数值 `#f8fafc` 位于 `#0b1220` 卡片上（对比度约 12:1 / 17:1）；标题 `#8fe3ff`、遮罩正文 `#dbe7ff`。
- 遮罩 `#overlay`：`ready` 标题「星港防线」；`paused`「已暂停」+ 按钮文案变「继续」；`gameover`「游戏结束」+ 最终得分/最高分；
  `victory`「胜利」+ 最终得分/最高分；`playing` 时加 `hidden` 类隐藏；`paused` 隐藏 `#overlay-actions`（难度/开始按钮）。
- 最高分：`localStorage` 键 `sf_highscore`；`syncUI()` 里当 `score > high` 立即写入并刷新 `#hud-high`；`#hud-wave` 为 `"{wave}/5"`。
- 实时循环：`requestAnimationFrame` 累加 `dt`，按 1/60 步长执行 `engine.step(1)`（每帧最多 8 步，防卡顿追帧）；
  非 `playing` 状态清零累加器，暂停即冻结。**`__game.step(n)` 同步跑逻辑并 `syncUI()`**，所以脚本化场景与真实操作共享同一实例、同一渲染结果。

## 5. 输入（js/input.js）与音效（js/audio.js）

- 键盘：window `keydown/keyup` → `engine.key(e.code, down)`；方向键/空格 `preventDefault`；重按键（`e.repeat`）不重复触发
  P/R/Enter/Space。指针：canvas 的 `pointerdown/pointermove`（鼠标需按住，`buttons>0`）按显示矩形映射到逻辑坐标 → `engine.pointer(x,y)`。
- 按钮：`#btn-start` = 应用 `#difficulty-select` 的值 → `engine.key('Enter', true)`；`#btn-pause` → `KeyP`；`#btn-restart` → 应用难度 → `KeyR`。
- 音效：首次用户手势时 `AudioContext.resume()`；`ensure()` 在无 `AudioContext`/构造失败时返回 null，所有 `tone()` 调用包在 `try/catch`，
  不会抛错或阻塞（S04 专门验证）。

## 6. 判分器（verifier/）设计

- `oracle.py`：从规格独立实现的 Python 引擎（`Engine` 类 + `run_ops` + `replay_to_ops`）。
- `goldens.json`：24 个 Q 场景的 ops 与 oracle 期望快照（含通关回放的全部检查点与终态）。
- `run_verifier.py`：
  - 用 `ThreadingHTTPServer` 把 `<target>` 目录以临时端口 `127.0.0.1` 静态服务；
  - Playwright 驱动系统 Chrome 无头；所有脚本化场景在**单个 `page.evaluate`** 内同步执行（`reset(seed,diff)` 起算，结束后 `freeze`/`pause`），
    避免 rAF 实时循环插入；
  - Q 组先复核 goldens 与 oracle 一致，再与浏览器快照逐字段 deep-equal（数字按 float 比较，零容差）；
  - V 组用真实 `getImageData` / `page.screenshot` + Pillow；F 组用真实点击/键盘/鼠标事件与 DOM 文本；S 组监听 console/pageerror/request；
  - 报告 `report.json`：`summary.{total,passed,failed,overall,groups,elapsed_seconds}` + `checks[56]`。
- `check_discrimination.py`：拷 reference → `.work/disc/<id>/ws` → 应用 `variants/<id>/variant.json`（整文件替换/精确 patch）→ 跑 `run_verifier.py`
  → 断言 ALT=56/56 PASS、S1–S9 FAIL 且命中各自 `must_fail`。
- 防作弊思路：Q 组期望值来自**独立语言实现**的 oracle 而非参考 JS；场景覆盖首 tick、首发射击、钳制、指针、暂停、重开、可重复性、
  三档难度、连击/倍率、道具、碎片、Boss、冻结、通关、3 段回放，任何硬编码/伪造快照都会在多个场景暴露；
  lazily 去掉任一机制（射击/扣血/倍率/波次/道具/分裂/难度/确定性）都会被对应检查抓住。

## 7. 已知边界

- `render.js` 使用 `ctx.roundRect`（Chrome 99+ / Node 不受影响）；不支持该 API 的旧浏览器仅影响 Boss 机身绘制，不影响引擎与判分（判分用系统 Chrome）。
- 参考实现的 DOM id/类名即为 `GAME_SPEC.md §8` 的契约；ALT 变体复用同一渲染器与 main.js，只替换引擎，换一种内部结构验证「不同正确实现均通过」。

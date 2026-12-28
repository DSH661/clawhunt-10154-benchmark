# GAME_SPEC.md — 星港防线 / Starport Defense 数值与接口规格 v1.0

> 本文件是题面 `task/TASK.md` 的**逐条可判定规格**：参考成品 `solution/reference/` 与独立判分器
> `verifier/`（Python 复算 oracle + 真实 Chrome 黑盒）均按本规格实现。任何与规格等价的实现
> （不同代码组织、不同渲染细节）都应通过判分；判分只读取规格中公开的契约。

- 逻辑场地：**960 × 540**（16:9），坐标原点左上，x 向右、y 向下。
- 固定步长：`DT = 1/60 s`；一「tick」= 一次固定步长模拟。**所有模拟只发生在 `step()` 内**（真实页面用
  `requestAnimationFrame` 累加器按 `DT` 驱动 `step(1)`）。
- 引擎必须**纯确定性**：不使用 `Math.random` / `Date` / `performance.now` / 网络 / 外部存储；所有随机性来自
  种子驱动的 mulberry32 型 PRNG（§2）。

## 1. 状态机

`phase ∈ { "ready", "playing", "paused", "gameover", "victory" }`

| 迁移 | 触发 |
|---|---|
| (初始/`reset`) → `ready` | `reset(seed, difficulty)`；tick=0，wave=0，score=0 |
| `ready` → `playing` | `start()`（仅 `ready` 有效，返回 `true`；其他 phase 返回 `false` 且无副作用）；开局即第 1 波，tick 从 0 起算 |
| `playing` ↔ `paused` | `key("KeyP", true)` 或页面「暂停」按钮（仅这两个状态互相切换） |
| `playing` → `gameover` | 玩家生命降到 0（`hp <= 0` 时 `hp` 记 0） |
| `playing` → `victory` | 第 5 波清场（生成队列空且场上无敌人） |
| 任意 → 重开 | `key("KeyR", true)`：等价于 `reset(当前seed, 当前难度)` 后立刻 `start()` |
| `gameover`/`victory` → 重开 | `key("Enter"/"Space", true)` 或「开始游戏/再来一局」按钮：同 `KeyR` |

`step(n)`：仅当 `phase == "playing"` 时逐 tick 推进；否则**完全不改变状态**（`paused`/`ready`/`gameover`/`victory` 下 tick、实体均冻结）。
`gameover`/`victory` 在导致该结果的那个 tick 内**仍执行完该 tick 的剩余阶段**（见 §6），之后不再推进。

## 2. 随机数与难度

### 2.1 PRNG（mulberry32 变体，32 位无符号状态）

`reset` 时 `rngState = seed >>> 0`。每次 `nextRand()`：

```
s = (rngState + 0x6D2B79F5) mod 2^32            ; rngState = s
t = (s XOR (s >>> 15))  （按 32 位无符号）
t = (t * (s OR 1))      mod 2^32                 ; Math.imul(t, s|1)
t = (t + ( (t XOR (t >>> 7)) * (t OR 61) )) mod 2^32
r = (t XOR (t >>> 14))  （32 位无符号）
返回 r / 4294967296
```

### 2.2 难度表 `DIFFS`

| difficulty | 页面文案 | playerHp | enemySpeed | bulletSpeed | fireInterval（tick） |
|---|---|---|---|---|---|
| `casual` | 休闲 | 5 | 0.85 | 0.85 | 10 |
| `standard` | 标准 | 3 | 1.00 | 1.00 | 12 |
| `expert` | 专家 | 2 | 1.25 | 1.25 | 14 |

`enemySpeed` 乘所有敌机位移（含横向 vx、Boss 进场与悬停）；`bulletSpeed` 乘 Boss 弹幕速度；
`fireInterval` 是玩家自动开火的周期（`tick % fireInterval == 0` 时开火）。

## 3. 玩家与输入

- 出生点 **(480, 480)**，半径 **14**，初始 `spread = 1`，`shield = 0`，`invuln = 0`。
- 键盘移动：`ArrowLeft/KeyA` 左、`ArrowRight/KeyD` 右、`ArrowUp/KeyW` 上、`ArrowDown/KeyS` 下；
  每 tick 位移 = 方向分量 × **5**（x、y 独立，斜向不归一化）；钳制 **x ∈ [14, 946]，y ∈ [14, 526]**。
- 指针/触控：`pointer(x, y)` 在 `playing` 时立即把玩家放到 `clamp(x, 14, 946), clamp(y, 14, 526)`；
  其他 phase 无效。页面画布上的 pointerdown/pointermove（含鼠标按住拖动）按画布实际显示矩形线性映射到 960×540 逻辑坐标后调用 `pointer`。
- 自动开火：`tick % fireInterval == 0` 时，在 `(player.x, player.y - 16)` 生成 `SPREAD_BULLETS[spread]` 子弹，每个 `dmg = 1`，半径 `4`，`id = nextId++`：

| spread | 子弹 (vx, vy) 列表（按序生成） |
|---|---|
| 1 | `(0, -10)` |
| 2 | `(0, -10), (-2.2, -9.6), (2.2, -9.6)` |
| 3 | `(0, -10.5), (-1.8, -10.2), (1.8, -10.2), (-3.6, -9.0), (3.6, -9.0)` |

  子弹离场条件：`y < -20` 或 `x < -20` 或 `x > 980`。

## 4. 敌机、波次与 Boss

### 4.1 敌机表 `ENEMY_STATS`（出场 y = `-r`，基分见 score）

| kind | hp | 半径 r | vy | score | 运动 |
|---|---|---|---|---|---|
| `dart` 直线 | 2 | 16 | 1.6 | 100 | `y += 1.6 * enemySpeed` |
| `weaver` 蛇形 | 3 | 18 | 1.4 | 150 | `y += 1.4 * enemySpeed`；`x = baseX + 70 * wave(age * 0.01)` |
| `splitter` 分裂体 | 4 | 20 | 1.2 | 200 | `y += 1.2 * enemySpeed`；死亡时生成 2 枚 shard |
| `shard` 碎片 | 1 | 10 | 2.0 | 50 | `x += vx * enemySpeed; y += vy * enemySpeed`（vx = ±1.4） |
| `boss` 旗舰 | 60 | 56 | 1.0 | 2000 | 见 §4.3 |

- `wave(p) = 4 * |frac(p) - 0.5| - 1`，`frac(p) = p - floor(p)`（取值 -1..1 的三角波）；`age` 从 0 起，每 tick 先 `age += 1` 再按上式更新位置。
- weaver 的 `baseX` 为出场 x；shard 由 splitter 死亡时在 `(x-12, y)`（vx=-1.4）与 `(x+12, y)`（vx=+1.4）生成，`id` 递增。
- 离场（逃脱）：`y - r > 540` 或 `x + r < 0` 或 `x - r > 960` → 移除该敌机，并把 `combo = 0, comboTimer = 0`（不扣血、不得分）。

### 4.2 波次生成（`_start_wave(w)`；波开始时 tick 记为 `base`）

| 波 w | 敌机种类池 | 数量 count |
|---|---|---|
| 1 | `["dart"]` | 6 |
| 2 | `["dart","weaver"]` | 8 |
| 3 | `["dart","weaver","splitter"]` | 10 |
| 4 | `["dart","weaver","splitter"]` | 12 |
| 5 | 特殊：Boss + 2 dart | 3 |

- `w = 1..4`：对 `i = 0..count-1` 依次执行两次 PRNG：
  1. `kind = kinds[floor(nextRand() * kinds.length)]`
  2. `baseX = 80 + floor(nextRand() * 801)`（80..880 整数）
  事件 `atTick = base + 30 + i * 30`（首只 0.5 s 后出现，此后每 0.5 s 一只）。
- `w = 5`：不消耗 PRNG，固定 3 个事件：`(base+30, boss, 480)`、`(base+90, dart, 200)`、`(base+120, dart, 760)`。
- 事件只在 `tick >= atTick` 的该 tick 的阶段 E 生成敌机（每 tick 至多按队列顺序弹出所有 `atTick <= tick` 的事件）。
- 清场判定（阶段 O，仅 `phase == "playing"`）：若 `waveClearAt == null` 且队列空且场上无敌人：`wave == 5` → `phase = "victory"`；否则 `waveClearAt = tick + 60`。若 `waveClearAt != null` 且 `tick >= waveClearAt` → `waveClearAt = null; _start_wave(wave + 1)`（新波 `base = 当前 tick`）。

### 4.3 Boss

- 生成：`y = -56, x = baseX = 480`。
- 每 tick：若 `y < 110`：`y = min(110, y + 1.0 * enemySpeed)`，`x = baseX (480)`；
  否则：`y = 110`，`x = 480 + 240 * wave(age * 0.003)`。
- 弹幕：每 tick 在阶段 H 检查所有 Boss：若 `y >= 110` 且 `age % 40 == 0`，从 `(x, y + 50)` 生成 3 枚敌弹，
  `vx ∈ {-1.2, 0, 1.2} * bulletSpeed`，`vy = 3.0 * bulletSpeed`，半径 `6`，`id = nextId++`（按 vx 顺序）。
- 敌弹离场：`y > 560` 或 `x < -20` 或 `x > 980`。
- Boss 不移动出界；必须被击杀（60 点伤害）才能清场。

## 5. 碰撞、得分、连击、道具、受伤

- 圆碰撞判定（`≤`）：`dx² + dy² ≤ (r1 + r2)²`。
- **玩家子弹 vs 敌机**（阶段 J）：按子弹 id 顺序遍历每颗子弹，对当前敌人列表按 id 顺序找**第一只** `hp > 0` 且相交的敌人：
  `enemy.hp -= 1`，该子弹消失（一颗子弹每 tick 至多命中一只）。`hp > 0` 的敌人才会被命中（同 tick 已死的敌人不再吸收子弹）。
- **死亡结算**（阶段 J2，按敌人列表顺序）：`hp <= 0` 的敌人：
  1. `kills += 1`；`combo += 1`；`comboTimer = 180`；
  2. `mult = 1 + min(3, floor((combo - 1) / 4))`；`score += ENEMY_STATS[kind].score * mult`；
  3. 若 `kills % 5 == 0`：掉落道具 —— `spread < 3` 掉 `"spread"`；否则若 `shield == 0` 掉 `"shield"`；否则不掉。道具 `(x, y) = 敌机死亡位置`，`vy = 1.5`，`id = nextId++`；
  4. 若 `kind == "splitter"`：生成 2 枚 shard（见 §4.1），新 shard 排在本 tick 存活敌人列表**末尾**（按生成顺序），且同 tick 不再被子弹命中或受伤。
- **敌机 vs 玩家（碰撞/自爆）**（阶段 K）：相交 → 该敌机**移除**（不得分、不触发分裂/掉落）；玩家按 §5 受伤规则结算。
- **敌弹 vs 玩家**（阶段 L）：相交 → 该敌弹移除；玩家按 §5 受伤规则结算。
- **受伤规则** `hitPlayer()`（仅 `phase == "playing"` 时有效）：
  - `invuln > 0` → 无效果；
  - 否则若 `shield > 0` → `shield = 0`，`invuln = 60`（无生命损失）；
  - 否则 → `hp -= 1`，`invuln = 90`；若 `hp <= 0` → `hp = 0`，`phase = "gameover"`。
- **道具**（阶段 M）：每 tick 先 `y += 1.5`；`y > 560` 移除；与玩家相交（半径 12 + 14）→ `spread` 类：`spread = min(3, spread + 1)`；`shield` 类：`shield = 1`；道具消失。
- **连击计时**（阶段 N）：`comboTimer > 0` 时 `comboTimer -= 1`，减到 0 时 `combo = 0`。
- **无敌倒计时**（阶段 B）：每 tick 开始时若 `invuln > 0` 则 `invuln -= 1`（先减，再做本 tick 碰撞判定）。

## 6. 单个 tick 的精确阶段顺序（`_tick()`，仅 `playing` 进入）

```
A. tick += 1
B. if invuln > 0: invuln -= 1
C. 键盘移动（5 px/轴，钳制）
D. 自动开火（tick % fireInterval == 0）
E. 弹出队列中 atTick <= tick 的全部事件并生成敌机（按队列顺序，id 递增）
F. 玩家子弹位移；移除离场子弹（y<-20 或 x<-20 或 x>980）
G. 敌机 age+=1 并按种类位移；移除离场敌机（并重置 combo=0, comboTimer=0）
H. Boss 弹幕（y>=110 且 age%40==0 时生成 3 枚敌弹）
I. 敌弹位移；移除离场敌弹（y>560 或 x<-20 或 x>980）
J. 玩家子弹 vs 敌机（逐子弹找第一只相交敌人，hp-=1，子弹消失）
J2. 死亡结算（按敌人列表顺序：kills/combo/score/道具/分裂体生成 shard 追加到存活列表末尾）
K. 敌机 vs 玩家（相交：移除敌机并 hurt()）
L. 敌弹 vs 玩家（相交：移除敌弹并 hurt()）
M. 道具 y+=1.5 → 移除 y>560 → 与玩家相交则拾取
N. comboTimer 递减（到 0 则 combo=0）
O. 清场/进波（仅 phase=="playing" 时执行）
```

`step(n)` 反复执行完整 tick `n` 次，直到 `phase != "playing"` 提前停止。

## 7. `window.__game` 测试接口（必须提供）

| 方法 | 语义 |
|---|---|
| `reset(seed, difficulty)` | 重置为 `ready`，采用给定种子（32 位无符号）与难度；返回 `snapshot()` |
| `start()` | `ready → playing`（开始第 1 波）；返回布尔值是否成功 |
| `step(n)` | 同步推进 n 个 tick（非 playing 时无操作） |
| `snapshot()` | 返回当前状态快照（JSON 可序列化，见 §7.1） |
| `key(code, down)` | 注入键盘事件（`code` 为 DOM `KeyboardEvent.code`，如 `"ArrowLeft"`, `"KeyP"`, `"KeyR"`, `"Enter"`, `"Space"`；`down` 为布尔） |
| `pointer(x, y)` | 注入指针/触控位置（逻辑坐标 960×540） |

- `key()` 约定：`Enter`/`Space` 在 `ready` 时等价 `start()`，在 `gameover`/`victory` 时等价重开；`KeyP` 在
  `playing`/`paused` 间切换；`KeyR` 任意状态立即重开；移动键（`ArrowLeft/Right/Up/Down`、`KeyA/D/W/S`）写入按键表。
- 页面必须使用**同一个**引擎实例：`__game` 调用后 HUD / 画布立即同步刷新；真实按键、按钮、指针事件与
  `__game` 操作作用在同一实例上。

### 7.1 `snapshot()` 结构（判分逐字段零容差比较）

```json
{
  "tick": 0, "phase": "ready", "wave": 0, "seed": 20260227, "difficulty": "standard",
  "rngState": 20260227, "nextId": 1, "score": 0, "combo": 0, "comboTimer": 0, "kills": 0,
  "waveClearAt": null, "queueRemaining": 0,
  "player": {"x": 480, "y": 480, "hp": 3, "maxHp": 3, "invuln": 0, "shield": 0, "spread": 1},
  "bullets":  [{"id": 1, "x": 480, "y": 454}],
  "enemies":  [{"id": 2, "kind": "dart", "x": 123.4, "y": 12.5, "hp": 2}],
  "ebullets": [{"id": 3, "x": 480, "y": 160}],
  "powerups": [{"id": 4, "kind": "spread", "x": 100, "y": 200}]
}
```

- 坐标/位置浮点数一律按 `floor(v * 1000 + 0.5) / 1000` **四舍五入到 3 位小数**后写入快照（JS 与 Python 同一公式）；
  整数保持整数。`seed`、`rngState` 为 0..4294967295 的无符号整数；`nextId` 为下一个将分配的实体 id（从 1 起）。
- 数组顺序 = 引擎内部列表顺序（生成顺序；死亡/离场后保持相对顺序；新 shard 追加到同 tick 存活列表末尾）。
- 快照字段集合必须与上例完全一致（不缺不多）。

## 8. 页面与视觉契约（DOM 标识）

| 元素 | 要求 |
|---|---|
| `<title>` | 包含「星港防线」 |
| `#game-canvas` | `<canvas width="960" height="540">`，CSS 16:9 自适应；页面主容器不得出现横向/纵向滚动溢出（1440×900、1280×720 均须成立） |
| `#hud-score` / `#hud-hp` / `#hud-wave` / `#hud-combo` / `#hud-high` | 文本分别为 得分整数 / 当前生命整数 / `"{wave}/5"`（未开局为 `0/5`）/ 连击整数 / 最高分整数；初始与每次状态变化后与引擎一致 |
| `.hud-label` 文本 | 得分、生命、波次、连击、最高分；与背景对比度 ≥ 4.5:1（WCAG） |
| `#overlay` + `#overlay-title` + `#overlay-text` | 非 `playing` 时可见（`playing` 时隐藏，class `hidden` 或 `display:none`）；`ready` 标题为「星港防线」；`paused` 标题「已暂停」；`gameover` 标题「游戏结束」且正文含最终得分；`victory` 标题「胜利」且正文含最终得分；可含 `#overlay-actions` |
| `#difficulty-select` | `<select>`，含 `option[value=casual/standard/expert]`，文案含 休闲/标准/专家；`ready`/`gameover`/`victory` 时可见；改变即按新难度 `reset(当前seed, 新难度)` |
| `#btn-start` | 按钮，文案「开始游戏」（`ready`）/「再来一局」（`gameover`/`victory`）；点击 = 应用难度选择并开始/重开 |
| `#btn-pause` | 按钮，文案「暂停」（非暂停时）/「继续」（暂停时）；点击切换暂停/继续 |
| `#btn-restart` | 按钮，文案「重新开始」；点击 = 以当前种子/难度重开并开始 |
| 最高分 | `localStorage` 键 **`sf_highscore`**：分数超过历史最高时立即写入（十进制整数字符串）；刷新页面后保留并显示在 `#hud-high` |

画布绘制要求（可由像素检查判定）：

- 玩家飞船绘制在 `(player.x, player.y)` 附近（±22 逻辑像素框内有明显亮色像素，亮度 ≥ 140 至少 8 个）；
- 存活敌机在其半径包围盒内非空（明显亮色像素 ≥ 2% 盒面积，≥ 2 种颜色）；
- 玩家子弹、Boss 敌弹、道具在其位置附近可见；
- 战斗画面（开局 200 tick，标准难度种子 20260227）整帧非背景像素（亮度 > 45）≥ 0.4%，量化颜色 ≥ 12 种；
- 必须**离线可用**：全部资源同源静态文件，无外部网络请求（无 CDN、无第三方脚本、无字体/图片外链），
  加载与运行期间 console error / pageerror / 失败请求均为 0；
- 音效为可选加分项，但必须用 WebAudio 合成（无音频文件），且在 `AudioContext` 不可用时不得抛错、不得阻塞游戏。

## 9. 固定数据与回放

- `task/data/spawns.json`：种子 `20260227` 的 5 波生成配置（`sf-spawns-v1`），由 PRNG 规则生成，可用于核对。
- `task/data/inputs/replay-*.json`：脚本化输入回放（`sf-replay-v1`）：

```json
{
  "format": "sf-replay-v1", "seed": 20260227, "difficulty": "standard",
  "final_tick": 300,
  "events": [
    {"tick": 0, "type": "key", "code": "ArrowLeft", "down": true},
    {"tick": 80, "type": "pointer", "x": 300.5, "y": 420.25}
  ],
  "checkpoints": [60, 120, 300]
}
```

  执行语义：`reset(seed, difficulty); start();` 然后 `t = 0..final_tick-1`：**先**按列表顺序应用所有 `tick == t`
  的事件（`key`/`pointer`），**再** `step(1)`；`t+1 ∈ checkpoints` 时记录一次 `snapshot()`。最终状态即 `tick == final_tick` 的快照。
  `replay-victory.json` 是一段**仅用方向键**的完整通关输入（casual，种子 20260227）：执行后必须得到
  `phase == "victory"`, `wave == 5`, `tick == 3077`, `score == 14200`, `kills == 51`, `player.spread == 3`。

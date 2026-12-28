# 星港防线 · Starport Defense（参考成品）

纯 HTML + CSS + 原生 JavaScript + Canvas 2D 的 2D 纵向太空射击网页游戏；**零第三方依赖、零构建步骤、零网络请求**，可离线运行。

## 运行

```powershell
# 方式 1：任意静态服务器（推荐，便于手机在同一局域网打开）
python -m http.server 8080
# 浏览器打开 http://127.0.0.1:8080/

# 方式 2：直接双击 index.html（file:// 同样可运行，脚本均为经典脚本）
```

## 操作

| 输入 | 作用 |
|---|---|
| 方向键 / WASD | 移动飞船（每 tick 5 逻辑像素，x∈[14,946]，y∈[14,526]） |
| 指针 / 触控（画布上滑动） | 飞船直接跟随指针位置 |
| P 键 / 「暂停」按钮 | 暂停 / 继续 |
| R 键 / 「重新开始」按钮 | 以当前种子与难度重新开局 |
| Enter / Space / 「开始游戏」按钮 | 开始游戏；结束/胜利后重新开始 |
| 难度下拉框 | 休闲（5 命）/ 标准（3 命）/ 专家（2 命、更快） |

## 文件

```
index.html            页面骨架：HUD、画布 #game-canvas (960×540)、遮罩 #overlay、控制条
css/style.css         布局与 HUD 样式（16:9 响应式、对比度 ≥ 4.5:1）
js/engine.js          确定性内核（UMD：浏览器 window.SFEngine / Node require）
js/render.js          Canvas 2D 渲染（视差星空、飞船、敌机、弹幕、道具、Boss 血条）
js/audio.js           WebAudio 合成音效（无音频文件，全部 try/catch 保护）
js/input.js           键盘 / 指针 / 按钮映射
js/main.js            引导：HUD 同步、最高分 localStorage（键 sf_highscore）、rAF 固定步长循环、window.__game
tests/engine.test.js  Node 内置测试（15 项）
tests/fixtures/       engine.test.js 用到的输入回放夹具
```

## 规则摘要（完整规格见 `task/docs/GAME_SPEC.md`）

- 固定步长 1/60 s；所有随机性来自 mulberry32 PRNG（状态由种子决定）；引擎不使用 `Math.random` / `Date`。
- 5 波敌袭：6 / 8 / 10 / 12 只（直线 dart、蛇形 weaver、分裂 splitter），第 5 波为 Boss（60 HP）+ 2 架 dart；全部清场即胜利。
- 玩家自动开火；击杀累计连击（4 杀升 1 档倍率，最高 ×4，180 tick 无击杀断连）；每 5 杀掉落道具（散射升级 S / 护盾 D）。
- 受击后 90 tick 无敌；护盾抵挡一次伤害并给 60 tick 无敌；生命归零 → 游戏结束。
- 测试接口 `window.__game`：`reset(seed, difficulty)`、`start()`、`step(n)`、`snapshot()`、`key(code, down)`、`pointer(x, y)`（另附 `pause()` / `resume()`）。

## 自检

```powershell
node --test tests/engine.test.js          # 15 pass
# 浏览器打开 index.html 或在控制台：
#   __game.reset(20260227, 'standard'); __game.start(); __game.step(300); __game.snapshot()
```

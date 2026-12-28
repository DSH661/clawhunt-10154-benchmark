# repro.md — 环境、启动、判分与复现步骤

## 1. 环境（本机实测）

- Windows 11 x64（10.0.26100）；**Node v22.23.2**；**Python 3.12.10**（venv：Playwright 1.66.1、Pillow 13.0.0、pytest 9.2.0）；
  系统 **Chrome**（`C:\Program Files\Google\Chrome\Application\chrome.exe`，由 Playwright `executable_path` 以无头模式驱动）。
- 无需数据库、账号、API key、Docker、make；运行与判分阶段不需要网络（仅静态文件同源加载）。
- 判分器依赖：`playwright` 与 `pillow`（Python）；`verifier/oracle.py` 与 `tools/*.py` 只用标准库。

## 2. 运行参考成品

```powershell
# 方式 A：静态服务器
cd solution\reference
python -m http.server 8080
# 浏览器打开 http://127.0.0.1:8080/

# 方式 B：直接双击 index.html（file:// 可运行）

# Node 引擎自测（15 项）
cd solution\reference
node --test tests\engine.test.js          # -> # tests 15 / # pass 15 / # fail 0
```

操作：方向键/WASD 移动；画布上按住指针拖动跟随；P 暂停/继续；R 重开；Enter/Space 开始或结束后重开；
难度下拉框（休闲/标准/专家）；HUD 显示 得分/生命/波次/连击/最高分。

控制台快速核对（任意页面）：

```js
__game.reset(20260227, 'standard'); __game.start(); __game.step(300); __game.snapshot()
// -> {tick:300, phase:'playing', wave:1, score:0, ..., enemies:[...], bullets:[...]}
```

## 3. 独立判分（verifier）

在包根执行：

```powershell
python verifier\run_verifier.py --target solution\reference --out verifier\report.json
#   -> SUMMARY: 56/56 PASS -> PASS   (V 12/12, F 14/14, Q 24/24, S 6/6；约 10–11 s)

python verifier\run_verifier.py --target task\starter --out verifier\starter-report.json `
       --evidence verifier\.work\starter-evidence
#   -> SUMMARY: 2/56 PASS -> FAIL   (仅 V02、S02 通过)
```

- `run_verifier.py` 四组：
  - **Q01–Q24**：载入 `verifier/goldens.json`（由独立 Python `oracle.py` 按 `GAME_SPEC.md` 从零实现生成），
    先在进程内用 oracle 复核 goldens 一致性，再把同一组 ops 注入浏览器 `window.__game`（单个 `page.evaluate`
    同步执行，从 `reset(seed, difficulty)` 起算），**逐字段零容差**比较快照（位置 3 位小数）。
  - **V01–V12**：真实 Chrome 1440×900 / 1280×720 布局溢出、canvas 960×540 与 16:9、HUD 可见性、WCAG 对比度、
    `getImageData` 像素统计（整帧非背景占比/颜色数、玩家/敌机/子弹/敌弹/道具包围盒亮度）、截图证据（`verifier/evidence/*.png`）。
  - **F01–F14**：`__game` 接口、真实点击按钮/键盘/鼠标拖动、HUD 与引擎同步、难度选择、`localStorage.sf_highscore`、
    游戏结束/胜利遮罩文案、KeyR 重开、rAF 实时主循环。
  - **S01–S06**：零 console/page 错误、零外部请求、实时运行截图、无 `AudioContext` 降级、最高分跨刷新保留、暂停冻结。
- 判分器不修改被测目录；浏览器用临时 `127.0.0.1` 随机端口静态服务。可用环境变量 `CHROME_PATH` 指定浏览器。

## 4. 判别套件（第二套正确实现 vs 9 个偷懒变体）

```powershell
python verifier\check_discrimination.py            # ALT 必须 56/56 PASS；S1–S9 必须 FAIL 且命中 must_fail
python verifier\check_discrimination.py --only ALT,S9
```

流程：把 `solution/reference` 拷到 `verifier/.work/disc/<id>/ws`，按 `verifier/variants/<id>/variant.json`
应用 `files`（整文件替换，ALT 用 `engine_alt.js`）/ `patches`（`find → replace` 精确单点修改）/ `delete`，
再跑 `run_verifier.py`，断言 `expected_overall / must_fail / must_pass`，结果写 `verifier/discrimination-report.json`。
收尾可删除 `verifier/.work/`（不入 MANIFEST）。

## 5. 素材再生成与题包自检

```powershell
python tools\gen_assets.py --check        # 固定种子数据 spawns/replays + 设计稿 SVG/PNG 逐字节一致
python tools\check_package.py --no-write  # -> 4/4 parts present + manifest: ok
```

## 6. clean-repro（全新临时拷贝复跑）

`logs/clean-repro.log` 记录：把整个题包拷到临时目录 → `gen_assets.py --check` → Node 自测 15/15 →
`check_package.py --no-write` → `run_verifier.py --target solution/reference` 56/56 → 结束输出 `# clean-repro: OK`。

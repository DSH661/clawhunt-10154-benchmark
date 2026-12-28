/* 星港防线 — bootstrap: engine + renderer + HUD + input + test interface (window.__game). */
(function (root) {
  'use strict';

  var WIDTH = 960, HEIGHT = 540;
  var DEFAULT_SEED = 20260227;
  var HIGH_KEY = 'sf_highscore';

  var doc = root.document;
  var canvas = doc.getElementById('game-canvas');
  var el = {
    score: doc.getElementById('hud-score'),
    hp: doc.getElementById('hud-hp'),
    wave: doc.getElementById('hud-wave'),
    combo: doc.getElementById('hud-combo'),
    high: doc.getElementById('hud-high'),
    overlay: doc.getElementById('overlay'),
    title: doc.getElementById('overlay-title'),
    text: doc.getElementById('overlay-text'),
    actions: doc.getElementById('overlay-actions'),
    select: doc.getElementById('difficulty-select'),
    btnStart: doc.getElementById('btn-start'),
    btnPause: doc.getElementById('btn-pause'),
    btnRestart: doc.getElementById('btn-restart')
  };

  function readHigh() {
    try {
      var v = parseInt(root.localStorage.getItem(HIGH_KEY) || '0', 10);
      return isNaN(v) || v < 0 ? 0 : v;
    } catch (err) { return 0; }
  }
  function writeHigh(v) {
    try { root.localStorage.setItem(HIGH_KEY, String(v)); } catch (err) { /* ignore */ }
  }

  var high = readHigh();
  var engine = root.SFEngine.create(DEFAULT_SEED, el.select ? el.select.value : 'standard');
  var renderer = root.SFXRender.createRenderer(canvas);
  var audio = root.SFXAudio.createAudio();
  var prev = { kills: 0, hp: 0, spread: 1, shield: 0, wave: 0 };

  function show(node, on) {
    if (!node) return;
    if (on) node.classList.remove('hidden');
    else node.classList.add('hidden');
  }

  function syncUI() {
    var p = engine.player;
    var ph = engine.phase;

    if (engine.score > high) { high = engine.score; writeHigh(high); }

    if (el.score) el.score.textContent = String(engine.score);
    if (el.hp) el.hp.textContent = String(p.hp);
    if (el.wave) el.wave.textContent = (engine.wave > 0 ? engine.wave : 0) + '/5';
    if (el.combo) el.combo.textContent = String(engine.combo);
    if (el.high) el.high.textContent = String(high);
    if (el.btnPause) el.btnPause.textContent = ph === 'paused' ? '继续' : '暂停';

    if (ph === 'playing') {
      show(el.overlay, false);
    } else {
      show(el.overlay, true);
      var showActions = ph !== 'paused';
      show(el.actions, showActions);
      if (el.select) show(el.select, true);
      if (ph === 'ready') {
        if (el.title) el.title.textContent = '星港防线';
        if (el.text) el.text.textContent = '守住星港：击退 5 波敌袭并击败舰队旗舰。';
        if (el.btnStart) el.btnStart.textContent = '开始游戏';
      } else if (ph === 'paused') {
        if (el.title) el.title.textContent = '已暂停';
        if (el.text) el.text.textContent = '按 P 或点击「继续」恢复游戏。';
      } else if (ph === 'gameover') {
        if (el.title) el.title.textContent = '游戏结束';
        if (el.text) el.text.textContent = '最终得分 ' + engine.score + ' · 最高分 ' + high + '。按 R 或点击「再来一局」重新开始。';
        if (el.btnStart) el.btnStart.textContent = '再来一局';
      } else if (ph === 'victory') {
        if (el.title) el.title.textContent = '胜利';
        if (el.text) el.text.textContent = '星港防线守住了！最终得分 ' + engine.score + ' · 最高分 ' + high + '。按 R 或点击「再来一局」重新开始。';
        if (el.btnStart) el.btnStart.textContent = '再来一局';
      }
    }

    // audio cues (no-ops until a user gesture unlocks audio; fully guarded)
    if (engine.kills > prev.kills) audio.boom();
    if (p.hp < prev.hp) audio.hit();
    if (p.spread > prev.spread || p.shield > prev.shield) audio.powerup();
    if (engine.wave > prev.wave) audio.wave();
    prev.kills = engine.kills; prev.hp = p.hp; prev.spread = p.spread;
    prev.shield = p.shield; prev.wave = engine.wave;

    renderer.draw(engine);
  }

  // ---------------------------------------------------------------- __game API
  root.__game = {
    reset: function (seed, difficulty) {
      engine.reset(seed === undefined ? DEFAULT_SEED : seed, difficulty);
      prev = { kills: 0, hp: engine.player.hp, spread: engine.player.spread, shield: 0, wave: 0 };
      syncUI();
      return engine.snapshot();
    },
    start: function () { var ok = engine.start(); syncUI(); return ok; },
    step: function (n) { engine.step(n); syncUI(); return engine.snapshot(); },
    pause: function () { if (engine.phase === 'playing') { engine.key('KeyP', true); syncUI(); } return engine.phase; },
    resume: function () { if (engine.phase === 'paused') { engine.key('KeyP', true); syncUI(); } return engine.phase; },
    key: function (code, down) { engine.key(code, !!down); syncUI(); return engine.phase; },
    pointer: function (x, y) { engine.pointer(x, y); syncUI(); return engine.snapshot(); },
    snapshot: function () { return engine.snapshot(); }
  };

  // ---------------------------------------------------------------- input wiring
  function onChange() { syncUI(); }
  function onGesture() { audio.unlock(); }
  root.SFXInput.attach({ window: root, canvas: canvas, engine: engine, onChange: onChange, onGesture: onGesture });

  function pickDifficulty() {
    if (!el.select) return;
    var want = el.select.value;
    if (want !== engine.difficulty) engine.reset(engine.seed, want);
  }
  if (el.select) el.select.addEventListener('change', function () { pickDifficulty(); syncUI(); });
  if (el.btnStart) el.btnStart.addEventListener('click', function () {
    onGesture();
    pickDifficulty();
    engine.key('Enter', true);
    syncUI();
  });
  if (el.btnPause) el.btnPause.addEventListener('click', function () {
    onGesture();
    engine.key('KeyP', true);
    syncUI();
  });
  if (el.btnRestart) el.btnRestart.addEventListener('click', function () {
    onGesture();
    pickDifficulty();
    engine.key('KeyR', true);
    syncUI();
  });

  // ---------------------------------------------------------------- realtime loop
  var last = null;
  var acc = 0;
  function frame(now) {
    if (last === null) last = now;
    var dt = Math.min(0.1, Math.max(0, (now - last) / 1000));
    last = now;
    if (engine.phase === 'playing') {
      acc += dt;
      var steps = 0;
      while (acc >= 1 / 60 && steps < 8) { engine.step(1); acc -= 1 / 60; steps += 1; }
      if (acc > 0.25) acc = 0;
      if (steps > 0) syncUI();
    } else {
      acc = 0;
    }
    root.requestAnimationFrame(frame);
  }

  prev.hp = engine.player.hp;
  syncUI();
  root.requestAnimationFrame(frame);
})(typeof globalThis !== 'undefined' ? globalThis : this);

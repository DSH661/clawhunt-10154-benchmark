/* 星港防线 / Starport Defense — deterministic simulation core.
 * Pure logic: no DOM, no timers, no Math.random, no Date. UMD: browser global SFEngine, Node require().
 * Implements GAME_SPEC.md v1.0 (fixed step 1/60s, mulberry32 PRNG, 5 waves).
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.SFEngine = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var WIDTH = 960, HEIGHT = 540, DT = 1 / 60;

  var PLAYER_R = 14, PLAYER_SPEED = 5, PLAYER_START_X = 480, PLAYER_START_Y = 480;
  var X_MIN = 14, X_MAX = 946, Y_MIN = 14, Y_MAX = 526;
  var FIRE_Y_OFFSET = 16, BULLET_R = 4, BULLET_OFFSCREEN_Y = -20, BULLET_OFFSCREEN_X = 20;
  var COMBO_WINDOW = 180, COMBO_STEP = 4, COMBO_MAX_MULT = 4;
  var POWERUP_R = 12, POWERUP_VY = 1.5, POWERUP_DROP_EVERY = 5;
  var INVULN_HIT = 90, INVULN_SHIELD = 60;

  var TOTAL_WAVES = 5, WAVE_FIRST_SPAWN_DELAY = 30, WAVE_SPAWN_SPACING = 30, WAVE_CLEAR_DELAY = 60;
  var WAVE_KINDS = {
    1: ['dart'],
    2: ['dart', 'weaver'],
    3: ['dart', 'weaver', 'splitter'],
    4: ['dart', 'weaver', 'splitter']
  };
  var WAVE_COUNT = { 1: 6, 2: 8, 3: 10, 4: 12 };
  var SPAWN_X_MIN = 80, SPAWN_X_SPAN = 801;

  var BOSS_HOVER_Y = 110, BOSS_AMP = 240, BOSS_FREQ = 0.003, BOSS_FIRE_PERIOD = 40;
  var BOSS_BULLET_OFFSET_Y = 50, BOSS_BULLET_VX = [-1.2, 0, 1.2], BOSS_BULLET_VY = 3;
  var EBULLET_R = 6, EBULLET_Y_MAX = 560;

  var DIFFS = {
    casual:   { hp: 5, enemySpeed: 0.85, fireInterval: 10, bulletSpeed: 0.85 },
    standard: { hp: 3, enemySpeed: 1.0,  fireInterval: 12, bulletSpeed: 1.0 },
    expert:   { hp: 2, enemySpeed: 1.25, fireInterval: 14, bulletSpeed: 1.25 }
  };

  var ENEMY_STATS = {
    dart:     { hp: 2,  r: 16, vy: 1.6, score: 100, freq: 0 },
    weaver:   { hp: 3,  r: 18, vy: 1.4, score: 150, freq: 0.01 },
    splitter: { hp: 4,  r: 20, vy: 1.2, score: 200, freq: 0 },
    shard:    { hp: 1,  r: 10, vy: 2.0, score: 50,  freq: 0 },
    boss:     { hp: 60, r: 56, vy: 1.0, score: 2000, freq: 0 }
  };

  var SPREAD_BULLETS = {
    1: [[0, -10]],
    2: [[0, -10], [-2.2, -9.6], [2.2, -9.6]],
    3: [[0, -10.5], [-1.8, -10.2], [1.8, -10.2], [-3.6, -9], [3.6, -9]]
  };

  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
  function r3(v) { return Math.floor(v * 1000 + 0.5) / 1000; }
  function waveFn(p) {
    var frac = p - Math.floor(p);
    return 4 * Math.abs(frac - 0.5) - 1;
  }
  function overlap(ax, ay, ar, bx, by, br) {
    var dx = ax - bx, dy = ay - by, rr = ar + br;
    return dx * dx + dy * dy <= rr * rr;
  }

  function Engine(seed, difficulty) {
    this.reset(seed, difficulty);
  }

  Engine.prototype.reset = function (seed, difficulty) {
    if (seed !== undefined && seed !== null) this.seed = (seed >>> 0);
    if (difficulty !== undefined && difficulty !== null) this.difficulty = difficulty;
    if (this.seed === undefined) this.seed = 20260227;
    if (this.difficulty === undefined) this.difficulty = 'standard';
    var d = DIFFS[this.difficulty] || DIFFS.standard;
    this.rngState = this.seed >>> 0;
    this.tick = 0;
    this.phase = 'ready';
    this.wave = 0;
    this.score = 0;
    this.combo = 0;
    this.comboTimer = 0;
    this.kills = 0;
    this.nextId = 1;
    this.player = {
      x: PLAYER_START_X, y: PLAYER_START_Y,
      hp: d.hp, maxHp: d.hp, invuln: 0, shield: 0, spread: 1
    };
    this.keys = {};
    this.bullets = [];
    this.enemies = [];
    this.ebullets = [];
    this.powerups = [];
    this.queue = [];
    this.waveClearAt = null;
  };

  Engine.prototype.restart = function () {
    this.reset(this.seed, this.difficulty);
    this.start();
  };

  Engine.prototype.start = function () {
    if (this.phase !== 'ready') return false;
    this.phase = 'playing';
    this.tick = 0;
    this.wave = 1;
    this._startWave(1);
    return true;
  };

  // mulberry32-flavoured PRNG (see GAME_SPEC.md §2.1)
  Engine.prototype.nextRand = function () {
    var s = (this.rngState + 0x6D2B79F5) | 0;
    this.rngState = s >>> 0;
    var t = (s ^ (s >>> 15)) | 0;
    t = Math.imul(t, s | 1);
    var a = (t ^ (t >>> 7)) | 0;
    var b = t | 61;
    t = (t + Math.imul(a, b)) | 0;
    var r = (t ^ (t >>> 14)) >>> 0;
    return r / 4294967296;
  };

  Engine.prototype.key = function (code, down) {
    down = !!down;
    if (down) {
      if (code === 'Enter' || code === 'Space') {
        if (this.phase === 'ready') this.start();
        else if (this.phase === 'gameover' || this.phase === 'victory') this.restart();
        return;
      }
      if (code === 'KeyP') {
        if (this.phase === 'playing') this.phase = 'paused';
        else if (this.phase === 'paused') this.phase = 'playing';
        return;
      }
      if (code === 'KeyR') { this.restart(); return; }
    }
    this.keys[code] = down;
  };

  Engine.prototype.pointer = function (x, y) {
    if (this.phase === 'playing') {
      var p = this.player;
      p.x = clamp(+x, X_MIN, X_MAX);
      p.y = clamp(+y, Y_MIN, Y_MAX);
    }
  };

  Engine.prototype._startWave = function (w) {
    this.wave = w;
    this.waveClearAt = null;
    var base = this.tick, i;
    if (w <= 4) {
      var kinds = WAVE_KINDS[w], count = WAVE_COUNT[w];
      for (i = 0; i < count; i++) {
        var kind = kinds[Math.floor(this.nextRand() * kinds.length)];
        var bx = SPAWN_X_MIN + Math.floor(this.nextRand() * SPAWN_X_SPAN);
        this.queue.push({ atTick: base + WAVE_FIRST_SPAWN_DELAY + i * WAVE_SPAWN_SPACING, kind: kind, x: bx });
      }
    } else {
      this.queue.push({ atTick: base + 30, kind: 'boss', x: 480 });
      this.queue.push({ atTick: base + 90, kind: 'dart', x: 200 });
      this.queue.push({ atTick: base + 120, kind: 'dart', x: 760 });
    }
  };

  Engine.prototype._spawnEnemy = function (ev) {
    var st = ENEMY_STATS[ev.kind];
    this.enemies.push({
      id: this.nextId, kind: ev.kind, x: ev.x, y: -st.r,
      hp: st.hp, maxHp: st.hp, r: st.r, age: 0, baseX: ev.x, vx: 0, vy: st.vy
    });
    this.nextId += 1;
  };

  Engine.prototype._spawnShard = function (x, y, vx) {
    var st = ENEMY_STATS.shard;
    this.enemies.push({
      id: this.nextId, kind: 'shard', x: x, y: y,
      hp: st.hp, maxHp: st.hp, r: st.r, age: 0, baseX: x, vx: vx, vy: st.vy
    });
    this.nextId += 1;
  };

  Engine.prototype.hitPlayer = function () {
    if (this.phase !== 'playing') return;
    var p = this.player;
    if (p.invuln > 0) return;
    if (p.shield > 0) { p.shield = 0; p.invuln = INVULN_SHIELD; return; }
    p.hp -= 1;
    p.invuln = INVULN_HIT;
    if (p.hp <= 0) { p.hp = 0; this.phase = 'gameover'; }
  };

  Engine.prototype.step = function (n) {
    n = n === undefined ? 1 : (n | 0);
    for (var i = 0; i < n; i++) {
      if (this.phase !== 'playing') break;
      this._tick();
    }
  };

  Engine.prototype._tick = function () {
    var d = DIFFS[this.difficulty] || DIFFS.standard;
    var p = this.player, keys = this.keys, i, b, e, k;
    var spd = d.enemySpeed;

    // A. clock
    this.tick += 1;
    // B. invulnerability countdown
    if (p.invuln > 0) p.invuln -= 1;
    // C. keyboard movement (no diagonal normalisation)
    var dx = ((keys.ArrowRight || keys.KeyD) ? 1 : 0) - ((keys.ArrowLeft || keys.KeyA) ? 1 : 0);
    var dy = ((keys.ArrowDown || keys.KeyS) ? 1 : 0) - ((keys.ArrowUp || keys.KeyW) ? 1 : 0);
    p.x = clamp(p.x + dx * PLAYER_SPEED, X_MIN, X_MAX);
    p.y = clamp(p.y + dy * PLAYER_SPEED, Y_MIN, Y_MAX);
    // D. auto fire
    if (this.tick % d.fireInterval === 0) {
      var pat = SPREAD_BULLETS[p.spread];
      for (i = 0; i < pat.length; i++) {
        this.bullets.push({
          id: this.nextId, x: p.x, y: p.y - FIRE_Y_OFFSET,
          vx: pat[i][0], vy: pat[i][1]
        });
        this.nextId += 1;
      }
    }
    // E. spawn due wave events
    while (this.queue.length && this.queue[0].atTick <= this.tick) {
      this._spawnEnemy(this.queue.shift());
    }
    // F. move player bullets, drop off-screen
    for (i = 0; i < this.bullets.length; i++) {
      b = this.bullets[i]; b.x += b.vx; b.y += b.vy;
    }
    this.bullets = this.bullets.filter(function (bb) {
      return !(bb.y < BULLET_OFFSCREEN_Y || bb.x < -BULLET_OFFSCREEN_X || bb.x > WIDTH + BULLET_OFFSCREEN_X);
    });
    // G. move enemies
    for (i = 0; i < this.enemies.length; i++) {
      e = this.enemies[i];
      e.age += 1;
      k = e.kind;
      if (k === 'dart') e.y += 1.6 * spd;
      else if (k === 'weaver') { e.y += 1.4 * spd; e.x = e.baseX + 70 * waveFn(e.age * 0.01); }
      else if (k === 'splitter') e.y += 1.2 * spd;
      else if (k === 'shard') { e.x += e.vx * spd; e.y += e.vy * spd; }
      else if (k === 'boss') {
        if (e.y < BOSS_HOVER_Y) { e.y = Math.min(BOSS_HOVER_Y, e.y + 1.0 * spd); e.x = e.baseX; }
        else { e.y = BOSS_HOVER_Y; e.x = 480 + BOSS_AMP * waveFn(e.age * BOSS_FREQ); }
      }
    }
    var self = this;
    this.enemies = this.enemies.filter(function (ee) {
      if (ee.y - ee.r > HEIGHT || ee.x + ee.r < 0 || ee.x - ee.r > WIDTH) {
        self.combo = 0; self.comboTimer = 0; return false;
      }
      return true;
    });
    // H. boss firing
    for (i = 0; i < this.enemies.length; i++) {
      e = this.enemies[i];
      if (e.kind === 'boss' && e.y >= BOSS_HOVER_Y && e.age % BOSS_FIRE_PERIOD === 0) {
        for (var vi = 0; vi < BOSS_BULLET_VX.length; vi++) {
          this.ebullets.push({
            id: this.nextId, x: e.x, y: e.y + BOSS_BULLET_OFFSET_Y,
            vx: BOSS_BULLET_VX[vi] * d.bulletSpeed, vy: BOSS_BULLET_VY * d.bulletSpeed
          });
          this.nextId += 1;
        }
      }
    }
    // I. move enemy bullets
    for (i = 0; i < this.ebullets.length; i++) { b = this.ebullets[i]; b.x += b.vx; b.y += b.vy; }
    this.ebullets = this.ebullets.filter(function (bb) {
      return !(bb.y > EBULLET_Y_MAX || bb.x < -20 || bb.x > WIDTH + 20);
    });
    // J. player bullets vs enemies
    var surviving = [];
    for (i = 0; i < this.bullets.length; i++) {
      b = this.bullets[i];
      var hit = false;
      for (var j = 0; j < this.enemies.length; j++) {
        e = this.enemies[j];
        if (e.hp > 0 && overlap(b.x, b.y, BULLET_R, e.x, e.y, e.r)) { e.hp -= 1; hit = true; break; }
      }
      if (!hit) surviving.push(b);
    }
    this.bullets = surviving;
    // J2. deaths
    var alive = [];
    for (i = 0; i < this.enemies.length; i++) {
      e = this.enemies[i];
      if (e.hp > 0) { alive.push(e); continue; }
      this.kills += 1;
      this.combo += 1;
      this.comboTimer = COMBO_WINDOW;
      var mult = 1 + Math.min(COMBO_MAX_MULT - 1, Math.floor((this.combo - 1) / COMBO_STEP));
      this.score += ENEMY_STATS[e.kind].score * mult;
      if (this.kills % POWERUP_DROP_EVERY === 0) {
        var pk = null;
        if (p.spread < 3) pk = 'spread';
        else if (p.shield === 0) pk = 'shield';
        if (pk !== null) {
          this.powerups.push({ id: this.nextId, kind: pk, x: e.x, y: e.y, vy: POWERUP_VY });
          this.nextId += 1;
        }
      }
      if (e.kind === 'splitter') {
        this._spawnShard(e.x - 12, e.y, -1.4);
        this._spawnShard(e.x + 12, e.y, 1.4);
      }
    }
    this.enemies = alive;
    // K. enemies vs player (ram): enemy removed, player may be hit
    var kept = [];
    for (i = 0; i < this.enemies.length; i++) {
      e = this.enemies[i];
      if (overlap(e.x, e.y, e.r, p.x, p.y, PLAYER_R)) this.hitPlayer();
      else kept.push(e);
    }
    this.enemies = kept;
    // L. enemy bullets vs player
    kept = [];
    for (i = 0; i < this.ebullets.length; i++) {
      b = this.ebullets[i];
      if (overlap(b.x, b.y, EBULLET_R, p.x, p.y, PLAYER_R)) this.hitPlayer();
      else kept.push(b);
    }
    this.ebullets = kept;
    // M. powerups
    for (i = 0; i < this.powerups.length; i++) this.powerups[i].y += POWERUP_VY;
    kept = [];
    for (i = 0; i < this.powerups.length; i++) {
      var pu = this.powerups[i];
      if (pu.y > HEIGHT + 20) continue;
      if (overlap(pu.x, pu.y, POWERUP_R, p.x, p.y, PLAYER_R)) {
        if (pu.kind === 'spread') p.spread = Math.min(3, p.spread + 1);
        else if (pu.kind === 'shield') p.shield = 1;
        continue;
      }
      kept.push(pu);
    }
    this.powerups = kept;
    // N. combo timer
    if (this.comboTimer > 0) {
      this.comboTimer -= 1;
      if (this.comboTimer === 0) this.combo = 0;
    }
    // O. wave progression
    if (this.phase === 'playing') {
      if (this.waveClearAt === null && this.queue.length === 0 && this.enemies.length === 0) {
        if (this.wave === TOTAL_WAVES) this.phase = 'victory';
        else this.waveClearAt = this.tick + WAVE_CLEAR_DELAY;
      } else if (this.waveClearAt !== null && this.tick >= this.waveClearAt) {
        this._startWave(this.wave + 1);
      }
    }
  };

  Engine.prototype.snapshot = function () {
    var p = this.player;
    return {
      tick: this.tick, phase: this.phase, wave: this.wave, seed: this.seed >>> 0,
      difficulty: this.difficulty, rngState: this.rngState >>> 0, nextId: this.nextId,
      score: this.score, combo: this.combo, comboTimer: this.comboTimer, kills: this.kills,
      waveClearAt: this.waveClearAt, queueRemaining: this.queue.length,
      player: { x: r3(p.x), y: r3(p.y), hp: p.hp, maxHp: p.maxHp, invuln: p.invuln, shield: p.shield, spread: p.spread },
      bullets: this.bullets.map(function (b) { return { id: b.id, x: r3(b.x), y: r3(b.y) }; }),
      enemies: this.enemies.map(function (e) { return { id: e.id, kind: e.kind, x: r3(e.x), y: r3(e.y), hp: e.hp }; }),
      ebullets: this.ebullets.map(function (b) { return { id: b.id, x: r3(b.x), y: r3(b.y) }; }),
      powerups: this.powerups.map(function (u) { return { id: u.id, kind: u.kind, x: r3(u.x), y: r3(u.y) }; })
    };
  };

  return {
    Engine: Engine,
    create: function (seed, difficulty) { return new Engine(seed, difficulty); },
    WIDTH: WIDTH, HEIGHT: HEIGHT, DT: DT,
    DIFFS: DIFFS, ENEMY_STATS: ENEMY_STATS, SPREAD_BULLETS: SPREAD_BULLETS,
    TOTAL_WAVES: TOTAL_WAVES, PLAYER_R: PLAYER_R, POWERUP_R: POWERUP_R,
    r3: r3
  };
});

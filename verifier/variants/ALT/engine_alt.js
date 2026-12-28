/* ALT — second, structurally different correct implementation of the 星港防线 simulation core.
 * Closure/state-object style (no prototypes, no Engine class), different helper organisation, same public
 * contract and the same GAME_SPEC.md v1.0 numerics. Used only for discrimination testing.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.SFEngine = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var WIDTH = 960, HEIGHT = 540, DT = 1 / 60;
  var DIFFS = {
    casual:   { hp: 5, enemySpeed: 0.85, fireInterval: 10, bulletSpeed: 0.85 },
    standard: { hp: 3, enemySpeed: 1.0,  fireInterval: 12, bulletSpeed: 1.0 },
    expert:   { hp: 2, enemySpeed: 1.25, fireInterval: 14, bulletSpeed: 1.25 }
  };
  var ENEMY_STATS = {
    dart:     { hp: 2,  r: 16, vy: 1.6, score: 100 },
    weaver:   { hp: 3,  r: 18, vy: 1.4, score: 150 },
    splitter: { hp: 4,  r: 20, vy: 1.2, score: 200 },
    shard:    { hp: 1,  r: 10, vy: 2.0, score: 50 },
    boss:     { hp: 60, r: 56, vy: 1.0, score: 2000 }
  };
  var SPREAD_BULLETS = {
    1: [[0, -10]],
    2: [[0, -10], [-2.2, -9.6], [2.2, -9.6]],
    3: [[0, -10.5], [-1.8, -10.2], [1.8, -10.2], [-3.6, -9], [3.6, -9]]
  };
  var WAVES = {
    1: { kinds: ['dart'], count: 6 },
    2: { kinds: ['dart', 'weaver'], count: 8 },
    3: { kinds: ['dart', 'weaver', 'splitter'], count: 10 },
    4: { kinds: ['dart', 'weaver', 'splitter'], count: 12 }
  };
  var TOTAL_WAVES = 5, PLAYER_R = 14, POWERUP_R = 12;

  function r3(v) { return Math.floor(v * 1000 + 0.5) / 1000; }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function tri(p) { var f = p - Math.floor(p); return 4 * Math.abs(f - 0.5) - 1; }
  function hit(ax, ay, ar, bx, by, br) {
    var dx = ax - bx, dy = ay - by, rs = ar + br;
    return dx * dx + dy * dy <= rs * rs;
  }

  function create(seed, difficulty) {
    var S = null;

    function newState(seedIn, diffIn) {
      var d = DIFFS[diffIn] || DIFFS.standard;
      return {
        seed: seedIn >>> 0, difficulty: DIFFS[diffIn] ? diffIn : 'standard',
        rng: seedIn >>> 0, tick: 0, phase: 'ready', wave: 0,
        score: 0, combo: 0, comboTimer: 0, kills: 0, seq: 1,
        player: { x: 480, y: 480, hp: d.hp, maxHp: d.hp, invuln: 0, shield: 0, spread: 1 },
        keys: {}, bullets: [], enemies: [], ebullets: [], powerups: [], pending: [], waveClearAt: null
      };
    }

    function rand() {
      S.rng = (S.rng + 0x6D2B79F5) >>> 0;
      var a = S.rng;
      var b = Math.imul((a ^ (a >>> 15)) | 0, a | 1);
      var c = (b ^ (b >>> 7)) | 0;
      var e = (b + Math.imul(c, b | 61)) | 0;
      return ((e ^ (e >>> 14)) >>> 0) / 4294967296;
    }

    function nextId() { return S.seq++; }

    function queueWave(w) {
      S.wave = w;
      S.waveClearAt = null;
      var t0 = S.tick;
      if (w === 5) {
        S.pending.push({ at: t0 + 30, kind: 'boss', x: 480 });
        S.pending.push({ at: t0 + 90, kind: 'dart', x: 200 });
        S.pending.push({ at: t0 + 120, kind: 'dart', x: 760 });
        return;
      }
      var spec = WAVES[w];
      for (var i = 0; i < spec.count; i++) {
        var k = spec.kinds[Math.floor(rand() * spec.kinds.length)];
        var x = 80 + Math.floor(rand() * 801);
        S.pending.push({ at: t0 + 30 + i * 30, kind: k, x: x });
      }
    }

    function makeEnemy(kind, x, y, vx) {
      var st = ENEMY_STATS[kind];
      return { id: nextId(), kind: kind, x: x, y: y, hp: st.hp, maxHp: st.hp, r: st.r, age: 0, baseX: x, vx: vx || 0, vy: st.vy };
    }

    function hurt() {
      if (S.phase !== 'playing') return;
      var p = S.player;
      if (p.invuln > 0) return;
      if (p.shield > 0) { p.shield = 0; p.invuln = 60; return; }
      p.hp = p.hp - 1;
      p.invuln = 90;
      if (p.hp <= 0) { p.hp = 0; S.phase = 'gameover'; }
    }

    function advance() {
      var p = S.player, d = DIFFS[S.difficulty], spd = d.enemySpeed, i, j, o, k;
      S.tick = S.tick + 1;
      if (p.invuln > 0) p.invuln = p.invuln - 1;

      // input / movement
      var mx = (S.keys.ArrowRight || S.keys.KeyD ? 1 : 0) - (S.keys.ArrowLeft || S.keys.KeyA ? 1 : 0);
      var my = (S.keys.ArrowDown || S.keys.KeyS ? 1 : 0) - (S.keys.ArrowUp || S.keys.KeyW ? 1 : 0);
      p.x = clamp(p.x + 5 * mx, 14, 946);
      p.y = clamp(p.y + 5 * my, 14, 526);

      // shooting
      if (S.tick % d.fireInterval === 0) {
        SPREAD_BULLETS[p.spread].forEach(function (v) {
          S.bullets.push({ id: nextId(), x: p.x, y: p.y - 16, vx: v[0], vy: v[1] });
        });
      }

      // spawn queue
      while (S.pending.length && S.pending[0].at <= S.tick) {
        o = S.pending.shift();
        S.enemies.push(makeEnemy(o.kind, o.x, -ENEMY_STATS[o.kind].r, 0));
      }

      // bullets
      S.bullets.forEach(function (b) { b.x += b.vx; b.y += b.vy; });
      S.bullets = S.bullets.filter(function (b) {
        return !(b.y < -20 || b.x < -20 || b.x > 980);
      });

      // enemies
      for (i = 0; i < S.enemies.length; i++) {
        o = S.enemies[i];
        o.age++;
        switch (o.kind) {
          case 'dart': o.y += 1.6 * spd; break;
          case 'weaver': o.y += 1.4 * spd; o.x = o.baseX + 70 * tri(o.age * 0.01); break;
          case 'splitter': o.y += 1.2 * spd; break;
          case 'shard': o.x += o.vx * spd; o.y += o.vy * spd; break;
          case 'boss':
            if (o.y < 110) { o.y = Math.min(110, o.y + 1.0 * spd); o.x = o.baseX; }
            else { o.y = 110; o.x = 480 + 240 * tri(o.age * 0.003); }
            break;
        }
      }
      S.enemies = S.enemies.filter(function (e) {
        if (e.y - e.r > HEIGHT || e.x + e.r < 0 || e.x - e.r > WIDTH) { S.combo = 0; S.comboTimer = 0; return false; }
        return true;
      });

      // boss cannon
      S.enemies.forEach(function (e) {
        if (e.kind === 'boss' && e.y >= 110 && e.age % 40 === 0) {
          [-1.2, 0, 1.2].forEach(function (vx) {
            S.ebullets.push({ id: nextId(), x: e.x, y: e.y + 50, vx: vx * d.bulletSpeed, vy: 3 * d.bulletSpeed });
          });
        }
      });
      S.ebullets.forEach(function (b) { b.x += b.vx; b.y += b.vy; });
      S.ebullets = S.ebullets.filter(function (b) { return !(b.y > 560 || b.x < -20 || b.x > 980); });

      // bullet -> enemy
      S.bullets = S.bullets.filter(function (b) {
        for (j = 0; j < S.enemies.length; j++) {
          o = S.enemies[j];
          if (o.hp > 0 && hit(b.x, b.y, 4, o.x, o.y, o.r)) { o.hp--; return false; }
        }
        return true;
      });

      // deaths
      var survivors = [];
      var extra = [];
      for (i = 0; i < S.enemies.length; i++) {
        o = S.enemies[i];
        if (o.hp > 0) { survivors.push(o); continue; }
        S.kills++;
        S.combo++;
        S.comboTimer = 180;
        var step = Math.floor((S.combo - 1) / 4);
        if (step > 3) step = 3;
        S.score += ENEMY_STATS[o.kind].score * (1 + step);
        if (S.kills % 5 === 0) {
          var drop = p.spread < 3 ? 'spread' : (p.shield === 0 ? 'shield' : null);
          if (drop) S.powerups.push({ id: nextId(), kind: drop, x: o.x, y: o.y, vy: 1.5 });
        }
        if (o.kind === 'splitter') {
          extra.push(makeEnemy('shard', o.x - 12, o.y, -1.4));
          extra.push(makeEnemy('shard', o.x + 12, o.y, 1.4));
        }
      }
      S.enemies = survivors.concat(extra);

      // ram
      S.enemies = S.enemies.filter(function (e) {
        if (hit(e.x, e.y, e.r, p.x, p.y, 14)) { hurt(); return false; }
        return true;
      });
      // ebullets vs player
      S.ebullets = S.ebullets.filter(function (b) {
        if (hit(b.x, b.y, 6, p.x, p.y, 14)) { hurt(); return false; }
        return true;
      });

      // powerups
      var keep = [];
      S.powerups.forEach(function (u) { u.y += 1.5; });
      for (i = 0; i < S.powerups.length; i++) {
        o = S.powerups[i];
        if (o.y > 560) continue;
        if (hit(o.x, o.y, 12, p.x, p.y, 14)) {
          if (o.kind === 'spread') p.spread = Math.min(3, p.spread + 1);
          else if (o.kind === 'shield') p.shield = 1;
          continue;
        }
        keep.push(o);
      }
      S.powerups = keep;

      // combo decay
      if (S.comboTimer > 0) {
        S.comboTimer--;
        if (S.comboTimer === 0) S.combo = 0;
      }

      // waves
      if (S.phase === 'playing') {
        if (S.waveClearAt === null && S.pending.length === 0 && S.enemies.length === 0) {
          if (S.wave === 5) S.phase = 'victory';
          else S.waveClearAt = S.tick + 60;
        } else if (S.waveClearAt !== null && S.tick >= S.waveClearAt) {
          queueWave(S.wave + 1);
        }
      }
    }

    function snapshot() {
      var p = S.player;
      return {
        tick: S.tick, phase: S.phase, wave: S.wave, seed: S.seed, difficulty: S.difficulty,
        rngState: S.rng >>> 0, nextId: S.seq, score: S.score, combo: S.combo, comboTimer: S.comboTimer,
        kills: S.kills, waveClearAt: S.waveClearAt, queueRemaining: S.pending.length,
        player: { x: r3(p.x), y: r3(p.y), hp: p.hp, maxHp: p.maxHp, invuln: p.invuln, shield: p.shield, spread: p.spread },
        bullets: S.bullets.map(function (b) { return { id: b.id, x: r3(b.x), y: r3(b.y) }; }),
        enemies: S.enemies.map(function (e) { return { id: e.id, kind: e.kind, x: r3(e.x), y: r3(e.y), hp: e.hp }; }),
        ebullets: S.ebullets.map(function (b) { return { id: b.id, x: r3(b.x), y: r3(b.y) }; }),
        powerups: S.powerups.map(function (u) { return { id: u.id, kind: u.kind, x: r3(u.x), y: r3(u.y) }; })
      };
    }

    var api = {
      reset: function (seedIn, diffIn) {
        if (seedIn === undefined || seedIn === null) seedIn = S ? S.seed : 20260227;
        if (diffIn === undefined || diffIn === null) diffIn = S ? S.difficulty : 'standard';
        S = newState(seedIn, diffIn);
        return snapshot();
      },
      restart: function () { var sd = S.seed, df = S.difficulty; S = newState(sd, df); this.start(); },
      start: function () {
        if (S.phase !== 'ready') return false;
        S.phase = 'playing'; S.tick = 0; S.wave = 1; queueWave(1);
        return true;
      },
      key: function (code, down) {
        down = !!down;
        if (down) {
          if (code === 'Enter' || code === 'Space') {
            if (S.phase === 'ready') this.start();
            else if (S.phase === 'gameover' || S.phase === 'victory') this.restart();
            return;
          }
          if (code === 'KeyP') {
            if (S.phase === 'playing') S.phase = 'paused';
            else if (S.phase === 'paused') S.phase = 'playing';
            return;
          }
          if (code === 'KeyR') { this.restart(); return; }
        }
        S.keys[code] = down;
      },
      pointer: function (x, y) {
        if (S.phase === 'playing') { S.player.x = clamp(+x, 14, 946); S.player.y = clamp(+y, 14, 526); }
      },
      step: function (n) {
        var k = n === undefined ? 1 : (n | 0);
        while (k-- > 0 && S.phase === 'playing') advance();
      },
      hitPlayer: hurt,
      snapshot: snapshot
    };

    Object.defineProperty(api, 'phase', { get: function () { return S ? S.phase : 'ready'; } });
    Object.defineProperty(api, 'player', { get: function () { return S.player; } });
    Object.defineProperty(api, 'bullets', { get: function () { return S.bullets; } });
    Object.defineProperty(api, 'enemies', { get: function () { return S.enemies; } });
    Object.defineProperty(api, 'ebullets', { get: function () { return S.ebullets; } });
    Object.defineProperty(api, 'powerups', { get: function () { return S.powerups; } });
    Object.defineProperty(api, 'tick', { get: function () { return S.tick; } });
    Object.defineProperty(api, 'seed', { get: function () { return S.seed; } });
    Object.defineProperty(api, 'difficulty', { get: function () { return S.difficulty; } });
    Object.defineProperty(api, 'score', { get: function () { return S.score; } });
    Object.defineProperty(api, 'combo', { get: function () { return S.combo; } });
    Object.defineProperty(api, 'wave', { get: function () { return S.wave; } });
    Object.defineProperty(api, 'kills', { get: function () { return S.kills; } });

    api.reset(seed === undefined ? 20260227 : seed, difficulty === undefined ? 'standard' : difficulty);
    return api;
  }

  return {
    create: create, DIFFS: DIFFS, ENEMY_STATS: ENEMY_STATS, SPREAD_BULLETS: SPREAD_BULLETS,
    WIDTH: WIDTH, HEIGHT: HEIGHT, DT: DT, TOTAL_WAVES: TOTAL_WAVES, PLAYER_R: PLAYER_R, POWERUP_R: POWERUP_R, r3: r3
  };
});

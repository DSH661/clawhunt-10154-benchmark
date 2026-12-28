/* Node self-tests for the deterministic engine (node --test tests/engine.test.js). */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const SF = require('../js/engine.js');

const SEED = 20260227;

function fresh(difficulty) {
  const e = SF.create(SEED, difficulty || 'standard');
  e.start();
  return e;
}

test('reset puts the engine in ready phase with the default player state', () => {
  const e = SF.create(SEED, 'standard');
  const s = e.snapshot();
  assert.equal(s.phase, 'ready');
  assert.equal(s.tick, 0);
  assert.equal(s.wave, 0);
  assert.equal(s.score, 0);
  assert.equal(s.player.x, 480);
  assert.equal(s.player.y, 480);
  assert.equal(s.player.hp, 3);
  assert.equal(s.player.spread, 1);
  assert.equal(s.player.shield, 0);
});

test('difficulty affects hp, enemy speed and fire interval', () => {
  const c = SF.create(SEED, 'casual');
  const x = SF.create(SEED, 'expert');
  assert.equal(c.snapshot().player.hp, 5);
  assert.equal(x.snapshot().player.hp, 2);
  assert.ok(SF.DIFFS.casual.enemySpeed < SF.DIFFS.standard.enemySpeed);
  assert.ok(SF.DIFFS.expert.enemySpeed > SF.DIFFS.standard.enemySpeed);
  assert.ok(SF.DIFFS.expert.fireInterval > SF.DIFFS.standard.fireInterval);
});

test('step() does nothing in ready phase', () => {
  const e = SF.create(SEED, 'standard');
  e.step(100);
  assert.equal(e.snapshot().tick, 0);
  assert.equal(e.snapshot().phase, 'ready');
});

test('start begins wave 1 and auto-fire produces the first bullet at tick 12', () => {
  const e = fresh('standard');
  e.step(11);
  assert.equal(e.snapshot().bullets.length, 0);
  e.step(1);
  const s = e.snapshot();
  assert.equal(s.tick, 12);
  assert.equal(s.bullets.length, 1);
  assert.equal(s.wave, 1);
});

test('keyboard movement moves 5 px per tick and clamps to the field', () => {
  const e = fresh('standard');
  e.key('ArrowLeft', true);
  e.step(100);
  e.key('ArrowLeft', false);
  assert.equal(e.snapshot().player.x, 14); // 100 ticks * 5 px -> clamped at 14
  e.key('ArrowUp', true);
  e.step(200);
  e.key('ArrowUp', false);
  assert.equal(e.snapshot().player.y, 14);
  e.key('ArrowRight', true);
  e.key('ArrowDown', true);
  e.step(400);
  assert.equal(e.snapshot().player.x, 946);
  assert.equal(e.snapshot().player.y, 526);
});

test('pointer() moves the player to the logical position and clamps', () => {
  const e = fresh('standard');
  e.pointer(300.5, 420.25);
  let s = e.snapshot();
  assert.equal(s.player.x, 300.5);
  assert.equal(s.player.y, 420.25);
  e.pointer(2000, -50);
  s = e.snapshot();
  assert.equal(s.player.x, 946);
  assert.equal(s.player.y, 14);
});

test('KeyP pauses and resumes; step() is a no-op while paused', () => {
  const e = fresh('standard');
  e.step(30);
  e.key('KeyP', true);
  assert.equal(e.phase, 'paused');
  e.step(100);
  assert.equal(e.snapshot().tick, 30);
  e.key('KeyP', true);
  e.step(1);
  assert.equal(e.snapshot().tick, 31);
});

test('KeyR restarts the run from tick 0', () => {
  const e = fresh('standard');
  e.step(200);
  e.key('KeyR', true);
  const s = e.snapshot();
  assert.equal(s.phase, 'playing');
  assert.equal(s.tick, 0);
  assert.equal(s.wave, 1);
  assert.equal(s.score, 0);
});

test('same seed and inputs are fully deterministic; different seeds diverge', () => {
  const run = (seed) => {
    const e = SF.create(seed, 'standard');
    e.start();
    e.step(700);
    return JSON.stringify(e.snapshot());
  };
  assert.equal(run(SEED), run(SEED));
  assert.notEqual(run(SEED), run(777));
  assert.equal(e_snapshot_tick(SEED, 700).rngState, e_snapshot_tick(SEED, 700).rngState);
});

function e_snapshot_tick(seed, n) {
  const e = SF.create(seed, 'standard');
  e.start();
  e.step(n);
  return e.snapshot();
}

test('idle standard run reaches gameover at tick 3315', () => {
  const e = fresh('standard');
  e.step(4000);
  const s = e.snapshot();
  assert.equal(s.phase, 'gameover');
  assert.equal(s.tick, 3315);
  assert.equal(s.player.hp, 0);
  e.step(50);
  assert.equal(e.snapshot().tick, 3315);
});

test('replay-01 fixture reproduces score 100 at tick 260', () => {
  const rep = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'replay-01.json'), 'utf8'));
  const e = SF.create(rep.seed, rep.difficulty);
  e.start();
  const byTick = {};
  for (const ev of rep.events) (byTick[ev.tick] = byTick[ev.tick] || []).push(ev);
  for (let t = 0; t < rep.final_tick; t++) {
    for (const ev of byTick[t] || []) {
      if (ev.type === 'key') e.key(ev.code, !!ev.down);
      else if (ev.type === 'pointer') e.pointer(ev.x, ev.y);
    }
    e.step(1);
  }
  const s = e.snapshot();
  assert.equal(s.tick, 260);
  assert.equal(s.score, 100);
  assert.equal(s.kills, 1);
});

test('victory replay fixture clears all 5 waves (scripted keyboard only)', () => {
  const rep = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'replay-victory.json'), 'utf8'));
  const e = SF.create(rep.seed, rep.difficulty);
  e.start();
  const byTick = {};
  for (const ev of rep.events) (byTick[ev.tick] = byTick[ev.tick] || []).push(ev);
  for (let t = 0; t < rep.final_tick; t++) {
    for (const ev of byTick[t] || []) {
      if (ev.type === 'key') e.key(ev.code, !!ev.down);
      else if (ev.type === 'pointer') e.pointer(ev.x, ev.y);
    }
    e.step(1);
  }
  const s = e.snapshot();
  assert.equal(s.phase, 'victory');
  assert.equal(s.wave, 5);
  assert.equal(s.tick, 3077);
  assert.equal(s.score, 14200);
  assert.equal(s.kills, 51);
  assert.equal(s.player.spread, 3);
});

test('spread powerup upgrades the bullet pattern (3 bullets at level 2)', () => {
  const e = fresh('casual');
  e.player.spread = 2;
  e.player.x = 480;
  e.step(10); // fireInterval 10 -> fires at tick 10
  const s = e.snapshot();
  assert.equal(s.bullets.length, 3);
});

test('splitter death spawns two shards', () => {
  const e = fresh('standard');
  // craft the deterministic state: one splitter at the player's bullet path
  e.bullets.push({ id: e.nextId++, x: 480, y: 300, vx: 0, vy: 0 });
  e.enemies.push({ id: e.nextId++, kind: 'splitter', x: 480, y: 300, hp: 1, maxHp: 4, r: 20, age: 0, baseX: 480, vx: 0, vy: 0 });
  e.step(1);
  const s = e.snapshot();
  const shards = s.enemies.filter((x) => x.kind === 'shard');
  assert.equal(shards.length, 2);
  assert.equal(s.kills, 1);
  assert.equal(s.score, 200);
  assert.equal(s.combo, 1);
});

test('snapshot is JSON-serialisable and stable across repeated calls', () => {
  const e = fresh('standard');
  e.step(150);
  assert.equal(JSON.stringify(e.snapshot()), JSON.stringify(e.snapshot()));
});

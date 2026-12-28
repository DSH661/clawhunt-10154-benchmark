/* 星港防线 — Canvas 2D renderer (visual only; no game state mutation). */
(function (root) {
  'use strict';

  var WIDTH = 960, HEIGHT = 540;

  function drawShip(ctx, p, tick) {
    var blink = p.invuln > 0 && (Math.floor(tick / 5) % 2 === 0);
    ctx.save();
    ctx.globalAlpha = blink ? 0.35 : 1;
    // engine glow
    ctx.fillStyle = '#38d6ff';
    ctx.beginPath();
    ctx.moveTo(p.x - 9, p.y + 16);
    ctx.lineTo(p.x, p.y + 24 + (tick % 6 < 3 ? 4 : 0));
    ctx.lineTo(p.x + 9, p.y + 16);
    ctx.closePath();
    ctx.fill();
    // hull
    ctx.fillStyle = '#e8f4ff';
    ctx.beginPath();
    ctx.moveTo(p.x, p.y - 18);
    ctx.lineTo(p.x + 14, p.y + 14);
    ctx.lineTo(p.x, p.y + 8);
    ctx.lineTo(p.x - 14, p.y + 14);
    ctx.closePath();
    ctx.fill();
    // stripe
    ctx.fillStyle = '#38d6ff';
    ctx.fillRect(p.x - 2, p.y - 10, 4, 16);
    ctx.restore();
    if (p.shield > 0) {
      ctx.save();
      ctx.strokeStyle = '#4db8ff';
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(p.x, p.y, 24, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
  }

  function drawEnemy(ctx, e, tick) {
    ctx.save();
    if (e.kind === 'dart') {
      ctx.fillStyle = '#ff5d73';
      ctx.beginPath();
      ctx.moveTo(e.x, e.y + e.r);
      ctx.lineTo(e.x + e.r, e.y - e.r);
      ctx.lineTo(e.x, e.y - e.r * 0.45);
      ctx.lineTo(e.x - e.r, e.y - e.r);
      ctx.closePath();
      ctx.fill();
    } else if (e.kind === 'weaver') {
      ctx.fillStyle = '#b388ff';
      ctx.beginPath();
      ctx.moveTo(e.x, e.y - e.r);
      ctx.lineTo(e.x + e.r, e.y);
      ctx.lineTo(e.x, e.y + e.r);
      ctx.lineTo(e.x - e.r, e.y);
      ctx.closePath();
      ctx.fill();
    } else if (e.kind === 'splitter') {
      ctx.fillStyle = '#ffb347';
      ctx.beginPath();
      for (var i = 0; i < 6; i++) {
        var a = Math.PI / 3 * i + Math.PI / 6;
        var px = e.x + Math.cos(a) * e.r, py = e.y + Math.sin(a) * e.r;
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.fill();
    } else if (e.kind === 'shard') {
      ctx.fillStyle = '#ff8a65';
      ctx.fillRect(e.x - e.r, e.y - e.r, e.r * 2, e.r * 2);
    } else if (e.kind === 'boss') {
      ctx.fillStyle = '#ff4d6d';
      ctx.beginPath();
      ctx.roundRect(e.x - 70, e.y - 50, 140, 100, 18);
      ctx.fill();
      ctx.fillStyle = '#ffd6de';
      ctx.beginPath();
      ctx.arc(e.x, e.y, 18 + (tick % 20 < 10 ? 2 : 0), 0, Math.PI * 2);
      ctx.fill();
      // boss hp bar
      ctx.fillStyle = '#2a0f18';
      ctx.fillRect(e.x - 70, e.y - 62, 140, 8);
      ctx.fillStyle = '#ff4d6d';
      ctx.fillRect(e.x - 70, e.y - 62, 140 * Math.max(0, e.hp) / e.maxHp, 8);
    }
    ctx.restore();
  }

  function createRenderer(canvas) {
    var ctx = canvas.getContext('2d');
    var grad = null;

    function draw(engine) {
      var tick = engine.tick;
      // background
      if (!grad) {
        grad = ctx.createLinearGradient(0, 0, 0, HEIGHT);
        grad.addColorStop(0, '#060b1f');
        grad.addColorStop(1, '#03050c');
      }
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, WIDTH, HEIGHT);

      // parallax starfield (deterministic, no state)
      ctx.fillStyle = 'rgba(190, 214, 255, 0.75)';
      for (var i = 0; i < 90; i++) {
        var sx = (i * 97 + (i * i % 53) * 7) % WIDTH;
        var sp = 0.6 + (i % 3) * 0.5;
        var sy = (i * 53 + tick * sp) % HEIGHT;
        var sz = 1 + (i % 3);
        ctx.fillRect(sx, sy, sz, sz);
      }

      var j;
      // powerups
      for (j = 0; j < engine.powerups.length; j++) {
        var pu = engine.powerups[j];
        ctx.save();
        ctx.beginPath();
        ctx.arc(pu.x, pu.y, 12, 0, Math.PI * 2);
        ctx.fillStyle = pu.kind === 'spread' ? '#3ddc97' : '#4db8ff';
        ctx.fill();
        ctx.fillStyle = '#04121f';
        ctx.font = 'bold 15px sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(pu.kind === 'spread' ? 'S' : 'D', pu.x, pu.y + 1);
        ctx.restore();
      }

      // enemies
      for (j = 0; j < engine.enemies.length; j++) drawEnemy(ctx, engine.enemies[j], tick);

      // player bullets
      ctx.fillStyle = '#ffe066';
      for (j = 0; j < engine.bullets.length; j++) {
        var b = engine.bullets[j];
        ctx.fillRect(b.x - 3, b.y - 9, 6, 16);
      }

      // enemy bullets
      for (j = 0; j < engine.ebullets.length; j++) {
        var eb = engine.ebullets[j];
        ctx.fillStyle = '#ff4d8d';
        ctx.beginPath();
        ctx.arc(eb.x, eb.y, 7, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = '#ffd1e0';
        ctx.beginPath();
        ctx.arc(eb.x, eb.y, 3, 0, Math.PI * 2);
        ctx.fill();
      }

      // player
      drawShip(ctx, engine.player, tick);

      // pause dim
      if (engine.phase === 'paused') {
        ctx.fillStyle = 'rgba(2, 4, 12, 0.45)';
        ctx.fillRect(0, 0, WIDTH, HEIGHT);
      }
    }

    return { draw: draw, ctx: ctx };
  }

  root.SFXRender = { createRenderer: createRenderer, WIDTH: WIDTH, HEIGHT: HEIGHT };
})(typeof globalThis !== 'undefined' ? globalThis : this);

/* 星港防线 — keyboard / pointer / button input wiring. */
(function (root) {
  'use strict';

  var MOVE_CODES = {
    ArrowLeft: 1, ArrowRight: 1, ArrowUp: 1, ArrowDown: 1,
    KeyA: 1, KeyD: 1, KeyW: 1, KeyS: 1
  };
  var ACTION_CODES = { KeyP: 1, KeyR: 1, Enter: 1, Space: 1 };

  function attach(opts) {
    var win = opts.window, canvas = opts.canvas, engine = opts.engine;
    var onChange = opts.onChange || function () {};
    var onGesture = opts.onGesture || function () {};

    win.addEventListener('keydown', function (e) {
      var code = e.code;
      if (MOVE_CODES[code] || ACTION_CODES[code]) {
        if (code === 'Space' || code.indexOf('Arrow') === 0) {
          if (e.preventDefault) e.preventDefault();
        }
        onGesture();
        if (MOVE_CODES[code]) engine.key(code, true);
        else if (!e.repeat) engine.key(code, true);
        onChange();
      }
    });

    win.addEventListener('keyup', function (e) {
      var code = e.code;
      if (MOVE_CODES[code]) {
        engine.key(code, false);
        onChange();
      }
    });

    function logicalFromEvent(ev) {
      var rect = canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return null;
      var x = (ev.clientX - rect.left) * (960 / rect.width);
      var y = (ev.clientY - rect.top) * (540 / rect.height);
      return { x: x, y: y };
    }

    function onPointer(ev) {
      if (ev.pointerType === 'mouse' && ev.buttons === 0 && ev.type !== 'pointerdown') return;
      var pos = logicalFromEvent(ev);
      if (!pos) return;
      onGesture();
      engine.pointer(pos.x, pos.y);
      onChange();
    }
    canvas.addEventListener('pointerdown', onPointer);
    canvas.addEventListener('pointermove', onPointer);
    canvas.addEventListener('pointerup', function () { /* position stays */ });
    canvas.addEventListener('touchmove', function (e) { if (e.preventDefault) e.preventDefault(); }, { passive: false });

    return { logicalFromEvent: logicalFromEvent };
  }

  root.SFXInput = { attach: attach, MOVE_CODES: MOVE_CODES, ACTION_CODES: ACTION_CODES };
})(typeof globalThis !== 'undefined' ? globalThis : this);

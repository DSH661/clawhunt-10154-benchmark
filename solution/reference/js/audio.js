/* 星港防线 — WebAudio synthesised sound effects (no audio files, all calls guarded). */
(function (root) {
  'use strict';

  function createAudio() {
    var actx = null;
    var enabled = true;

    function ensure() {
      if (!enabled) return null;
      try {
        var AC = root.AudioContext || root.webkitAudioContext;
        if (!AC) { enabled = false; return null; }
        if (!actx) actx = new AC();
      } catch (err) {
        enabled = false;
        return null;
      }
      return actx;
    }

    function unlock() {
      try {
        var a = ensure();
        if (a && a.state === 'suspended' && typeof a.resume === 'function') a.resume();
      } catch (err) { /* ignore */ }
    }

    function tone(freq, dur, type, gain) {
      try {
        var a = ensure();
        if (!a) return;
        var osc = a.createOscillator();
        var g = a.createGain();
        osc.type = type || 'square';
        osc.frequency.value = freq;
        g.gain.value = gain || 0.04;
        g.gain.exponentialRampToValueAtTime(0.0001, a.currentTime + dur);
        osc.connect(g);
        g.connect(a.destination);
        osc.start();
        osc.stop(a.currentTime + dur);
      } catch (err) { /* ignore */ }
    }

    return {
      unlock: unlock,
      shoot: function () { tone(880, 0.06, 'square', 0.025); },
      boom: function () { tone(180, 0.16, 'sawtooth', 0.06); },
      hit: function () { tone(90, 0.28, 'triangle', 0.09); },
      powerup: function () { tone(1320, 0.12, 'sine', 0.05); },
      wave: function () { tone(440, 0.2, 'sine', 0.05); }
    };
  }

  root.SFXAudio = { createAudio: createAudio };
})(typeof globalThis !== 'undefined' ? globalThis : this);

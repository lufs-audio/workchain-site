/* ══════════════════════════════════════════════════════════════════════════
   LUFS Workchain — textmode hero
   A live browser port of the `textmode` process from amacher-visual-process.

   The field is evaluated every frame rather than replayed from pre-baked
   frames, so what ships is the process itself.

   Low-res and hi-res coexist via a 4x4 BAYER ORDERED DITHER: the field is
   computed in floats at continuous time, then quantised to the 15-step density
   ramp. A cell sitting between two ramp steps resolves upward only where the
   dither threshold passes, so a gradient crossing the grid reads as sub-cell
   motion. Ordered rather than random keeps the pattern stable frame to frame,
   so it gradates without shimmering.

   No dependencies, no build step.
   ══════════════════════════════════════════════════════════════════════════ */
(function (global) {
  'use strict';

  /* the density ramp, verbatim from processes/textmode/generator.ts.
     U, L, F, S sit in the upper-mid densities — the brand is inside the ramp. */
  var RAMP = [' ', ' ', '.', '·', '-', ':', '=', '+', '*', 'o', 'U', 'L', 'F', 'S', '#'];

  var PAL = { ink: '#EDEDE7', lead: '#78BEBA', accent: '#E7B225' };

  /* seeded PRNG: splitmix32 -> sfc32, matching the registry's kernel/rng.ts, so
     a given seed produces the same field here as in the offline renderer. */
  function splitmix32(a) {
    return function () {
      a |= 0; a = (a + 0x9e3779b9) | 0;
      var t = a ^ (a >>> 16); t = Math.imul(t, 0x21f0aaad);
      t = t ^ (t >>> 15); t = Math.imul(t, 0x735a2d97);
      return ((t = t ^ (t >>> 15)) >>> 0);
    };
  }
  function sfc32(a, b, c, d) {
    return function () {
      a >>>= 0; b >>>= 0; c >>>= 0; d >>>= 0;
      var t = (a + b) | 0;
      a = b ^ (b >>> 9); b = (c + (c << 3)) | 0;
      c = (c << 21) | (c >>> 11); d = (d + 1) | 0;
      t = (t + d) | 0; c = (c + t) | 0;
      return (t >>> 0) / 4294967296;
    };
  }
  function makeRng(seed) {
    var s = splitmix32(seed | 0), r = sfc32(s(), s(), s(), s());
    return { range: function (lo, hi) { return lo + r() * (hi - lo); } };
  }

  var BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(function (v) {
    return (v + 0.5) / 16;
  });
  function bayer(x, y) { return BAYER[(y & 3) * 4 + (x & 3)]; }
  function clamp01(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

  /* ── the mark, as a coverage mask ──
     The synth mark reduced to its OUTLINE (a morphological gradient of the
     alpha), so textmode traces the device rather than filling its body. The
     source alpha is padded before the gradient is taken, or the outer frame —
     which sits flush against the artwork's edge — gets clipped away.

     The PNG is area-averaged down to ~128px wide, so a stroke a pixel or two
     wide becomes real coverage in a cell rather than a hairline the sampler
     misses. It is passed in as a data URI to keep canvas reads untainted when
     the page is opened over file://. */
  var MASK = { ready: false, w: 0, h: 0, data: null };

  function loadMask(src, onReady) {
    var img = new Image();
    img.onload = function () {
      var c = document.createElement('canvas');
      c.width = img.width; c.height = img.height;
      var g = c.getContext('2d');
      g.drawImage(img, 0, 0);
      var px = g.getImageData(0, 0, c.width, c.height).data;
      var d = new Float32Array(c.width * c.height);
      for (var i = 0, n = d.length; i < n; i++) d[i] = px[i * 4] / 255;
      MASK.w = c.width; MASK.h = c.height; MASK.data = d; MASK.ready = true;
      if (onReady) onReady();
    };
    img.src = src;
  }

  function tap(mu, mv) {
    if (mu < 0 || mu >= 1 || mv < 0 || mv >= 1) return 0;
    var fx = mu * (MASK.w - 1), fy = mv * (MASK.h - 1);
    var x0 = Math.floor(fx), y0 = Math.floor(fy);
    var tx = fx - x0, ty = fy - y0;
    var x1 = Math.min(x0 + 1, MASK.w - 1), y1 = Math.min(y0 + 1, MASK.h - 1);
    var D = MASK.data, W = MASK.w;
    return (D[y0 * W + x0] * (1 - tx) + D[y0 * W + x1] * tx) * (1 - ty)
         + (D[y1 * W + x0] * (1 - tx) + D[y1 * W + x1] * tx) * ty;
  }

  /* Letterbox-fit the mark into the stage. The fit uses the stage's PIXEL
     aspect, not its cell aspect — character cells are about 1.4x taller than
     they are wide, and fitting in cell units squashes the mark. Then 2x2
     supersample, because one tap per cell lands between the outline's strokes
     as often as on them. */
  function sampleMask(u, v, pxAspect, fill, cols, rows) {
    if (!MASK.ready) return 0;
    var ma = MASK.w / MASK.h, sw, sh;
    if (ma > pxAspect) { sw = fill; sh = fill * pxAspect / ma; }
    else { sh = fill; sw = fill * ma / pxAspect; }
    var mu = (u - (1 - sw) / 2) / sw;
    var mv = (v - (1 - sh) / 2) / sh;
    if (mu < -0.02 || mu >= 1.02 || mv < -0.02 || mv >= 1.02) return 0;
    var du = 0.25 / (sw * cols), dv = 0.25 / (sh * rows);
    return 0.25 * (tap(mu - du, mv - dv) + tap(mu + du, mv - dv)
                 + tap(mu - du, mv + dv) + tap(mu + du, mv + dv));
  }

  /* ── the process ──
     v = sin(x*waveX + time) * cos(y*waveY - time) + ripple*sin(md*0.28 - time*2)
     The study's pointer-driven ripple centre becomes a seeded orbiting
     attractor, as the canonical offline port does. */
  function createHero(canvas, opts) {
    opts = opts || {};
    var ctx = canvas.getContext('2d');
    var seed = opts.seed || 909;
    var P = { waveX: 0.34, waveY: 0.30, ripple: 0.45, speed: 1, cellW: 8, cellH: 11 };
    // Cell size is derived from the stage width to hold a roughly constant
    // column count. Fixed 8x11 cells on a 350px phone stage give ~43 columns,
    // and the mark's outline cannot survive that few — it reads as noise. The
    // aspect ratio (1.375) is preserved so the mark's proportions never change.
    var TARGET_COLS = opts.targetCols || 132;
    var CELL_MIN = 4.5, CELL_MAX = 8, CELL_ASPECT = 11 / 8;
    var LOOP = opts.loopSec || 16;
    var dpr = 1, cols = 0, rows = 0, raf = null, running = false, mounted = false;
    var reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
    var st = {};

    function init() {
      var rng = makeRng(seed);
      st.homeX = rng.range(0.25, 0.75) * cols;
      st.homeY = rng.range(0.25, 0.75) * rows;
      st.orbitR = rng.range(0.08, 0.2) * Math.min(cols, rows);
      st.orbitPhase = rng.range(0, Math.PI * 2);
      st.phase = rng.range(0, Math.PI * 2);
    }

    function resize() {
      dpr = Math.min(2, window.devicePixelRatio || 1);
      var r = canvas.getBoundingClientRect();
      if (!r.width || !r.height) return false;
      canvas.width = Math.floor(r.width * dpr);
      canvas.height = Math.floor(r.height * dpr);
      st.cssW = r.width; st.cssH = r.height;
      var cw0 = r.width / TARGET_COLS;
      P.cellW = Math.max(CELL_MIN, Math.min(CELL_MAX, cw0));
      P.cellH = P.cellW * CELL_ASPECT;
      cols = Math.max(8, Math.ceil(r.width / P.cellW));
      rows = Math.max(8, Math.ceil(r.height / P.cellH));
      init();
      ctx.textBaseline = 'middle';
      ctx.textAlign = 'center';
      return true;
    }

    function draw(t) {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      var cw = P.cellW * dpr, ch = P.cellH * dpr;
      var time = st.phase + t * Math.PI * 2 * P.speed;
      var mx = st.homeX + Math.cos(t * Math.PI * 2 + st.orbitPhase) * st.orbitR;
      var my = st.homeY + Math.sin(t * Math.PI * 2 + st.orbitPhase) * st.orbitR;
      var head = -0.2 + t * 1.4;                       // a scan crosses once per loop
      var pxAspect = st.cssW / st.cssH;
      var N = RAMP.length - 1;

      ctx.font = (P.cellH * dpr * 0.86) + "px 'Space Mono', ui-monospace, monospace";

      for (var y = 0; y < rows; y++) {
        for (var x = 0; x < cols; x++) {
          // Sample at the cell's CENTRE in canvas-pixel space, not in grid
          // space. cols/rows are ceil()-ed, so the grid overshoots the canvas;
          // centring the mark in the grid pushed it ~19px low, which read as
          // more padding above the mark than below it.
          var m = sampleMask(((x + 0.5) * P.cellW) / st.cssW,
                             ((y + 0.5) * P.cellH) / st.cssH,
                             pxAspect, 0.94, cols, rows);
          if (m <= 0.004) continue;
          var u = ((x + 0.5) * P.cellW) / st.cssW;
          var bump = Math.exp(-Math.pow((u - head) / 0.16, 2));
          var shape = Math.min(1, m * 1.05) * (1.0 + 0.8 * bump);

          var dx = x - mx, dy = y - my;
          var md = Math.sqrt(dx * dx + dy * dy);
          var f = Math.sin(x * P.waveX + time) * Math.cos(y * P.waveY - time)
                + P.ripple * Math.sin(md * 0.28 - time * 2);
          // lift the floor so a trough never erases whole strokes of the mark
          f = 0.42 + 0.58 * f;

          var p01 = clamp01(clamp01(f * 0.5 + 0.5) * shape);
          var fi = p01 * N, i0 = Math.floor(fi);
          var idx = i0 + (fi - i0 > bayer(x, y) ? 1 : 0);
          if (idx > N) idx = N;
          var chr = RAMP[idx];
          if (chr === ' ') continue;

          if (idx === N) { ctx.fillStyle = PAL.accent; ctx.globalAlpha = 0.95; }
          else if (idx >= N - 4) { ctx.fillStyle = PAL.lead; ctx.globalAlpha = 0.9; }
          else { ctx.fillStyle = PAL.ink; ctx.globalAlpha = 0.07 + 0.3 * (idx / RAMP.length); }
          ctx.fillText(chr, x * cw + cw / 2, y * ch + ch / 2);
        }
      }
      ctx.globalAlpha = 1;
    }

    var t0 = 0;
    function loop(ts) {
      if (!running) return;
      if (!t0) t0 = ts;
      draw(((ts - t0) / 1000 / LOOP) % 1);
      raf = requestAnimationFrame(loop);
    }
    function start() {
      if (running || reduced || !mounted) return;
      running = true; t0 = 0; raf = requestAnimationFrame(loop);
    }
    function stop() { running = false; if (raf) cancelAnimationFrame(raf); raf = null; }
    function still() { draw(0.3); }

    function mount() {
      if (!resize()) { requestAnimationFrame(mount); return; }
      mounted = true;
      if (reduced) { still(); return; }
      start();
    }

    // pause off-screen and on blur, so an idle tab costs nothing
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (es) {
        es.forEach(function (e) { if (e.isIntersecting) start(); else stop(); });
      }, { threshold: 0.01 }).observe(canvas);
    }
    addEventListener('blur', stop);
    addEventListener('focus', function () {
      var r = canvas.getBoundingClientRect();
      if (r.bottom > 0 && r.top < innerHeight) start();
    });
    var rt = null;
    addEventListener('resize', function () {
      clearTimeout(rt);
      rt = setTimeout(function () { if (resize() && reduced) still(); }, 140);
    });

    return {
      mount: mount, start: start, stop: stop,
      // reduced motion paints a single frame; if the mask decodes after that
      // frame the stage would otherwise stay empty for good
      redraw: function () { if (mounted && reduced) still(); }
    };
  }

  global.WorkchainHero = { createHero: createHero, loadMask: loadMask };
})(window);

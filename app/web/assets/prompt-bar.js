/* PromptBar（React Bits）原生移植：发送键文字变形 + 思考峰值底部光效 */
(function () {
  'use strict';

  var ARROW_UP = [12, 4, 19, 11, 12.35, 4.35, 12.35, 20, 11.65, 20, 11.65, 4.35, 5, 11];
  var SQUARE = [12, 6, 18, 6, 18, 12, 18, 18, 6, 18, 6, 12, 6, 6];
  var LIGHT_DURATION = 340;

  function mix(a, b, t) { return a + (b - a) * t; }

  function pathAt(a, b, t) {
    var d = '';
    for (var i = 0; i < a.length; i += 2) {
      d += (i ? 'L' : 'M') + mix(a[i], b[i], t).toFixed(2) + ' ' + mix(a[i + 1], b[i + 1], t).toFixed(2);
    }
    return d + 'Z';
  }

  /* cubic-bezier(0.77, 0, 0.175, 1) 的数值求解，用于复刻 motion 的缓动 */
  function makeBezier(x1, y1, x2, y2) {
    function sample(a, b, s) {
      return (((1 - 3 * b + 3 * a) * s + (3 * b - 6 * a)) * s + 3 * a) * s;
    }
    return function (x) {
      if (x <= 0) return 0;
      if (x >= 1) return 1;
      var lo = 0, hi = 1, mid = x;
      for (var i = 0; i < 14; i += 1) {
        mid = (lo + hi) / 2;
        var v = sample(x1, x2, mid);
        if (v < x) lo = mid; else hi = mid;
      }
      return sample(y1, y2, mid);
    };
  }

  var EASE_IN_OUT = makeBezier(0.77, 0, 0.175, 1);

  function reducedMotion() {
    return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }

  /* ---------- 发送键箭头 ↔ 停止方块变形 ---------- */
  function sendGlyph(button) {
    if (!button) return null;
    var svg = button.querySelector('.prompt-bar__glyph');
    var path = svg ? svg.querySelector('path') : null;
    if (!svg || !path) return null;
    var busy = false;
    var current = 0;
    var raf = 0;
    var dir = -1;

    function paint(v) {
      path.setAttribute('d', pathAt(ARROW_UP, SQUARE, v));
      var goo = reducedMotion() ? 0 : Math.sin(v * Math.PI);
      var sx = 1 - 0.12 * goo;
      svg.style.transform = goo
        ? 'rotate(' + (dir * 8 * goo) + 'deg) scale(' + sx + ',' + (1 / sx) + ')'
        : '';
    }

    function animateTo(target) {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
      var from = current;
      dir = target > from ? 1 : -1;
      if (reducedMotion() || from === target) {
        current = target;
        paint(current);
        return;
      }
      var start = performance.now();
      var duration = 240;
      function step(now) {
        var k = Math.min(1, (now - start) / duration);
        current = from + (target - from) * EASE_IN_OUT(k);
        paint(current);
        if (k < 1) raf = requestAnimationFrame(step);
        else { raf = 0; current = target; paint(target); }
      }
      raf = requestAnimationFrame(step);
    }

    paint(0);
    button.addEventListener('pointerdown', function (e) {
      if (e.button === 0) button.setAttribute('data-pressed', '');
    });
    ['pointerup', 'pointercancel', 'pointerleave'].forEach(function (name) {
      button.addEventListener(name, function () { button.removeAttribute('data-pressed'); });
    });

    return {
      setBusy: function (next) {
        next = !!next;
        if (busy === next) return;
        busy = next;
        animateTo(busy ? 1 : 0);
      },
      destroy: function () {
        if (raf) cancelAnimationFrame(raf);
      }
    };
  }

  /* ---------- 思考等级达到最高时的底部流光（WebGL2，官方着色器逐字保留） ---------- */
  var VERTEX = '#version 300 es\n' +
    'out vec2 uv;\n' +
    'void main(){\n' +
    '  vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);\n' +
    '  uv = p;\n' +
    '  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);\n' +
    '}';

  var FRAGMENT = '#version 300 es\n' +
    'precision highp float;\n' +
    'in vec2 uv;\n' +
    'uniform float time;\n' +
    'uniform float power;\n' +
    'uniform vec3 accent;\n' +
    'out vec4 fragColor;\n' +
    '\n' +
    'float grain(vec2 p) {\n' +
    '  return fract(52.982 * fract(dot(p, vec2(0.06711,0.00584))));\n' +
    '}\n' +
    '\n' +
    'void main(){\n' +
    '  float t = time * 0.75;\n' +
    '  float x = uv.x;\n' +
    '  float y = uv.y;\n' +
    '  float edge = pow(abs(x * 2.0 - 1.0), 3.0);\n' +
    '  float z = y / (0.27 + edge * 0.5 + power * 0.10);\n' +
    '  float flute = fract(uv.x * 64.0 + y * (2.9 * x - 1.45)) - 0.5;\n' +
    '  float lens = flute / sqrt(0.35 - flute * flute);\n' +
    '  float a = x * 7.0 + 1.25 * sin(x * 3.2 + t) + 0.15 * lens;\n' +
    '  float v = z * 2.3 - a - 0.95 * sin(1.7 * a - t - z) + sin(t) * 2.2;\n' +
    '  float f = 0.5 + 0.5 * cos(v * 2.0);\n' +
    '  float shine = pow(f, 7.0) * (0.4 + 0.3 * cos(a + 1.6 * t));\n' +
    '  float light = 0.23 + f * 0.72 + shine + 0.085 * lens;\n' +
    '  light *= exp(-z * 1.72) * (1.4 + power * 0.84);\n' +
    '  float bloom = smoothstep(0.64, 2.1, light);\n' +
    '  vec3 c = mix(accent * vec3(0.58,0.32,0.9), accent, smoothstep(0.0,0.6,light));\n' +
    '  c = mix(c, vec3(0.88,0.82,1.0), bloom);\n' +
    '  float alpha = (1.0 - exp(-light * 1.35)) * (1.0 - smoothstep(0.18, 0.79, y));\n' +
    '  alpha *= 1.0 - 0.56 * smoothstep(0.055, 0.25, y);\n' +
    '  alpha += (grain(gl_FragCoord.xy)-0.5) * 0.12 * smoothstep(0.0,0.18,alpha);\n' +
    '  fragColor = vec4(c, clamp(alpha,0.0,1.0));\n' +
    '}';

  function light(canvas) {
    if (!canvas) return null;
    var gl = null;
    var program = null;
    var timeLoc = null;
    var powerLoc = null;
    var raf = 0;
    var last = 0;
    var tTime = 0;
    var energy = 0;
    var charge = 0;
    var illuminated = false;
    var active = false;
    var hideTimer = 0;
    var ro = null;

    // 画布 backing 分辨率跟随实际显示尺寸 × DPR，避免被放大后流光发虚泛白
    function resize() {
      var w = Math.round((canvas.clientWidth || 896) * Math.max(1, Math.min(3, window.devicePixelRatio || 1)));
      var h = Math.round((canvas.clientHeight || 200) * Math.max(1, Math.min(3, window.devicePixelRatio || 1)));
      if (w < 1 || h < 1) return;
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      if (gl) gl.viewport(0, 0, canvas.width, canvas.height);
    }

    function attach(type, source) {
      var shader = gl.createShader(type);
      if (!shader) return;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }

    function init() {
      if (!gl) gl = canvas.getContext('webgl2', { premultipliedAlpha: false, antialias: false, depth: false });
      if (!gl) return false;
      if (program) return true;
      var next = gl.createProgram();
      if (!next) return false;
      program = next;
      attach(gl.VERTEX_SHADER, VERTEX);
      attach(gl.FRAGMENT_SHADER, FRAGMENT);
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
        gl.deleteProgram(program);
        program = null;
        return false;
      }
      gl.useProgram(program);
      timeLoc = gl.getUniformLocation(program, 'time');
      powerLoc = gl.getUniformLocation(program, 'power');
      var rgb = getComputedStyle(canvas).color.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)/);
      var r = rgb ? Number(rgb[1]) : 144;
      var g = rgb ? Number(rgb[2]) : 91;
      var b = rgb ? Number(rgb[3]) : 255;
      gl.uniform3f(gl.getUniformLocation(program, 'accent'), r / 255, g / 255, b / 255);
      resize();
      gl.viewport(0, 0, canvas.width, canvas.height);
      return true;
    }

    function draw(now) {
      raf = 0;
      if (!illuminated || !program || !gl) return;
      var still = reducedMotion();
      var dt = last ? Math.min((now - last) / 1000, 0.05) : 0;
      last = now;
      charge *= Math.exp(-3.2 * dt);
      energy += (charge - energy) * (1 - Math.exp(-12 * dt));
      tTime += dt * (0.52 + energy * 0.82);
      gl.uniform1f(timeLoc, tTime);
      gl.uniform1f(powerLoc, energy);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      if (!still) raf = requestAnimationFrame(draw);
    }

    function start() {
      if (!illuminated) return;
      if (!init()) return;
      charge = reducedMotion() ? 0 : 1;
      last = 0;
      if (raf) cancelAnimationFrame(raf);
      raf = requestAnimationFrame(draw);
    }

    function stopLoop() {
      if (raf) { cancelAnimationFrame(raf); raf = 0; }
    }

    function setActive(on) {
      active = !!on;
      if (hideTimer) { clearTimeout(hideTimer); hideTimer = 0; }
      if (active) {
        canvas.setAttribute('data-on', '');
        if (!illuminated) {
          illuminated = true;
          start();
        } else if (!raf) {
          start();
        }
        return;
      }
      canvas.removeAttribute('data-on');
      if (!illuminated) return;
      hideTimer = setTimeout(function () {
        hideTimer = 0;
        illuminated = false;
        stopLoop();
      }, LIGHT_DURATION);
    }

    function boost() {
      if (!active) return;
      charge = Math.min(1, charge + 0.38);
    }

    canvas.addEventListener('webglcontextlost', function (event) {
      event.preventDefault();
      stopLoop();
      program = null;
      gl = null;
    });
    canvas.addEventListener('webglcontextrestored', function () {
      program = null;
      gl = null;
      if (illuminated) start();
    });
    resize();
    if (typeof ResizeObserver === 'function') {
      ro = new ResizeObserver(function () {
        resize();
        if (illuminated && !raf) start();
      });
      ro.observe(canvas);
    } else {
      window.addEventListener('resize', resize);
    }

    return {
      setActive: setActive,
      charge: boost,
      destroy: function () {
        if (hideTimer) { clearTimeout(hideTimer); hideTimer = 0; }
        stopLoop();
        illuminated = false;
        active = false;
        if (ro) { ro.disconnect(); ro = null; }
      }
    };
  }

  window.NexusPromptBar = { sendGlyph: sendGlyph, light: light };
})();

/* React Bits Gooey Nav 的原生 JS 移植：WebGL2 液态胶囊 + 粒子融合。
 * 仅依赖浏览器原生 API，供 Nexus 左侧栏竖向摆放使用；保留原始着色器与弹簧/粒子算法。
 */
(function () {
  'use strict';

  const MAX_DROPS = 32;
  const MAX_PILLS = 4;
  const MARGIN = 72;

  const VERTEX = `#version 300 es
in vec2 aPosition;
void main() {
  gl_Position = vec4(aPosition, 0.0, 1.0);
}
`;

  const FRAGMENT = `#version 300 es
precision highp float;

uniform vec2 uSize;
uniform float uRatio;
uniform vec4 uPills[${MAX_PILLS}];
uniform vec4 uHover;
uniform vec4 uDrops[${MAX_DROPS}];
uniform vec2 uTails[${MAX_DROPS}];
uniform vec3 uTints[${MAX_DROPS}];
uniform int uCount;
uniform float uSmooth;
uniform vec3 uPill;
uniform vec4 uHoverColor;
uniform float uShadow;

out vec4 outColor;

float sdPill(vec2 p, vec4 box) {
  vec2 extent = max(box.zw, vec2(0.0));
  float r = min(extent.x, extent.y);
  vec2 q = abs(p - box.xy) - extent + r;
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

float sdCapsule(vec2 p, vec2 a, vec2 b, float r) {
  vec2 pa = p - a;
  vec2 ba = b - a;
  float h = clamp(dot(pa, ba) / max(dot(ba, ba), 0.0001), 0.0, 1.0);
  return length(pa - ba * h) - r;
}

vec4 blend(vec4 a, vec4 b, float k) {
  float h = clamp(0.5 + 0.5 * (b.w - a.w) / k, 0.0, 1.0);
  return vec4(mix(b.rgb, a.rgb, h), mix(b.w, a.w, h) - k * h * (1.0 - h));
}

vec4 field(vec2 p) {
  vec4 shape = vec4(uPill, 1e5);
  for (int i = 0; i < ${MAX_PILLS}; i++) {
    vec4 pill = uPills[i];
    if (pill.z <= 0.0) continue;
    shape = blend(shape, vec4(uPill, sdPill(p, pill)), uSmooth);
  }
  for (int i = 0; i < ${MAX_DROPS}; i++) {
    if (i >= uCount) break;
    vec4 drop = uDrops[i];
    if (drop.z <= 0.0) continue;
    float d = sdCapsule(p, drop.xy, drop.xy - uTails[i], drop.z);
    if (d > shape.w + uSmooth) continue;
    shape = blend(shape, vec4(uTints[i], d), uSmooth);
  }
  return shape;
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, uSize.y * uRatio - gl_FragCoord.y) / uRatio;
  vec4 shape = field(p);
  float d = shape.w;
  float aa = max(fwidth(d), 0.35);
  float body = clamp(0.5 - d / aa, 0.0, 1.0);

  vec2 grad = vec2(dFdx(d), -dFdy(d));
  vec2 n = length(grad) > 0.0001 ? normalize(grad) : vec2(0.0, 1.0);
  float rim = (1.0 - smoothstep(0.0, 1.6, -d)) * max(0.0, -n.y) * 0.3;
  vec3 fill = mix(shape.rgb, vec3(1.0), rim) * (1.0 - 0.06 * max(0.0, n.y) * (1.0 - smoothstep(0.0, 6.0, -d)));

  float lifted = field(p - vec2(0.0, 3.0)).w;
  float shadow = (1.0 - smoothstep(-3.0, 9.0, lifted)) * uShadow * (1.0 - body);

  float hover = clamp(0.5 - sdPill(p, uHover) / aa, 0.0, 1.0) * uHoverColor.a;

  vec4 color = vec4(0.0, 0.0, 0.0, shadow);
  color = vec4(uHoverColor.rgb * hover, hover) + color * (1.0 - hover);
  color = vec4(fill * body, body) + color * (1.0 - body);
  outColor = color;
}
`;

  const parse = function (value) {
    const match = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(String(value).trim());
    if (match) {
      const hex = match[1].length === 3
        ? match[1].replace(/./g, function (digit) { return digit + digit; })
        : match[1];
      return [0, 2, 4].map(function (index) { return parseInt(hex.slice(index, index + 2), 16) / 255; }).concat(1);
    }
    const rgba = /rgba?\(([^)]+)\)/i.exec(String(value));
    if (rgba) {
      const parts = rgba[1].split(',').map(parseFloat);
      return [parts[0] / 255, parts[1] / 255, parts[2] / 255, parts[3] == null ? 1 : parts[3]];
    }
    return [1, 1, 1, 1];
  };

  const clamp01 = function (value) { return Math.min(1, Math.max(0, value)); };

  const travelEase = function (t) {
    const x = clamp01(t);
    return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  };

  const bezier = function (a, b, c, d, t) {
    const u = 1 - t;
    return u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * d;
  };

  const pillPath = function (x, y, w, h) {
    if (w <= 0.5 || h <= 0.5) return '';
    const r = Math.min(w, h) / 2;
    return 'M' + (x + r) + ',' + y + 'H' + (x + w - r) +
      'A' + r + ',' + r + ' 0 0 1 ' + (x + w) + ',' + (y + r) +
      'V' + (y + h - r) + 'A' + r + ',' + r + ' 0 0 1 ' + (x + w - r) + ',' + (y + h) +
      'H' + (x + r) + 'A' + r + ',' + r + ' 0 0 1 ' + x + ',' + (y + h - r) +
      'V' + (y + r) + 'A' + r + ',' + r + ' 0 0 1 ' + (x + r) + ',' + y + 'Z';
  };

  const compile = function (gl, type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    return shader;
  };

  const UNIFORMS = [
    'uSize', 'uRatio', 'uPills', 'uHover', 'uDrops', 'uTails', 'uTints',
    'uCount', 'uSmooth', 'uPill', 'uHoverColor', 'uShadow'
  ];

  const build = function (gl) {
    const program = gl.createProgram();
    gl.attachShader(program, compile(gl, gl.VERTEX_SHADER, VERTEX));
    gl.attachShader(program, compile(gl, gl.FRAGMENT_SHADER, FRAGMENT));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      gl.deleteProgram(program);
      return null;
    }
    const uniforms = {};
    UNIFORMS.forEach(function (name) { uniforms[name] = gl.getUniformLocation(program, name); });
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    return { program: program, uniforms: uniforms, buffer: buffer, position: gl.getAttribLocation(program, 'aPosition') };
  };

  const motionReduced = function () {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches ||
      document.documentElement.getAttribute('data-motion') === 'off';
  };

  function create(host, options) {
    const opts = Object.assign({
      items: [],
      initialActiveIndex: 0,
      onChange: null,
      onSelect: null,
      pillColor: '',
      colors: [],
      size: 'md',
      frame: true,
      animationTime: 600,
      particleCount: 15,
      timeVariance: 300,
      spread: 44,
      gooeyness: 0.5,
      wobble: 0.5,
      hoverEffect: true,
      className: ''
    }, options || {});
    const items = opts.items || [];
    const startIndex = Math.min(Math.max(0, opts.initialActiveIndex || 0), Math.max(0, items.length - 1));
    let current = startIndex;

    const nav = document.createElement('nav');
    nav.className = ('gooey-nav gooey-nav--' + (opts.size || 'md') +
      (opts.frame ? ' gooey-nav--framed' : '') + (opts.className ? ' ' + opts.className : '')).trim();
    nav.setAttribute('aria-label', opts.ariaLabel || '快捷导航');

    if (opts.frame) {
      const rim = document.createElement('span');
      rim.className = 'gooey-nav__rim';
      rim.setAttribute('aria-hidden', 'true');
      nav.appendChild(rim);
    }
    const stage = document.createElement('div');
    stage.className = 'gooey-nav__stage';
    const canvas = document.createElement('canvas');
    canvas.className = 'gooey-nav__canvas';
    canvas.setAttribute('aria-hidden', 'true');
    const fallback = document.createElement('span');
    fallback.className = 'gooey-nav__fallback';
    fallback.setAttribute('aria-hidden', 'true');
    const list = document.createElement('ul');
    list.className = 'gooey-nav__list';
    const overlay = document.createElement('ul');
    overlay.className = 'gooey-nav__list gooey-nav__list--active';
    overlay.setAttribute('aria-hidden', 'true');
    stage.appendChild(canvas);
    stage.appendChild(fallback);
    stage.appendChild(list);
    stage.appendChild(overlay);
    nav.appendChild(stage);

    const makeContent = function (item) {
      const frag = document.createDocumentFragment();
      if (item.icon) {
        const icon = document.createElement('span');
        icon.className = 'gooey-nav__icon';
        icon.innerHTML = item.icon;
        frag.appendChild(icon);
      }
      if (item.label) {
        const label = document.createElement('span');
        label.className = 'gooey-nav__label';
        label.textContent = item.label;
        frag.appendChild(label);
      }
      return frag;
    };

    const buttons = [];
    items.forEach(function (item, index) {
      const li = document.createElement('li');
      li.className = 'gooey-nav__item';
      li.setAttribute('data-gooey-index', String(index));
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'gooey-nav__link';
      if (item.label) {
        btn.title = item.label;
        btn.setAttribute('aria-label', item.label);
      }
      btn.appendChild(makeContent(item));
      btn.addEventListener('click', function () { select(index); });
      li.appendChild(btn);
      list.appendChild(li);
      buttons.push(btn);

      const oli = document.createElement('li');
      oli.className = 'gooey-nav__item';
      const ospan = document.createElement('span');
      ospan.className = 'gooey-nav__link';
      ospan.appendChild(makeContent(item));
      oli.appendChild(ospan);
      overlay.appendChild(oli);
    });

    const syncActive = function () {
      Array.prototype.slice.call(list.children).forEach(function (li, index) {
        const btn = li.firstChild;
        if (index === current) {
          li.setAttribute('data-active', '');
          if (btn) btn.setAttribute('aria-current', 'page');
        } else {
          li.removeAttribute('data-active');
          if (btn) btn.removeAttribute('aria-current');
        }
      });
    };

    host.appendChild(nav);
    syncActive();

    const settings = {
      animationTime: opts.animationTime,
      particleCount: opts.particleCount,
      timeVariance: opts.timeVariance,
      spread: opts.spread,
      gooeyness: opts.gooeyness,
      wobble: opts.wobble,
      hoverEffect: opts.hoverEffect,
      pillRgb: parse(opts.pillColor || '#4176e6'),
      tints: (opts.colors || []).map(parse),
      hoverRgb: [1, 1, 1, 0.08],
      shadow: 0.4
    };

    const readTheme = function () {
      const root = document.documentElement;
      const cs = window.getComputedStyle(root);
      const accentRaw = opts.pillColor || (cs.getPropertyValue('--accent') || '#4176e6').trim();
      settings.pillRgb = parse(accentRaw);
      const dark = root.getAttribute('data-theme') === 'dark';
      settings.hoverRgb = dark ? [1, 1, 1, 0.08] : [24 / 255, 24 / 255, 27 / 255, 0.06];
      settings.shadow = dark ? 0.4 : 0.2;
    };

    const reduced = motionReduced();
    const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false });
    const pipeline = gl ? build(gl) : null;
    fallback.style.display = pipeline ? 'none' : 'block';
    canvas.style.display = pipeline ? 'block' : 'none';

    const view = { width: 0, height: 0 };
    let rects = [];
    let target = -1;
    const pills = new Map();
    const drops = [];
    const hover = { x: 0, y: 0, w: 0, h: 0, alpha: 0, index: -1 };
    const pillData = new Float32Array(MAX_PILLS * 4);
    const dropData = new Float32Array(MAX_DROPS * 4);
    const tailData = new Float32Array(MAX_DROPS * 2);
    const tintData = new Float32Array(MAX_DROPS * 3);
    let raf = 0;
    let last = 0;
    let disposed = false;

    const measure = function () {
      const box = stage.getBoundingClientRect();
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      view.width = box.width;
      view.height = box.height;
      const outerWidth = box.width + MARGIN * 2;
      const outerHeight = box.height + MARGIN * 2;
      canvas.style.left = (-MARGIN) + 'px';
      canvas.style.top = (-MARGIN) + 'px';
      canvas.style.width = outerWidth + 'px';
      canvas.style.height = outerHeight + 'px';
      const width = Math.max(1, Math.round(outerWidth * ratio));
      const height = Math.max(1, Math.round(outerHeight * ratio));
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
      rects = Array.prototype.slice.call(list.children).map(function (item) {
        const rect = item.getBoundingClientRect();
        return { x: rect.left - box.left, y: rect.top - box.top, w: rect.width, h: rect.height };
      });
    };

    const trace = function (boxes, blobs, smooth) {
      const field = function (x, y) {
        let d = 1e5;
        const merge = function (value) {
          const h = clamp01(0.5 + (0.5 * (value - d)) / smooth);
          d = value + (d - value) * h - smooth * h * (1 - h);
        };
        for (let i = 0; i < boxes.length; i++) {
          const box = boxes[i];
          const r = Math.min(box.hw, box.hh);
          const qx = Math.abs(x - box.cx) - box.hw + r;
          const qy = Math.abs(y - box.cy) - box.hh + r;
          merge(Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) + Math.min(Math.max(qx, qy), 0) - r);
        }
        for (let i = 0; i < blobs.length; i++) {
          const blob = blobs[i];
          const px = x - blob.x;
          const py = y - blob.y;
          const bx = -blob.tx;
          const by = -blob.ty;
          const span = bx * bx + by * by;
          const h = span > 0.0001 ? clamp01((px * bx + py * by) / span) : 0;
          const value = Math.hypot(px - bx * h, py - by * h) - blob.r;
          if (value > d + smooth) continue;
          merge(value);
        }
        return d;
      };
      const step = 2;
      const parts = [];
      for (let y = 0; y < view.height; y += 1) {
        const cy = y + 0.5;
        let previous = field(0, cy);
        let start = previous < 0 ? 0 : null;
        for (let x = step; x <= view.width + step; x += step) {
          const value = field(Math.min(x, view.width), cy);
          if ((previous < 0) !== (value < 0)) {
            const cross = x - step + (step * previous) / (previous - value);
            if (value < 0) start = cross;
            else if (start !== null) {
              parts.push('M' + start.toFixed(1) + ',' + y + 'H' + cross.toFixed(1) + 'V' + (y + 1) + 'H' + start.toFixed(1) + 'Z');
              start = null;
            }
          }
          previous = value;
        }
        if (start !== null) parts.push('M' + start.toFixed(1) + ',' + y + 'H' + view.width + 'V' + (y + 1) + 'H' + start.toFixed(1) + 'Z');
      }
      return parts.join('');
    };

    const pill = function (index) {
      if (!pills.has(index)) pills.set(index, { mass: 0, scale: 0, velocity: 0, outgoing: 0 });
      return pills.get(index);
    };

    const shape = function (index, amount) {
      const rect = rects[index];
      if (!rect || amount <= 0.002) return null;
      const h = rect.h * Math.min(1.08, 0.42 + 0.58 * Math.sqrt(Math.max(0, amount)));
      const w = Math.max(h, rect.w * Math.pow(Math.max(0, amount), 0.75));
      return { x: rect.x + rect.w / 2 - w / 2, y: rect.y + rect.h / 2 - h / 2, w: w, h: h };
    };

    const plan = function (drop, index, now, fresh) {
      const s = settings;
      const rect = rects[index];
      if (!rect) return;
      const reach = Math.max(0, s.spread);
      const ex = rect.x + rect.w / 2 + (Math.random() - 0.5) * rect.w * 0.45;
      const ey = rect.y + rect.h / 2 + (Math.random() - 0.5) * rect.h * 0.2;
      const base = Math.max(0.15, s.animationTime / 1000);
      const variance = (Math.random() - 0.5) * (Math.max(0, s.timeVariance) / 1000);
      const duration = Math.max(0.15, base * (0.62 + Math.random() * 0.32) + variance * 0.6);
      const out = Math.random() * Math.PI * 2;
      const into = Math.random() * Math.PI * 2;
      const burst = reach * (0.7 + Math.random() * 0.6);
      const swing = reach * (0.55 + Math.random() * 0.55);
      const carry = Math.min(duration / 3, 0.12);
      drop.index = index;
      drop.start = now;
      drop.duration = duration;
      drop.path = [
        drop.x, drop.y,
        fresh ? drop.x + Math.cos(out) * burst * 1.6 : drop.x + drop.vx * carry,
        fresh ? drop.y + Math.sin(out) * burst * 1.6 : drop.y + drop.vy * carry,
        ex + Math.cos(into) * swing * 1.5, ey + Math.sin(into) * swing * 1.5,
        ex, ey
      ];
    };

    const emit = function (from, to, now) {
      const s = settings;
      const source = pills.get(from);
      const rect = rects[from];
      if (!source || !rect || !rects[to]) return;
      const available = source.mass - source.outgoing;
      if (available <= 0.002) return;
      const room = MAX_DROPS - drops.length;
      const count = Math.min(room, Math.max(1, Math.round(Math.max(1, s.particleCount) * available)));
      if (count <= 0) return;
      const windowMs = Math.max(0.15, s.animationTime / 1000) * 0.16;
      for (let i = 0; i < count; i++) {
        const mass = available / count;
        source.outgoing += mass;
        drops.push({
          x: rect.x + rect.w / 2 + (Math.random() - 0.5) * rect.w * 0.6,
          y: rect.y + rect.h / 2 + (Math.random() - 0.5) * rect.h * 0.3,
          vx: 0, vy: 0, mass: mass,
          size: 0.8 + Math.random() * 0.4,
          given: 0, source: from, index: to,
          leave: now + Math.random() * windowMs * 1000,
          emerged: 0, absorbed: 0, state: 'waiting',
          tint: s.tints.length ? s.tints[Math.floor(Math.random() * s.tints.length)] : null
        });
      }
    };

    const render = function () {
      const s = settings;
      const height = (rects[target] && rects[target].h) || (rects[0] && rects[0].h) || 36;
      const smooth = height * (0.18 + 0.5 * clamp01(s.gooeyness));
      const boxes = [];
      const blobs = [];
      pills.forEach(function (state, index) {
        const box = shape(index, state.scale);
        if (box) boxes.push({ cx: box.x + box.w / 2, cy: box.y + box.h / 2, hw: box.w / 2, hh: box.h / 2 });
      });
      for (let i = 0; i < drops.length; i++) {
        const drop = drops[i];
        if (drop.state === 'waiting') continue;
        const radius = 0.26 * height * drop.size * Math.min(drop.emerged, 1 - drop.absorbed);
        if (radius <= 0.05) continue;
        const speed = Math.hypot(drop.vx, drop.vy);
        const length = Math.min(radius * 1.1, speed * 0.018);
        blobs.push({
          x: drop.x, y: drop.y, r: radius,
          tx: speed > 0.01 ? (drop.vx / speed) * length : 0,
          ty: speed > 0.01 ? (drop.vy / speed) * length : 0,
          tint: drop.tint
        });
      }

      const settledPill = boxes.length === 1 && !blobs.length;
      if (settledPill) {
        const box = boxes[0];
        overlay.style.clipPath = "path('" + pillPath(box.cx - box.hw, box.cy - box.hh, box.hw * 2, box.hh * 2) + "')";
      } else {
        overlay.style.clipPath = "path('" + (trace(boxes, blobs, smooth) || 'M0,0Z') + "')";
      }
      overlay.style.visibility = 'visible';

      if (!pipeline || !gl) {
        const box = shape(target, 1);
        if (box) {
          fallback.style.transform = 'translate(' + box.x.toFixed(2) + 'px, ' + box.y.toFixed(2) + 'px)';
          fallback.style.width = box.w + 'px';
          fallback.style.height = box.h + 'px';
        }
        fallback.style.opacity = box ? '1' : '0';
        return;
      }

      let slot = 0;
      for (let i = 0; i < boxes.length; i++) {
        if (slot >= MAX_PILLS) break;
        const box = boxes[i];
        pillData[slot * 4] = box.cx + MARGIN;
        pillData[slot * 4 + 1] = box.cy + MARGIN;
        pillData[slot * 4 + 2] = box.hw;
        pillData[slot * 4 + 3] = box.hh;
        slot += 1;
      }
      pillData.fill(0, slot * 4);
      let count = 0;
      for (let i = 0; i < blobs.length; i++) {
        if (count >= MAX_DROPS) break;
        const blob = blobs[i];
        dropData[count * 4] = blob.x + MARGIN;
        dropData[count * 4 + 1] = blob.y + MARGIN;
        dropData[count * 4 + 2] = blob.r;
        dropData[count * 4 + 3] = 0;
        tailData[count * 2] = blob.tx;
        tailData[count * 2 + 1] = blob.ty;
        const tint = blob.tint || s.pillRgb;
        tintData[count * 3] = tint[0];
        tintData[count * 3 + 1] = tint[1];
        tintData[count * 3 + 2] = tint[2];
        count += 1;
      }

      const program = pipeline.program;
      const uniforms = pipeline.uniforms;
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(program);
      gl.bindBuffer(gl.ARRAY_BUFFER, pipeline.buffer);
      gl.enableVertexAttribArray(pipeline.position);
      gl.vertexAttribPointer(pipeline.position, 2, gl.FLOAT, false, 0, 0);
      gl.uniform2f(uniforms.uSize, view.width + MARGIN * 2, view.height + MARGIN * 2);
      gl.uniform1f(uniforms.uRatio, canvas.width / Math.max(1, view.width + MARGIN * 2));
      gl.uniform4fv(uniforms.uPills, pillData);
      gl.uniform4f(uniforms.uHover, hover.x + MARGIN, hover.y + MARGIN, hover.w / 2, hover.h / 2);
      gl.uniform4fv(uniforms.uDrops, dropData);
      gl.uniform2fv(uniforms.uTails, tailData);
      gl.uniform3fv(uniforms.uTints, tintData);
      gl.uniform1i(uniforms.uCount, count);
      gl.uniform1f(uniforms.uSmooth, smooth);
      gl.uniform3f(uniforms.uPill, s.pillRgb[0], s.pillRgb[1], s.pillRgb[2]);
      gl.uniform4f(uniforms.uHoverColor, s.hoverRgb[0], s.hoverRgb[1], s.hoverRgb[2], s.hoverRgb[3] * hover.alpha);
      gl.uniform1f(uniforms.uShadow, s.shadow);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    };

    const frame = function (now) {
      raf = 0;
      const s = settings;
      const dt = Math.min(0.05, (now - last) / 1000 || 0);
      last = now;
      const emergeTime = 0.09;
      const absorbTime = 0.12;

      for (let i = drops.length - 1; i >= 0; i--) {
        const drop = drops[i];
        if (drop.state === 'waiting') {
          if (now < drop.leave) continue;
          drop.state = 'flying';
          plan(drop, drop.index, now, true);
        }
        if (drop.state === 'flying') {
          drop.emerged = Math.min(1, drop.emerged + dt / emergeTime);
          const source = pills.get(drop.source);
          if (source && drop.given < drop.mass) {
            const step = Math.min(drop.mass * (dt / emergeTime), drop.mass - drop.given);
            source.mass = Math.max(0, source.mass - step);
            source.outgoing = Math.max(0, source.outgoing - step);
            drop.given += step;
          }
          const t = clamp01((now - drop.start) / 1000 / drop.duration);
          const eased = travelEase(t);
          const path = drop.path;
          const x = bezier(path[0], path[2], path[4], path[6], eased);
          const y = bezier(path[1], path[3], path[5], path[7], eased);
          if (dt > 0) {
            drop.vx = (x - drop.x) / dt;
            drop.vy = (y - drop.y) / dt;
          }
          drop.x = x;
          drop.y = y;
          if (t >= 1) drop.state = 'absorbing';
        }
        if (drop.state === 'absorbing') {
          const step = Math.min(1 - drop.absorbed, dt / absorbTime);
          drop.absorbed += step;
          drop.vx *= 0.8;
          drop.vy *= 0.8;
          const hostPill = pill(drop.index);
          hostPill.mass = Math.min(1, hostPill.mass + drop.mass * step);
          if (drop.absorbed >= 1) drops.splice(i, 1);
        }
      }

      const zeta = reduced ? 1 : 1 - 0.72 * clamp01(s.wobble);
      const omega = 26;
      const steps = Math.max(1, Math.ceil(dt / (1 / 240)));
      const h = dt / steps;
      pills.forEach(function (state, index) {
        for (let n = 0; n < steps; n++) {
          state.velocity += (omega * omega * (state.mass - state.scale) - 2 * zeta * omega * state.velocity) * h;
          state.scale += state.velocity * h;
        }
        if (index !== target && state.mass <= 0.002 && state.outgoing <= 0.002 && Math.abs(state.scale) < 0.004) {
          pills.delete(index);
        }
      });

      if (hover.index >= 0 && rects[hover.index]) {
        const rect = rects[hover.index];
        const k = 1 - Math.exp(-dt / 0.06);
        hover.x += (rect.x + rect.w / 2 - hover.x) * k;
        hover.y += (rect.y + rect.h / 2 - hover.y) * k;
        hover.w += (rect.w - hover.w) * k;
        hover.h += (rect.h - hover.h) * k;
      }
      const hoverGoal = s.hoverEffect && hover.index >= 0 && hover.index !== target ? 1 : 0;
      hover.alpha += (hoverGoal - hover.alpha) * (1 - Math.exp(-dt / 0.08));

      render();

      const hostPill = pills.get(target);
      const resting = drops.length === 0 && pills.size === 1 && hostPill &&
        Math.abs(hostPill.mass - hostPill.scale) < 0.0008 &&
        Math.abs(hostPill.velocity) < 0.004;
      const hoverRect = rects[hover.index];
      const hovering = Math.abs(hoverGoal - hover.alpha) > 0.003 ||
        (hoverRect && Math.abs(hoverRect.x + hoverRect.w / 2 - hover.x) + Math.abs(hoverRect.w - hover.w) > 0.1);
      if (!resting || hovering) {
        raf = requestAnimationFrame(frame);
      } else {
        hostPill.mass = 1;
        hostPill.scale = 1;
        hostPill.velocity = 0;
        hover.alpha = hoverGoal;
        render();
      }
    };

    const wake = function () {
      if (raf || disposed) return;
      last = performance.now();
      raf = requestAnimationFrame(frame);
    };

    const settle = function (index) {
      pills.clear();
      drops.length = 0;
      target = index;
      const state = pill(index);
      state.mass = 1;
      state.scale = 1;
      state.velocity = 0;
      render();
    };

    const go = function (index, animate) {
      if (index === target) return;
      if (!rects[index] || !animate || reduced || motionReduced() || target < 0) {
        settle(index);
        return;
      }
      const now = performance.now();
      target = index;
      pill(index);
      for (let i = 0; i < drops.length; i++) {
        const drop = drops[i];
        drop.index = index;
        if (drop.state === 'flying') plan(drop, index, now, false);
        if (drop.state === 'absorbing') {
          drop.state = 'flying';
          drop.mass *= 1 - drop.absorbed;
          drop.absorbed = 0;
          plan(drop, index, now, false);
        }
      }
      Array.from(pills.keys()).forEach(function (from) {
        if (from !== index) emit(from, index, now);
      });
      wake();
    };

    const onOver = function (event) {
      const item = event.target.closest ? event.target.closest('[data-gooey-index]') : null;
      if (!item || !list.contains(item)) return;
      const index = Number(item.getAttribute('data-gooey-index'));
      const rect = rects[index];
      if (!rect) return;
      if (hover.alpha < 0.01) {
        hover.x = rect.x + rect.w / 2;
        hover.y = rect.y + rect.h / 2;
        hover.w = rect.w;
        hover.h = rect.h;
      }
      hover.index = index;
      wake();
    };

    const onLeave = function () {
      hover.index = -1;
      wake();
    };

    const resizeObserver = new ResizeObserver(function () {
      measure();
      if (!drops.length) settle(target < 0 ? current : target);
      else render();
    });
    resizeObserver.observe(stage);
    resizeObserver.observe(list);

    const themeObserver = new MutationObserver(function () {
      readTheme();
      render();
      wake();
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme', 'data-accent', 'data-motion']
    });

    list.addEventListener('pointerover', onOver);
    list.addEventListener('pointerleave', onLeave);

    readTheme();
    measure();
    settle(current);
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(function () {
        if (disposed) return;
        measure();
        if (!drops.length) settle(target);
      });
    }

    const select = function (index) {
      const next = Math.min(Math.max(0, index), Math.max(0, items.length - 1));
      if (next === current) return;
      // onSelect 返回 false 可取消本次切换（用于未开放入口）
      if (typeof opts.onSelect === 'function' && opts.onSelect(next, items[next]) === false) return;
      current = next;
      syncActive();
      go(current, true);
      if (typeof opts.onChange === 'function') opts.onChange(current, items[current]);
    };

    const api = {
      el: nav,
      setActive: function (index, animate) {
        const next = Math.min(Math.max(0, index), Math.max(0, items.length - 1));
        if (next === current) return;
        current = next;
        syncActive();
        go(current, animate !== false);
      },
      refresh: function () {
        readTheme();
        render();
        wake();
      },
      resize: function () {
        measure();
        if (!drops.length) settle(target < 0 ? current : target);
      },
      destroy: function () {
        disposed = true;
        if (raf) cancelAnimationFrame(raf);
        raf = 0;
        resizeObserver.disconnect();
        themeObserver.disconnect();
        list.removeEventListener('pointerover', onOver);
        list.removeEventListener('pointerleave', onLeave);
        if (gl && pipeline) {
          gl.deleteBuffer(pipeline.buffer);
          gl.deleteProgram(pipeline.program);
        }
        if (nav.parentNode) nav.parentNode.removeChild(nav);
      }
    };
    return api;
  }

  window.NexusGooeyNav = { create: create };
})();

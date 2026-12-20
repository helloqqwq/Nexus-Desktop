(function () {
  'use strict';

  /* React Bits Signal Orb 1:1 移植（WebGL2 片元着色器，无 React 依赖）。
     用法：window.NexusSignalOrb.create(canvasEl, { color, highlight, size })
     实例方法：setState / setLevel / resize / destroy */

  const rates = { idle: 0.065, listening: 0.44, thinking: 0.82, speaking: 0.94 };

  const FRAGMENT = `#version 300 es
precision highp float;
uniform float time;
uniform vec2 resolution;
uniform vec3 tint;
uniform vec3 light;
uniform vec2 cursor;
uniform vec4 motion;
uniform float intensity;
out vec4 color;

float grain(vec2 p) {
  vec3 q = fract(p.xyx * vec3(0.1031, 0.103, 0.0973));
  q += dot(q, q.yzx + 33.33);
  return fract((q.x + q.y) * q.z);
}

float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(grain(i), grain(i + vec2(1, 0)), f.x),
             mix(grain(i + vec2(0, 1)), grain(i + 1.0), f.x), f.y) - 0.5;
}

float haze(vec2 p) {
  mat2 m = mat2(1.69, 1.27, -1.27, 1.69);
  return noise(p) + 0.48 * noise(m*p) + 0.24 * noise(m*m*p) + 0.12 * noise(m*m*m*p);
}

float speechRipple(float a, float t, float energy) {
  float roll = sin(2.0*a + t*3.1 + 0.6*sin(2.4*t));
  float swell = sin(3.0*a - t*3.9 + 1.2*sin(1.9*t));
  float ripple = sin(5.0*a + t*5.8 + roll) + 0.5*sin(7.0*a - t*4.4 + swell);
  return (0.51 + 0.49*energy) * (0.038*roll + 0.045*swell + 0.019*ripple);
}

void main() {
  vec2 uv = gl_FragCoord.xy / resolution.x * 2.0 - 1.0;
  float t = time;
  float energy = motion.x, listen = motion.y, wave = motion.z, speak = motion.w;
  float small = 1.0 - smoothstep(36.0, 124.0, resolution.y);
  float radius = 0.84 + 0.024*listen + 0.006*sin(t*2.0) + energy*0.076 - 0.018*speak;
  float ripple = speechRipple(atan(uv.y, uv.x + 0.00001), t, energy);
  ripple *= speak * smoothstep(0.0, 0.68, length(uv));
  float peak = max(0.0, radius + ripple - 0.92);
  radius += ripple - peak * peak / (peak + 0.07);

  vec2 p = uv / radius;
  float phase = (5.1 - small*0.4)*p.x - 3.2*t + 0.34*sin(p.x*2.4 + t*1.6) - cursor.x*0.7;
  float crest = sin(phase);
  float swell = 0.5 + 0.5*sin(2.2*t);
  p /= vec2(1.0 + wave*0.032, 1.0 - wave*0.059);
  p.y -= wave * (0.03 + 0.019*swell) * crest;
  float d = length(p) - 1.0;
  float aa = max(1.0/resolution.x, 0.5*fwidth(d));
  float coverage = 1.0 - smoothstep(-aa, aa, d);
  if (coverage <= 0.0) { color = vec4(0.0); return; }

  vec3 mist = mix(light, vec3(1.0), 0.65);
  vec3 deep = tint * vec3(0.17, 0.14, 0.28);
  float z = sqrt(max(0.0, 1.0 - dot(p, p)));
  float arc = 1.0 - z;
  vec2 q = p - cursor * vec2(0.12, 0.16) * z;
  q *= 1.0 + 0.80*arc;
  float angle = (0.18 + 0.24*sin(0.82*t) + (0.56 + speak*0.32)*z) * (1.0 - 0.63*wave);
  q = mat2(cos(angle), sin(angle), -sin(angle), cos(angle)) * q;
  float band = (0.23 + 0.094*swell) * sin(phase + 2.1*arc);
  q.y -= 0.54*arc;
  q.y += mix(0.24*sin(q.x*3.6 - t*1.3), -0.46*band, wave) - energy*0.22 + ripple*0.85;

  vec2 drift = vec2(haze(q*1.45 - vec2(t*0.42, 0.7)), haze(q*1.15 + vec2(2.0, t*0.36)));
  vec2 flow = q + 0.62*drift;
  float vapor = haze(flow*1.7 - vec2(0.31*t, 0.0));
  float wisps = haze(flow*vec2(2.6, 6.4) + vapor*0.78 - t*0.16);
  float h = q.y - 0.54*wave*band + (0.44*drift.y + 0.36*vapor + (1.0-small)*0.092*wisps)*(1.0 - 0.30*wave);

  float shade = 0.26*vapor + 0.35*drift.x - 0.18*drift.y;
  float offset = p.x + 0.27 + shade;
  float beam = exp(-1.85*offset*offset);
  float cloud = h + 0.072*wisps*(1.0-small) + 0.10*drift.y;
  float height = p.y + 0.61*drift.y + 0.15*vapor;
  vec3 air = mix(tint, light, 0.49 + 0.41*beam);
  vec3 sky = mix(air, tint*0.54, smoothstep(0.06, 1.57, height)*(0.77 + 0.23*wave));
  float density = smoothstep(-0.15, 0.28 + 0.06*wave, cloud);
  float scatter = smoothstep(-0.41, 0.16, h)*(1.0 - smoothstep(0.12, 0.68, cloud));
  sky = mix(sky, mist, (0.22 + 0.69*beam - 0.08*wave + 0.09*small)*scatter);

  float wake = p.y + 0.25 - 0.23*sin(phase + 0.84 + 2.3*arc) + 0.26*vapor;
  float fold = mix(h + 0.34 + 0.37*drift.x - 0.14*flow.x, wake, 0.55*wave);
  float front = smoothstep(-0.32, 0.13, fold);
  vec3 base = mix(deep, tint*0.94, smoothstep(-0.95, 0.0, h - shade));
  base = mix(base, light, 0.52*front*smoothstep(-0.45, 0.21, h + shade + 0.16));
  vec3 col = mix(base, sky, density);
  col = mix(col, deep, 0.44*(1.0-front));
  float layer = 1.0 - smoothstep(0.0, 0.21, abs(fold + 0.07*vapor));
  col = mix(col, light, layer*(0.035 + 0.20*beam));

  vec3 keyDir = normalize(vec3(-0.50, 0.58, 0.64) + vec3(cursor*0.14, 0.0));
  float key = dot(vec3(p, z), keyDir);
  float fill = smoothstep(-0.12, 0.98, dot(p, vec2(0.76, -0.65)));
  float rim = arc*arc;
  float diffuse = smoothstep(-0.18, 0.88, key + 0.10*shade);
  col *= 0.23 + 0.85*diffuse;
  col = mix(col, mist, 0.18*smoothstep(0.62, 1.0, key + 0.11*shade));
  col += tint * fill * (0.17 + 0.65*arc);
  col = mix(col, light, rim*(0.2 + 0.46*fill + 0.52*smoothstep(-0.31, 0.65, key)));
  col = pow(max(col, vec3(0.001)), vec3(1.0 / max(0.01, intensity)));
  col += (grain(gl_FragCoord.xy) - 0.5) * 0.068 * (1.0-small);
  color = vec4(clamp(col, 0.0, 1.0) * coverage, coverage);
}`;

  const VERTEX = `#version 300 es
void main(){
  vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`;

  function channel(hex) {
    const raw = String(hex || '#2852f5').replace('#', '');
    const full = raw.length === 3
      ? raw[0] + raw[0] + raw[1] + raw[1] + raw[2] + raw[2] : raw;
    const n = parseInt(full, 16) || 0;
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  }

  function createProgram(gl) {
    const program = gl.createProgram();
    if (!program) return null;
    const attach = function (type, source) {
      const shader = gl.createShader(type);
      if (!shader) return;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    };
    attach(gl.VERTEX_SHADER, VERTEX);
    attach(gl.FRAGMENT_SHADER, FRAGMENT);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      gl.deleteProgram(program);
      return null;
    }
    gl.useProgram(program);
    return program;
  }

  function Orb(host, canvas, options) {
    const opts = options || {};
    this.host = host;
    this.canvas = canvas;
    this.glow = host ? host.querySelector('.signal-orb__glow') : null;
    this.state = 'idle';
    this.level = null;
    this.color = opts.color || '#2852f5';
    this.highlight = opts.highlight || '#7ec9ff';
    this.speed = 1;
    this.intensity = 1;
    this.sensitivity = 1;
    this.followPointer = opts.followPointer !== false;
    this.paused = false;
    this.gl = null;
    this.program = null;
    this.uniforms = {};
    this.frame = 0;
    this.previous = 0;
    this.time = 0;
    this.x = 0;
    this.y = 0;
    this.px = 0;
    this.py = 0;
    this.velocity = rates.idle;
    this.listening = 0;
    this.thinking = 0;
    this.speaking = 0;
    this.energy = 0;
    this.last = { state: 'idle', level: null };
    this.visible = true;
    this.media = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
    this.paint = this.paint.bind(this);
    this.sync = this.sync.bind(this);
    this.resize = this.resize.bind(this);
    this.applyHostStyle();
    this.init();
    this.observe();
  }

  Orb.prototype.applyHostStyle = function () {
    if (this.host) {
      this.host.style.setProperty('--so-low', this.color);
      this.host.style.setProperty('--so-high', this.highlight);
    }
    if (this.glow) {
      // 与原版一致的 cqw 单位光晕（容器查询宽度）
      this.glow.style.boxShadow =
        '0 -4cqw 18cqw 2cqw var(--so-high), 0 4cqw 22cqw 3cqw var(--so-low)';
      this.glow.style.opacity = this.state === 'listening' ? '1' : '0';
    }
  };

  Orb.prototype.init = function () {
    let gl = null;
    try {
      gl = this.canvas.getContext('webgl2', { antialias: false, depth: false });
    } catch (e) {
      gl = null;
    }
    if (!gl) return; // 无 WebGL2 时保留 CSS 径向渐变球
    this.gl = gl;
    this.program = createProgram(gl);
    if (!this.program) return;
    this.uniforms = {};
    const names = ['time', 'intensity', 'resolution', 'tint', 'light', 'cursor', 'motion'];
    for (let i = 0; i < names.length; i++) {
      this.uniforms[names[i]] = gl.getUniformLocation(this.program, names[i]);
    }
    this.resize();
    this.canvas.dataset.ready = '';
  };

  Orb.prototype.observe = function () {
    const self = this;
    if (window.ResizeObserver) {
      this.observer = new ResizeObserver(function () { self.resize(); });
      this.observer.observe(this.canvas);
    }
    if (window.IntersectionObserver) {
      this.visibleObserver = new IntersectionObserver(function (entries) {
        self.visible = entries[entries.length - 1].isIntersecting;
        if (self.visible) self.sync();
        else self.stop();
      });
      this.visibleObserver.observe(this.canvas);
    }
    if (this.media && this.media.addEventListener) {
      this.mediaListener = function () { self.sync(); };
      this.media.addEventListener('change', this.mediaListener);
    }
    this.onMove = function (e) {
      if (!self.followPointer || (self.media && self.media.matches)) return;
      const rect = self.canvas.getBoundingClientRect();
      self.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      self.y = 1 - ((e.clientY - rect.top) / rect.height) * 2;
    };
    this.onLeave = function () { self.x = 0; self.y = 0; };
    this.canvas.addEventListener('pointermove', this.onMove);
    this.canvas.addEventListener('pointerleave', this.onLeave);
    this.onLost = function (e) {
      e.preventDefault();
      self.stop();
      self.program = null;
      delete self.canvas.dataset.ready;
    };
    this.onRestored = function () { self.init(); };
    this.canvas.addEventListener('webglcontextlost', this.onLost);
    this.canvas.addEventListener('webglcontextrestored', this.onRestored);
  };

  Orb.prototype.stop = function () {
    if (this.frame) cancelAnimationFrame(this.frame);
    this.frame = 0;
    this.previous = 0;
  };

  Orb.prototype.sync = function () {
    if (!this.program) return;
    const gl = this.gl;
    gl.uniform1f(this.uniforms.intensity, this.intensity);
    gl.uniform3fv(this.uniforms.tint, channel(this.color));
    gl.uniform3fv(this.uniforms.light, channel(this.highlight));
    if (this.visible && !this.frame) this.frame = requestAnimationFrame(this.paint);
  };

  Orb.prototype.resize = function () {
    if (!this.program) return;
    const gl = this.gl;
    const size = this.canvas.clientWidth || 0;
    if (!size) return;
    const density = size < 100 ? 3 : Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.min(900, Math.round(size * density)));
    this.canvas.width = width;
    this.canvas.height = width;
    gl.viewport(0, 0, width, width);
    gl.uniform2f(this.uniforms.resolution, width, size);
    this.sync();
  };

  Orb.prototype.setState = function (state) {
    if (['idle', 'listening', 'thinking', 'speaking'].indexOf(state) < 0) state = 'idle';
    this.state = state;
    if (this.glow) this.glow.style.opacity = state === 'listening' ? '1' : '0';
    if (this.host) this.host.dataset.state = state;
    this.sync();
  };

  Orb.prototype.setLevel = function (level) {
    this.level = (level === null || level === undefined) ? null
      : Math.max(0, Math.min(1, Number(level) || 0));
  };

  Orb.prototype.paint = function (now) {
    this.frame = 0;
    const gl = this.gl;
    if (!this.visible || !this.program || !gl) return;
    const still = (this.media && this.media.matches) || this.paused;
    const dt = this.previous ? Math.min(0.05, (now - this.previous) / 1000) : 0.016;
    const freeze = this.paused && this.previous !== 0 &&
      this.last.state === this.state && this.last.level === this.level;
    const k = still ? Number(!freeze) : 1 - Math.exp(-dt * 7.5);
    this.previous = now;
    this.last = { state: this.state, level: this.level };
    this.velocity += ((rates[this.state] || rates.thinking) - this.velocity) * k;
    this.listening += (Number(this.state === 'listening') - this.listening) * k;
    this.thinking += (Number(this.state === 'thinking') - this.thinking) * k;
    this.speaking += (Number(this.state === 'speaking') - this.speaking) * k;
    const speech = 0.16 + 0.68 * Math.abs(Math.sin(8 * this.time) * Math.sin(5.4 * this.time + 0.72));
    const signal = this.level === null
      ? this.speaking * speech + this.listening * (0.24 + 0.15 * Math.sin(this.time * 5))
      : this.level;
    const amplitude = Math.max(0, Math.min(1, signal * this.sensitivity));
    if (!freeze) this.energy += (amplitude - this.energy) * (still ? 1 : 1 - Math.exp(-dt * 16));
    if (!still) this.time += dt * this.velocity * this.speed;
    this.px += ((this.followPointer && !still ? this.x : 0) - this.px) * k;
    this.py += ((this.followPointer && !still ? this.y : 0) - this.py) * k;
    gl.uniform1f(this.uniforms.time, this.time);
    gl.uniform2f(this.uniforms.cursor, this.px, this.py);
    gl.uniform4f(this.uniforms.motion, this.energy, this.listening, this.thinking, this.speaking);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    if (!still) this.frame = requestAnimationFrame(this.paint);
  };

  Orb.prototype.destroy = function () {
    this.stop();
    if (this.observer) this.observer.disconnect();
    if (this.visibleObserver) this.visibleObserver.disconnect();
    if (this.media && this.mediaListener) this.media.removeEventListener('change', this.mediaListener);
    if (this.canvas) {
      this.canvas.removeEventListener('pointermove', this.onMove);
      this.canvas.removeEventListener('pointerleave', this.onLeave);
      this.canvas.removeEventListener('webglcontextlost', this.onLost);
      this.canvas.removeEventListener('webglcontextrestored', this.onRestored);
    }
    if (this.gl && this.program) {
      this.gl.useProgram(null);
      this.gl.deleteProgram(this.program);
    }
    this.program = null;
  };

  window.NexusSignalOrb = {
    create: function (host, options) {
      if (!host) return null;
      const canvas = host.tagName === 'CANVAS' ? host : host.querySelector('canvas');
      if (!canvas) return null;
      const button = host.tagName === 'CANVAS' ? null : host;
      return new Orb(button, canvas, options);
    }
  };
})();

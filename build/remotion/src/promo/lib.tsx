import React, { useEffect, useId, useState } from "react";
import {
  AbsoluteFill,
  Easing,
  OffthreadVideo,
  continueRender,
  delayRender,
  staticFile,
  useCurrentFrame,
} from "remotion";

/* ------------------------------------------------------------------ */
/* Canvas + brand tokens                                               */
/* ------------------------------------------------------------------ */
export const W = 1920;
export const H = 1080;
export const FPS = 30;
/* 成片输出 2K@60fps：画面在 1920×1080 舞台内编排后整体放大 4/3，
   场景内部的帧号仍以 30fps 帧为单位（60fps 下每帧取半帧），保持所有节拍与动效时长不变 */
export const BASE_FPS = 30;
export const PROMO_FPS = 60;
export const usePromoFrame = (): number => useCurrentFrame() / 2;
export const TOTAL = 3036; // 50.6s @60fps（… → 撕页转场 → 安全防护介绍 → 主标收尾动画 V 4.1 → 独立二维码尾页）

export const INK = "#07080c";
export const INK_SOFT = "#0c0e15";
export const PAPER = "#f2f4f7";
export const BLUE = "#4176e6";
export const BLUE_DEEP = "#2452c7";
export const BLUE_LIGHT = "#8fb8ff";
export const ICE = "#cfe1ff";
export const WHITE = "#f5f7fb";
export const MUTED = "#95a1b6";

export const FONT_CN = "'Nexus SC', 'Noto Sans SC', 'Microsoft YaHei', sans-serif";
export const FONT_EN = "'Nexus En', 'Segoe UI', Arial, sans-serif";
export const FONT_MONO = "'Nexus Mono', Consolas, monospace";

/* ------------------------------------------------------------------ */
/* Gemini-learned kinetic primitives                                   */
/* ------------------------------------------------------------------ */
const rand01 = (seed: number) => {
  const x = Math.sin(seed * 12.9898) * 43758.5453;
  return x - Math.floor(x);
};

/**
 * ScrambleWord — ported from the Gemini replica: letters fly in from
 * scattered offsets with chromatic blue/cyan blur ghosts that settle behind.
 */
export const ScrambleWord: React.FC<{
  f: number;
  text: string;
  start: number;
  stagger?: number;
  dur?: number;
  salt?: number;
  style?: React.CSSProperties;
  ghostA?: string;
  ghostB?: string;
}> = ({
  f,
  text,
  start,
  stagger = 1.0,
  dur = 18,
  salt = 1,
  style,
  ghostA = "#3f7cff",
  ghostB = "#8fc6ff",
}) => {
  const chars = Array.from(text);
  return (
    <span style={{ display: "inline-block", whiteSpace: "nowrap", ...style }}>
      {chars.map((ch, i) => {
        const st = start + i * stagger;
        const p = ramp(f, st, st + dur, easeOutExpo);
        const gp = ramp(f, st, st + dur * 2.1, easeOutExpo);
        const r1 = rand01(i * 7.31 + salt * 13.7) - 0.5;
        const r2 = rand01(i * 3.17 + salt * 5.9 + 2.3) - 0.5;
        const dx = r1 * 2 * (1 - p) * 46;
        const dy = r2 * 2 * (1 - p) * 32;
        const rot = r1 * (1 - p) * 26;
        const gdx = r1 * 2 * (1 - gp) * 36;
        const gdy = r2 * 2 * (1 - gp) * 24;
        const gOp = 0.55 * (1 - 0.78 * gp);
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              position: "relative",
              opacity: clamp01(ramp(f, st, st + 5, easeOutExpo)),
            }}
          >
            <span
              aria-hidden
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                color: ghostA,
                opacity: gOp,
                filter: "blur(2px)",
                transform: `translate(${gdx - 2}px, ${gdy + 1}px) rotate(${rot * 0.7}deg)`,
              }}
            >
              {ch}
            </span>
            <span
              aria-hidden
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                color: ghostB,
                opacity: gOp * 0.8,
                filter: "blur(2px)",
                transform: `translate(${-gdx * 0.7 + 2}px, ${-gdy * 0.7}px) rotate(${-rot * 0.7}deg)`,
              }}
            >
              {ch}
            </span>
            <span
              style={{
                display: "inline-block",
                position: "relative",
                transform: `translate(${dx}px, ${dy}px) rotate(${rot}deg)`,
                filter: `blur(${(1 - p) * 2.2}px)`,
              }}
            >
              {ch}
            </span>
          </span>
        );
      })}
    </span>
  );
};

/** Four-point star sparkle with horizontal flares (Gemini S7/S9 homage). */
export const StarSpark: React.FC<{
  size?: number;
  opacity?: number;
  scale?: number;
  rotate?: number;
  colorA?: string;
  colorB?: string;
  colorC?: string;
  glow?: string;
}> = ({
  size = 600,
  opacity = 1,
  scale = 1,
  rotate = 0,
  colorA = "#2563eb",
  colorB = "#4f86f5",
  colorC = "#9cc2ff",
  glow = "rgba(37,99,235,0.35)",
}) => {
  const raw = useId();
  const uid = raw.replace(/[^a-zA-Z0-9]/g, "");
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 100 100"
      style={{
        opacity,
        transform: `rotate(${rotate}deg) scale(${scale})`,
        filter: `drop-shadow(0 0 8px ${glow})`,
        overflow: "visible",
      }}
    >
      <defs>
        <linearGradient id={`so${uid}`} x1="0%" y1="100%" x2="100%" y2="0%">
          <stop offset="0%" stopColor={colorA} />
          <stop offset="55%" stopColor={colorB} />
          <stop offset="100%" stopColor={colorC} />
        </linearGradient>
        <linearGradient id={`sl${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="rgba(37,99,235,0)" />
          <stop offset="100%" stopColor="rgba(70,130,255,0.85)" />
        </linearGradient>
        <linearGradient id={`sr${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="rgba(120,170,255,0.85)" />
          <stop offset="100%" stopColor="rgba(120,170,255,0)" />
        </linearGradient>
      </defs>
      <path
        d="M50 3 C52.6 28 72 47.4 97 50 C72 52.6 52.6 72 50 97 C47.4 72 28 52.6 3 50 C28 47.4 47.4 28 50 3 Z"
        fill="none"
        stroke={`url(#so${uid})`}
        strokeWidth={0.18}
      />
      <rect x={3} y={49.8} width={23} height={0.4} fill={`url(#sl${uid})`} />
      <rect x={74} y={49.8} width={23} height={0.4} fill={`url(#sr${uid})`} />
    </svg>
  );
};

/** Words rise one by one (per-word stagger). */
export const Words: React.FC<{
  f: number;
  words: string[];
  start: number;
  step?: number;
  dur?: number;
  gap?: string;
  style?: React.CSSProperties;
}> = ({ f, words, start, step = 3, dur = 18, gap = "0.28em", style }) => (
  <span style={{ display: "inline-flex", alignItems: "baseline", whiteSpace: "nowrap", gap, ...style }}>
    {words.map((w, i) => {
      const p = ramp(f, start + i * step, start + i * step + dur, easeOutExpo);
      return (
        <span
          key={i}
          style={{
            display: "inline-block",
            opacity: p,
            transform: `translateY(${(1 - p) * 34}px)`,
            filter: p < 0.995 ? `blur(${(1 - p) * 9}px)` : undefined,
          }}
        >
          {w}
        </span>
      );
    })}
  </span>
);

/** Shared clean paper background (Gemini-film style: soft white with blue light fields, no grid). */
export const SOFT_BG =
  "radial-gradient(ellipse 62% 56% at 80% 4%, rgba(37,99,235,0.12) 0%, rgba(246,248,253,0) 70%), radial-gradient(ellipse 56% 52% at 6% 98%, rgba(120,170,255,0.16) 0%, rgba(246,248,253,0) 70%), linear-gradient(180deg, #fbfcff 0%, #eef4fd 100%)";

/* ------------------------------------------------------------------ */
/* Font loading                                                        */
/* ------------------------------------------------------------------ */
let fontsLoaded = false;

export const usePromoFonts = () => {
  const [handle] = useState(() =>
    fontsLoaded ? null : delayRender("Loading Nexus promo fonts"),
  );
  useEffect(() => {
    if (fontsLoaded) {
      if (handle !== null) continueRender(handle);
      return;
    }
    const defs: Array<[string, string, FontFaceDescriptors]> = [
      ["Nexus SC", "promo/fonts/NotoSansSC-VF.ttf", { weight: "100 900", style: "normal" }],
      ["Nexus En", "promo/fonts/Figtree.ttf", { weight: "300 900", style: "normal" }],
      ["Nexus Mono", "promo/fonts/jbmono-400.woff2", { weight: "400", style: "normal" }],
      ["Nexus Mono", "promo/fonts/jbmono-500.woff2", { weight: "500", style: "normal" }],
    ];
    Promise.all(
      defs.map(([family, url, desc]) =>
        new FontFace(family, `url(${staticFile(url)})`, desc).load(),
      ),
    )
      .then((faces) => {
        faces.forEach((f) =>
          (document.fonts as unknown as { add: (ff: FontFace) => void }).add(f),
        );
        fontsLoaded = true;
      })
      .catch(() => undefined)
      .finally(() => {
        if (handle !== null) continueRender(handle);
      });
  }, [handle]);
};

/* ------------------------------------------------------------------ */
/* Math + keyframes                                                    */
/* ------------------------------------------------------------------ */
export type RGB = [number, number, number];

export const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

/** Keyframe table: [[frame, value], ...], clamped at both ends. */
export const kf = (x: number, pts: [number, number][]) => {
  if (x <= pts[0][0]) return pts[0][1];
  for (let i = 0; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i];
    const [x1, y1] = pts[i + 1];
    if (x <= x1) return y0 + ((y1 - y0) * (x - x0)) / (x1 - x0);
  }
  return pts[pts.length - 1][1];
};

export const easeOutExpo = Easing.bezier(0.16, 1, 0.3, 1);
export const easeOutStrong = Easing.bezier(0.19, 1, 0.22, 1);
export const easeInOut = Easing.bezier(0.65, 0, 0.35, 1);
export const easeIn = Easing.bezier(0.55, 0, 0.75, 0.2);
export const easeBack = Easing.bezier(0.34, 1.56, 0.64, 1);

/** Normalized 0..1 ramp with clamping. */
export const ramp = (
  f: number,
  a: number,
  b: number,
  ease: (t: number) => number = easeOutExpo,
) => {
  if (b <= a) return f >= b ? 1 : 0;
  const t = clamp01((f - a) / (b - a));
  return ease(t);
};

/** Fade in over [a,b] and out over [c,d]. */
export const inOut = (
  f: number,
  a: number,
  b: number,
  c: number,
  d: number,
  easeInCurve: (t: number) => number = easeOutExpo,
) => Math.min(ramp(f, a, b, easeInCurve), 1 - ramp(f, c, d, easeInOut));

/* ------------------------------------------------------------------ */
/* Color + gradient text                                               */
/* ------------------------------------------------------------------ */
export const mixRGB = (a: RGB, b: RGB, t: number): RGB => [
  a[0] + (b[0] - a[0]) * t,
  a[1] + (b[1] - a[1]) * t,
  a[2] + (b[2] - a[2]) * t,
];

export const cssRGB = (c: RGB, alpha = 1) =>
  alpha >= 1
    ? `rgb(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])})`
    : `rgba(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])},${alpha})`;

/**
 * Dual-tone gradient with a moving specular band (the Gemini-film sweep recipe,
 * retuned to the Nexus blue palette).
 * tL/tR: hue progress at left/right edges, hp/hw/hk: highlight pos/width/height.
 */
export const sweepGrad = (
  tL: number,
  tR: number,
  hp: number,
  hw: number,
  hk: number,
  cA: RGB = [36, 84, 204],
  cB: RGB = [124, 170, 255],
  hl: RGB = [178, 212, 255],
  N = 18,
) => {
  const stops: string[] = [];
  for (let i = 0; i <= N; i++) {
    const u = i / N;
    const t = clamp01(tL + (tR - tL) * u);
    let c = mixRGB(cA, cB, t);
    const h = hk * Math.exp(-Math.pow((u - hp) / hw, 2));
    c = mixRGB(c, hl, Math.min(1, Math.max(0, h)));
    stops.push(`${cssRGB(c)} ${Math.round(u * 100)}%`);
  }
  return `linear-gradient(90deg, ${stops.join(", ")})`;
};

export const Grad: React.FC<{
  g: string;
  style?: React.CSSProperties;
  children: React.ReactNode;
}> = ({ g, style, children }) => (
  <span
    style={{
      backgroundImage: g,
      WebkitBackgroundClip: "text",
      backgroundClip: "text",
      color: "transparent",
      WebkitTextFillColor: "transparent",
      ...style,
    }}
  >
    {children}
  </span>
);

/* ------------------------------------------------------------------ */
/* Enter helper                                                        */
/* ------------------------------------------------------------------ */
export const enter = (
  f: number,
  start: number,
  dur = 22,
  opts?: { y?: number; blur?: number; scale?: number },
): React.CSSProperties => {
  const p = ramp(f, start, start + dur, easeOutExpo);
  const y = opts?.y ?? 44;
  const blur = opts?.blur ?? 10;
  const sc = opts?.scale ?? 1;
  return {
    opacity: p,
    transform: `translateY(${(1 - p) * y}px) scale(${1 + (1 - p) * (sc - 1)})`,
    filter: p < 0.995 && blur > 0 ? `blur(${(1 - p) * blur}px)` : undefined,
  };
};

/** Per-character deterministic scramble: reveals target text over [start, start+span]. */
export const decodeText = (
  target: string,
  f: number,
  start: number,
  span: number,
  seed = 1,
) => {
  const HEX = "0123456789abcdef";
  let out = "";
  const n = target.length;
  for (let i = 0; i < n; i++) {
    const ch = target[i];
    if (ch === " ") {
      out += " ";
      continue;
    }
    const revealAt = start + (i / Math.max(1, n - 1)) * span;
    if (f >= revealAt) {
      out += ch;
    } else if (f >= start - span * 0.35) {
      const h = Math.abs(Math.floor((i * 7919 + seed * 104729 + Math.floor(f / 3) * 15485863) % 16));
      out += HEX[h];
    } else {
      out += " ";
    }
  }
  return out;
};

/* ------------------------------------------------------------------ */
/* Brand mark: ring + blue node (from site logo-mark)                  */
/* ------------------------------------------------------------------ */
export const LogoMark: React.FC<{
  size?: number;
  color?: string;
  accent?: string;
  draw?: number;
  dot?: number;
  dotScale?: number;
  spin?: number;
  glow?: number;
  strokeWidth?: number;
}> = ({
  size = 120,
  color = "#f5f7fb",
  accent = BLUE,
  draw = 1,
  dot = 1,
  dotScale = 1,
  spin = 0,
  glow = 0,
  strokeWidth = 8.2,
}) => {
  const raw = useId();
  const uid = raw.replace(/[^a-zA-Z0-9]/g, "");
  const R = 45.5;
  const C = 2 * Math.PI * R;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 100 100"
      style={{
        display: "block",
        overflow: "visible",
        filter: glow > 0 ? `drop-shadow(0 0 ${glow}px rgba(65,118,230,0.75))` : undefined,
      }}
    >
      <defs>
        <mask id={`lm${uid}`}>
          <rect x="0" y="0" width="100" height="100" fill="#fff" />
          <circle cx="87" cy="87" r="29" fill="#000" opacity={dot > 0 ? 1 : 0} />
        </mask>
      </defs>
      <g mask={`url(#lm${uid})`}>
        <circle
          cx="50"
          cy="50"
          r={R}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={C}
          strokeDashoffset={C * (1 - clamp01(draw))}
          transform={`rotate(${-90 + spin} 50 50)`}
        />
      </g>
      <circle
        cx="87"
        cy="87"
        r={15.6 * dotScale}
        fill={accent}
        opacity={clamp01(dot)}
      />
    </svg>
  );
};

/* ------------------------------------------------------------------ */
/* Background helpers                                                  */
/* ------------------------------------------------------------------ */
export const GridField: React.FC<{
  color?: string;
  size?: number;
  mask?: string;
  opacity?: number;
  offsetX?: number;
  offsetY?: number;
}> = ({
  color = "rgba(255,255,255,0.05)",
  size = 80,
  mask = "radial-gradient(ellipse 82% 78% at 50% 46%, #000 18%, transparent 82%)",
  opacity = 1,
  offsetX = 0,
  offsetY = 0,
}) => (
  <AbsoluteFill
    style={{
      opacity,
      backgroundImage: `linear-gradient(${color} 1px, transparent 1px), linear-gradient(90deg, ${color} 1px, transparent 1px)`,
      backgroundSize: `${size}px ${size}px`,
      backgroundPosition: `${offsetX}px ${offsetY}px`,
      WebkitMaskImage: mask,
      maskImage: mask,
    }}
  />
);

export const Vignette: React.FC<{ strength?: number; color?: string }> = ({
  strength = 0.5,
  color = "0,0,0",
}) => (
  <AbsoluteFill
    style={{
      background: `radial-gradient(ellipse 78% 78% at 50% 48%, rgba(${color},0) 46%, rgba(${color},${strength}) 100%)`,
      pointerEvents: "none",
    }}
  />
);

export const CropMarks: React.FC<{ dark?: boolean; inset?: number }> = ({
  dark = false,
  inset = 44,
}) => {
  const c = dark ? "rgba(255,255,255,0.28)" : "rgba(15,17,21,0.26)";
  const tick = (style: React.CSSProperties) => (
    <div style={{ position: "absolute", background: c, ...style }} />
  );
  const corner = (x: number, y: number, key: number) => (
    <React.Fragment key={key}>
      {tick({ left: x - 12, top: y - 0.75, width: 24, height: 1.5 })}
      {tick({ left: x - 0.75, top: y - 12, width: 1.5, height: 24 })}
    </React.Fragment>
  );
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      {corner(inset, inset, 0)}
      {corner(W - inset, inset, 1)}
      {corner(inset, H - inset, 2)}
      {corner(W - inset, H - inset, 3)}
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ */
/* Persistent frame HUD                                                */
/* ------------------------------------------------------------------ */
export const SceneHud: React.FC<{
  idx: string;
  label: string;
  right: string;
  dark?: boolean;
  opacity?: number;
}> = ({ idx, label, right, dark = true, opacity = 1 }) => {
  const c = dark ? "rgba(226,233,247,0.62)" : "rgba(15,17,21,0.56)";
  const c2 = dark ? "rgba(226,233,247,0.36)" : "rgba(15,17,21,0.34)";
  return (
    <AbsoluteFill style={{ pointerEvents: "none", opacity, fontFamily: FONT_MONO }}>
      <div
        style={{
          position: "absolute",
          left: 84,
          top: 62,
          display: "flex",
          alignItems: "center",
          gap: 18,
          fontSize: 19,
          letterSpacing: "0.2em",
          color: c,
          textTransform: "uppercase",
        }}
      >
        <span
          style={{
            width: 10,
            height: 10,
            borderRadius: "50%",
            background: BLUE,
            boxShadow: "0 0 14px rgba(65,118,230,0.9)",
            display: "block",
          }}
        />
        <span style={{ color: dark ? "#eef2fa" : "#0f1115", fontWeight: 500 }}>{idx}</span>
        <span style={{ opacity: 0.55 }}>/</span>
        <span>{label}</span>
      </div>
      <div
        style={{
          position: "absolute",
          right: 84,
          top: 62,
          fontSize: 18,
          letterSpacing: "0.22em",
          color: c2,
          textTransform: "uppercase",
        }}
      >
        {right}
      </div>
      <div
        style={{
          position: "absolute",
          left: 84,
          bottom: 52,
          fontSize: 15,
          letterSpacing: "0.26em",
          color: c2,
        }}
      >
        NEXUS · 0.4
      </div>
      <div
        style={{
          position: "absolute",
          right: 84,
          bottom: 52,
          fontSize: 15,
          letterSpacing: "0.26em",
          color: c2,
        }}
      >
        LOCAL-FIRST · WINDOWS
      </div>
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ */
/* Real-UI clip inside a window frame                                  */
/* ------------------------------------------------------------------ */
export const VideoWindow: React.FC<{
  src: string;
  width: number;
  height: number;
  clipFrom?: number;
  clipRate?: number;
  title?: string;
  badge?: string;
  dark?: boolean;
  chrome?: number;
  radius?: number;
  style?: React.CSSProperties;
  screenStyle?: React.CSSProperties;
  videoStyle?: React.CSSProperties;
}> = ({
  src,
  width,
  height,
  clipFrom = 0,
  clipRate = 1,
  title = "NEXUS",
  badge,
  dark = true,
  chrome = 46,
  radius = 22,
  style,
  screenStyle,
  videoStyle,
}) => (
  <div
    style={{
      width,
      height,
      borderRadius: radius,
      overflow: "hidden",
      background: dark ? "#0b0d12" : "#ffffff",
      border: dark
        ? "1px solid rgba(255,255,255,0.16)"
        : "1px solid rgba(15,17,21,0.12)",
      boxShadow: dark
        ? "0 50px 130px rgba(0,0,0,0.62), inset 0 1px 0 rgba(255,255,255,0.08)"
        : "0 40px 100px rgba(15,23,42,0.26), inset 0 1px 0 rgba(255,255,255,0.8)",
      display: "flex",
      flexDirection: "column",
      ...style,
    }}
  >
    {chrome > 0 && (
      <div
        style={{
          height: chrome,
          flex: "0 0 auto",
          display: "flex",
          alignItems: "center",
          gap: 16,
          padding: "0 22px",
          background: dark ? "#10131b" : "#f4f5f8",
          borderBottom: dark
            ? "1px solid rgba(255,255,255,0.07)"
            : "1px solid rgba(15,17,21,0.08)",
          fontFamily: FONT_MONO,
          fontSize: 14,
          letterSpacing: "0.16em",
          color: dark ? "#8d9ab3" : "#666e7c",
          textTransform: "uppercase",
          whiteSpace: "nowrap",
        }}
      >
        <span style={{ display: "flex", gap: 8, flex: "0 0 auto" }}>
          {["#ff5f57", "#febc2e", "#28c840"].map((cc) => (
            <i
              key={cc}
              style={{
                width: 11,
                height: 11,
                borderRadius: "50%",
                background: dark ? cc : "rgba(15,17,21,0.16)",
                display: "block",
              }}
            />
          ))}
        </span>
        <span style={{ flex: 1, overflow: "hidden" }}>{title}</span>
        {badge && (
          <span
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              color: dark ? "#9db8ff" : "#2f5fd0",
              flex: "0 0 auto",
            }}
          >
            <span
              style={{
                width: 8,
                height: 8,
                borderRadius: "50%",
                background: BLUE,
                boxShadow: "0 0 10px rgba(65,118,230,0.9)",
                display: "block",
              }}
            />
            {badge}
          </span>
        )}
      </div>
    )}
    <div
      style={{
        position: "relative",
        flex: 1,
        minHeight: 0,
        overflow: "hidden",
        background: "#0a0c11",
      }}
    >
      <OffthreadVideo
        src={staticFile(src)}
        muted
        startFrom={clipFrom}
        playbackRate={clipRate}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          display: "block",
          ...videoStyle,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 0,
          boxShadow: "inset 0 0 0 1px rgba(255,255,255,0.06)",
          pointerEvents: "none",
          ...screenStyle,
        }}
      />
    </div>
  </div>
);

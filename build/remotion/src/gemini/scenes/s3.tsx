import React from "react";
import {
  AbsoluteFill,
  interpolate,
  random,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { MeshBg } from "../meshbg";
import { Star4 } from "../bits";
import { Grad } from "../fx";
import { FONT, clamp, easeIn, easeInOut, easeOut, ramp } from "../theme";

/**
 * S3 — 全局 414–518 帧（13.80s–17.30s）
 * 文字升腾散成粒子 → 紫蓝粉烟雾爆开/白闪 → 浅色背景 → Gemini 字标与星形
 * 局部帧 local = global - 414
 */
const kf = (f: number, pts: [number, number][]) => {
  if (f <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) {
    if (f <= pts[i][0]) {
      const [f0, v0] = pts[i - 1];
      const [f1, v1] = pts[i];
      return v0 + ((v1 - v0) * (f - f0)) / (f1 - f0);
    }
  }
  return pts[pts.length - 1][1];
};

/* ---------- 粒子（确定性随机） ---------- */
const PALETTE = [
  "#7c5cf0", "#a95cf0", "#e05ab0", "#5b7cf5", "#c9b6ff",
  "#ffffff", "#f0a0e0", "#8f7cf5", "#4f6ff5",
];

type Burst = {
  a0: number; rMax: number; life: number; birth: number; size: number;
  col: string; swirl: number; up: number; sq: number; op: number;
};
const BURSTS: Burst[] = Array.from({ length: 950 }).map((_, i) => ({
  a0: random(`b-a-${i}`) * Math.PI * 2,
  rMax: 170 + Math.pow(random(`b-r-${i}`), 0.65) * 560,
  life: 15 + random(`b-l-${i}`) * 14,
  birth: random(`b-t-${i}`) * 9,
  size: 1.6 + Math.pow(random(`b-s-${i}`), 2) * 8,
  col: PALETTE[Math.floor(random(`b-c-${i}`) * PALETTE.length)],
  swirl: (0.7 + random(`b-w-${i}`) * 1.4) * (i % 2 === 0 ? 1 : -1),
  up: 20 + random(`b-u-${i}`) * 110,
  sq: 0.62 + random(`b-q-${i}`) * 0.26,
  op: 0.45 + random(`b-o-${i}`) * 0.55,
}));

/* 汇聚到字标的粒子 */
type Conv = {
  tx: number; ty: number; a0: number; r0: number; delay: number; size: number; col: string;
};
const CONVS: Conv[] = Array.from({ length: 520 }).map((_, i) => ({
  tx: 339 + random(`c-x-${i}`) * 345,
  ty: 236 + random(`c-y-${i}`) * 95,
  a0: random(`c-a-${i}`) * Math.PI * 2,
  r0: 140 + random(`c-r-${i}`) * 240,
  delay: random(`c-d-${i}`) * 7,
  size: 1.2 + random(`c-s-${i}`) * 3.4,
  col: PALETTE[Math.floor(random(`c-c-${i}`) * PALETTE.length)],
}));

/* 烟雾色斑（浅底上的粉紫蓝柔光团） */
const SMOKE = [
  { c: "#9b86f0", w: 760, h: 440, ph: 0, o: 0.5 },
  { c: "#c79af5", w: 640, h: 400, ph: 1.7, o: 0.48 },
  { c: "#7f9cf5", w: 700, h: 380, ph: 3.1, o: 0.46 },
  { c: "#f09ac8", w: 560, h: 360, ph: 4.4, o: 0.42 },
  { c: "#ffffff", w: 620, h: 400, ph: 5.6, o: 0.6 },
];

/* 甩尾流线（运动模糊拉丝） */
const STREAKS = Array.from({ length: 160 }).map((_, i) => ({
  a: random(`s-a-${i}`) * Math.PI * 2,
  r: 150 + random(`s-r-${i}`) * 430,
  len: 40 + random(`s-l-${i}`) * 150,
  th: 3 + random(`s-t-${i}`) * 8,
  col: PALETTE[Math.floor(random(`s-c-${i}`) * PALETTE.length)],
  ph: random(`s-p-${i}`) * 6.28,
  op: 0.25 + random(`s-o-${i}`) * 0.45,
}));

const BODY_LINE: React.CSSProperties = {
  fontFamily: FONT,
  fontSize: 40.5,
  fontWeight: 500,
  letterSpacing: "-0.012em",
  lineHeight: 1,
  whiteSpace: "nowrap",
  color: "#f4f4f6",
};

/* 每个词升腾起点（local）与水平位置 */
const LIFT_WORDS = [
  { t: "Today,", x: 287, start: 2.5 },
  { t: "Bard", x: 417, start: -3.5, grad: true },
  { t: "is", x: 512, start: 6.2 },
  { t: "becoming", x: 552, start: 7.6 },
];

export const S3Gemini: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  /* ---------- 阶段 1：文字升腾 + 烟雾爆开 ---------- */
  const smokeEnv = ramp(frame, 6, 15) * (1 - ramp(frame, 20, 31, easeInOut));
  const streakEnv = ramp(frame, 7, 12) * (1 - ramp(frame, 21, 30, easeInOut));
  const burstOut = 1 - ramp(frame, 24, 33, easeInOut);
  const convOut = 1 - ramp(frame, 42, 50, easeInOut);

  /* ---------- 阶段 2：浅色背景 / 字标 ---------- */
  const lightIn = kf(frame, [
    [8, 0], [12, 0.03], [14, 0.08], [16, 0.12], [18, 0.18], [20, 0.38],
    [21, 0.6], [22, 0.85], [24, 0.87], [28, 0.9], [34, 0.96], [40, 1],
  ]);
  const bloom = ramp(frame, 19, 22) * (1 - ramp(frame, 22, 31, easeInOut));

  const wmIn = ramp(frame, 30, 35);
  const wmExit = ramp(frame, 88, 104, easeInOut);
  const wmSlow = 1 - 0.045 * ramp(frame, 52, 86, (t) => t);
  const letters = Array.from("Gemini");

  return (
    <AbsoluteFill style={{ backgroundColor: "#121212", fontFamily: FONT, overflow: "hidden" }}>
      {/* 暗场上升腾散开的文字 */}
      {frame <= 15
        ? LIFT_WORDS.map((w) => {
            const age = frame - w.start;
            const lift = age > 0 ? Math.pow(age, 1.9) * 1.4 : 0;
            const blur = age > 0 ? age * 0.75 : 0;
            const op = 1 - ramp(age, 4, 11);
            if (op <= 0) return null;
            return (
              <div
                key={w.t}
                style={{
                  position: "absolute",
                  left: w.x,
                  top: 288 - 4,
                  height: 41,
                  opacity: op,
                  filter: `blur(${blur}px)`,
                  transform: `translateY(${-lift}px)`,
                  whiteSpace: "nowrap",
                }}
              >
                {w.grad ? (
                  <Grad
                    gradient="linear-gradient(95deg, #cb6cb6 0%, #9c70d8 48%, #6f7be4 100%)"
                    size="100% 100%"
                    pos={0}
                    style={BODY_LINE}
                  >
                    {w.t}
                  </Grad>
                ) : (
                  <span style={{ ...BODY_LINE, display: "inline-block" }}>{w.t}</span>
                )}
              </div>
            );
          })
        : null}

      {/* 浅色背景渐显（在烟雾/粒子下层） */}
      <AbsoluteFill style={{ opacity: lightIn }}>
        <MeshBg time={(414 + frame) / 30} />
      </AbsoluteFill>

      {/* 旋转烟雾色斑 */}
      {smokeEnv > 0.001 ? (
        <AbsoluteFill style={{ opacity: smokeEnv }}>
          {SMOKE.map((s, i) => {
            const ang = (frame / 26 + s.ph) * 1.0;
            const cx = 512 + Math.cos(ang) * 130;
            const cy = 282 + Math.sin(ang * 1.2) * 70;
            return (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: cx - s.w / 2,
                  top: cy - s.h / 2,
                  width: s.w,
                  height: s.h,
                  borderRadius: "50%",
                  background: `radial-gradient(ellipse at center, ${s.c} 0%, ${s.c} 30%, rgba(0,0,0,0) 72%)`,
                  opacity: s.o,
                  transform: `rotate(${Math.sin(ang) * 24 + i * 14}deg) scale(${0.8 + 0.35 * ramp(frame, 6, 24)})`,
                  filter: "blur(26px)",
                }}
              />
            );
          })}
        </AbsoluteFill>
      ) : null}

      {/* 甩尾流线：沿切向拉长的运动模糊色带 */}
      {frame >= 7 && frame <= 31 ? (
        <AbsoluteFill style={{ opacity: streakEnv }}>
          {STREAKS.map((s, i) => {
            const ang = s.a + frame * 0.16 + Math.sin(frame / 5 + s.ph) * 0.25;
            const rr = s.r * (0.72 + 0.4 * ramp(frame, 7, 26, (t) => t));
            const x = 512 + Math.cos(ang) * rr * 1.1;
            const y = 282 + Math.sin(ang) * rr * 0.62;
            const deg = (ang + Math.PI / 2) * (180 / Math.PI);
            return (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: x,
                  top: y,
                  width: s.len,
                  height: s.th,
                  marginLeft: -s.len / 2,
                  marginTop: -s.th / 2,
                  borderRadius: s.th / 2,
                  background: s.col,
                  opacity: s.op,
                  transform: `rotate(${deg}deg)`,
                  filter: "blur(3px)",
                }}
              />
            );
          })}
        </AbsoluteFill>
      ) : null}

      {/* 爆发粒子云 */}
      {frame >= 4 && frame <= 34 ? (
        <AbsoluteFill style={{ opacity: burstOut }}>
          {BURSTS.map((p, i) => {
            const tt = (frame - 4 - p.birth) / p.life;
            if (tt <= 0 || tt >= 1) return null;
            const e = easeOut(tt);
            const r = p.rMax * e;
            const ang = p.a0 + tt * p.swirl;
            const x = 512 + Math.cos(ang) * r * 1.08;
            const y = 280 + Math.sin(ang) * r * p.sq - p.up * tt;
            const op = Math.sin(Math.PI * Math.min(1, tt)) * p.op;
            return (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: x - p.size / 2,
                  top: y - p.size / 2,
                  width: p.size,
                  height: p.size,
                  borderRadius: "50%",
                  background: p.col,
                  opacity: op,
                  boxShadow: `0 0 ${p.size * 2.2}px ${p.col}`,
                }}
              />
            );
          })}
        </AbsoluteFill>
      ) : null}

      {/* 白色 bloom 闪光 */}
      <AbsoluteFill
        style={{
          opacity: bloom * 0.5,
          background:
            "radial-gradient(ellipse at 50% 48%, rgba(255,255,255,0.98) 0%, rgba(255,240,250,0.75) 30%, rgba(255,255,255,0) 68%)",
        }}
      />

      {/* 汇聚粒子（形成字标前） */}
      {frame >= 22 && frame <= 50 ? (
        <AbsoluteFill style={{ opacity: 1 - convOut * 0.9 }}>
          {CONVS.map((p, i) => {
            const t = (frame - 22 - p.delay) / 18;
            if (t <= 0) return null;
            const e = easeIn(Math.min(1, t));
            const x = p.tx + Math.cos(p.a0) * p.r0 * (1 - e);
            const y = p.ty + Math.sin(p.a0) * p.r0 * 0.8 * (1 - e);
            const op = Math.min(1, t * 3) * (1 - Math.max(0, (t - 0.75) * 4));
            const sz = p.size * (0.6 + 0.5 * (1 - e));
            return (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: x - sz / 2,
                  top: y - sz / 2,
                  width: sz,
                  height: sz,
                  borderRadius: "50%",
                  background: p.col,
                  opacity: op,
                  boxShadow: `0 0 ${sz * 2.4}px ${p.col}`,
                }}
              />
            );
          })}
        </AbsoluteFill>
      ) : null}

      {/* Gemini 字标 */}
      {frame >= 28 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
          <div
            style={{
              position: "relative",
              opacity: wmIn * (1 - wmExit),
              transform: `translateY(-3px) scale(${(wmSlow * (1 - 0.62 * wmExit)).toFixed(4)})`,
              filter: `blur(${(1 - wmIn) * 8 + wmExit * 5}px)`,
            }}
          >
            <div style={{ display: "flex", alignItems: "baseline" }}>
              {letters.map((ch, i) => {
                const st = 30 + i * 1.15;
                const p = spring({
                  frame: frame - st,
                  fps,
                  config: { damping: 18, mass: 0.65, stiffness: 120 },
                  durationInFrames: 26,
                });
                const op = ramp(frame, st, st + 8);
                return (
                  <span
                    key={i}
                    style={{
                      display: "inline-block",
                      opacity: op,
                      transform: `translate(${(random(`g-dx-${i}`) - 0.5) * 44 * (1 - p)}px, ${(1 - p) * 14}px) scale(${0.86 + 0.14 * p})`,
                      filter: `blur(${(1 - p) * 10}px)`,
                    }}
                  >
                    <Grad
                      gradient="linear-gradient(90deg, #bb5aa2 0%, #9063c0 28%, #6472de 54%, #4b80eb 74%, #5b86ee 100%)"
                      size={`${letters.length * 92}% 100%`}
                      pos={(i / (letters.length - 1)) * 100}
                      style={{
                        fontFamily: FONT,
                        fontSize: 117,
                        fontWeight: 500,
                        letterSpacing: "-0.02em",
                        lineHeight: 1,
                      }}
                    >
                      {ch}
                    </Grad>
                  </span>
                );
              })}
            </div>
            {/* 蓝紫四角星 */}
            <div
              style={{
                position: "absolute",
                right: 87,
                top: -19,
                opacity: ramp(frame, 34, 39),
                transform: `scale(${0.5 + 0.5 * ramp(frame, 34, 42)}) rotate(${(1 - ramp(frame, 34, 42)) * -40}deg)`,
              }}
            >
              <Star4 size={46} fill="gem" />
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

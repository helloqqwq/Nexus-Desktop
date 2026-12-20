import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { MeshBg } from "../meshbg";
import { Grad } from "../fx";
import { FONT, ramp } from "../theme";

/**
 * S2 — 全局 353–413 帧（11.77s–13.80s）
 * 浅色页面绕左缘 3D 翻出 → 暗场大字 Today → "Today, Bard is becoming"
 * 局部帧 local = global - 353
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

const hex2rgb = (h: string): [number, number, number] => [
  parseInt(h.slice(1, 3), 16),
  parseInt(h.slice(3, 5), 16),
  parseInt(h.slice(5, 7), 16),
];
const mixHex = (a: string, b: string, t: number) => {
  const A = hex2rgb(a);
  const B = hex2rgb(b);
  const c = A.map((v, i) => Math.round(v + (B[i] - v) * t));
  return `#${c.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
};
type GradKey = { f: number; cols: string[] };
const gradAt = (f: number, keys: GradKey[], angle = 92) => {
  let a = keys[0];
  let b = keys[keys.length - 1];
  let t = 0;
  if (f <= keys[0].f) {
    a = b = keys[0];
  } else if (f >= keys[keys.length - 1].f) {
    a = b = keys[keys.length - 1];
  } else {
    for (let i = 1; i < keys.length; i++) {
      if (f <= keys[i].f) {
        a = keys[i - 1];
        b = keys[i];
        t = (f - a.f) / (b.f - a.f);
        break;
      }
    }
  }
  const cols = a.cols.map((c, i) => mixHex(c, b.cols[i], t));
  return `linear-gradient(${angle}deg, ${cols
    .map((c, i) => `${c} ${((i / (cols.length - 1)) * 100).toFixed(1)}%`)
    .join(", ")})`;
};

/* 页面翻出的旋转角（perspective 1400px，绕左缘） */
const SWING_DEG: [number, number][] = [
  [0, 0.4], [2, 1.1], [4, 1.7], [6, 2.3], [8, 2.9], [9, 3.2], [10, 3.6],
  [11, 4.4], [12, 5.0], [13, 5.8], [14, 6.8], [15, 13], [16, 24], [17, 45.6],
  [18, 71], [19, 90],
];

/* 大 Today 的缩放 / 透明度 */
const TODAY_SCALE: [number, number][] = [
  [17, 0.5], [18, 0.72], [19, 0.81], [20, 0.87], [21, 0.90], [22, 0.94],
  [23, 0.95], [24, 0.97], [25, 0.98], [26, 0.99], [27, 1.0], [29, 1.0],
  [30, 0.99], [31, 0.977], [32, 0.957], [33, 0.934], [34, 0.90], [35, 0.84], [36, 0.73],
];
const TODAY_OP: [number, number][] = [
  [17, 0.9], [18, 1], [34, 1], [35, 0.72], [36, 0.32], [37, 0],
];
const TODAY_GRAD: GradKey[] = [
  { f: 19, cols: ["#8a5ab0", "#a95ba0", "#c05b8f", "#c95c86", "#c85a82"] },
  { f: 22, cols: ["#b55b98", "#c25b8d", "#c95b86", "#cd5c82", "#c85a84"] },
  { f: 25, cols: ["#c35b8d", "#bb5c93", "#ab5f9f", "#9a63ae", "#8968c0"] },
  { f: 28, cols: ["#a863ab", "#9868b8", "#876cc8", "#7b70d2", "#7374dc"] },
  { f: 31, cols: ["#8b7ad0", "#807fd8", "#7784e0", "#6f89e4", "#698de8"] },
  { f: 34, cols: ["#9a92d8", "#9799de", "#93a0e2", "#8fa6e6", "#8baae8"] },
  { f: 36, cols: ["#c2bde8", "#c4c2ea", "#c6c6ec", "#c8caee", "#cacdf0"] },
];

/* 文案行：词左缘与入场帧（local） */
const LINE_X: [number, number][] = [
  [38, 444], [39, 442], [40, 437], [41, 428], [42, 414], [43, 340], [44, 329],
  [45, 319], [46, 311], [47, 305], [48, 300], [49, 296], [50, 293], [51, 291],
  [52, 290], [53, 289], [54, 288], [55, 287],
];
const WORDS = [
  { t: "Today,", off: 0, at: 38 },
  { t: "Bard", off: 130, at: 43, grad: true },
  { t: "is", off: 225, at: 50 },
  { t: "becoming", off: 265, at: 56 },
];

const BODY_LINE: React.CSSProperties = {
  fontFamily: FONT,
  fontSize: 40.5,
  fontWeight: 500,
  letterSpacing: "-0.012em",
  lineHeight: 1,
  whiteSpace: "nowrap",
};

export const S2Today: React.FC = () => {
  const frame = useCurrentFrame();

  const swingDeg = kf(frame, SWING_DEG);
  const showPage = frame <= 18;
  const showToday = frame >= 17 && frame <= 37;
  const showLine = frame >= 38;

  return (
    <AbsoluteFill style={{ backgroundColor: "#121212", fontFamily: FONT, overflow: "hidden" }}>
      {/* 大 Today（在翻出的页面后方） */}
      {showToday ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
          <div
            style={{
              transform: `translateY(-4px) scale(${kf(frame, TODAY_SCALE)})`,
              opacity: kf(frame, TODAY_OP),
              filter: `blur(${frame >= 35 ? (frame - 34) * 2.4 : 0}px)`,
            }}
          >
            <Grad
              gradient={gradAt(frame, TODAY_GRAD, 95)}
              size="100% 100%"
              pos={0}
              style={{
                fontFamily: FONT,
                fontSize: 96,
                fontWeight: 500,
                letterSpacing: "-0.028em",
                lineHeight: 1,
                textShadow: "0 0 34px rgba(160,90,220,0.25)",
              }}
            >
              Today
            </Grad>
          </div>
        </AbsoluteFill>
      ) : null}

      {/* Today, Bard is becoming */}
      {showLine ? (
        <div
          style={{
            position: "absolute",
            left: kf(frame, LINE_X),
            top: 288 - 4,
            height: 41,
            whiteSpace: "nowrap",
          }}
        >
          {WORDS.map((w) => {
            if (frame < w.at) return null;
            const p = ramp(frame, w.at, w.at + 5);
            const rise =
              w.grad && frame >= 57
                ? -kf(frame, [[57, 0], [58, 4], [59, 8], [60, 13]])
                : 0;
            const riseBlur = w.grad && frame >= 58 ? (frame - 57) * 0.9 : 0;
            return (
              <span
                key={w.t}
                style={{
                  position: "absolute",
                  left: w.off,
                  top: 0,
                  ...BODY_LINE,
                  display: "inline-block",
                  opacity: p,
                  filter: `blur(${(1 - p) * 4 + riseBlur}px)`,
                  transform: `translateY(${(1 - p) * 5 + rise}px)`,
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
                  <span style={{ color: "#f4f4f6" }}>{w.t}</span>
                )}
              </span>
            );
          })}
        </div>
      ) : null}

      {/* 翻出的浅色页面 */}
      {showPage ? (
        <AbsoluteFill
          style={{
            transformOrigin: "left center",
            transform: `perspective(1400px) rotateY(${swingDeg}deg) rotateZ(${-swingDeg * 0.1}deg)`,
            filter: `brightness(${1 - ramp(frame, 13, 19, (t) => t) * 0.12})`,
            boxShadow: "40px 0 90px rgba(0,0,0,0.5)",
          }}
        >
          <MeshBg time={(353 + frame) / 30} />
          <div
            style={{
              position: "absolute",
              left: 359,
              top: 288 - 4,
              height: 41,
              whiteSpace: "nowrap",
            }}
          >
            <span style={{ ...BODY_LINE, color: "#1b1a1e", display: "inline-block" }}>
              the next chapter
            </span>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

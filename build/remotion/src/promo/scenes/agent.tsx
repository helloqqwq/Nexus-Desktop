import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import {
  FONT_CN,
  FONT_EN,
  FONT_MONO,
  Grad,
  SOFT_BG,
  ScrambleWord,
  StarSpark,
  Words,
  clamp01,
  easeBack,
  easeIn,
  easeOutExpo,
  enter,
  kf,
  ramp,
  sweepGrad,
} from "../lib";

const STAGES = [
  { en: "think", cn: "理解", note: "先查证，再动手。" },
  { en: "plan", cn: "规划", note: "复杂任务，先写计划。" },
  { en: "build", cn: "构建", note: "按计划动手，多工具并行。" },
  { en: "review", cn: "审查", note: "独立审查 + 安全检查。" },
  { en: "deliver", cn: "交付", note: "逐条核对原始需求。" },
];

const STAGE_START = 60;
const STAGE_STEP = 12;
const CHECKS = ["独立审查", "安全检查", "阻塞项清零"];

/** 6.8 – 14s: Agent Loop V4 — one giant word per beat, then the review gate on the 11.2s lift. */
export const AgentScene: React.FC = () => {
  const f = useCurrentFrame();

  const b1Out = ramp(f, 48, 60, easeIn);
  const hpV4 = kf(f, [
    [8, -0.32],
    [56, 1.35],
  ]);
  const titleBlur = kf(f, [
    [0, 16],
    [16, 0],
  ]);
  const titleLS = kf(f, [
    [0, 0.14],
    [6, 0.08],
    [12, 0.02],
    [18, -0.045],
  ]);
  const starIn = ramp(f, 0, 8, easeOutExpo);
  const starOut = ramp(f, 36, 52, easeIn);
  const starScale = kf(f, [
    [0, 0.42],
    [26, 0.7],
    [52, 0.78],
  ]);

  const bridgeIn = ramp(f, 120, 126, easeOutExpo);
  const bridgeOut = ramp(f, 125, 132, easeIn);

  const b3In = ramp(f, 130, 138, easeOutExpo);
  const b3Out = ramp(f, 204, 216, easeIn);
  const l1p = ramp(f, 130, 138, easeOutExpo);
  const l2p = ramp(f, 133, 142, easeOutExpo);
  const hpRev = kf(f, [
    [142, -0.3],
    [192, 1.3],
  ]);

  return (
    <AbsoluteFill style={{ background: SOFT_BG, overflow: "hidden" }}>
      {/* title */}
      {f < 64 && (
        <AbsoluteFill
          style={{
            opacity: rampf(f, 0, 8) * (1 - b1Out),
            transform: `scale(${kf(f, [
              [0, 1.5],
              [20, 1],
              [48, 1],
              [62, 1.28],
            ])})`,
            transformOrigin: "960px 470px",
            filter: f < 16 ? `blur(${titleBlur}px)` : b1Out > 0.01 ? `blur(${b1Out * 10}px)` : undefined,
          }}
        >
          <div style={{ position: "absolute", left: 580, top: 90, width: 760, height: 760, display: "flex", alignItems: "center", justifyContent: "center" }}>
            <StarSpark size={760} opacity={starIn * (1 - starOut) * 0.85} scale={starScale} rotate={f * 1.4} />
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 268, textAlign: "center", fontFamily: FONT_MONO, fontSize: 23, letterSpacing: "0.5em", color: "#2563eb", opacity: ramp(f, 6, 18, easeOutExpo) }}>
            AGENT LOOP
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 342, display: "flex", justifyContent: "center", alignItems: "baseline", fontFamily: FONT_EN, fontWeight: 900, fontSize: 236, letterSpacing: `${titleLS}em`, lineHeight: 1.05, color: "#0b1220", whiteSpace: "nowrap" }}>
            <span style={{ textShadow: "0 24px 80px rgba(37,99,235,0.14)" }}>AGENT</span>
            <Grad g={sweepGrad(0.1, 0.95, hpV4, 0.2, 0.85, [29, 78, 216], [96, 150, 255], [178, 212, 255])} style={{ marginLeft: 40 }}>
              V4
            </Grad>
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 632, display: "flex", justifyContent: "center", fontFamily: FONT_CN, fontSize: 48, fontWeight: 500, letterSpacing: "0.02em", color: "#3f4f68" }}>
            <Words f={f} words={["不是更长的回答，", "是完整的交付。"]} start={18} step={4} gap="0.02em" />
          </div>
        </AbsoluteFill>
      )}

      {/* five stages : one word per beat */}
      {STAGES.map((s, i) => {
        const t0 = STAGE_START + i * STAGE_STEP;
        const t1 = t0 + STAGE_STEP;
        if (f < t0 || f >= t1) return null;
        const pin = ramp(f, t0, t0 + 4, easeOutExpo);
        const pout = ramp(f, t1 - 3, t1, easeIn);
        const stampP = i === 3 ? clamp01(ramp(f, t0 + 5, t0 + 11, easeBack)) : 0;
        return (
          <AbsoluteFill
            key={s.en}
            style={{
              opacity: pin * (1 - pout),
              transform: `translateX(${(1 - pin) * 90 - pout * 110}px) scale(${1.14 - 0.14 * pin})`,
              filter: pin < 0.995 || pout > 0.01 ? `blur(${(1 - pin) * 12 + pout * 10}px)` : undefined,
            }}
          >
            <div style={{ position: "absolute", left: 0, right: 0, top: 300, textAlign: "center", fontFamily: FONT_CN, fontSize: 320, fontWeight: 900, letterSpacing: "0.02em", color: "rgba(37,99,235,0.065)", lineHeight: 1, whiteSpace: "nowrap", transform: `translateX(${kf(f, [[t0, 36], [t1, -36]])}px) scale(${kf(f, [[t0, 1.04], [t1, 1.0]])})` }}>
              {s.cn}
            </div>
            <div style={{ position: "absolute", left: 0, right: 0, top: 258, textAlign: "center", fontFamily: FONT_MONO, fontSize: 24, letterSpacing: "0.3em", color: "#2563eb" }}>
              0{i + 1} / 05 · <span style={{ fontFamily: FONT_CN, letterSpacing: "0.16em" }}>{s.cn}</span>
            </div>
            <div style={{ position: "absolute", left: 0, right: 0, top: 330, display: "flex", justifyContent: "center", alignItems: "baseline", fontFamily: FONT_EN, fontSize: 296, fontWeight: 800, letterSpacing: "-0.045em", lineHeight: 1.05, color: "#0b1220", whiteSpace: "nowrap", textShadow: "0 30px 90px rgba(37,99,235,0.14)" }}>
              {Array.from(s.en).map((ch, ci) => {
                const cp = ramp(f, t0 + ci * 0.35, t0 + ci * 0.35 + 4, easeOutExpo);
                return (
                  <span key={ci} style={{ display: "inline-block", opacity: cp, transform: `translateY(${(1 - cp) * 96}px) rotate(${(1 - cp) * 6}deg)`, filter: cp < 0.995 ? `blur(${(1 - cp) * 18}px)` : undefined }}>
                    {ch}
                  </span>
                );
              })}
              <span style={{ color: "#2563eb", display: "inline-block", opacity: ramp(f, t0 + 1, t0 + 4, easeOutExpo) }}>.</span>
            </div>
            <div style={{ position: "absolute", left: 760, top: 672, width: 400, height: 8, borderRadius: 5, background: "linear-gradient(90deg,#2452c7,#79a7ff)", transform: `scaleX(${ramp(f, t0 + 1, t0 + 6, easeOutExpo)})`, transformOrigin: "0 50%", opacity: 0.9 }} />
            <div style={{ position: "absolute", left: 0, right: 0, top: 716, textAlign: "center", fontFamily: FONT_CN, fontSize: 46, fontWeight: 500, letterSpacing: "0.03em", color: "#3f4f68", opacity: ramp(f, t0 + 1, t0 + 6, easeOutExpo), transform: `translateY(${(1 - ramp(f, t0 + 1, t0 + 6, easeOutExpo)) * 18}px)` }}>
              {s.note}
            </div>
            {i === 3 && stampP > 0 && (
              <div style={{ position: "absolute", left: 1292, top: 786, padding: "10px 24px", borderRadius: 14, border: "2px solid rgba(37,99,235,0.55)", background: "rgba(255,255,255,0.85)", color: "#1d4ed8", fontFamily: FONT_EN, fontSize: 34, fontWeight: 700, letterSpacing: "-0.01em", transform: `rotate(-6deg) scale(${1.5 - 0.5 * stampP})`, opacity: clamp01(stampP * 2), whiteSpace: "nowrap" }}>
                0 blockers
              </div>
            )}
          </AbsoluteFill>
        );
      })}

      {/* stage progress bars */}
      {f >= STAGE_START && f < 126 && (
        <div style={{ position: "absolute", left: 0, right: 0, top: 886, display: "flex", justifyContent: "center", gap: 14, opacity: ramp(f, STAGE_START + 2, STAGE_START + 8, easeOutExpo) * (1 - ramp(f, 120, 126, easeIn)) }}>
          {STAGES.map((s, i) => {
            const t0 = STAGE_START + i * STAGE_STEP;
            const active = f >= t0 && f < t0 + STAGE_STEP;
            const done = f >= t0 + STAGE_STEP;
            return <div key={s.en} style={{ width: 86, height: 5, borderRadius: 3, background: active ? "linear-gradient(90deg,#2563eb,#7aa8ff)" : done ? "rgba(37,99,235,0.55)" : "rgba(15,23,42,0.10)", boxShadow: active ? "0 0 16px rgba(37,99,235,0.45)" : undefined }} />;
          })}
        </div>
      )}

      {/* bridge */}
      {f >= 118 && f < 133 && (
        <AbsoluteFill style={{ opacity: bridgeIn * (1 - bridgeOut), transform: `scale(${1.08 - 0.08 * bridgeIn + 0.05 * bridgeOut})`, filter: bridgeOut > 0.01 ? `blur(${bridgeOut * 10}px)` : undefined }}>
          <div style={{ position: "absolute", left: 0, right: 0, top: 418, textAlign: "center", fontFamily: FONT_EN, fontSize: 132, fontWeight: 900, letterSpacing: "-0.035em", lineHeight: 1.1, color: "#0b1220", whiteSpace: "nowrap" }}>
            Five stages,{" "}
            <Grad g={sweepGrad(0.05, 0.95, kf(f, [[122, -0.3], [136, 1.2]]), 0.2, 0.86, [29, 78, 216], [96, 150, 255], [178, 212, 255])}>
              one delivery.
            </Grad>
          </div>
        </AbsoluteFill>
      )}

      {/* review statement (music lift at 11.2s) */}
      {f >= 130 && (
        <AbsoluteFill style={{ opacity: b3In * (1 - b3Out), transform: `scale(${1 + 0.07 * b3Out})`, transformOrigin: "960px 520px", filter: b3Out > 0.01 ? `blur(${b3Out * 9}px)` : undefined }}>
          <div style={{ position: "absolute", left: 0, right: 0, top: 318, textAlign: "center", fontFamily: FONT_CN, fontSize: 150, fontWeight: 900, letterSpacing: "-0.04em", color: "#0b1220", lineHeight: 1.1, opacity: l1p, transform: `scale(${1.28 - 0.28 * l1p})`, filter: l1p < 0.995 ? `blur(${(1 - l1p) * 14}px)` : undefined }}>
            改过文件，
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 496, textAlign: "center", fontFamily: FONT_CN, fontSize: 150, fontWeight: 900, letterSpacing: "-0.04em", lineHeight: 1.1, color: "#0b1220", opacity: l2p, transform: `translateY(${(1 - l2p) * 54}px)`, filter: l2p < 0.995 ? `blur(${(1 - l2p) * 12}px)` : undefined, whiteSpace: "nowrap" }}>
            必须
            <span style={{ position: "relative", display: "inline-block", marginLeft: 8 }}>
              <span style={{ position: "absolute", left: -12, right: -12, top: "16%", bottom: "8%", borderRadius: 16, background: "linear-gradient(100deg, rgba(37,99,235,0.16), rgba(120,170,255,0.10))", transform: `scaleX(${ramp(f, 146, 166, easeOutExpo)})`, transformOrigin: "0 50%" }} />
              <Grad g={sweepGrad(0.08, 0.95, hpRev, 0.18, 0.88, [29, 78, 216], [96, 150, 255], [178, 212, 255])} style={{ position: "relative" }}>
                独立审查
              </Grad>
            </span>
            。
          </div>
          {/* checklist ticks on beats */}
          <div style={{ position: "absolute", left: 0, right: 0, top: 764, display: "flex", justifyContent: "center", alignItems: "center", gap: 44, fontFamily: FONT_CN, fontSize: 36, fontWeight: 600, letterSpacing: "0.05em", color: "#3f4f68" }}>
            {CHECKS.map((c, i) => {
              const p = ramp(f, 156 + i * 6, 156 + i * 6 + 10, easeOutExpo);
              return (
                <span key={c} style={{ display: "inline-flex", alignItems: "center", gap: 10, opacity: p, transform: `translateY(${(1 - p) * 18}px)` }}>
                  <span style={{ color: "#2563eb", fontWeight: 800 }}>✓</span>
                  {c}
                </span>
              );
            })}
          </div>
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};

function rampf(f: number, a: number, b: number) {
  return ramp(f, a, b, easeOutExpo);
}
void ScrambleWord;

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
  easeIn,
  easeInOut,
  easeOutExpo,
  enter,
  kf,
  ramp,
  sweepGrad,
} from "../lib";

const ITEMS = ["对话记录", "模型密钥", "长期记忆", "提示词", "技能", "插件", "项目文件", "偏好设置"];
const LAUNCH0 = 60;
const LAUNCH_STEP = 6;
const FLIGHT = 18;
const CORE: [number, number] = [960, 664];

const qbez = (p0: [number, number], cp: [number, number], p1: [number, number], t: number): [number, number] => {
  const u = 1 - t;
  return [u * u * p0[0] + 2 * u * t * cp[0] + t * t * p1[0], u * u * p0[1] + 2 * u * t * cp[1] + t * t * p1[1]];
};

const LockIcon: React.FC<{ size?: number; color?: string }> = ({ size = 42, color = "#1d4ed8" }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" style={{ display: "block" }}>
    <rect x="4.2" y="10.4" width="15.6" height="10.2" rx="2.8" fill="none" stroke={color} strokeWidth="1.7" />
    <path d="M7.8 10.4V7.6a4.2 4.2 0 018.4 0v2.8" fill="none" stroke={color} strokeWidth="1.7" strokeLinecap="round" />
    <circle cx="12" cy="15.5" r="1.8" fill={color} />
  </svg>
);

const rangeOpacity = (f: number, a: number, b: number) => Math.max(0, Math.min(1, (f - a) / (b - a)));

/** 50.8 – 58s: breakdown — one password packs everything, "出发。" launches the drop. */
export const MigrateScene: React.FC = () => {
  const f = useCurrentFrame();

  const b1Out = ramp(f, 44, 56, easeIn);
  const b2In = ramp(f, 48, 60, easeOutExpo);
  const gatherP = ramp(f, 128, 142, easeOutExpo);
  const titleOut = ramp(f, 124, 138, easeIn);
  const burstP = ramp(f, 134, 184, easeIn);
  const linesP = ramp(f, 134, 150, easeOutExpo);
  const flash = kf(f, [[176, 0], [188, 0.72], [192, 1]]);
  const hpTitle = kf(f, [[52, -0.3], [132, 1.25]]);
  const goIn = ramp(f, 138, 146, easeOutExpo);
  const goOut = ramp(f, 180, 196, easeIn);
  const goOpacity = goIn * (1 - goOut);
  const goScale = (1.42 - 0.42 * goIn) * (1 + 1.5 * goOut);
  const goBlur = (1 - goIn) * 16 + goOut * 18;
  const hpGo = kf(f, [[146, -0.3], [184, 1.3]]);

  const arrivals = ITEMS.map((_, i) => LAUNCH0 + i * LAUNCH_STEP + FLIGHT);
  const packedCount = arrivals.reduce((n, a) => (f >= a ? n + 1 : n), 0);
  const lastArrival = arrivals.reduce((best, a) => (f >= a && f - a < 16 ? Math.max(best, 1 - (f - a) / 16) : best), 0);
  const coreScale = kf(f, [[42, 0.7], [62, 1], [134, 1], [150, 0.12]]);

  return (
    <AbsoluteFill style={{ background: SOFT_BG, overflow: "hidden" }}>
      {/* B1 */}
      {f < 58 && (
        <AbsoluteFill style={{ opacity: 1 - b1Out, transform: `translateX(${-120 * b1Out}px) scale(${kf(f, [[0, 1.2], [12, 1]])})`, transformOrigin: "960px 470px", filter: b1Out > 0.01 ? `blur(${b1Out * 12}px)` : f < 10 ? `blur(${kf(f, [[0, 14], [8, 0]])}px)` : undefined }}>
          <div style={{ position: "absolute", left: 0, right: 0, top: 356, textAlign: "center", fontFamily: FONT_CN, fontSize: 172, fontWeight: 900, letterSpacing: "-0.045em", color: "#0b1220", lineHeight: 1.1 }}>
            <ScrambleWord f={f} text="换一台电脑" start={0} stagger={1.1} dur={14} salt={6} style={{ color: "#0b1220" }} />
            <span style={{ color: "#2563eb" }}>？</span>
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 584, textAlign: "center", fontFamily: FONT_CN, fontSize: 46, fontWeight: 500, color: "#3f4f68", letterSpacing: "0.03em", ...enter(f, 8, 14, { y: 26, blur: 8 }) }}>
            旧电脑的一切，不用重来。
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 676, textAlign: "center", fontFamily: FONT_MONO, fontSize: 19, letterSpacing: "0.34em", color: "rgba(15,23,42,0.42)", opacity: ramp(f, 12, 24, easeOutExpo) }}>
            NEW PC · SAME NEXUS
          </div>
        </AbsoluteFill>
      )}

      {/* B2 pack */}
      {f >= 48 && f < 192 && (
        <AbsoluteFill style={{ opacity: b2In }}>
          <div style={{ position: "absolute", left: 0, right: 0, top: 128, display: "flex", justifyContent: "center", alignItems: "baseline", fontFamily: FONT_CN, fontSize: 106, fontWeight: 900, letterSpacing: "-0.035em", color: "#0b1220", lineHeight: 1.1, whiteSpace: "nowrap", opacity: 1 - titleOut, transform: `translateY(${(1 - b2In) * 36 - 30 * gatherP}px) scale(${(1.1 - 0.1 * b2In) * (1 - 0.06 * gatherP)})`, filter: b2In < 0.995 ? `blur(${(1 - b2In) * 10}px)` : titleOut > 0.01 ? `blur(${titleOut * 12}px)` : undefined }}>
            <span>一个压缩包，</span>
            <span style={{ position: "relative", display: "inline-block" }}>
              <span style={{ position: "absolute", left: -14, right: -14, top: "14%", bottom: "8%", borderRadius: 16, background: "linear-gradient(100deg, rgba(37,99,235,0.14), rgba(120,170,255,0.08))", transform: `scaleX(${ramp(f, 52, 72, easeOutExpo)})`, transformOrigin: "0 50%" }} />
              <Grad g={sweepGrad(0.06, 0.95, hpTitle, 0.19, 0.88, [29, 78, 216], [96, 150, 255], [178, 212, 255])} style={{ position: "relative" }}>
                全部带走。
              </Grad>
            </span>
          </div>

          <div style={{ position: "absolute", inset: 0, opacity: 1 - rangeOpacity(f, 118, 134), transform: `scale(${1 + 0.08 * gatherP})`, transformOrigin: "960px 664px" }}>
            {ITEMS.map((t, i) => {
              const left = i < 4;
              const row = left ? i : i - 4;
              const la = LAUNCH0 + i * LAUNCH_STEP;
              const launched = f >= la;
              const arrived = f >= arrivals[i];
              const entP = ramp(f, 50 + i * 3, 64 + i * 3, easeOutExpo);
              const x = left ? 170 : 1368;
              const y = 354 + row * 76;
              return (
                <div key={t} style={{ position: "absolute", left: x, top: y, width: 384, height: 58, display: "flex", alignItems: "center", gap: 16, borderBottom: "1px solid rgba(15,23,42,0.08)", opacity: entP * (launched ? (arrived ? 0.5 : 0.85) : 1), transform: `perspective(900px) translateX(${(1 - entP) * (left ? -46 : 46)}px) rotateY(${(1 - entP) * (left ? 48 : -48)}deg)`, transformOrigin: left ? "0% 50%" : "100% 50%", filter: entP < 0.995 ? `blur(${(1 - entP) * 8}px)` : undefined, whiteSpace: "nowrap" }}>
                  <span style={{ width: 18, height: 18, borderRadius: "50%", border: arrived ? "2px solid #2563eb" : launched ? "2px solid rgba(37,99,235,0.65)" : "2px solid rgba(15,23,42,0.2)", background: arrived ? "rgba(37,99,235,0.12)" : "transparent", display: "flex", alignItems: "center", justifyContent: "center", flex: "0 0 auto", boxSizing: "border-box" }}>
                    {arrived && <svg width={10} height={10} viewBox="0 0 12 12"><path d="M2 6.4l2.4 2.3L10 3.2" fill="none" stroke="#2563eb" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" /></svg>}
                  </span>
                  <span style={{ fontFamily: FONT_CN, fontSize: 36, fontWeight: 600, color: arrived ? "#1d4ed8" : "#1b2a44", letterSpacing: "0.02em", flex: 1 }}>{t}</span>
                  <span style={{ fontFamily: FONT_MONO, fontSize: 13, letterSpacing: "0.08em", color: arrived ? "#2563eb" : launched ? "#4d6080" : "rgba(70,90,120,0.45)" }}>{arrived ? "已打包" : launched ? "发送中" : `${(i + 1).toString().padStart(2, "0")}`}</span>
                </div>
              );
            })}
          </div>

          <div style={{ position: "absolute", left: CORE[0] - 210, top: CORE[1] - 210, width: 420, height: 420, display: "flex", alignItems: "center", justifyContent: "center", transform: `scale(${coreScale})`, opacity: 1 - rangeOpacity(f, 138, 154) }}>
            <div style={{ position: "absolute", left: 0, top: 0, width: 420, height: 420, borderRadius: "50%", background: `radial-gradient(circle, rgba(37,99,235,${0.18 + 0.14 * lastArrival + 0.1 * gatherP}) 0%, rgba(37,99,235,0) 66%)` }} />
            <svg width={420} height={420} viewBox="0 0 420 420" style={{ position: "absolute", inset: 0 }}>
              <circle cx="210" cy="210" r="176" fill="none" stroke="rgba(37,99,235,0.34)" strokeWidth="1.8" strokeDasharray="4 14" transform={`rotate(${f * 1.1} 210 210)`} />
              <circle cx="210" cy="210" r="148" fill="none" stroke="rgba(37,99,235,0.18)" strokeWidth="1.6" strokeDasharray="2 10" transform={`rotate(${-f * 0.8} 210 210)`} />
            </svg>
            {arrivals.map((a, i) => {
              const dt = f - a;
              if (dt < 0 || dt > 20) return null;
              const p = dt / 20;
              return <div key={i} style={{ position: "absolute", left: 210 - 108 - p * 70, top: 210 - 108 - p * 70, width: 216 + p * 140, height: 216 + p * 140, borderRadius: "50%", border: `2px solid rgba(37,99,235,${0.5 * (1 - p)})` }} />;
            })}
            <div style={{ position: "relative", width: 218 + 10 * lastArrival, height: 218 + 10 * lastArrival, borderRadius: "50%", padding: 4, boxSizing: "border-box", background: `conic-gradient(from ${f * 5}deg, #2563eb, #5b94ff, #9cc2ff, #2563eb)`, boxShadow: "0 28px 70px rgba(37,99,235,0.32)" }}>
              <div style={{ width: "100%", height: "100%", borderRadius: "50%", background: "radial-gradient(circle at 50% 32%, #ffffff, #eef4ff 72%)", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 10, boxSizing: "border-box", border: "1px solid rgba(37,99,235,0.12)" }}>
                <LockIcon size={46} />
                <div style={{ fontFamily: FONT_MONO, fontSize: 19, letterSpacing: "0.14em", color: "#1d4ed8" }}>nexus.zip</div>
              </div>
            </div>
          </div>

          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
            {ITEMS.map((t, i) => {
              const la = LAUNCH0 + i * LAUNCH_STEP;
              if (f < la || f >= la + FLIGHT) return null;
              const u = (f - la) / FLIGHT;
              const left = i < 4;
              const row = left ? i : i - 4;
              const p0: [number, number] = [left ? 554 : 1368, 354 + row * 76 + 29];
              const cp: [number, number] = [(p0[0] + CORE[0]) / 2 + (left ? 30 : -30), Math.min(p0[1], CORE[1]) - 60];
              const pos = qbez(p0, cp, CORE, easeInOut(u));
              const trailPos = qbez(p0, cp, CORE, easeInOut(Math.max(0, u - 0.14)));
              return (
                <g key={t}>
                  <line x1={trailPos[0]} y1={trailPos[1]} x2={pos[0]} y2={pos[1]} stroke="rgba(37,99,235,0.4)" strokeWidth={3} strokeLinecap="round" />
                  <circle cx={pos[0]} cy={pos[1]} r={7} fill="#2563eb" />
                  <circle cx={pos[0]} cy={pos[1]} r={15} fill="rgba(37,99,235,0.18)" />
                </g>
              );
            })}
          </svg>

          <div style={{ position: "absolute", left: 0, right: 0, top: 892, textAlign: "center", opacity: ramp(f, 56, 74, easeOutExpo) * (1 - rangeOpacity(f, 122, 136)) }}>
            <div style={{ fontFamily: FONT_MONO, fontSize: 21, letterSpacing: "0.18em", color: "rgba(15,23,42,0.52)" }}>ARGON2ID (256 MiB) + AES-256-GCM</div>
            <div style={{ marginTop: 14, display: "flex", justifyContent: "center", alignItems: "center", gap: 16, fontFamily: FONT_MONO, fontSize: 18, letterSpacing: "0.2em", color: "rgba(15,23,42,0.5)" }}>
              <span>PACKING</span>
              <span style={{ color: "#0b1220", fontSize: 22, fontFamily: FONT_EN, fontWeight: 700 }}>{packedCount} / 8</span>
            </div>
          </div>
        </AbsoluteFill>
      )}

      {/* B3 GO */}
      {f >= 134 && (
        <AbsoluteFill style={{ pointerEvents: "none" }}>
          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: linesP * 0.8 }}>
            {Array.from({ length: 14 }).map((_, i) => {
              const y = 130 + ((i * 71) % 820);
              const len = 160 + ((i * 53) % 240);
              const speed = 2.0 + (i % 5) * 0.4;
              const x = ((f - 134) * speed * 52 + i * 173) % 2300 - 200;
              return <line key={i} x1={x} y1={y} x2={x + len} y2={y} stroke={i % 3 === 0 ? "rgba(37,99,235,0.4)" : "rgba(37,99,235,0.18)"} strokeWidth={i % 4 === 0 ? 3 : 2} strokeLinecap="round" />;
            })}
          </svg>
          <div style={{ position: "absolute", left: 960 - (200 + burstP * 800), top: 660, width: (200 + burstP * 800) * 2, height: kf(f, [[134, 3], [164, 9], [192, 42]]), transform: "translateY(-50%)", background: "linear-gradient(90deg, rgba(37,99,235,0), #4176e6 20%, #2563eb 50%, #4176e6 80%, rgba(37,99,235,0))", borderRadius: 20, boxShadow: "0 0 80px rgba(37,99,235,0.5)", opacity: linesP }} />
          <div style={{ position: "absolute", left: 540, top: 46, width: 840, height: 840, display: "flex", alignItems: "center", justifyContent: "center", opacity: ramp(f, 138, 146, easeOutExpo) * (1 - ramp(f, 172, 192, easeIn)) * 0.7 }}>
            <StarSpark size={840} scale={kf(f, [[138, 0.46], [178, 0.94]])} rotate={f * 1.6} />
          </div>
          {f >= 136 && (
            <div style={{ position: "absolute", left: 0, right: 0, top: 330, textAlign: "center", fontFamily: FONT_CN, fontSize: 236, fontWeight: 900, letterSpacing: "-0.05em", lineHeight: 1.08, whiteSpace: "nowrap", opacity: goOpacity, transform: `scale(${goScale})`, transformOrigin: "960px 460px", filter: goBlur > 0.05 ? `blur(${goBlur}px)` : undefined }}>
              <Grad g={sweepGrad(0.06, 0.95, hpGo, 0.18, 0.88, [29, 78, 216], [96, 150, 255], [178, 212, 255])}>出发</Grad>
              <span style={{ color: "#2563eb" }}>。</span>
            </div>
          )}
          <div style={{ position: "absolute", left: 0, right: 0, top: 760, textAlign: "center", fontFamily: FONT_MONO, fontSize: 24, letterSpacing: "0.42em", color: "rgba(15,23,42,0.46)", opacity: ramp(f, 146, 160, easeOutExpo) * (1 - goOut) }}>
            ENCRYPTED · SEALED · READY TO MOVE
          </div>
        </AbsoluteFill>
      )}

      <AbsoluteFill style={{ background: "radial-gradient(circle at 50% 62%, #ffffff 0%, #f0f6ff 40%, #cfe2ff 100%)", opacity: flash, pointerEvents: "none" }} />
    </AbsoluteFill>
  );
};

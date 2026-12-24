import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import {
  BLUE,
  FONT_CN,
  FONT_EN,
  FONT_MONO,
  Grad,
  LogoMark,
  ScrambleWord,
  StarSpark,
  clamp01,
  easeBack,
  easeIn,
  easeInOut,
  easeOutExpo,
  enter,
  kf,
  ramp,
} from "../lib";

const ARC_C = 2 * Math.PI * 45.5;

/** 67.2 – 72s: lockup finale; final pulse on the 69s accent, fade with the track. */
export const FinaleScene: React.FC = () => {
  const f = useCurrentFrame();

  const draw = ramp(f, 4, 26, easeInOut);
  const dotIn = clamp01(ramp(f, 20, 34, easeBack));
  const pulse = kf(f, [[54, 1], [60, 1.28], [68, 1]]);
  const glowPulse = kf(f, [[54, 0], [60, 1], [72, 0]]);
  const ringY = kf(f, [[0, 540], [10, 392]]);
  const pointR = kf(f, [[0, 30], [6, 40], [12, 0]]);
  const fadeOut = ramp(f, 78, 124, easeIn);

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(ellipse 50% 54% at 50% 40%, rgba(37,99,235,${0.12 + 0.04 * Math.sin(f / 20)}) 0%, rgba(246,248,253,0) 68%), radial-gradient(ellipse 40% 44% at 12% 86%, rgba(120,160,255,0.14) 0%, rgba(246,248,253,0) 72%), radial-gradient(ellipse 40% 44% at 88% 86%, rgba(140,180,255,0.13) 0%, rgba(246,248,253,0) 72%), linear-gradient(180deg, #fbfcff 0%, #eef4fd 100%)`,
        overflow: "hidden",
      }}
    >
      <AbsoluteFill
        style={{
          background: `repeating-conic-gradient(from ${f * 0.6}deg at 50% 38%, rgba(37,99,235,0.045) 0deg 1.6deg, rgba(37,99,235,0) 1.6deg 13deg)`,
          WebkitMaskImage: "radial-gradient(ellipse 44% 54% at 50% 38%, #000 6%, transparent 72%)",
          maskImage: "radial-gradient(ellipse 44% 54% at 50% 38%, #000 6%, transparent 72%)",
        }}
      />

      {f < 13 && (
        <div style={{ position: "absolute", left: 960 - pointR, top: ringY - pointR, width: pointR * 2, height: pointR * 2, borderRadius: "50%", background: "radial-gradient(circle at 42% 38%, #ffffff 0%, #cfe2ff 46%, #2563eb 100%)", boxShadow: "0 0 60px 18px rgba(37,99,235,0.5)", opacity: kf(f, [[0, 1], [7, 0.6], [12, 0]]) }} />
      )}

      <div style={{ position: "absolute", left: 580, top: 12, width: 760, height: 760, display: "flex", alignItems: "center", justifyContent: "center", opacity: ramp(f, 0, 4, easeOutExpo) * (1 - ramp(f, 14, 28, easeIn)) * 0.85 }}>
        <StarSpark size={760} scale={kf(f, [[0, 0.28], [14, 0.9], [28, 1.02]])} rotate={f * 2.4} />
      </div>

      {f >= 2 && f < 38 && (
        <svg width={300} height={300} viewBox="0 0 100 100" style={{ position: "absolute", left: 810, top: 242, opacity: ramp(f, 2, 8, easeOutExpo) * (1 - ramp(f, 24, 36, easeIn)), filter: "drop-shadow(0 0 6px rgba(37,99,235,0.45))" }}>
          <defs>
            <linearGradient id="finaleArc" x1="0%" y1="100%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#2563eb" />
              <stop offset="55%" stopColor="#4f86f5" />
              <stop offset="100%" stopColor="#9cc2ff" />
            </linearGradient>
          </defs>
          <circle cx="50" cy="50" r="45.5" fill="none" stroke="url(#finaleArc)" strokeWidth="2.2" strokeLinecap="round" strokeDasharray={`${ARC_C * 0.3} ${ARC_C}`} transform={`rotate(${-110 + f * 12} 50 50)`} />
          <circle cx="50" cy="50" r="45.5" fill="none" stroke="rgba(255,255,255,0.8)" strokeWidth="0.8" strokeLinecap="round" strokeDasharray={`${ARC_C * 0.16} ${ARC_C}`} transform={`rotate(${-110 + f * 12 + 20} 50 50)`} />
        </svg>
      )}

      {/* logo */}
      <div style={{ position: "absolute", left: 856, top: 288, width: 208, height: 208 }}>
        <div style={{ position: "absolute", left: -60, top: -60, width: 328, height: 328, borderRadius: "50%", background: `radial-gradient(circle, rgba(37,99,235,${0.2 + 0.12 * glowPulse}) 0%, rgba(37,99,235,0) 68%)` }} />
        <LogoMark size={208} color="#0b1220" accent={BLUE} draw={draw} dot={clamp01(dotIn * 2)} dotScale={(0.45 + 0.55 * dotIn) * pulse} spin={-24 * (1 - draw)} glow={26 + 20 * glowPulse} strokeWidth={6.8} />
      </div>

      {/* wordmark */}
      <div style={{ position: "absolute", left: 960, top: 618, transform: "translate(-50%,-50%)", display: "flex", fontFamily: FONT_EN, fontSize: 198, fontWeight: 800, letterSpacing: "-0.04em", lineHeight: 1, color: "#0b1220", textShadow: "0 24px 80px rgba(37,99,235,0.14)" }}>
        <ScrambleWord f={f} text="Nexus" start={10} stagger={2.0} dur={16} salt={9} ghostA="#3f7cff" ghostB="#8fc6ff" />
      </div>

      {/* tagline */}
      <div style={{ position: "absolute", left: 0, right: 0, top: 742, display: "flex", justifyContent: "center", alignItems: "baseline", gap: 6, fontFamily: FONT_CN, fontSize: 56, fontWeight: 650, letterSpacing: "-0.01em", color: "#334155", whiteSpace: "nowrap" }}>
        <span style={enter(f, 24, 14, { y: 24, blur: 8 })}>会规划，</span>
        <span style={enter(f, 28, 14, { y: 24, blur: 8 })}>会审查，</span>
        <span style={enter(f, 34, 16, { y: 24, blur: 10 })}>
          <Grad g="linear-gradient(100deg, #1d4ed8, #2563eb 55%, #5b94ff)">有自己的电脑。</Grad>
        </span>
      </div>

      {/* footer */}
      <div style={{ position: "absolute", left: 0, right: 0, top: 878, textAlign: "center", fontFamily: FONT_MONO, fontSize: 20, letterSpacing: "0.16em", color: "rgba(42,62,100,0.62)", opacity: ramp(f, 48, 66, easeOutExpo), lineHeight: 1.9 }}>
        <div>WINDOWS 10 / 11 · MITNC-1.0 许可 · 本地优先</div>
        <div style={{ color: "#1d4ed8", letterSpacing: "0.08em" }}>github.com/helloqqwq/Nexus-Desktop</div>
      </div>

      <AbsoluteFill style={{ background: "#f6f8fd", opacity: fadeOut }} />
    </AbsoluteFill>
  );
};

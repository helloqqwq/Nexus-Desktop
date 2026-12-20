import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { DarkLaptopUI, PhoneFrame, PhoneGoodMorningScreen } from "../ui";
import { FONT, ramp } from "../theme";
import { kf } from "./s7";

const CX = 511;
const CY = 288;
const BLUE: [number, number, number] = [86, 136, 240];
const PINK: [number, number, number] = [209, 94, 131];
const mix = (a: [number, number, number], b: [number, number, number], t: number): [number, number, number] => [
  a[0] + (b[0] - a[0]) * t,
  a[1] + (b[1] - a[1]) * t,
  a[2] + (b[2] - a[2]) * t,
];

// 蓝/粉双波段渐变：b1 为左侧蓝→粉分界，b2 为右侧粉→蓝分界（越界即视为同色）
const geminiGrad = (b1: number, b2: number, N = 18) => {
  const stops: string[] = [];
  const w = 0.12;
  for (let i = 0; i <= N; i++) {
    const u = i / N;
    // 蓝权重：u 远离粉区（u < b1 或 u > b2）
    const leftB = 1 - Math.min(1, Math.max(0, (u - (b1 - w)) / (2 * w)));
    const rightB = Math.min(1, Math.max(0, (u - (b2 - w)) / (2 * w)));
    const bw = 1 - (1 - leftB) * (1 - rightB);
    const c = mix(PINK, BLUE, bw);
    stops.push(`rgb(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])}) ${Math.round(u * 100)}%`);
  }
  return `linear-gradient(90deg, ${stops.join(", ")})`;
};

/**
 * S8 — "Ultra 1.0" 环形光晕（推近→膨胀→霓虹）→ "Experience Gemini" 结尾卡
 * 起点全局 64.3s（G1929），共 171 帧。
 */
export const S8Ultra: React.FC = () => {
  const frame = useCurrentFrame();
  const G = 1929 + frame;

  /* ================= Ultra 1.0 段（G1954–1997） ================= */
  const ultraVisible = G >= 1953 && G <= 1997;
  // 文字轨道：斜向入场 → 归正 → 退场放大虚焦
  const uRot = kf(G, [[1953, -32], [1958, -18], [1962, -8], [1965, -2], [1967, 0]]);
  const uCx = kf(G, [[1953, 498], [1958, 514], [1961, 517], [1964, 513], [1967, 511]]);
  const uCy = kf(G, [[1953, 316], [1958, 308], [1962, 295], [1965, 290], [1967, 288]]);
  const uS = kf(G, [[1953, 0.9], [1960, 0.98], [1966, 1], [1988, 1], [1991, 1.11], [1994, 1.28], [1996, 1.45], [1997, 1.5]]);
  const uBlur = kf(G, [[1953, 7.5], [1958, 5.5], [1960, 4.2], [1962, 2.6], [1964, 1.2], [1966, 0], [1988, 0], [1991, 1.0], [1994, 3.2], [1997, 5]]);
  const uWhite = kf(G, [[1954, 0], [1960, 0.1], [1962, 0.45], [1964, 0.85], [1966, 1]]);
  const uOp = kf(G, [[1953, 0.5], [1956, 0.9], [1960, 1], [1994, 1], [1996, 0.7], [1997, 0]]);
  // 环轨道
  const rR = kf(G, [[1955, 250], [1978, 250], [1982, 262], [1985, 282], [1988, 290], [1991, 322], [1994, 398], [1996, 445], [1997, 490]]);
  const rP = kf(G, [[1955, 0.16], [1958, 0.34], [1961, 0.56], [1964, 0.7], [1968, 0.82], [1973, 0.93], [1977, 1]]);
  const rAng = kf(G, [[1960, -40], [1966, -35], [1972, -40], [1978, -45], [1984, 40], [1988, 135], [1991, 150], [1993, 60], [1995, 10]]);
  const rCore = kf(G, [[1960, 2.0], [1978, 2.2], [1984, 2.8], [1988, 4.0], [1994, 5.6], [1996, 6.2]]);
  const rGlow = kf(G, [[1960, 0.55], [1966, 0.35], [1976, 0.45], [1982, 0.8], [1986, 1.15], [1990, 1.45], [1994, 1.7], [1996, 1.2]]);
  const rIn = kf(G, [[1958, 0], [1966, 0.6], [1978, 1], [1990, 1.1], [1995, 0.85], [1997, 0]]);
  const rOp = kf(G, [[1955, 0.7], [1958, 0.9], [1960, 1], [1994, 1], [1996, 0.7], [1997, 0]]);
  const C = 2 * Math.PI * rR;
  const angRad = (rAng * Math.PI) / 180;
  const gx = Math.cos(angRad) * rR;
  const gy = Math.sin(angRad) * rR;

  /* ================= Experience Gemini 段（G1997–2099） ================= */
  const eVis = G >= 1997;
  const eS = kf(G, [[1997, 1.32], [2000, 1.19], [2002, 1.12], [2004, 1.09], [2006, 1.045], [2008, 1.015], [2010, 1.0]]);
  const eCx = kf(G, [[1998, 499], [2001, 505], [2006, 510], [2010, 511.5]]);
  const eOp = kf(G, [[1997, 0], [1999, 0.75], [2001, 1], [2084, 1], [2090, 0.78], [2094, 0.5], [2096, 0.25], [2097, 0]]);
  const eBlur = kf(G, [[1997, 6], [2000, 2], [2003, 0.6], [2006, 0]]);
  // 上移 + 尾部左滑
  const eDy = kf(G, [[2013, 0], [2015, -10], [2017, -62], [2019, -125], [2021, -166], [2023, -183], [2026, -193], [2030, -195], [2034, -197]]);
  const eDx = kf(G, [[2082, 0], [2085, -4], [2088, -16], [2091, -52], [2094, -108], [2097, -175]]);
  const b1 = kf(G, [[2010, 0.78], [2024, 0.45], [2030, 0.35], [2040, 0.05], [2046, -0.15]]);
  const b2 = kf(G, [[2040, 1.45], [2048, 1.03], [2060, 0.72], [2078, 0.45], [2095, 0.3]]);
  const eGrad = geminiGrad(b1, b2);
  const subOp = kf(G, [[2022, 0], [2026, 0.5], [2030, 1], [2084, 1], [2090, 0.78], [2094, 0.5], [2096, 0.25], [2097, 0]]);
  // 设备升起 + 缓推
  const devY = kf(G, [[2018, 270], [2021, 160], [2024, 70], [2027, 22], [2030, 0]]);
  const devOp = kf(G, [[2018, 0], [2021, 0.55], [2024, 0.9], [2027, 1], [2084, 1], [2090, 0.78], [2094, 0.5], [2096, 0.25], [2097, 0]]);
  const bgOp = kf(G, [[2084, 1], [2090, 0.78], [2094, 0.5], [2096, 0.34], [2097, 0]]);
  const phL = kf(G, [[2023, 308], [2030, 300], [2040, 294], [2050, 290], [2086, 284]]);
  const phT = kf(G, [[2023, 330], [2026, 285], [2030, 250], [2036, 238], [2045, 231], [2050, 227], [2086, 222]]);
  const phS = kf(G, [[2023, 0.71], [2030, 0.735], [2045, 0.755], [2086, 0.78]]);
  const phR = kf(G, [[2023, -2.5], [2040, -2.7], [2086, -3.0]]);
  const laL = kf(G, [[2024, 538], [2030, 514], [2086, 498]]);
  const laT = kf(G, [[2024, 330], [2028, 250], [2030, 220], [2086, 208]]);
  const laS = kf(G, [[2030, 1.02], [2086, 1.1]]);
  const blackOut = G >= 2097 ? 1 : 0;
  const gradOut = kf(G, [[2084, 1], [2090, 0.72], [2093, 0.45], [2096, 0.18], [2097, 0]]);
  // 结尾星点
  const sparkS = kf(G, [[2096, 0], [2097, 1], [2100, 1.25]]);

  return (
    <AbsoluteFill style={{ fontFamily: FONT, overflow: "hidden", backgroundColor: "#121212" }}>
      <AbsoluteFill style={{ background: "#121212" }} />

      {/* Experience 段暗色渐变场 */}
      {G >= 1997 && bgOp > 0 ? (
        <AbsoluteFill style={{ opacity: bgOp }}>
          <AbsoluteFill style={{ background: "radial-gradient(ellipse 46% 42% at 90% 12%, rgba(92,58,112,0.24) 0%, rgba(18,18,18,0) 70%)" }} />
          <AbsoluteFill style={{ background: "radial-gradient(ellipse 40% 38% at 96% 96%, rgba(88,58,106,0.30) 0%, rgba(18,18,18,0) 70%)" }} />
          <AbsoluteFill style={{ background: "radial-gradient(ellipse 34% 34% at 97% 52%, rgba(84,56,108,0.26) 0%, rgba(18,18,18,0) 70%)" }} />
          <AbsoluteFill style={{ background: "radial-gradient(ellipse 40% 38% at 5% 82%, rgba(38,62,112,0.21) 0%, rgba(18,18,18,0) 70%)" }} />
          <AbsoluteFill style={{ background: "radial-gradient(ellipse 30% 24% at 52% 4%, rgba(70,52,86,0.16) 0%, rgba(18,18,18,0) 70%)" }} />
        </AbsoluteFill>
      ) : null}

      {/* ============ Ultra 1.0 ============ */}
      {ultraVisible ? (
        <>
          <svg width={1024} height={576} viewBox="0 0 1024 576" style={{ position: "absolute", left: 0, top: 0, opacity: rOp }}>
            <defs>
              <linearGradient id="s8ring" gradientUnits="userSpaceOnUse" x1={CX - gx} y1={CY - gy} x2={CX + gx} y2={CY + gy}>
                <stop offset="0%" stopColor="#9fd8ff" />
                <stop offset="30%" stopColor="#8fa8ff" />
                <stop offset="62%" stopColor="#c9a0ff" />
                <stop offset="100%" stopColor="#ff9fc0" />
              </linearGradient>
              <radialGradient id="s8inner" cx="50%" cy="50%" r="50%">
                <stop offset="0%" stopColor="rgba(110,80,140,0.16)" />
                <stop offset="72%" stopColor="rgba(100,80,135,0.12)" />
                <stop offset="100%" stopColor="rgba(90,80,130,0)" />
              </radialGradient>
              <filter id="s8blur" x="-30%" y="-30%" width="160%" height="160%">
                <feGaussianBlur stdDeviation={7} />
              </filter>
            </defs>
            <circle cx={CX} cy={CY} r={rR} fill="url(#s8inner)" opacity={rIn} />
            <g transform={`rotate(180 ${CX} ${CY})`}>
              <circle cx={CX} cy={CY} r={rR} fill="none" stroke="url(#s8ring)" strokeWidth={rCore * 4.5} opacity={0.55 * rGlow} filter="url(#s8blur)" strokeDasharray={`${rP * C} ${C}`} strokeLinecap="round" />
              <circle cx={CX} cy={CY} r={rR} fill="none" stroke="url(#s8ring)" strokeWidth={rCore} strokeDasharray={`${rP * C} ${C}`} strokeLinecap="round" />
              <circle cx={CX} cy={CY} r={rR} fill="none" stroke="rgba(255,255,255,0.55)" strokeWidth={Math.max(0.8, rCore * 0.36)} strokeDasharray={`${rP * C} ${C}`} strokeLinecap="round" />
            </g>
          </svg>
          <div
            style={{
              position: "absolute",
              left: uCx,
              top: uCy,
              transform: `translate(-50%, -50%) translateY(-4px) rotate(${uRot}deg) scale(${uS})`,
              opacity: uOp,
              filter: `blur(${uBlur}px)`,
              fontSize: 105,
              fontWeight: 500,
              letterSpacing: "-0.02em",
              lineHeight: 1,
              whiteSpace: "nowrap",
            }}
          >
            <div
              style={{
                backgroundImage: "linear-gradient(90deg,#ff6f9e 0%,#c56ad8 45%,#5b8cff 100%)",
                WebkitBackgroundClip: "text",
                backgroundClip: "text",
                color: "transparent",
              }}
            >
              Ultra 1.0
            </div>
            <div style={{ position: "absolute", left: 0, top: 0, color: "#ffffff", opacity: uWhite, textShadow: "0 0 24px rgba(255,255,255,0.25)" }}>Ultra 1.0</div>
          </div>
        </>
      ) : null}

      {/* ============ Experience Gemini 结尾卡 ============ */}
      {eVis ? (
        <>
          {/* 标题 + 副标题（随退场左移） */}
          <div
            style={{
              position: "absolute",
              left: eCx,
              top: 291 + eDy,
              transform: `translate(-50%, -50%) translateY(${eDx * 0.2}px) translateX(${eDx}px) scale(${eS})`,
              opacity: eOp,
              filter: `blur(${eBlur}px)`,
              fontSize: 43.5,
              fontWeight: 500,
              letterSpacing: "-0.015em",
              lineHeight: 1,
              whiteSpace: "nowrap",
              color: "#ededf0",
            }}
          >
            <span>Experience</span>
            <span
              style={{
                marginLeft: 12,
                backgroundImage: eGrad,
                WebkitBackgroundClip: "text",
                backgroundClip: "text",
                color: "transparent",
              }}
            >
              Gemini
            </span>
          </div>
          <div
            style={{
              position: "absolute",
              left: 511.5 + eDx,
              top: 161 + eDy * 0.88,
              transform: "translate(-50%, -50%)",
              opacity: subOp,
              filter: `blur(${eBlur}px)`,
              fontSize: 23.5,
              fontWeight: 400,
              letterSpacing: "-0.01em",
              lineHeight: 1,
              color: "#6c6d78",
              whiteSpace: "nowrap",
            }}
          >
            gemini.google.com
          </div>
          {/* 设备 */}
          <AbsoluteFill style={{ perspective: 650, opacity: devOp }}>
            <div style={{ position: "absolute", inset: 0, transform: `translateY(${devY}px) translateX(${eDx}px)` }}>
              {/* 手机 */}
              <div
                style={{
                  position: "absolute",
                  left: phL,
                  top: phT,
                  transformOrigin: "top left",
                  transform: `rotate(${phR}deg) scale(${phS})`,
                  filter: "drop-shadow(0 30px 60px rgba(0,0,0,0.55))",
                }}
              >
                <div style={{ position: "relative", width: 250, height: 520 }}>
                  <PhoneFrame>
                    <PhoneGoodMorningScreen />
                  </PhoneFrame>
                  {/* 屏幕明暗渐变（参考中手机左下偏暗） */}
                  <div
                    style={{
                      position: "absolute",
                      left: 8,
                      top: 8,
                      width: 234,
                      height: 504,
                      pointerEvents: "none",
                      background:
                        "linear-gradient(178deg, rgba(12,12,16,0) 26%, rgba(12,12,16,0.22) 55%, rgba(12,12,16,0.42) 80%, rgba(12,12,16,0.52) 100%), linear-gradient(90deg, rgba(12,12,16,0.16) 0%, rgba(12,12,16,0) 62%)",
                    }}
                  />
                </div>
              </div>
              {/* 笔记本 */}
              <div
                style={{
                  position: "absolute",
                  left: laL,
                  top: laT,
                  transformOrigin: "top left",
                  transform: `rotateY(52deg) scale(${laS})`,
                  filter: "drop-shadow(-20px 30px 60px rgba(0,0,0,0.5))",
                }}
              >
                <DarkLaptopUI glowPos={40 + frame} />
              </div>
            </div>
          </AbsoluteFill>
        </>
      ) : null}

      {/* 结尾压黑（接 S9 的 #010101 底色） */}
      {blackOut > 0 ? <AbsoluteFill style={{ background: "#010101", opacity: blackOut }} /> : null}

      {/* 结尾星点（接 S9） */}
      {sparkS > 0 ? (
        <div
          style={{
            position: "absolute",
            left: 515,
            top: 281,
            width: 1,
            height: 1,
            opacity: sparkS,
          }}
        >
          <div style={{ position: "absolute", left: -80, top: -80, width: 160, height: 160, borderRadius: "50%", background: "radial-gradient(circle, rgba(150,120,220,0.32) 0%, rgba(90,70,160,0.10) 32%, rgba(0,0,0,0) 68%)" }} />
          <div style={{ position: "absolute", left: -3, top: -3, width: 6, height: 6, borderRadius: "50%", background: "#dcd8ff", boxShadow: "0 0 8px 2px rgba(190,170,255,0.8)" }} />
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

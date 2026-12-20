import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { GoogleG } from "../bits";
import { FONT } from "../theme";
import { kf } from "./s7";

/**
 * S9 — 星点膨胀 → 发光弧段旋转成形 → 彩虹 G 落定（带体积光场）→ 顶部免责声明
 * 起点全局 70.0s（G2100），共 120 帧。
 */
export const S9Google: React.FC = () => {
  const frame = useCurrentFrame();
  const G = 2100 + frame;

  /* ---------- 体积光场（多色斑 + 关键帧透明度） ---------- */
  const a1 = kf(G, [[2121, 0], [2124, 0.03], [2126, 0.05], [2129, 0.2], [2132, 0.30], [2135, 0.56], [2138, 0.82], [2141, 0.66], [2144, 0.44], [2147, 0.26], [2150, 0.15], [2154, 0.03], [2158, 0]]);
  const a2 = kf(G, [[2122, 0], [2126, 0.12], [2129, 0.34], [2132, 0.74], [2135, 0.96], [2138, 1.0], [2141, 0.68], [2144, 0.24], [2147, 0.08], [2150, 0.02], [2154, 0]]);
  const a3 = kf(G, [[2118, 0.06], [2122, 0.18], [2124, 0.30], [2126, 0.54], [2130, 0.64], [2134, 0.72], [2138, 0.42], [2141, 0.15], [2144, 0.04], [2147, 0.01], [2150, 0]]);
  const a3b = kf(G, [[2127, 0], [2130, 0.14], [2133, 0.26], [2137, 0.22], [2140, 0.06], [2143, 0.01], [2146, 0]]);
  const a4 = kf(G, [[2122, 0.08], [2126, 0.28], [2130, 0.36], [2134, 0.30], [2138, 0.18], [2141, 0.12], [2144, 0.10], [2148, 0.07], [2152, 0.03], [2156, 0]]);
  const a5 = kf(G, [[2128, 0.02], [2132, 0.06], [2135, 0.24], [2138, 0.55], [2142, 0.48], [2146, 0.26], [2150, 0.12], [2155, 0]]);
  const a6 = kf(G, [[2120, 0.05], [2126, 0.22], [2132, 0.50], [2138, 0.34], [2143, 0.1], [2148, 0]]);

  /* ---------- 星点膨胀（2097–2114） ---------- */
  const spX = kf(G, [[2097, 514], [2100, 518.5], [2104, 534], [2110, 548], [2114, 550]]);
  const spY = kf(G, [[2097, 281], [2100, 278.5], [2104, 276], [2110, 278], [2114, 285]]);
  const spR = kf(G, [[2097, 3.6], [2100, 6.2], [2102, 10], [2104, 15], [2108, 17.5], [2112, 21]]);
  const spOp = kf(G, [[2097, 1], [2110, 1], [2114, 0.7], [2120, 0]]);
  const spHalo = kf(G, [[2097, 0.8], [2104, 1.0], [2112, 1.35], [2120, 1.6]]);

  /* ---------- 发光弧段 → 彩虹 G（2110–2152） ---------- */
  const gx = kf(G, [[2110, 550], [2126, 540], [2132, 530], [2136, 508], [2140, 498], [2144, 505], [2148, 510], [2152, 511.5]]);
  const gy = kf(G, [[2110, 282], [2126, 302], [2132, 326], [2136, 329], [2140, 318], [2144, 301], [2148, 292], [2152, 287.5]]);
  const gR = kf(G, [[2110, 14], [2118, 17], [2126, 21], [2132, 26], [2136, 31], [2140, 33], [2144, 33.5], [2148, 33.5]]);
  const gW = kf(G, [[2110, 8], [2120, 10], [2128, 12], [2136, 13.5], [2144, 14]]);
  const gSweep = kf(G, [[2110, 70], [2118, 95], [2126, 130], [2132, 170], [2136, 220], [2140, 255], [2144, 285], [2148, 300]]);
  const gStart = kf(G, [[2110, -50], [2126, -15], [2132, -40], [2136, -30], [2140, -15], [2144, 0], [2148, 0]]);
  const arcOp = kf(G, [[2107, 0], [2110, 0.85], [2116, 1], [2145, 1], [2152, 0]]);
  const cyanOp = kf(G, [[2107, 1], [2128, 1], [2136, 0.5], [2142, 0]]);
  const rainbowOp = kf(G, [[2124, 0], [2132, 0.5], [2138, 0.95], [2146, 1]]);
  const gStaticOp = kf(G, [[2143, 0], [2149, 1]]);
  const gStaticS = kf(G, [[2149, 72], [2154, 75.5]]);
  const gGlowOp = kf(G, [[2144, 0], [2152, 1]]);

  /* ---------- 中心 bloom ---------- */
  const bx = kf(G, [[2108, 548], [2114, 549], [2126, 540], [2132, 528], [2136, 505], [2140, 496], [2144, 505], [2150, 511]]);
  const by = kf(G, [[2108, 278], [2114, 285], [2126, 303], [2132, 328], [2136, 331], [2140, 314], [2144, 300], [2150, 288]]);
  const bR = kf(G, [[2104, 55], [2110, 75], [2120, 100], [2126, 112], [2136, 150], [2144, 115], [2152, 78]]);
  const bA = kf(G, [[2103, 0.45], [2110, 0.82], [2120, 0.95], [2126, 0.92], [2136, 1.18], [2142, 0.85], [2148, 0.52], [2152, 0.3], [2156, 0]]);
  // 弧芯颜色：早期青蓝 → 2132 起转为薄荷青绿
  const cR = Math.round(kf(G, [[2118, 150], [2132, 170]]));
  const cG = Math.round(kf(G, [[2118, 214], [2132, 255]]));
  const cB = Math.round(kf(G, [[2118, 240], [2132, 218]]));

  const C = 2 * Math.PI * gR;
  const dash = (gSweep / 360) * C;

  return (
    <AbsoluteFill style={{ backgroundColor: "#010101", fontFamily: FONT, overflow: "hidden" }}>
      {/* ===== 体积光场 ===== */}
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 50% 68% at 24% 54%, rgba(150,124,64,${a1}) 0%, rgba(1,1,1,0) 100%)` }} />
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 34% 42% at 46% 76%, rgba(116,170,98,${a2}) 0%, rgba(1,1,1,0) 100%)` }} />
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 55% 100% at 82% 52%, rgba(62,72,94,${a3}) 0%, rgba(1,1,1,0) 100%)` }} />
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 56% 70% at 58% 40%, rgba(62,74,96,${a3b}) 0%, rgba(1,1,1,0) 100%)` }} />
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 80% 30% at 60% 96%, rgba(56,76,86,${a6}) 0%, rgba(1,1,1,0) 100%)` }} />
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 46% 30% at 52% 6%, rgba(130,62,66,${a4}) 0%, rgba(1,1,1,0) 100%)` }} />
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 30% 44% at 6% 20%, rgba(118,96,58,${a5}) 0%, rgba(1,1,1,0) 100%)` }} />

      {/* ===== 中心 bloom ===== */}
      {bA > 0 ? (
        <AbsoluteFill
          style={{
            background: `radial-gradient(circle ${bR}px at ${bx}px ${by}px, rgba(214,242,255,${0.72 * bA}) 0%, rgba(150,200,255,${0.42 * bA}) 22%, rgba(96,140,196,${0.2 * bA}) 48%, rgba(40,60,100,${0.08 * bA}) 74%, rgba(1,1,1,0) 100%)`,
          }}
        />
      ) : null}

      {/* ===== 星点膨胀 ===== */}
      {spOp > 0 ? (
        <div style={{ position: "absolute", left: 0, top: 0, opacity: spOp }}>
          <div
            style={{
              position: "absolute",
              left: spX - 74 * spHalo,
              top: spY - 74 * spHalo,
              width: 148 * spHalo,
              height: 148 * spHalo,
              borderRadius: "50%",
              background: "radial-gradient(circle, rgba(150,128,214,0.46) 0%, rgba(96,72,152,0.22) 34%, rgba(1,1,1,0) 70%)",
            }}
          />
          <div
            style={{
              position: "absolute",
              left: spX - spR * 1.35,
              top: spY - spR * 1.15,
              width: spR * 2.7,
              height: spR * 2.3,
              borderRadius: "50%",
              background: "radial-gradient(circle, #fdf8ff 0%, #efe6ff 40%, rgba(210,190,255,0.85) 62%, rgba(150,130,230,0.25) 82%, rgba(1,1,1,0) 100%)",
              boxShadow: `0 0 ${spR * 1.2}px ${spR * 0.35}px rgba(200,182,255,0.55)`,
            }}
          />
        </div>
      ) : null}

      {/* ===== 发光弧段 → 彩虹 G ===== */}
      {arcOp > 0 ? (
        <svg width={1024} height={576} viewBox="0 0 1024 576" style={{ position: "absolute", left: 0, top: 0, opacity: arcOp }}>
          <defs>
            <linearGradient id="s9rainbow" gradientUnits="userSpaceOnUse" x1={gx - gR} y1={gy - gR} x2={gx + gR} y2={gy + gR}>
              <stop offset="0%" stopColor="#ea4335" />
              <stop offset="28%" stopColor="#fbbc05" />
              <stop offset="56%" stopColor="#34d8a8" />
              <stop offset="82%" stopColor="#4aa0ff" />
              <stop offset="100%" stopColor="#4285f4" />
            </linearGradient>
            <filter id="s9glow" x="-80%" y="-80%" width="260%" height="260%">
              <feGaussianBlur stdDeviation={10} />
            </filter>
            <filter id="s9glowS" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation={3.2} />
            </filter>
          </defs>
          <g transform={`rotate(${gStart} ${gx} ${gy})`}>
            <g opacity={cyanOp}>
              <circle cx={gx} cy={gy} r={gR} fill="none" stroke={`rgb(${cR},${cG},${cB})`} strokeWidth={gW * 2} strokeLinecap="round" strokeDasharray={`${dash} ${C}`} opacity={0.8} filter="url(#s9glow)" />
              <circle cx={gx} cy={gy} r={gR} fill="none" stroke={`rgb(${cR},${cG},${cB})`} strokeWidth={gW} strokeLinecap="round" strokeDasharray={`${dash} ${C}`} opacity={0.7} filter="url(#s9glowS)" />
              <circle cx={gx} cy={gy} r={gR} fill="none" stroke={`rgb(${Math.min(255, cR + 36)},${Math.min(255, cG + 18)},${Math.min(255, cB + 16)})`} strokeWidth={gW * 0.66} strokeLinecap="round" strokeDasharray={`${dash} ${C}`} />
            </g>
            <g opacity={rainbowOp}>
              <circle cx={gx} cy={gy} r={gR} fill="none" stroke="url(#s9rainbow)" strokeWidth={gW * 1.9} strokeLinecap="round" strokeDasharray={`${dash} ${C}`} opacity={0.55} filter="url(#s9glow)" />
              <circle cx={gx} cy={gy} r={gR} fill="none" stroke="url(#s9rainbow)" strokeWidth={gW} strokeLinecap="round" strokeDasharray={`${dash} ${C}`} />
              <circle cx={gx} cy={gy} r={gR} fill="none" stroke="rgba(255,255,255,0.45)" strokeWidth={gW * 0.26} strokeLinecap="round" strokeDasharray={`${dash} ${C}`} />
            </g>
          </g>
        </svg>
      ) : null}

      {/* ===== 落定的 Google G ===== */}
      {gStaticOp > 0 ? (
        <>
          {gGlowOp > 0 ? (
            <AbsoluteFill
              style={{
                opacity: gGlowOp,
                background: "radial-gradient(circle 62px at 511.5px 288px, rgba(132,122,196,0.62) 0%, rgba(104,94,168,0.34) 40%, rgba(60,56,110,0.12) 66%, rgba(1,1,1,0) 100%)",
              }}
            />
          ) : null}
          <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
            <div style={{ opacity: gStaticOp, transform: "translate(-0.5px, -0.5px)" }}>
              <GoogleG size={gStaticS} />
            </div>
          </AbsoluteFill>
        </>
      ) : null}

      {/* ===== 顶部免责声明（G2188 起硬切出现） ===== */}
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: 2.5,
          textAlign: "center",
          fontSize: 13,
          fontWeight: 400,
          letterSpacing: "0.02em",
          color: "rgba(255,255,255,0.75)",
          opacity: G >= 2188 ? 1 : 0,
        }}
      >
        画面为模拟效果，序列经过缩短；实际体验可能因设备而异。
      </div>
    </AbsoluteFill>
  );
};

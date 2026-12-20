import React from "react";
import { AbsoluteFill, Img, staticFile, useCurrentFrame } from "remotion";
import { Grad } from "../fx";
import { DarkLaptopUI } from "../ui";
import { FONT, GR, easeInOut, easeOut, ramp, s } from "../theme";

/* 关键帧线性插值 / 渐变扫光工具 */
export const kf = (x: number, pts: [number, number][]) => {
  if (x <= pts[0][0]) return pts[0][1];
  for (let i = 0; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i];
    const [x1, y1] = pts[i + 1];
    if (x <= x1) return y0 + ((y1 - y0) * (x - x0)) / (x1 - x0);
  }
  return pts[pts.length - 1][1];
};
type RGB = [number, number, number];
const mixRGB = (a: RGB, b: RGB, t: number): RGB => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
// 粉色→蓝紫基底渐变 + 白色高光带扫过（tL/tR 为两端色相进度，hp/hw/hk 为高光位置/宽度/强度）
const PINK: RGB = [200, 105, 152];
const BLUE: RGB = [122, 124, 218];
export const sweepGrad = (tL: number, tR: number, hp: number, hw: number, hk: number) => {
  const stops: string[] = [];
  const N = 16;
  for (let i = 0; i <= N; i++) {
    const u = i / N;
    const t = Math.max(0, Math.min(1, tL + (tR - tL) * u));
    let c = mixRGB(PINK, BLUE, t);
    const h = hk * Math.exp(-Math.pow((u - hp) / hw, 2));
    c = mixRGB(c, [255, 254, 255], Math.min(1, h));
    stops.push(`rgb(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])}) ${Math.round(u * 100)}%`);
  }
  return `linear-gradient(90deg, ${stops.join(", ")})`;
};

/* ---------------- dark prompt cards ---------------- */
const GlowCard: React.FC<{
  width: number;
  style?: React.CSSProperties;
  children: React.ReactNode;
}> = ({ width, style, children }) => (
  <div
    style={{
      width,
      borderRadius: 16,
      padding: 1.2,
      background: "linear-gradient(165deg, rgba(255,255,255,0.14) 0%, rgba(150,110,240,0.30) 62%, rgba(240,110,170,0.55) 100%)",
      boxShadow: "0 34px 70px rgba(0,0,0,0.65), 0 0 34px rgba(150,90,255,0.14)",
      ...style,
    }}
  >
    <div
      style={{
        borderRadius: 15,
        background: "#131418",
        padding: 16,
        boxSizing: "border-box",
        fontFamily: FONT,
        color: "#e8e9ec",
      }}
    >
      {children}
    </div>
  </div>
);

const CardTitle: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ fontSize: 13, fontWeight: 500, letterSpacing: "-0.005em", lineHeight: 1.3, marginBottom: 10 }}>{children}</div>
);

const CardWalk: React.FC<{ width: number; style?: React.CSSProperties }> = ({ width, style }) => (
  <GlowCard width={width} style={style}>
    <CardTitle>Walk me through solving a problem</CardTitle>
    <div style={{ fontSize: 8.8, color: "#c6c9cf", lineHeight: 1.62 }}>
      Step 1: Identify the chemical formula of cane sugar.
    </div>
    <div style={{ fontSize: 8.8, color: "#c6c9cf", lineHeight: 1.62, marginTop: 4 }}>
      Cane sugar, also known as sucrose, has the chemical formula C12H22O11.
    </div>
    <div style={{ fontSize: 8.8, color: "#8e929a", lineHeight: 1.62, marginTop: 4, opacity: 0.72 }}>
      Step 2: Calculate the molar mass of each element.
    </div>
  </GlowCard>
);

const CardCode: React.FC<{ width: number; style?: React.CSSProperties }> = ({ width, style }) => (
  <GlowCard width={width} style={style}>
    <CardTitle>Help me write HTML, CSS, and JS</CardTitle>
    <div style={{ fontFamily: "Consolas, monospace", fontSize: 6.6, lineHeight: 1.62, whiteSpace: "pre", color: "#9aa3b8" }}>
      <span style={{ color: "#7c8cff" }}>{"<!DOCTYPE html>"}</span>
      {"\n"}
      <span style={{ color: "#c084fc" }}>{"<html>"}</span>
      {"\n  "}
      <span style={{ color: "#7c8cff" }}>{"<body>"}</span>
      {"\n    "}
      <span style={{ color: "#e879f9" }}>{"<h1>"}</span>
      <span style={{ color: "#e5e7eb" }}>{"Hello!"}</span>
      <span style={{ color: "#e879f9" }}>{"</h1>"}</span>
      {"\n    "}
      <span style={{ color: "#7c8cff" }}>{"<script>"}</span>
      {"\n      "}
      <span style={{ color: "#93c5fd" }}>{"const app = () => {"}</span>
      {"\n        "}
      <span style={{ color: "#a7f3d0" }}>{"render();"}</span>
      {"\n      "}
      <span style={{ color: "#93c5fd" }}>{"};"}</span>
      {"\n    "}
      <span style={{ color: "#7c8cff" }}>{"</script>"}</span>
      {"\n  "}
      <span style={{ color: "#7c8cff" }}>{"</body>"}</span>
      {"\n"}
      <span style={{ color: "#c084fc" }}>{"</html>"}</span>
    </div>
    <div style={{ marginTop: 10, fontSize: 7.2, color: "#8e929a", lineHeight: 1.5 }}>
      I will build a small interactive page with a heading, button and click handler.
    </div>
  </GlowCard>
);

const CardImages: React.FC<{ width: number; style?: React.CSSProperties }> = ({ width, style }) => (
  <GlowCard width={width} style={style}>
    <CardTitle>Generate a set of fantastical images</CardTitle>
    <div style={{ display: "flex", gap: 10 }}>
      <div style={{ width: 92, height: 92, borderRadius: 12, overflow: "hidden" }}>
        <Img src={staticFile("gemini/fantasy.jpg")} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
      </div>
      <div style={{ width: 92, height: 92, borderRadius: 12, overflow: "hidden" }}>
        <Img src={staticFile("gemini/fantasy.jpg")} style={{ width: "190%", height: "190%", objectFit: "cover", objectPosition: "70% 60%", marginLeft: "-40%", marginTop: "-20%" }} />
      </div>
    </div>
    <div style={{ marginTop: 10, fontSize: 7.4, color: "#8e929a" }}>A glowing forest with lanterns and a tiny dragon.</div>
  </GlowCard>
);

const CardRoleplay: React.FC<{ width: number; style?: React.CSSProperties }> = ({ width, style }) => (
  <GlowCard width={width} style={style}>
    <CardTitle>Role play as a character from a novel</CardTitle>
    <div style={{ fontSize: 8.6, lineHeight: 1.62, color: "#b9bdc6" }}>
      Goodness, what a delightful day! The sun finally beams upon us - I should say it's an exceptional day for a walk in the countryside, wouldn't you agree? Though I'm not certain what the afternoon holds, I do hope it brings a bit of adventure.
    </div>
  </GlowCard>
);

/* ---------------- tilted backdrop headline ---------------- */
const TiltedHeadline: React.FC<{
  left: number;
  top: number;
  rotate?: number;
  opacity?: number;
}> = ({ left, top, rotate = -14, opacity = 1 }) => (
  <div
    style={{
      position: "absolute",
      left,
      top,
      whiteSpace: "nowrap",
      transformOrigin: "left top",
      transform: `rotate(${rotate}deg) scale(1, 0.84)`,
      opacity,
    }}
  >
    <div style={{ fontSize: 66, fontWeight: 500, letterSpacing: "-0.025em", lineHeight: 1.0 }}>
      <Grad gradient="linear-gradient(95deg,#9b6bf5 0%,#c66be0 45%,#ef5f9a 100%)" size="140% 100%" pos={30} style={{ fontWeight: 500 }}>
        Hello, Lisa.
      </Grad>
    </div>
    <div style={{ fontSize: 60, color: "rgba(206,208,214,0.34)", fontWeight: 500, letterSpacing: "-0.02em", marginTop: 2 }}>
      How can I help you today?
    </div>
  </div>
);

/**
 * S7 — dark capabilities: "Our most capable AI" → "for reasoning" →
 * tilted prompt cards → "coding _" → "and more" → more cards →
 * "With access to". Starts at global 53.3s, runs 11.0s.
 */
export const S7Dark: React.FC = () => {
  const frame = useCurrentFrame();

  /* ---------------- laptop opening ---------------- */
  const lapOut = ramp(frame, s(0.92), s(1.14), easeInOut);
  const laptop =
    frame <= s(1.16) ? (
      <>
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", opacity: 1 - lapOut }}>
          <div style={{ transform: `scale(${1.04 + 0.04 * ramp(frame, 0, s(1.1), easeInOut)})`, filter: `blur(${lapOut * 8}px)` }}>
            <DarkLaptopUI glowPos={55 + frame * 0.6} />
          </div>
        </AbsoluteFill>
        <div style={{ position: "absolute", left: 24, bottom: 14, fontSize: 8, color: "#8a8d93", fontFamily: FONT, opacity: 1 - lapOut }}>
          Gemini Advanced with Ultra 1.0 is only available in English and for ages 18+. Subscription required.
        </div>
      </>
    ) : null;

  /* ---------------- "Our most capable AI"（G1640–1676，实测轨道） ---------------- */
  const G = frame + 1599;
  const starIn = ramp(G, 1630, 1641);
  const starOut = ramp(G, 1650, 1658, easeOut);
  const starScale = kf(G, [[1633, 0.48], [1650, 0.64], [1658, 0.66]]);
  // 文字：宽度收缩（居中 504.5）→ 尾部向左加速滑出
  const capS = kf(G, [[1644, 1.04], [1650, 1], [1652, 0.97], [1656, 0.93], [1660, 0.909], [1664, 0.898], [1670, 0.884]]);
  const capCX = kf(G, [[1650, 505.5], [1669, 505], [1670, 502.5], [1671, 500.5], [1672, 497.5], [1673, 493.5], [1674, 486.5], [1675, 476.5], [1676, 453.5]]);
  const capOp = kf(G, [[1644, 0], [1647, 0.75], [1650, 1], [1673, 1], [1675, 0.82], [1676, 0.45], [1677, 0]]);
  const capBlur = kf(G, [[1644, 5], [1648, 1], [1650, 0.4], [1652, 0], [1674, 0], [1675, 1.5], [1676, 3]]);
  const capTL = kf(G, [[1648, 0.05], [1650, 0.13], [1658, 0.42], [1666, 0.88], [1670, 1]]);
  const capTR = kf(G, [[1648, 0], [1650, 0.02], [1658, 0.15], [1666, 0.55], [1672, 0.95], [1674, 1]]);
  const capHP = kf(G, [[1645, 0.92], [1650, 0.8], [1652, 1.3], [1666, -0.25], [1670, 0.05], [1672, 0.2], [1674, 0.5], [1675, 0.75], [1676, 0.95]]);
  const capHK = kf(G, [[1645, 0.9], [1650, 1], [1652, 0], [1666, 0], [1670, 0.8], [1675, 1], [1676, 1]]);
  const capGrad = sweepGrad(capTL, capTR, capHP, 0.22, capHK);
  const capable =
    G >= 1644 && G <= 1677 ? (
      <AbsoluteFill>
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
          <svg width={920} height={920} viewBox="0 0 100 100" style={{ opacity: starIn * (1 - starOut) * 0.9, transform: `translateY(5px) scale(${starScale})`, filter: "drop-shadow(0 0 8px rgba(140,110,255,0.30))" }}>
            <defs>
              <linearGradient id="starOutline" x1="0%" y1="100%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="#5b6cff" />
                <stop offset="50%" stopColor="#8f6bff" />
                <stop offset="100%" stopColor="#ff5f9e" />
              </linearGradient>
              <linearGradient id="starFlareL" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="rgba(91,108,255,0)" />
                <stop offset="100%" stopColor="rgba(110,130,255,0.9)" />
              </linearGradient>
              <linearGradient id="starFlareR" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="rgba(255,110,170,0.9)" />
                <stop offset="100%" stopColor="rgba(255,110,170,0)" />
              </linearGradient>
            </defs>
            <path
              d="M50 3 C52.6 28 72 47.4 97 50 C72 52.6 52.6 72 50 97 C47.4 72 28 52.6 3 50 C28 47.4 47.4 28 50 3 Z"
              fill="none"
              stroke="url(#starOutline)"
              strokeWidth={0.15}
            />
            <rect x={3} y={49.82} width={23} height={0.36} fill="url(#starFlareL)" />
            <rect x={74} y={49.82} width={23} height={0.36} fill="url(#starFlareR)" />
          </svg>
        </AbsoluteFill>
        <div
          style={{
            position: "absolute",
            left: capCX,
            top: 287,
            transform: `translate(-50%, -50%) translateY(${-4 * capS}px) scale(${capS})`,
            opacity: capOp,
            filter: `blur(${capBlur}px)`,
            fontFamily: FONT,
            fontSize: 52.8,
            fontWeight: 500,
            letterSpacing: "-0.02em",
            lineHeight: 1,
            whiteSpace: "nowrap",
            color: "#ececf0",
          }}
        >
          <span>Our</span>
          <span
            style={{
              margin: "0 11px",
              backgroundImage: capGrad,
              WebkitBackgroundClip: "text",
              backgroundClip: "text",
              color: "transparent",
              filter: "drop-shadow(0 0 14px rgba(200,120,220,0.35))",
            }}
          >
            most capable
          </span>
          <span>AI</span>
        </div>
      </AbsoluteFill>
    ) : null;

  /* ---------------- "for reasoning"（G1677–1703，实测轨道） ---------------- */
  const forX = kf(G, [[1677, 424], [1678, 410], [1679, 402], [1680, 397], [1681, 393], [1682, 390], [1683, 388], [1684, 386], [1685, 385], [1686, 384], [1688, 382], [1690, 381]]);
  const forOp = kf(G, [[1677, 0.45], [1678, 0.78], [1679, 1]]);
  const reaX = kf(G, [[1680, 468], [1681, 463], [1682, 459], [1683, 456], [1684, 454], [1685, 453], [1686, 452], [1687, 451], [1688, 451], [1689, 450], [1690, 450]]);
  const reaOp = kf(G, [[1679, 0], [1680, 0.55], [1681, 0.82], [1682, 1]]);
  const reaBlur = kf(G, [[1679, 3], [1680, 2.2], [1681, 0.8], [1682, 0]]);
  const reaS = kf(G, [[1694, 1], [1696, 1.03], [1698, 1.05], [1699, 1.07], [1700, 1.1], [1701, 1.15], [1702, 1.22], [1703, 1.33], [1704, 1.5]]);
  const reaHP = kf(G, [[1693, -0.15], [1696, 0.05], [1699, 0.28], [1701, 0.5], [1703, 0.75]]);
  const reaHK = kf(G, [[1693, 0], [1695, 0.8], [1699, 1], [1703, 1]]);
  const reaGrad = sweepGrad(kf(G, [[1680, 1], [1696, 1]]), kf(G, [[1680, 0.5], [1695, 0.52], [1699, 0.15]]), reaHP, 0.2, reaHK);
  const reaOut = kf(G, [[1703, 1], [1703.6, 0.5], [1704, 0]]);
  const reaOutBlur = kf(G, [[1700, 0], [1702, 0.6], [1703, 1.4]]);
  const reasoning =
    G >= 1677 && G <= 1704 ? (
      <div
        style={{
          position: "absolute",
          inset: 0,
          transformOrigin: "509.5px 287px",
          transform: `scale(${reaS})`,
          opacity: reaOut,
        }}
      >
        <div
          style={{
            position: "absolute",
            left: forX,
            top: 287,
            transform: "translateY(-50%) translateY(-3.5px)",
            opacity: forOp,
            filter: `blur(${reaBlur}px)`,
            fontFamily: FONT,
            fontSize: 45.4,
            fontWeight: 500,
            letterSpacing: "-0.015em",
            lineHeight: 1,
            color: "#e9e9ee",
            whiteSpace: "nowrap",
          }}
        >
          for
        </div>
        <div
          style={{
            position: "absolute",
            left: reaX,
            top: 287,
            transform: "translateY(-50%) translateY(-3.5px)",
            opacity: reaOp,
            filter: `blur(${reaBlur + reaOutBlur}px) drop-shadow(0 0 12px rgba(130,140,255,0.40))`,
            fontFamily: FONT,
            fontSize: 45.4,
            fontWeight: 500,
            letterSpacing: "-0.015em",
            lineHeight: 1,
            backgroundImage: reaGrad,
            WebkitBackgroundClip: "text",
            backgroundClip: "text",
            color: "transparent",
            whiteSpace: "nowrap",
          }}
        >
          reasoning
        </div>
      </div>
    ) : null;

  /* ---------------- tilted card scenes ---------------- */
  const sceneAIn = ramp(G, 1700, 1707, easeOut);
  const sceneAOut = ramp(G, 1732, 1738, easeInOut);
  const sceneA =
    G >= 1699 && G <= 1738.5 ? (
      <AbsoluteFill style={{ opacity: sceneAIn * (1 - sceneAOut), filter: `blur(${(1 - sceneAIn) * 4}px)`, transform: `translateX(${kf(G, [[1704, 30], [1712, 6], [1728, -26], [1738, -44]])}px) scale(${kf(G, [[1704, 1.035], [1714, 1.0], [1738, 0.98]])})` }}>
        {/* glowing screen edge on the left */}
        <div
          style={{
            position: "absolute",
            left: 96,
            top: -160,
            width: 150,
            height: 960,
            background: "linear-gradient(90deg, rgba(20,21,24,0) 0%, #1b1c20 22%, #27282d 50%, #1b1c20 78%, rgba(20,21,24,0) 100%)",
            transform: "rotate(11deg)",
            opacity: 0.95,
          }}
        />
        <TiltedHeadline left={478} top={-16} rotate={-8} />
        <div style={{ position: "absolute", left: 486, top: 244, transformOrigin: "top left", transform: "rotate(-5.5deg) scale(1)" }}>
          <CardWalk width={236} />
        </div>
      </AbsoluteFill>
    ) : null;

  const sceneBIn = ramp(G, 1773, 1778, easeOut);
  const sceneBOut = ramp(G, 1803, 1808, easeInOut);
  const sceneB =
    G >= 1772 && G <= 1809 ? (
      <AbsoluteFill style={{ opacity: sceneBIn * (1 - sceneBOut), transform: `translate(${30 - 50 * ramp(frame, 5.88 * 30, 7.02 * 30, easeInOut)}px, ${-6 * ramp(frame, 5.88 * 30, 7.02 * 30)}px) scale(${1.05 - 0.04 * ramp(frame, 5.88 * 30, 7.02 * 30, easeInOut)})` }}>
        <TiltedHeadline left={120} top={14} rotate={-13} opacity={0.9} />
        <div style={{ position: "absolute", left: 132, top: 302 + 8 * Math.sin(frame / 38), transformOrigin: "top left", transform: "rotate(-9deg) scale(0.98)", opacity: 0.95 }}>
          <CardWalk width={244} />
        </div>
        <div style={{ position: "absolute", left: 418, top: 132 + 10 * Math.sin(frame / 44 + 1), transformOrigin: "top left", transform: `translateY(${(1 - sceneBIn) * 60}px) rotate(-7deg) scale(1.28)` }}>
          <CardCode width={252} />
        </div>
      </AbsoluteFill>
    ) : null;

  const sceneCIn = ramp(G, 1843, 1850, easeOut);
  const sceneCOut = ramp(G, 1899, 1905, easeInOut);
  const cp = ramp(G, 1844, 1903, easeInOut);
  const sceneC =
    G >= 1842 && G <= 1906 ? (
      <AbsoluteFill style={{ opacity: sceneCIn * (1 - sceneCOut), transform: `translateX(${-34 + 60 * cp}px) translateY(${-12 * cp}px) scale(${1.02 + 0.07 * cp})` }}>
        <TiltedHeadline left={26} top={34} rotate={-13} opacity={0.82} />
        <div style={{ position: "absolute", left: -64, top: 320 + 9 * Math.sin(frame / 40), transformOrigin: "top left", transform: "rotate(-10deg) scale(0.74)", opacity: 0.55 }}>
          <CardWalk width={244} />
        </div>
        <div style={{ position: "absolute", left: 126, top: 244 + 9 * Math.sin(frame / 42 + 1), transformOrigin: "top left", transform: "rotate(-9deg) scale(0.86)", opacity: 0.9 }}>
          <CardCode width={252} />
        </div>
        <div style={{ position: "absolute", left: 318, top: 150 + 10 * Math.sin(frame / 46 + 1), transformOrigin: "top left", transform: `translateY(${(1 - sceneCIn) * 70}px) rotate(-6deg) scale(1.28)` }}>
          <CardImages width={268} />
        </div>
        <div style={{ position: "absolute", left: 664, top: 96 + 9 * Math.sin(frame / 42 + 2), transformOrigin: "top left", transform: `translateY(${(1 - sceneCIn) * 60}px) rotate(-5deg) scale(1.46)` }}>
          <CardRoleplay width={284} />
        </div>
      </AbsoluteFill>
    ) : null;

  /* ---------------- "coding _"（G1741–1772，实测轨道） ---------------- */
  const codX = kf(G, [[1741, 508], [1742, 497], [1743, 488], [1744, 481], [1745, 476], [1746, 469], [1747, 466], [1748, 463], [1749, 461], [1750, 459], [1751, 458], [1752, 456], [1753, 455], [1754, 454], [1755, 453], [1756, 453], [1757, 452], [1758, 451], [1759, 450], [1760, 449], [1761, 449], [1762, 448], [1763, 446], [1764, 445], [1765, 444], [1766, 442], [1767, 440], [1768, 437], [1769, 434], [1770, 429], [1771, 422], [1772, 407], [1773, 385]]);
  const codLS = kf(G, [[1741, 0.13], [1744, 0.07], [1746, 0.03], [1748, 0.005], [1752, -0.015]]);
  const codOp = kf(G, [[1741, 0.4], [1742, 0.75], [1743, 1], [1772, 1], [1773, 0]]);
  const codBlur = kf(G, [[1741, 2.2], [1743, 0.8], [1745, 0.2], [1747, 0], [1771, 0], [1772, 0.8]]);
  const codBright = kf(G, [[1741, 0.86], [1752, 0.92], [1756, 0.97], [1760, 1], [1772, 1]]);
  const usOp = kf(G, [[1741, 0], [1742, 0.8], [1743, 1], [1755, 1], [1756, 0]]);
  const coding =
    G >= 1741 && G <= 1773 ? (
      <div
        style={{
          position: "absolute",
          left: codX,
          top: 287.5,
          transform: "translateY(-50%) translateY(-3px)",
          opacity: codOp,
          filter: `blur(${codBlur}px)`,
          fontFamily: FONT,
          fontSize: 47.6,
          fontWeight: 500,
          letterSpacing: `${codLS}em`,
          lineHeight: 1,
          color: `rgb(${Math.round(227 * codBright)},${Math.round(226 * codBright)},${Math.round(229 * codBright)})`,
          whiteSpace: "nowrap",
        }}
      >
        coding
      </div>
    ) : null;
  const codingCursor =
    G >= 1741 && G <= 1756 ? (
      <div
        style={{
          position: "absolute",
          left: codX + 145,
          top: 303,
          width: 20,
          height: 4.4,
          borderRadius: 2,
          background: "#e2e1e4",
          opacity: usOp,
        }}
      />
    ) : null;

  /* ---------------- "and more"（G1806–1843，实测轨道） ---------------- */
  const amS = kf(G, [[1808, 2.1], [1810, 1.95], [1812, 1.8], [1814, 1.665], [1816, 1.36], [1818, 1.206], [1820, 1.11], [1822, 1.07], [1824, 1.035], [1826, 1.024], [1828, 1.012], [1830, 1.0]]);
  const amDx = kf(G, [[1832, 0], [1834, -1], [1836, -3], [1838, -7.5], [1840, -15], [1842, -28], [1843, -44]]);
  const amOp = kf(G, [[1806, 0], [1809, 0.8], [1812, 1], [1842, 1], [1843.5, 0]]);
  const amBlur = kf(G, [[1806, 6], [1810, 2.5], [1814, 0.8], [1818, 0.2], [1822, 0], [1840, 0], [1842, 1.2], [1843, 2.5]]);
  const andMore =
    G >= 1806 && G <= 1844 ? (
      <div
        style={{
          position: "absolute",
          left: 512 + amDx,
          top: 287.5,
          transform: `translate(-50%, -50%) translateY(-3px) scale(${amS})`,
          opacity: amOp,
          filter: `blur(${amBlur}px)`,
          fontSize: 45.5,
          fontWeight: 500,
          letterSpacing: "-0.015em",
          lineHeight: 1,
          whiteSpace: "nowrap",
        }}
      >
        <span style={{ color: "#e9e6ea" }}>and</span>
        <span style={{ marginLeft: 12, color: "#f3c4de", textShadow: "0 0 16px rgba(255,120,190,0.45)" }}>more</span>
      </div>
    ) : null;

  /* ---------------- "With access to"（G1905–1943，实测轨道） ---------------- */
  const acS = kf(G, [[1905, 1.5], [1906, 1.41], [1908, 1.197], [1910, 1.086], [1912, 1.048], [1914, 1.026], [1916, 1.015], [1918, 1.007], [1920, 1.0]]);
  const acDx = kf(G, [[1934, 0], [1935, 1], [1936, 6], [1937, 14], [1938, 24], [1939, 36], [1940, 52], [1941, 72], [1942, 100], [1943, 138]]);
  const acS2 = kf(G, [[1934, 1], [1936, 1.01], [1938, 1.03], [1940, 1.12], [1942, 1.3], [1943, 1.42]]);
  const acOp = kf(G, [[1904, 0], [1906, 0.85], [1908, 1], [1940, 1], [1942, 0.5], [1943, 0]]);
  const acBlur = kf(G, [[1904, 5], [1907, 2.5], [1910, 1.0], [1914, 0.25], [1918, 0], [1939, 0], [1941, 1.2], [1942, 2.4], [1943, 4]]);
  const acTL = kf(G, [[1905, 0.15], [1912, 0.45], [1924, 0.85], [1932, 1]]);
  const acGrad = sweepGrad(acTL, kf(G, [[1905, 0.0], [1912, 0.25], [1924, 0.5], [1932, 0.6]]), kf(G, [[1905, 0.85], [1912, 0.6], [1924, 0.35], [1932, 0.2]]), 0.3, kf(G, [[1905, 0.8], [1924, 0.4], [1930, 0.9], [1934, 0.95]]));
  const access =
    G >= 1904 && G <= 1929 ? (
      <div
        style={{
          position: "absolute",
          left: 507.5 + acDx,
          top: 288,
          transform: `translate(-50%, -50%) translateY(-3.5px) scale(${acS * acS2})`,
          opacity: acOp,
          filter: `blur(${acBlur}px)`,
          fontSize: 45.8,
          fontWeight: 500,
          letterSpacing: "-0.015em",
          lineHeight: 1,
          whiteSpace: "nowrap",
          color: "#eaeaea",
        }}
      >
        <span>With</span>
        <span
          style={{
            margin: "0 12px",
            backgroundImage: acGrad,
            WebkitBackgroundClip: "text",
            backgroundClip: "text",
            color: "transparent",
            filter: "drop-shadow(0 0 10px rgba(220,140,210,0.30))",
          }}
        >
          access
        </span>
        <span>to</span>
      </div>
    ) : null;

  return (
    <AbsoluteFill style={{ fontFamily: FONT, overflow: "hidden", backgroundColor: "#121212" }}>
      {/* dark stage：暗色渐变场（右上紫、顶部星辉、左下蓝；第二段右下渐紫） */}
      <AbsoluteFill style={{ background: "#121212" }} />
      {G < 1704 ? (
        <>
          <AbsoluteFill style={{ background: `radial-gradient(ellipse 46% 42% at 90% 12%, rgba(92,58,118,${kf(G, [[1640, 0.30], [1650, 0.21], [1660, 0.20], [1680, 0.18], [1695, 0.15], [1703, 0.14]])}) 0%, rgba(18,18,18,0) 70%)` }} />
          <AbsoluteFill style={{ background: `radial-gradient(ellipse 52% 34% at 50% 4%, rgba(72,74,128,${kf(G, [[1645, 0.55], [1650, 0.5], [1654, 0.28], [1660, 0.24], [1670, 0.14], [1680, 0.08], [1703, 0.06]])}) 0%, rgba(18,18,18,0) 70%)` }} />
          <AbsoluteFill style={{ background: `radial-gradient(ellipse 42% 40% at 6% 84%, rgba(38,62,116,0.21) 0%, rgba(18,18,18,0) 70%)` }} />
          <AbsoluteFill style={{ background: `radial-gradient(ellipse 38% 36% at 95% 89%, rgba(86,56,106,${kf(G, [[1672, 0], [1680, 0.10], [1690, 0.26], [1703, 0.28]])}) 0%, rgba(18,18,18,0) 70%)` }} />
          {G >= 1676 ? <AbsoluteFill style={{ background: `rgba(22,30,52,${kf(G, [[1676, 0], [1684, 0.10], [1703, 0.12]])})` }} /> : null}
        </>
      ) : null}
      {/* coding 段背景：微亮蓝灰基底 + 右下紫色 */}
      {G >= 1740 && G < 1773 ? (
        <>
          <AbsoluteFill style={{ background: "#15161b" }} />
          <AbsoluteFill style={{ background: "radial-gradient(ellipse 40% 38% at 96% 90%, rgba(92,58,102,0.36) 0%, rgba(21,22,27,0) 70%)" }} />
          <AbsoluteFill style={{ background: "radial-gradient(ellipse 46% 40% at 4% 10%, rgba(30,42,64,0.20) 0%, rgba(21,22,27,0) 70%)" }} />
        </>
      ) : null}
      {laptop}
      {capable}
      {reasoning}
      {sceneA}
      {sceneB}
      {sceneC}
      {coding}
      {codingCursor}
      {andMore}
      {access}
    </AbsoluteFill>
  );
};

import React from "react";
import { AbsoluteFill, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { LightBackdrop, Star4 } from "../bits";
import { Grad } from "../fx";
import { DarkLaptopUI, GeminiDropdownWindow } from "../ui";
import { BLACK, FONT, GR, easeIn, easeInOut, easeOut, ramp, s } from "../theme";
import { kf } from "./s7";

/* "Introducing" 渐变 + 暗色遮罩波（参考逐帧反推） */
const INTRO_PINK: [number, number, number] = [216, 86, 116];
const INTRO_PURPLE: [number, number, number] = [154, 100, 170];
const INTRO_BLUE: [number, number, number] = [80, 122, 225];
const INTRO_DARK: [number, number, number] = [30, 29, 44];
const mix3 = (a: [number, number, number], b: [number, number, number], t: number): [number, number, number] => [
  a[0] + (b[0] - a[0]) * t,
  a[1] + (b[1] - a[1]) * t,
  a[2] + (b[2] - a[2]) * t,
];
const introGrad = (w1: number, w2: number) => {
  const stops: string[] = [];
  const N = 20;
  for (let i = 0; i <= N; i++) {
    const u = i / N;
    // 基础色：粉 → 紫 → 蓝
    let c: [number, number, number];
    if (u < 0.28) c = INTRO_PINK;
    else if (u < 0.52) c = mix3(INTRO_PINK, INTRO_PURPLE, (u - 0.28) / 0.24);
    else if (u < 0.68) c = INTRO_PURPLE;
    else if (u < 0.88) c = mix3(INTRO_PURPLE, INTRO_BLUE, (u - 0.68) / 0.2);
    else c = INTRO_BLUE;
    // 暗色遮罩：u > w1 或 u < w2
    const k1 = Math.min(1, Math.max(0, (u - w1) / 0.05));
    const k2 = Math.min(1, Math.max(0, (w2 - u) / 0.05));
    const k = Math.min(1, k1 + k2);
    c = mix3(c, INTRO_DARK, k);
    stops.push(`rgb(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])}) ${Math.round(u * 100)}%`);
  }
  return `linear-gradient(90deg, ${stops.join(", ")})`;
};

/**
 * S6 — "Introducing" → model dropdown (Gemini Advanced) → glowing dark
 * "Gemini Advanced" wordmark → dark laptop UI. Starts at global 48.0s.
 */
export const S6Advanced: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  /* ---------------- "Introducing"（G1440–1474，实测轨道） ---------------- */
  const G = 1440 + frame;
  const inS = kf(G, [[1440, 2.3], [1442, 2.05], [1444, 1.6], [1446, 1.37], [1448, 1.18], [1450, 1.125], [1452, 1.085], [1454, 1.052], [1456, 1.03], [1458, 1.008], [1460, 1.0], [1462, 0.98], [1464, 0.953], [1466, 0.917], [1468, 0.866], [1470, 0.79], [1472, 0.667], [1474, 0.45]]);
  const inCy = kf(G, [[1442, 287.5], [1460, 287.5], [1464, 282.5], [1466, 276.5], [1468, 267.5], [1470, 254.5], [1472, 234], [1474, 215]]);
  const inBlur = kf(G, [[1440, 7], [1442, 3.5], [1444, 2], [1446, 1], [1448, 0.5], [1450, 0.25], [1452, 0], [1470, 0], [1472, 1.5], [1474, 4]]);
  const inOp = kf(G, [[1440, 0.35], [1442, 0.88], [1444, 1], [1470, 1], [1472, 0.65], [1474, 0]]);
  const inW1 = kf(G, [[1440, 0.02], [1442, 0.06], [1444, 0.22], [1446, 0.42], [1448, 0.64], [1450, 0.78], [1452, 0.90], [1454, 0.98], [1456, 1.05]]);
  const inW2 = kf(G, [[1464, -0.05], [1466, 0.02], [1468, 0.16], [1470, 0.48], [1472, 0.85], [1474, 1.2]]);
  const introGradStr = introGrad(inW1, inW2);
  const intro =
    G >= 1439 && G <= 1474 ? (
      <div
        style={{
          position: "absolute",
          left: 511,
          top: inCy,
          transform: `translate(-50%, -50%) translateY(${-6 * inS}px) scale(${inS})`,
          opacity: inOp,
          filter: `blur(${inBlur}px)`,
          fontFamily: FONT,
          fontSize: 62,
          fontWeight: 500,
          letterSpacing: "-0.02em",
          lineHeight: 1,
          whiteSpace: "nowrap",
        }}
      >
        <span
          style={{
            backgroundImage: introGradStr,
            WebkitBackgroundClip: "text",
            backgroundClip: "text",
            color: "transparent",
          }}
        >
          Introducing
        </span>
      </div>
    ) : null;

  /* ---------------- dropdown window（G1474–1516，实测轨道） ---------------- */
  const ddVisible = G >= 1474 && G <= 1516;
  const ddOp = kf(G, [[1473, 0], [1476, 0.85], [1478, 1], [1506, 1], [1514, 0]]);
  const ddBlur = kf(G, [[1474, 7], [1476, 3], [1478, 1.5], [1480, 0]]);
  const wL = kf(G, [[1475, 88], [1478, 106], [1480, 114], [1482, 122], [1484, 128], [1486, 129], [1488, 133], [1492, 135], [1496, 136], [1502, 136.5], [1508, 133]]);
  const wT = kf(G, [[1474, 350], [1476, 315], [1478, 280], [1480, 245], [1482, 218], [1484, 200], [1486, 186], [1488, 175], [1490, 163], [1492, 153], [1494, 145], [1496, 137], [1498, 131], [1500, 126], [1502, 121], [1508, 103]]);
  const wS = kf(G, [[1475, 2.3], [1478, 2.125], [1482, 2.04], [1484, 2.0], [1488, 1.98], [1494, 1.96], [1508, 1.96]]);
  const dropdown = ddVisible ? (
    <div
      style={{
        position: "absolute",
        left: wL,
        top: wT,
        transformOrigin: "top left",
        transform: `scale(${wS})`,
        opacity: ddOp,
        filter: `blur(${ddBlur}px)`,
      }}
    >
      <GeminiDropdownWindow />
    </div>
  ) : null;

  /* ---------------- dark "Gemini Advanced" slab ---------------- */
  const slabIn = ramp(frame, s(2.18), s(2.42));
  const slabOut = ramp(frame, s(3.42), s(3.68), easeInOut);
  const slabScale = 0.92 + 0.08 * ramp(frame, s(2.18), s(3.5), easeInOut);
  const pulse = 0.55 + 0.25 * Math.sin(frame / 6);
  const word = Array.from("Gemini Advanced");
  const slab =
    frame >= s(2.16) && frame <= s(3.7) ? (
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", perspective: 1500, opacity: slabIn * (1 - slabOut) }}>
        <div
          style={{
            position: "absolute",
            width: 700,
            height: 420,
            borderRadius: "50%",
            background: "radial-gradient(ellipse, rgba(120,80,230,0.35) 0%, rgba(6,6,8,0) 68%)",
            filter: "blur(30px)",
          }}
        />
        <div
          style={{
            width: 730,
            height: 420,
            borderRadius: 22,
            padding: 1.6,
            boxSizing: "border-box",
            background: "linear-gradient(130deg,#5b7df9 0%,#a05bf0 38%,#e0569a 72%,#5b7df9 100%)",
            backgroundSize: "240% 100%",
            backgroundPosition: `${20 + 40 * ramp(frame, s(2.2), s(3.6))}% 50%`,
            boxShadow: `0 0 ${60 + 30 * pulse}px rgba(150,90,255,${0.28 + 0.16 * pulse})`,
            transform: `rotateY(-20deg) rotateX(6deg) rotateZ(-7deg) scale(${slabScale})`,
          }}
        >
          <div
            style={{
              width: "100%",
              height: "100%",
              borderRadius: 20.5,
              background: "#121212",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 14,
              overflow: "hidden",
              position: "relative",
            }}
          >
            <div style={{ position: "absolute", inset: 0, background: "radial-gradient(ellipse at 50% 110%, rgba(150,90,255,0.22) 0%, rgba(11,11,14,0) 62%)" }} />
            <div style={{ transform: `scale(${ramp(frame, s(2.55), s(2.9))}) rotate(${(1 - ramp(frame, s(2.55), s(2.9))) * -40}deg)` }}>
              <Star4 size={40} fill="gem" style={{ filter: "drop-shadow(0 0 12px rgba(170,120,255,0.6))" }} />
            </div>
            <div style={{ display: "flex", fontSize: 46, fontWeight: 500, letterSpacing: "-0.022em", lineHeight: 1.1 }}>
              {word.map((ch, i) => {
                if (ch === " ") return <span key={i} style={{ width: "0.26em" }} />;
                const st = s(2.4) + i * 0.9;
                const p = spring({ frame: frame - st, fps, config: { damping: 22, mass: 0.7, stiffness: 95 }, durationInFrames: 26 });
                const op = ramp(frame, st, st + 10);
                const isAdv = i >= 7;
                return (
                  <span
                    key={i}
                    style={{
                      display: "inline-block",
                      opacity: op,
                      filter: `blur(${(1 - p) * 12}px)`,
                      transform: `translateY(${(1 - p) * 10}px)`,
                      ...(isAdv
                        ? {
                            backgroundImage: "linear-gradient(90deg,#6f8cff 0%,#b06bff 48%,#ff7aa8 100%)",
                            backgroundSize: "340% 100%",
                            backgroundPosition: `${((i - 7) / 7) * 100}% 50%`,
                            WebkitBackgroundClip: "text",
                            backgroundClip: "text",
                            WebkitTextFillColor: "transparent",
                            color: "transparent",
                          }
                        : { color: "#f4f4f6" }),
                    }}
                  >
                    {ch}
                  </span>
                );
              })}
            </div>
          </div>
        </div>
      </AbsoluteFill>
    ) : null;

  /* ---------------- dark laptop UI ---------------- */
  const lapOpacity = ramp(frame, s(3.58), s(3.76));
  const lapScale = 1 + 0.04 * ramp(frame, s(3.58), s(5.3), easeInOut);
  const laptop =
    frame >= s(3.56) ? (
      <>
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", opacity: lapOpacity }}>
          <div style={{ transform: `scale(${lapScale})` }}>
            <DarkLaptopUI glowPos={30 + frame * 0.5} />
          </div>
        </AbsoluteFill>
        <div
          style={{
            position: "absolute",
            left: 24,
            bottom: 14,
            fontSize: 8,
            color: "#8a8d93",
            fontFamily: FONT,
            opacity: ramp(frame, s(3.8), s(4.1)),
          }}
        >
          Gemini Advanced with Ultra 1.0 is only available in English and for ages 18+. Subscription required.
        </div>
      </>
    ) : null;

  return (
    <AbsoluteFill style={{ fontFamily: FONT, overflow: "hidden", backgroundColor: BLACK }}>
      {/* light act */}
      {frame < s(2.46) ? (
        <AbsoluteFill style={{ opacity: 1 - ramp(frame, s(2.18), s(2.42), easeInOut) }}>
          <LightBackdrop frameOffset={1440} />
        </AbsoluteFill>
      ) : null}
      {/* dark act */}
      {frame >= s(2.16) ? (
        <AbsoluteFill style={{ opacity: ramp(frame, s(2.16), s(2.4)) }}>
          <AbsoluteFill style={{ background: "#121212" }} />
          <AbsoluteFill style={{ background: "radial-gradient(ellipse at 50% 105%, rgba(110,70,210,0) 0%, rgba(7,7,9,0) 60%)" }} />
        </AbsoluteFill>
      ) : null}
      {intro}
      {dropdown}
      {slab}
      {laptop}
    </AbsoluteFill>
  );
};

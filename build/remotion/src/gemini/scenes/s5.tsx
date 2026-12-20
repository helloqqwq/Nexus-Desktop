import React from "react";
import { AbsoluteFill, interpolate, random, useCurrentFrame } from "remotion";
import { LightBackdrop } from "../bits";
import { BlurLine, Grad } from "../fx";
import {
  PhoneAnswerScreen,
  PhoneCameraScreen,
  PhoneComposerScreen,
  PhoneFrame,
  PhoneGoodMorningScreen,
  PhoneHiScreen,
  PhoneHomeScreen,
  PhonePreviewScreen,
} from "../ui";
import { BLACK, FONT, GR, clamp, easeIn, easeInOut, easeOut, ramp, s } from "../theme";

const START_WORDS = ["Starting", "with", "the", "new", "Gemini", "app"];
const START_AT = [1.15, 1.45, 1.62, 1.76, 1.9, 2.02];

/* 结尾爱心 & emoji：按参考轨迹关键帧（local 帧） */
const kf5 = (f: number, pts: [number, number][]) => {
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
const HEARTS: {
  keys: [number, number, number][]; // [local, x, y]
  size: number;
  col: string;
  ph: number;
}[] = [
  {
    keys: [[540, 761, 568], [555, 761, 550], [562, 761, 544], [568, 759, 527], [575, 551, 511], [579, 515, 498]],
    size: 58,
    col: "#e8322e",
    ph: 0.4,
  },
  {
    keys: [[540, 698, 438], [555, 698, 416], [562, 697, 402], [568, 696, 390], [575, 578, 376], [579, 548, 362]],
    size: 40,
    col: "#d92b4b",
    ph: 1.7,
  },
  {
    keys: [[540, 795, 490], [550, 795, 455], [555, 795, 425], [562, 796, 381], [568, 794, 343], [575, 614, 298], [579, 590, 282]],
    size: 46,
    col: "#f03e5a",
    ph: 2.9,
  },
  {
    keys: [[540, 520, 186], [555, 512, 196], [568, 504, 186], [575, 480, 168], [579, 462, 156]],
    size: 16,
    col: "#f03e5a",
    ph: 3.8,
  },
  {
    keys: [[540, 447, 214], [555, 438, 220], [568, 430, 208], [575, 404, 186], [579, 388, 172]],
    size: 14,
    col: "#e8322e",
    ph: 5.1,
  },
];
const EMOJIS = [
  { e: "🐶", keys: [[540, 330, 430], [568, 330, 428], [575, 300, 392], [579, 286, 372]] as [number, number, number][] },
  { e: "😍", keys: [[540, 330, 486], [568, 330, 484], [575, 300, 450], [579, 286, 432]] as [number, number, number][] },
];

const ANSWER_FULL =
  "Baxter is the happiest king! 🐶 Look who's on top of the world! #doglover #majestic #hikingdog";

/**
 * S5 — "And more" → "Starting with the new Gemini app" → phone demo
 * (home → Hi I'm Gemini → Designed to supercharge → Good morning →
 * camera → caption for Baxter → hearts) → "But that's not all..."
 * Starts at global 27.0s, runs 21.0s.
 */
export const S5Phones: React.FC = () => {
  const frame = useCurrentFrame();

  /* ---------------- 1. "And more" ---------------- */
  const andIn = ramp(frame, 0, 10);
  const shrink = ramp(frame, s(0.44), s(0.64), easeInOut);
  const andGone = ramp(frame, s(0.66), s(0.8), easeInOut);
  const andMore =
    frame <= s(0.83) ? (
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div
          style={{
            fontSize: 46,
            fontWeight: 500,
            letterSpacing: "-0.02em",
            opacity: andIn * (1 - andGone),
            transform: `scale(${(1.07 - 0.07 * ramp(frame, 0, s(0.3))) * (1 - 0.41 * shrink)})`,
            filter: `blur(${(1 - andIn) * 9}px)`,
            whiteSpace: "nowrap",
          }}
        >
          <span style={{ color: BLACK }}>And </span>
          <Grad gradient="linear-gradient(95deg,#7b5cff 0%,#a26bff 55%,#c37bff 100%)" size="160% 100%" pos={20 + shrink * 40} style={{ fontWeight: 500 }}>
            more
          </Grad>
        </div>
      </AbsoluteFill>
    ) : null;

  /* ---------------- 2. "And moooooooore" ---------------- */
  const mo = ramp(frame, s(0.8), s(1.32), easeInOut);
  const moOut = ramp(frame, s(1.46), s(1.66), easeInOut);
  const moCount = 2 + Math.floor(mo * 14);
  const moooore =
    frame >= s(0.8) && frame <= s(1.68) ? (
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div
          style={{
            fontSize: 27 - 7 * mo,
            fontWeight: 500,
            letterSpacing: "-0.01em",
            opacity: (1 - 0.22 * mo) * (1 - moOut),
            transform: `translateX(${-90 * mo}px)`,
            filter: `blur(${moOut * 4}px)`,
            whiteSpace: "nowrap",
          }}
        >
          <Grad gradient={GR.purplePink} pos={20 + mo * 60} size="220% 100%" style={{ fontWeight: 500 }}>
            And m{"o".repeat(moCount)}re
          </Grad>
        </div>
      </AbsoluteFill>
    ) : null;

  /* ---------------- 3. "Starting with the new Gemini app" ---------------- */
  const startBuild =
    frame >= s(1.12) && frame <= s(3.22) ? (
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: "0.26em", fontSize: 27, fontWeight: 500, letterSpacing: "-0.01em", color: BLACK, whiteSpace: "nowrap" }}>
          {START_WORDS.map((w, wi) => {
            const st = s(START_AT[wi]);
            if (frame < st) return null;
            const out = ramp(frame, s(2.95) + wi * 0.8, s(3.18) + wi * 0.8, easeInOut);
            const wIn = ramp(frame, st, st + 13);
            return (
              <span
                key={w}
                style={{
                  display: "inline-flex",
                  opacity: wIn * (1 - out),
                  filter: `blur(${(1 - wIn) * 7 + out * 5}px)`,
                  transform: `translate(${out * (random(`sw-${wi}`) - 0.5) * 70}px, ${(1 - wIn) * 9 - out * 8}px)`,
                }}
              >
                {Array.from(w).map((ch, ci) => {
                  const jx = out * (random(`sx-${wi}-${ci}`) - 0.5) * 60;
                  const jy = out * (random(`sy-${wi}-${ci}`) - 0.5) * 40;
                  const jr = out * (random(`sr-${wi}-${ci}`) - 0.5) * 50;
                  const isGem = w === "Gemini";
                  return (
                    <span key={ci} style={{ display: "inline-block", transform: `translate(${jx}px, ${jy}px) rotate(${jr}deg)` }}>
                      {isGem ? (
                        <Grad gradient={GR.geminiSoft} size="100% 100%" style={{ fontWeight: 500 }}>
                          <span style={{ display: "inline-block", transform: `translate(${jx}px, ${jy}px) rotate(${jr}deg)` }}>{ch}</span>
                        </Grad>
                      ) : (
                        ch
                      )}
                    </span>
                  );
                })}
              </span>
            );
          })}
        </div>
      </AbsoluteFill>
    ) : null;

  /* ---------------- 4. Phone: home → Hi I'm Gemini ---------------- */
  const homeIn = ramp(frame, s(3.1), s(4.35), easeOut);
  const homeZoom = ramp(frame, s(4.5), s(4.98), easeIn);
  const homePhone =
    frame >= s(3.05) && frame <= s(5.0) ? (
      <div
        style={{
          position: "absolute",
          left: 72,
          top: 26,
          transformOrigin: "center center",
          opacity: ramp(frame, s(3.05), s(3.25)) * (1 - ramp(frame, s(4.78), s(4.98))),
          transform: `translate(${(1 - homeIn) * -120 + homeZoom * 42}px, ${(1 - homeIn) * 250 + homeZoom * 40}px) rotate(${-16 + 10 * homeIn}deg) scale(${1.24 - 0.24 * homeIn + 2.6 * homeZoom})`,
          zIndex: 5,
        }}
      >
        <PhoneFrame>
          <PhoneHomeScreen />
        </PhoneFrame>
      </div>
    ) : null;

  const hiIn = ramp(frame, s(4.58), s(4.72));
  const hiTilt = ramp(frame, s(5.75), s(6.55), easeInOut);
  const hiOut = ramp(frame, s(7.05), s(7.32), easeInOut);
  const hiPhone =
    frame >= s(4.56) && frame <= s(7.34) ? (
      <div
        style={{
          position: "absolute",
          left: 45,
          top: -15,
          transformOrigin: "top left",
          opacity: hiIn * (1 - hiOut),
          transform: `scale(${3.7 - 0.5 * hiTilt})`,
          zIndex: 6,
        }}
      >
        <div
          style={{
            transformOrigin: "center center",
            perspective: 380,
            transform: `translate(${36 * hiTilt}px, ${-8 * hiTilt}px) rotateX(${hiTilt * 58}deg) rotateY(${hiTilt * -16}deg) rotateZ(${hiTilt * -13}deg)`,
          }}
        >
          <PhoneFrame punchHole={false}>
            <PhoneHiScreen />
          </PhoneFrame>
        </div>
      </div>
    ) : null;

  /* ---------------- 5. "Designed to supercharge your ideas" ---------------- */
  const desIn = ramp(frame, s(7.32), s(7.54));
  const desOut = ramp(frame, s(8.84), s(9.04), easeInOut);
  const designed =
    frame >= s(7.3) && frame <= s(9.08) ? (
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div
          style={{
            fontSize: 28,
            fontWeight: 500,
            letterSpacing: "-0.012em",
            color: BLACK,
            whiteSpace: "nowrap",
            opacity: desIn * (1 - desOut),
            filter: `blur(${(1 - desIn) * 9 + desOut * 5}px)`,
            transform: `scale(${0.96 + 0.04 * desIn}) translateY(${desOut * -6}px)`,
          }}
        >
          Designed to{" "}
          <Grad gradient="linear-gradient(95deg,#f0558d 0%,#b366f0 52%,#5b7df9 100%)" size="140% 100%" pos={20 + 40 * ramp(frame, s(7.4), s(8.9))} style={{ fontWeight: 500 }}>
            supercharge
          </Grad>{" "}
          your ideas
        </div>
      </AbsoluteFill>
    ) : null;

  /* ---------------- 6/7/8. Phone: Good morning → camera → preview → composer → answer ---------------- */
  const phIn = ramp(frame, s(9.0), s(9.95), easeOut);
  const ansPhase = ramp(frame, s(16.35), s(17.05), easeInOut);
  const phExit = ramp(frame, s(18.35), s(18.8), easeInOut);
  const phWobble = Math.sin(frame / 17) * 3 * ansPhase;
  const isClose = frame >= s(17.0);
  const clS = kf5(frame, [
    [510, 1.14], [568, 1.14], [571, 1.07], [573, 0.95], [575, 0.73],
    [577, 0.45], [579, 0.3],
  ]);
  const clDx = kf5(frame, [
    [510, 0], [568, 0], [571, -15], [573, -61], [575, -155], [577, -227], [579, -240],
  ]);
  const clDy = kf5(frame, [[510, 0], [573, 1], [575, 5], [579, 12]]);
  const clRot = kf5(frame, [
    [510, 0], [568, 0], [571, 0], [573, -4], [575, -12], [577, -15], [579, -16],
  ]);
  const closeScreen = frame >= s(16.0);
  const phoneStage =
    frame >= s(8.98) && frame <= s(18.82) ? (
      <div
        style={{
          position: "absolute",
          left: isClose ? 404.5 : 300,
          top: isClose ? 26.6 : -8,
          transformOrigin: "center center",
          perspective: 1300,
          opacity: isClose ? ramp(frame, s(8.98), s(9.2)) * (1 - ramp(frame, 575, 578)) : ramp(frame, s(8.98), s(9.2)) * (1 - phExit),
          transform: isClose
            ? `translate(${clDx}px, ${clDy}px) rotateZ(${clRot}deg) scale(${clS})`
            : `translate(${(1 - phIn) * 110 - 45 * ansPhase}px, ${(1 - phIn) * 150 + 30 * ansPhase + phExit * 40 - 6 * ramp(frame, s(9.95), s(16.0))}px) rotateY(${18 * ansPhase}deg) rotateZ(${-17 + 12 * phIn - 4 * ansPhase + phWobble + Math.sin(frame / 52) * 0.6}deg) scale(${1.12 - 0.12 * phIn - 0.27 * ansPhase})`,
          zIndex: 8,
        }}
      >
        <PhoneFrame screenBg={frame >= s(10.72) && frame < s(12.75) ? "#0b0b0c" : "#fff"}>
          {frame < s(10.72) ? <PhoneGoodMorningScreen keyboard={frame >= s(10.42)} /> : null}
          {frame >= s(10.72) && frame < s(12.0) ? (
            <PhoneCameraScreen press={ramp(frame, s(11.64), s(11.74)) * (1 - ramp(frame, s(11.78), s(11.92)))} />
          ) : null}
          {/* shutter white flash */}
          {frame >= s(11.8) && frame < s(12.0) ? (
            <div
              style={{
                position: "absolute",
                inset: 0,
                background: "#ffffff",
                zIndex: 40,
                opacity: ramp(frame, s(11.8), s(11.86)) * (1 - ramp(frame, s(11.88), s(12.0))),
              }}
            />
          ) : null}
          {frame >= s(12.0) && frame < s(12.75) ? <PhonePreviewScreen /> : null}
          {frame >= s(12.75) && frame < s(16.0) ? (
            <PhoneComposerScreen
              typed={Math.floor(clampScalar((frame - s(13.05)) / 1.97, 0, 35))}
              withKeyboard
            />
          ) : null}
          {frame >= s(16.0) ? (
            <PhoneAnswerScreen
              typed={Math.floor(clampScalar((frame - s(16.12)) / 0.27, 0, 200))}
            />
          ) : null}
        </PhoneFrame>
      </div>
    ) : null;

  /* ---------------- hearts & emoji reactions ---------------- */
  const heartEnv = ramp(frame, 535, 542) * (1 - ramp(frame, 575, 580));
  const hearts =
    frame >= 535 && frame <= 580 ? (
      <AbsoluteFill>
        {HEARTS.map((h, i) => {
          const x = kf5(frame, h.keys.map((k) => [k[0], k[1]] as [number, number]));
          const y = kf5(frame, h.keys.map((k) => [k[0], k[2]] as [number, number]));
          const bob = Math.sin(frame / 9 + h.ph) * 2.5;
          return (
            <span
              key={i}
              style={{
                position: "absolute",
                left: x,
                top: y + bob,
                fontSize: h.size,
                lineHeight: 1,
                color: h.col,
                opacity: heartEnv,
                transform: `translate(-50%, -50%) rotate(${Math.sin(frame / 11 + h.ph) * 8}deg)`,
                textShadow: "0 4px 10px rgba(200,40,60,0.30)",
                zIndex: 9,
              }}
            >
              ♥
            </span>
          );
        })}
        {EMOJIS.map((e, i) => {
          if (frame < e.keys[0][0]) return null;
          const x = kf5(frame, e.keys.map((k) => [k[0], k[1]] as [number, number]));
          const y = kf5(frame, e.keys.map((k) => [k[0], k[2]] as [number, number]));
          return (
            <div
              key={i}
              style={{
                position: "absolute",
                left: x,
                top: y,
                width: 32,
                height: 32,
                borderRadius: 16,
                background: "#ffffff",
                boxShadow: "0 6px 18px rgba(80,60,140,0.22)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 19,
                opacity: heartEnv,
                transform: "translate(-50%, -50%)",
                zIndex: 9,
              }}
            >
              {e.e}
            </div>
          );
        })}
      </AbsoluteFill>
    ) : null;

  /* ---------------- 9. "But that's not all..." ---------------- */
  const bOut = ramp(frame, s(20.84), s(21.0), easeInOut);
  const butAll =
    frame >= s(18.96) && frame <= s(21.0) ? (
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", opacity: 1 - bOut }}>
        <div style={{ position: "relative", width: 0, height: 60 }}>
          <div style={{ position: "absolute", left: "50%", top: "50%", transform: "translate(-50%, -50%)" }}>
            <BlurLine start={578} dur={11} fontSize={29} style={{ whiteSpace: "nowrap" }}>
              <span style={{ color: BLACK }}>But </span>
              <Grad gradient="linear-gradient(95deg,#b65bd6 0%,#d069e8 100%)" size="120% 100%" style={{ fontWeight: 500 }}>
                that's
              </Grad>
              <span style={{ color: BLACK }}> not </span>
              <Grad gradient="linear-gradient(95deg,#5b7cf7 0%,#8e6bf5 100%)" size="120% 100%" style={{ fontWeight: 500 }}>
                all
              </Grad>
              <span style={{ color: BLACK }}>...</span>
            </BlurLine>
          </div>
        </div>
      </AbsoluteFill>
    ) : null;

  /* ---------------- disclaimer ---------------- */
  const disc =
    frame >= s(3.1) && frame <= s(18.8) ? (
      <div
        style={{
          position: "absolute",
          left: 24,
          bottom: 40,
          fontSize: 8,
          color: "rgba(90,94,100,0.55)",
          fontFamily: FONT,
          opacity: ramp(frame, s(3.1), s(3.5)) * (1 - ramp(frame, s(18.4), s(18.8))),
        }}
      >
        Sequences shortened and simulated.
      </div>
    ) : null;

  return (
    <AbsoluteFill style={{ fontFamily: FONT, overflow: "hidden", backgroundColor: "#f6f5fb" }}>
      <LightBackdrop frameOffset={1180} />
      {/* 手机近景段背景（实测淡粉/淡蓝pastel场，覆盖原 LightBackdrop） */}
      {frame >= 503 ? (
        <AbsoluteFill style={{ opacity: ramp(frame, 503, 512) }}>
          <AbsoluteFill style={{ background: "#f4f5fa" }} />
          <AbsoluteFill style={{ background: `radial-gradient(ellipse 40% 58% at 23% 52%, rgba(232,206,222,${kf5(frame, [[503, 0.46], [562, 0.46], [575, 0.2], [582, 0]])}) 0%, rgba(244,245,250,0) 72%)` }} />
          <AbsoluteFill style={{ background: "radial-gradient(ellipse 34% 30% at 68% 8%, rgba(170,200,255,0.16) 0%, rgba(244,245,250,0) 72%)" }} />
          <AbsoluteFill style={{ background: "radial-gradient(ellipse 26% 34% at 98% 40%, rgba(170,200,255,0.12) 0%, rgba(244,245,250,0) 72%)" }} />
        </AbsoluteFill>
      ) : null}
      {andMore}
      {moooore}
      {startBuild}
      {homePhone}
      {hiPhone}
      {designed}
      {phoneStage}
      {hearts}
      {butAll}
      {disc}
    </AbsoluteFill>
  );
};

function clampScalar(v: number, a: number, b: number) {
  return Math.max(a, Math.min(b, v));
}

import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import {
  FONT_CN,
  FONT_EN,
  FONT_MONO,
  Grad,
  SOFT_BG,
  ScrambleWord,
  clamp01,
  easeIn,
  easeOutExpo,
  enter,
  inOut,
  kf,
  ramp,
  sweepGrad,
} from "../lib";

const ROLE_START = 48;
const ROLE_STEP = 12;
const TRAVEL = 12;
const WORK = 24;
const RETURN = 12;

const WORKERS = [
  { role: "query", cn: "查资料" },
  { role: "explore", cn: "读代码" },
  { role: "plan", cn: "规划" },
  { role: "build", cn: "构建" },
  { role: "review", cn: "审查" },
];

const WALL_WORDS = ["query", "explore", "plan", "build", "review", "parallel", "5 agents", "report"];

const rowTiming = (i: number) => {
  const t0 = ROLE_START + i * ROLE_STEP;
  return { t0, arrive: t0 + TRAVEL, runEnd: t0 + TRAVEL + WORK, done: t0 + TRAVEL + WORK + RETURN };
};

/** 14 – 22.8s: DROP 1 — one orchestrator, five specialists; every dispatch on a beat. */
export const MultiScene: React.FC = () => {
  const f = useCurrentFrame();

  const b1Out = ramp(f, 26, 38, easeIn);
  const h1 = { o: inOut(f, 26, 38, 94, 106), hp: kf(f, [[30, -0.25], [108, 1.3]]) };
  const h2 = { o: inOut(f, 100, 112, 142, 154), hp: kf(f, [[104, -0.25], [156, 1.3]]) };
  const h3 = { o: inOut(f, 148, 160, 182, 194), hp: kf(f, [[152, -0.25], [196, 1.3]]) };

  const rowsOut = ramp(f, 180, 192, easeIn);
  const buildIn = ramp(f, 192, 204, easeOutExpo);
  const buildP = ramp(f, 222, 258, easeIn);
  const buildOut = ramp(f, 252, 264, easeIn);
  const flash = kf(f, [[232, 0], [254, 0.72], [264, 1]]);
  const hpBuild = kf(f, [[196, -0.3], [262, 1.3]]);

  return (
    <AbsoluteFill style={{ background: SOFT_BG, overflow: "hidden" }}>
      <AbsoluteFill style={{ background: "#dbe8ff", opacity: kf(f, [[0, 0.42], [8, 0]]), pointerEvents: "none" }} />

      {/* title */}
      {f < 40 && (
        <AbsoluteFill
          style={{
            opacity: rampf(f, 0, 10) * (1 - b1Out),
            transform: `scale(${kf(f, [[0, 1.14], [14, 1], [26, 1], [38, 1.1]])})`,
            transformOrigin: "960px 480px",
            filter: f < 12 ? `blur(${Math.max(0, 1 - f / 12) * 10}px)` : b1Out > 0.01 ? `blur(${b1Out * 10}px)` : undefined,
          }}
        >
          <div style={{ position: "absolute", left: 0, right: 0, top: 406, display: "flex", justifyContent: "center", alignItems: "baseline", fontFamily: FONT_CN, fontSize: 148, fontWeight: 900, letterSpacing: "-0.04em", color: "#0b1220", whiteSpace: "nowrap", lineHeight: 1.1 }}>
            <span>一个主控，</span>
            <ScrambleWord f={f} text="五个子代理" start={0} stagger={1.1} dur={14} salt={3} style={{ color: "#2563eb" }} />
            <span style={{ color: "#2563eb" }}>。</span>
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 616, textAlign: "center", fontFamily: FONT_MONO, fontSize: 22, letterSpacing: "0.34em", color: "rgba(15,23,42,0.44)", ...enter(f, 8, 12, { y: 16, blur: 6 }) }}>
            ONE ORCHESTRATOR · FIVE SPECIALISTS
          </div>
        </AbsoluteFill>
      )}

      {/* headlines */}
      {f >= 24 && f < 196 && (
        <div style={{ position: "absolute", left: 0, right: 0, top: 112, textAlign: "center", fontFamily: FONT_EN, fontSize: 78, fontWeight: 900, letterSpacing: "-0.03em", color: "#0b1220", whiteSpace: "nowrap", lineHeight: 1.15, opacity: 1 - rowsOut }}>
          {[
            { o: h1.o, hp: h1.hp, a: "One orchestrator, ", b: "five specialists." },
            { o: h2.o, hp: h2.hp, a: "Parallel work, ", b: "isolated context." },
            { o: h3.o, hp: h3.hp, a: "Only conclusions ", b: "come back." },
          ].map((line, idx) => (
            <div key={idx} style={{ position: "absolute", left: 0, right: 0, top: 0, opacity: line.o, transform: `translateY(${(1 - line.o) * 22}px)`, filter: line.o < 0.99 ? `blur(${(1 - line.o) * 7}px)` : undefined }}>
              {line.a}
              <Grad g={sweepGrad(0.08, 0.95, line.hp, 0.19, 0.86, [29, 78, 216], [96, 150, 255], [178, 212, 255])}>{line.b}</Grad>
            </div>
          ))}
        </div>
      )}

      {/* role rows */}
      {f >= 36 && f < 198 && (
        <AbsoluteFill
          style={{
            opacity: 1 - rowsOut,
            transform: `translateY(${-48 * rowsOut}px) scale(${1 - 0.04 * rowsOut})`,
            filter: rowsOut > 0.01 ? `blur(${rowsOut * 9}px)` : undefined,
          }}
        >
          <div style={{ position: "absolute", right: 70, top: 296, fontFamily: FONT_EN, fontSize: 520, fontWeight: 900, lineHeight: 1, color: "rgba(37,99,235,0.05)", letterSpacing: "-0.06em", opacity: ramp(f, 38, 60, easeOutExpo) }}>5</div>
          {WORKERS.map((w, i) => {
            const t = rowTiming(i);
            const entP = ramp(f, 44 + i * 6, 52 + i * 6, easeOutExpo);
            const arrived = f >= t.arrive;
            const running = f >= t.arrive && f < t.runEnd;
            const done = f >= t.done;
            const runProg = clamp01((f - t.arrive) / WORK);
            return (
              <div key={w.role} style={{ position: "absolute", left: 220, width: 1480, top: 286 + i * 116, height: 102, display: "flex", alignItems: "center", gap: 30, opacity: entP, transform: `perspective(1400px) translateY(${(1 - entP) * 20}px) rotateY(${(1 - entP) * 64}deg)`, transformOrigin: "0% 50%", filter: entP < 0.995 ? `blur(${(1 - entP) * 8}px)` : undefined }}>
                <span style={{ fontFamily: FONT_MONO, fontSize: 22, letterSpacing: "0.1em", color: arrived ? "#2563eb" : "#a3b0c6", width: 46, flex: "0 0 auto" }}>0{i + 1}</span>
                <span style={{ fontFamily: FONT_EN, fontSize: 92, fontWeight: 800, letterSpacing: "-0.035em", lineHeight: 1, color: arrived ? "#0b1220" : "#1d2a3f", width: 420, flex: "0 0 auto", textShadow: running ? "0 18px 46px rgba(37,99,235,0.24)" : undefined }}>{w.role}</span>
                <span style={{ fontFamily: FONT_CN, fontSize: 42, fontWeight: 600, letterSpacing: "0.04em", color: arrived ? "#1d4ed8" : "#5a6b85", width: 170, flex: "0 0 auto" }}>{w.cn}</span>
                <span style={{ flex: 1 }} />
                <span style={{ fontFamily: FONT_CN, fontSize: 26, fontWeight: 600, letterSpacing: "0.04em", color: done ? "#1d4ed8" : running ? "#2563eb" : "#98a6bc", whiteSpace: "nowrap", flex: "0 0 auto" }}>{done ? "已回收 ✓" : running ? "执行中…" : arrived ? "启动" : "待命"}</span>
                <div style={{ position: "absolute", left: 0, right: 0, bottom: 2, height: 2, background: "rgba(15,23,42,0.08)" }}>
                  <div style={{ width: `${(done ? 1 : arrived ? runProg : 0) * 100}%`, height: "100%", background: "linear-gradient(90deg,#2563eb,#7aa8ff)", boxShadow: running ? "0 0 12px rgba(37,99,235,0.6)" : undefined, opacity: arrived ? 1 : 0 }} />
                </div>
              </div>
            );
          })}
          <div style={{ position: "absolute", left: 0, right: 0, top: 894, display: "flex", justifyContent: "center", gap: 26, fontFamily: FONT_MONO, fontSize: 18, letterSpacing: "0.16em", color: "rgba(42,62,100,0.66)", opacity: ramp(f, 56, 72, easeOutExpo), whiteSpace: "nowrap" }}>
            <span>tasks · 并行派发</span><span style={{ color: "rgba(37,99,235,0.5)" }}>·</span><span>after · 依赖编排</span><span style={{ color: "rgba(37,99,235,0.5)" }}>·</span><span>agent_message · 同批通信</span>
          </div>
        </AbsoluteFill>
      )}

      {/* build-up statement + tiled wall */}
      {f >= 186 && (
        <AbsoluteFill style={{ opacity: buildIn * (1 - buildOut), transform: `scale(${(1.22 - 0.22 * buildIn) * (1 + 0.5 * buildP)})`, transformOrigin: "960px 470px", filter: buildOut > 0.01 ? `blur(${buildOut * 10}px)` : undefined }}>
          <div style={{ position: "absolute", inset: 0, overflow: "hidden", opacity: ramp(f, 192, 204, easeOutExpo) }}>
            <div style={{ position: "absolute", left: -260, top: -120, transform: `translateX(${kf(f, [[186, 0], [264, -340]])}px) scale(${kf(f, [[186, 1.28], [264, 1.02]])})`, transformOrigin: "50% 50%", whiteSpace: "nowrap" }}>
              {[0, 1, 2, 3, 4, 5].map((r) => (
                <div key={r} style={{ display: "flex", gap: 70, fontFamily: FONT_EN, fontWeight: 800, fontSize: 150, letterSpacing: "-0.035em", lineHeight: 1.62, color: r % 2 ? "rgba(37,99,235,0.075)" : "rgba(15,23,42,0.05)", transform: `translateX(${r % 2 ? -180 : 0}px)` }}>
                  {[0, 1, 2, 3, 4, 5, 6, 7, 8].map((k) => (
                    <span key={k}>{WALL_WORDS[(k + r) % WALL_WORDS.length]}</span>
                  ))}
                </div>
              ))}
            </div>
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 372, textAlign: "center", fontFamily: FONT_EN, fontSize: 186, fontWeight: 900, letterSpacing: "-0.04em", lineHeight: 1.1, color: "#0b1220", whiteSpace: "nowrap" }}>
            Parallel{" "}
            <Grad g={sweepGrad(0.06, 0.95, hpBuild, 0.19, 0.88, [29, 78, 216], [96, 150, 255], [178, 212, 255])}>wins.</Grad>
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 606, textAlign: "center", fontFamily: FONT_CN, fontSize: 40, fontWeight: 500, color: "#5a6b85", letterSpacing: "0.05em", opacity: ramp(f, 206, 220, easeOutExpo) }}>
            5 个子代理 · 独立上下文 · 只把结论带回来
          </div>
        </AbsoluteFill>
      )}

      <AbsoluteFill style={{ background: "radial-gradient(circle at 50% 52%, #ffffff 0%, #f1f6ff 46%, #d6e5ff 100%)", opacity: flash, pointerEvents: "none" }} />
    </AbsoluteFill>
  );
};

function rampf(f: number, a: number, b: number) {
  return ramp(f, a, b, easeOutExpo);
}

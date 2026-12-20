import React from "react";
import { AbsoluteFill } from "remotion";
import { FONT_EN, easeIn, easeOutExpo, ramp } from "../lib";

/**
 * Agent V4 五步流程介绍：Think → Plan → Build → Review → Deliver。
 * 从本地 216 帧（全局 21.2s）起，踩拍每 12 帧（0.4s）出现一步：
 * 21.2 / 21.6 / 22.0 / 22.4 / 22.8s；新步出现时旧步自动退居次要（缩小、变淡），
 * 底部进度线随拍点向当前步骤延伸。
 */
const STEPS = [
  { n: "01", label: "Think" },
  { n: "02", label: "Plan" },
  { n: "03", label: "Build" },
  { n: "04", label: "Review" },
  { n: "05", label: "Deliver" },
];
const CENTERS = [300, 630, 960, 1290, 1620];
const ROW_Y = 592;
const LINE_Y = 700;
const FIRST = 216; // 全局 21.2s
const BEAT = 12;
const EXIT_START = 276; // 全局 23.2s 起退场，给任务清单让位
const EXIT_END = 288; // 全局 23.6s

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

export const FiveSteps: React.FC<{ f: number }> = ({ f }) => {
  if (f < FIRST || f >= EXIT_END) return null;
  const exitP = ramp(f, EXIT_START, EXIT_END, easeIn);

  const activeIdx = Math.min(STEPS.length - 1, Math.floor((f - FIRST) / BEAT));

  /* 底部蓝色进度线：每一步出现时从上一节点滑到当前节点 */
  let progressX = CENTERS[0];
  if (activeIdx >= 1) {
    const fk = FIRST + BEAT * activeIdx;
    const prevC = CENTERS[activeIdx - 1];
    const nextC = CENTERS[activeIdx];
    const t = ramp(f, fk, fk + 9, easeOutExpo);
    progressX = prevC + (nextC - prevC) * t;
  }

  return (
    <AbsoluteFill
      style={{
        pointerEvents: "none",
        opacity: 1 - exitP,
        transform: `translateY(${exitP * 18}px)`,
        filter: exitP > 0.005 ? `blur(${exitP * 5}px)` : undefined,
      }}
    >
      {/* 底部进度线与节点 */}
      <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: "absolute" }}>
        <line
          x1={CENTERS[0]}
          y1={LINE_Y}
          x2={CENTERS[4]}
          y2={LINE_Y}
          stroke="rgba(15,23,42,0.10)"
          strokeWidth={3}
          strokeLinecap="round"
        />
        <line
          x1={CENTERS[0]}
          y1={LINE_Y}
          x2={progressX}
          y2={LINE_Y}
          stroke="#2563eb"
          strokeWidth={3}
          strokeLinecap="round"
        />
        {CENTERS.map((cx, i) => {
          const fk = FIRST + BEAT * i;
          const pop = f >= fk ? ramp(f, fk, fk + 8, easeOutExpo) : 0;
          const reached = i <= activeIdx;
          return (
            <circle
              key={i}
              cx={cx}
              cy={LINE_Y}
              r={4.5 + 1.8 * pop}
              fill={reached ? "#2563eb" : "#cbd5e1"}
              opacity={f >= fk ? 1 : 0.55}
            />
          );
        })}
      </svg>

      {/* 五个步骤 */}
      {STEPS.map((st, i) => {
        const fk = FIRST + BEAT * i;
        if (f < fk) return null;
        const age = f - fk;
        const p = ramp(age, 0, 9, easeOutExpo);
        /* 下一步出现后自动退居次要 */
        const dimP = i < STEPS.length - 1 ? ramp(f, fk + BEAT, fk + BEAT + 10, easeOutExpo) : 0;
        const scale = (0.90 + 0.10 * p) * (1 - 0.18 * dimP);
        const op = p * (1 - 0.56 * dimP);
        const numColor = mixHex("#2563eb", "#94a3b8", dimP);
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: CENTERS[i],
              top: ROW_Y,
              transform: `translate(-50%, -50%) translateY(${(1 - p) * 22}px) scale(${scale})`,
              opacity: op,
              filter: p > 0.995 ? undefined : `blur(${(1 - p) * 8}px)`,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              textAlign: "center",
              whiteSpace: "nowrap",
            }}
          >
            <div
              style={{
                fontFamily: FONT_EN,
                fontWeight: 600,
                fontSize: 22,
                letterSpacing: "0.2em",
                lineHeight: 1,
                color: numColor,
                marginBottom: 16,
              }}
            >
              {st.n}
            </div>
            <div
              style={{
                fontFamily: FONT_EN,
                fontWeight: 600,
                fontSize: 72,
                letterSpacing: "-0.012em",
                lineHeight: 1,
                color: "#0c0c0e",
              }}
            >
              {st.label}
            </div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

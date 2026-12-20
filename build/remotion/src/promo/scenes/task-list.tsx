import React from "react";
import { AbsoluteFill } from "remotion";
import { FONT_EN, easeOutExpo, ramp } from "../lib";

/**
 * Agent V4 自主规划任务列表：
 * 五步流程退场后（本地 288 帧 = 全局 23.6s）卡片浮现；
 * 24.0s 起踩拍每 0.4s 由模型自动“规划”出一项任务，共 5 项（对应五步）；
 * 25.8s 起状态切到 Executing，任务依次自动打勾完成，26.87s 状态变为 Done。
 */
const TASKS = [
  { step: "THINK", text: "Analyze the landing page requirements" },
  { step: "PLAN", text: "Plan layout, sections & content" },
  { step: "BUILD", text: "Build responsive page components" },
  { step: "REVIEW", text: "Review layout, copy & accessibility" },
  { step: "DELIVER", text: "Deliver preview & final assets" },
];

const CARD_IN = 288; // 全局 23.6s
const ITEM_FIRST = 300; // 全局 24.0s，第一项任务出现
const ITEM_BEAT = 12; // 每拍规划出一项
const EXEC_START = 354; // 全局 25.8s，开始逐项完成
const CHECK_STEP = 5; // 每项打勾间隔（帧）
const DONE_FRAME = EXEC_START + TASKS.length * CHECK_STEP + 2; // 状态变为 Done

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

const StatusChip: React.FC<{ f: number }> = ({ f }) => {
  const done = f >= DONE_FRAME;
  const label = done ? "Done" : f >= EXEC_START ? "Executing" : "Planning";
  /* 规划/执行中圆点呼吸，完成时静止 */
  const pulse = done ? 1 : 0.55 + 0.45 * (0.5 + 0.5 * Math.sin((f - CARD_IN) * 0.42));
  const pop = done ? ramp(f, DONE_FRAME, DONE_FRAME + 7, easeOutExpo) : 0;
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: 10,
        padding: "9px 18px",
        borderRadius: 999,
        background: "rgba(37,99,235,0.08)",
        border: "1px solid rgba(37,99,235,0.20)",
        color: "#2563eb",
        fontSize: 20,
        fontWeight: 600,
        letterSpacing: "0.02em",
        lineHeight: 1,
      }}
    >
      <span
        style={{
          width: 9 + 2 * pop,
          height: 9 + 2 * pop,
          borderRadius: 9,
          background: "#2563eb",
          opacity: pulse,
          display: "inline-block",
        }}
      />
      {label}
    </div>
  );
};

export const TaskList: React.FC<{ f: number }> = ({ f }) => {
  if (f < CARD_IN) return null;

  const cardP = ramp(f, CARD_IN, CARD_IN + 12, easeOutExpo);

  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <div
        style={{
          position: "absolute",
          left: 460,
          top: 286,
          width: 1000,
          boxSizing: "border-box",
          padding: "38px 54px 34px",
          borderRadius: 28,
          background: "rgba(255,255,255,0.84)",
          border: "1px solid rgba(15,23,42,0.08)",
          boxShadow: "0 28px 70px rgba(15,23,42,0.10), 0 2px 6px rgba(15,23,42,0.04)",
          opacity: cardP,
          transform: `translateY(${(1 - cardP) * 26}px) scale(${0.96 + 0.04 * cardP})`,
          transformOrigin: "50% 40%",
          fontFamily: FONT_EN,
        }}
      >
        {/* 卡片头部：标题 + 状态 */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "baseline", gap: 16 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span
                style={{ width: 10, height: 10, borderRadius: 5, background: "#2563eb", display: "inline-block" }}
              />
              <span
                style={{
                  fontSize: 22,
                  fontWeight: 700,
                  letterSpacing: "0.18em",
                  color: "#0f172a",
                }}
              >
                TASK LIST
              </span>
            </div>
            <span style={{ fontSize: 22, fontWeight: 500, color: "#94a3b8", letterSpacing: "-0.005em" }}>
              Autonomous plan
            </span>
          </div>
          <StatusChip f={f} />
        </div>

        <div style={{ height: 1, background: "rgba(15,23,42,0.08)", margin: "22px 0 10px" }} />

        {/* 任务条目 */}
        {TASKS.map((task, i) => {
          const fk = ITEM_FIRST + i * ITEM_BEAT;
          if (f < fk) return null;
          const age = f - fk;
          const p = ramp(age, 0, 9, easeOutExpo);
          const fd = EXEC_START + i * CHECK_STEP;
          const done = ramp(f, fd, fd + 7, easeOutExpo);
          const boxPop = 1 + 0.12 * Math.sin(Math.PI * Math.min(1, Math.max(0, age / 10)));
          const stepColor = mixHex("#8fa0bd", "#b6c1d4", done);
          return (
            <div
              key={i}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 24,
                height: 78,
                opacity: p,
                transform: `translateX(${(1 - p) * -20}px)`,
                filter: p > 0.995 ? undefined : `blur(${(1 - p) * 6}px)`,
              }}
            >
              {/* 复选框 */}
              <div
                style={{
                  width: 34,
                  height: 34,
                  borderRadius: 10,
                  position: "relative",
                  flexShrink: 0,
                  boxSizing: "border-box",
                  border: `2.5px solid ${mixHex("#cbd5e1", "#2563eb", done)}`,
                  background: `rgba(37,99,235,${0.92 * done})`,
                  transform: `scale(${(0.72 + 0.28 * p) * boxPop})`,
                }}
              >
                <svg
                  width={34}
                  height={34}
                  viewBox="0 0 34 34"
                  style={{ position: "absolute", left: -2.5, top: -2.5 }}
                >
                  <path
                    d="M 8.5 17.5 L 14.5 23.5 L 25.5 11"
                    fill="none"
                    stroke="#ffffff"
                    strokeWidth={3.4}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    pathLength={1}
                    strokeDasharray={1}
                    strokeDashoffset={1 - done}
                  />
                </svg>
              </div>

              {/* 任务描述 */}
              <div
                style={{
                  fontSize: 34,
                  fontWeight: 500,
                  letterSpacing: "-0.01em",
                  lineHeight: 1,
                  color: mixHex("#0c0c0e", "#9aa7bd", done),
                  whiteSpace: "nowrap",
                }}
              >
                {task.text}
              </div>

              {/* 对应阶段标签 */}
              <div
                style={{
                  marginLeft: "auto",
                  fontSize: 17,
                  fontWeight: 600,
                  letterSpacing: "0.16em",
                  color: stepColor,
                }}
              >
                {task.step}
              </div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

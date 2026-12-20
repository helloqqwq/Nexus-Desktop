import React from "react";
import { AbsoluteFill } from "remotion";
import { FONT_MONO, easeIn, easeOutExpo, ramp } from "../lib";

/* ------------------------------------------------------------------ */
/* Building projects 阶段的终端构建日志（f204–228，24 帧 = 2 拍）      */
/* 克制的小型终端卡片：绿色日志快速逐行输出，体现 Building projects = code */
/* 结束后面板淡出，Building projects 继续进入词云搜索。                */
/* ------------------------------------------------------------------ */

const CMD = "nexus build ./landing-page";
const LOGS = [
  { text: "compiling components", time: "0.4s" },
  { text: "bundling styles & assets", time: "0.9s" },
  { text: "running layout checks", time: "1.3s" },
  { text: "preview ready  localhost:3000", time: "1.6s" },
];
const LOG_STARTS = [8, 10, 12, 14] as const;

export const BuildLogStage: React.FC<{ f: number }> = ({ f }) => {
  const t = f - 204;
  if (t < 0 || t > 24) return null;

  const panelIn = ramp(t, 0, 4, easeOutExpo);
  const panelOut = ramp(t, 20, 24, easeIn);
  const op = panelIn * (1 - panelOut);
  const y = (1 - panelIn) * 16 - panelOut * 6;

  const typed = Math.min(CMD.length, Math.floor(Math.max(0, Math.min(1, (t - 1) / 6)) * CMD.length));
  const typingDone = t >= 7;
  const cursorOn = t >= 16 ? Math.floor(t / 3) % 2 === 0 : true;

  return (
    <AbsoluteFill style={{ alignItems: "center", pointerEvents: "none" }}>
      <div
        style={{
          position: "absolute",
          top: 636,
          width: 780,
          padding: "20px 28px 22px",
          borderRadius: 16,
          background: "linear-gradient(180deg, #10161f 0%, #0b1017 100%)",
          border: "1px solid rgba(255,255,255,0.08)",
          boxShadow: "0 22px 56px rgba(15,23,42,0.18), inset 0 1px 0 rgba(255,255,255,0.05)",
          opacity: op,
          transform: `translateY(${y}px)`,
          fontFamily: FONT_MONO,
          fontSize: 21,
          lineHeight: 1.6,
          letterSpacing: "-0.01em",
          color: "#dbe4f0",
          whiteSpace: "pre",
        }}
      >
        {/* 第 1 行：命令逐字打出 */}
        <div style={{ display: "flex", alignItems: "center", height: 34 }}>
          <span style={{ color: "#4ade80", marginRight: 12 }}>$</span>
          <span style={{ color: "#e8eef8" }}>{CMD.slice(0, typed)}</span>
          {(!typingDone || t < 8) && (
            <span
              style={{
                display: "inline-block",
                width: 11,
                height: 22,
                marginLeft: 6,
                borderRadius: 2,
                background: "#4ade80",
                opacity: cursorOn ? 1 : 0,
              }}
            />
          )}
        </div>

        {/* 绿色日志逐行输出 */}
        {LOGS.map((l, i) => {
          const st = LOG_STARTS[i];
          const p = ramp(t, st, st + 3, easeOutExpo);
          return (
            <div
              key={l.text}
              style={{
                display: "flex",
                alignItems: "center",
                height: 34,
                opacity: p,
                transform: `translateY(${(1 - p) * 6}px)`,
              }}
            >
              <span
                style={{
                  color: "#4ade80",
                  marginRight: 10,
                  display: "inline-block",
                  transform: `scale(${0.7 + 0.3 * p})`,
                }}
              >
                ✓
              </span>
              <span style={{ color: "#86efac" }}>{l.text}</span>
              <span style={{ flex: 1 }} />
              <span style={{ color: "#64748b", fontSize: 18 }}>{l.time}</span>
            </div>
          );
        })}

        {/* 末尾等待光标 */}
        <div style={{ display: "flex", alignItems: "center", height: 30 }}>
          <span style={{ color: "#4ade80", marginRight: 12, opacity: t >= 16 ? 1 : 0 }}>$</span>
          <span
            style={{
              display: "inline-block",
              width: 11,
              height: 22,
              borderRadius: 2,
              background: "#4ade80",
              opacity: t >= 16 && cursorOn ? 1 : 0,
            }}
          />
        </div>
      </div>
    </AbsoluteFill>
  );
};

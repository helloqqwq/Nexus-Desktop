import React, { useId } from "react";
import { AbsoluteFill, spring } from "remotion";
import { BASE_FPS, easeIn, easeOutExpo, ramp } from "../lib";
import { CIRCLE_CX, CIRCLE_CY, CIRCLE_R } from "./line-head-path";

/**
 * 接在 Agent V4 圆标之后：成圆后留一拍小节，对齐强拍在 17.2 / 18.0 / 18.8s（间隔 0.8s）让 3 圈轨道环从核心圆环的边缘向外长出来；
 * 每圈环上分布 3–4 个代表子 Agent 的图形，出现后沿各自环的轨迹绕着 Agent V4 旋转。
 * 每个环长出来时都带一组踩拍动画：由核心圆环向外生长 + 环身脉冲 + 蓝色光弧绕环一周 + 光环外扩 + 子 Agent 依次弹入。
 */
const RING_FIRST = 96; // 成圆（15.6s）后停一拍小节，对齐音乐强拍到 17.2s 才出现第 1 个环
const RING_BEAT = 24; // 三个环各自踩在音乐强拍上，环与环之间隔 0.8s：17.2 / 18.0 / 18.8s
const RINGS = [305, 402, 500]; // 半径（3 圈）
const RING_WIDTHS = [2.6, 2.2, 1.9];
const RING_OPACITY = [0.24, 0.18, 0.13];
const RING_DIRS: Array<1 | -1> = [1, -1, 1];
const RING_OMEGA = [1.6, 1.2, 0.95]; // 角速度（度/帧），线速度约统一 8px/帧
const RING_START_R = CIRCLE_R + 5; // 从核心圆环的外缘长出来（与核心圆相接）
const RING_GROW = 10; // 快速展开
const ORBIT_RAMP = 18; // 子 Agent 从静止加速到匀速
const TOKEN_R = 26;
const SWEEP_DUR = 16; // 蓝色光弧绕环一周的帧数
const TOKEN_START_DELAY = 1.0; // 环出现后子 Agent 开始弹出的延迟
const TOKEN_STAGGER = 1.5; // 同一环上子 Agent 依次弹入的间隔
const COLLAPSE_START = 180; // 本地 20.0s（全局 600 帧）：所有环开始收回核心
const COLLAPSE_DUR = 12; // 收回核心时长（20.0–20.4s）
const EMBLEM_HIDE_R = CIRCLE_R + 2.5; // 收进核心内部的部分被圆标遮住

type IconKind =
  | "code"
  | "search"
  | "spark"
  | "doc"
  | "chat"
  | "check"
  | "term"
  | "image"
  | "globe"
  | "bolt";

type Tok = { a0: number; color: string; icon: IconKind };

/* 3 圈：4 + 4 + 3 共 11 个子 Agent */
const RING_TOKENS: Tok[][] = [
  [
    { a0: 45, color: "#5b7be4", icon: "code" },
    { a0: 135, color: "#cf7bb0", icon: "chat" },
    { a0: 225, color: "#8a7be0", icon: "search" },
    { a0: 315, color: "#4b9aa8", icon: "check" },
  ],
  [
    { a0: 15, color: "#d276ae", icon: "spark" },
    { a0: 105, color: "#5f6fdc", icon: "doc" },
    { a0: 195, color: "#4f8fe6", icon: "globe" },
    { a0: 285, color: "#7e6fd8", icon: "term" },
  ],
  [
    { a0: 90, color: "#4fa3b0", icon: "image" },
    { a0: 210, color: "#d276ae", icon: "bolt" },
    { a0: 330, color: "#5b7be4", icon: "chat" },
  ],
];

/* 角位移：0 → 匀速的平滑加速（速度 smoothstep 过渡），解析积分 */
const orbitDist = (tt: number, omegaRad: number) => {
  if (tt <= 0) return 0;
  if (tt >= ORBIT_RAMP) return omegaRad * (tt - ORBIT_RAMP / 2);
  const x = tt / ORBIT_RAMP;
  return omegaRad * ORBIT_RAMP * (x * x * x - (x * x * x * x) / 2);
};

const ringRadiusAt = (k: number, tt: number) => {
  const p = ramp(tt, 0, RING_GROW, easeOutExpo);
  return RING_START_R + (RINGS[k] - RING_START_R) * p;
};

const Icon: React.FC<{ kind: IconKind; color: string }> = ({ kind, color }) => {
  const stroke = {
    stroke: color,
    strokeWidth: 2.6,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    fill: "none",
  };
  switch (kind) {
    case "code":
      return (
        <g {...stroke}>
          <path d="M -7 -5.5 L -12.5 0 L -7 5.5" />
          <path d="M 7 -5.5 L 12.5 0 L 7 5.5" />
          <path d="M 2.5 -8.5 L -2.5 8.5" />
        </g>
      );
    case "search":
      return (
        <g {...stroke}>
          <circle cx="-2" cy="-2" r="6.4" />
          <path d="M 3 3 L 9.5 9.5" />
        </g>
      );
    case "spark":
      return (
        <path
          d="M 0 -11.5 Q 1.6 -1.6 11.5 0 Q 1.6 1.6 0 11.5 Q -1.6 1.6 -11.5 0 Q -1.6 -1.6 0 -11.5 Z"
          fill={color}
        />
      );
    case "doc":
      return (
        <g {...stroke}>
          <path d="M -9 -6.5 H 9" />
          <path d="M -9 0 H 4.5" />
          <path d="M -9 6.5 H 7.5" />
        </g>
      );
    case "chat":
      return (
        <g {...stroke}>
          <path d="M -10 -7.5 H 10 V 5 H -2.5 L -7.5 10 V 5 H -10 Z" />
        </g>
      );
    case "check":
      return (
        <g {...stroke}>
          <path d="M -9 0.5 L -3 6.5 L 9.5 -6.5" />
        </g>
      );
    case "term":
      return (
        <g {...stroke}>
          <path d="M -10 -6 L -4.5 0 L -10 6" />
          <path d="M -1.5 6.5 H 10" />
        </g>
      );
    case "image":
      return (
        <g {...stroke}>
          <rect x="-10.5" y="-8" width="21" height="16" rx="3" />
          <circle cx="-4" cy="-2.5" r="1.7" fill={color} stroke="none" />
          <path d="M -8.5 5.5 L -2.5 0 L 1.5 3.8 L 4.5 1.5 L 8.5 5.5" />
        </g>
      );
    case "globe":
      return (
        <g {...stroke}>
          <circle r="9" />
          <ellipse rx="4" ry="9" />
          <path d="M -9 0 H 9" />
        </g>
      );
    case "bolt":
      return (
        <path
          d="M 3.5 -11.5 L -6.5 1 H -0.5 L -3 11.5 L 7 -1 H 1 Z"
          fill={color}
        />
      );
  }
};

/* 圆环上从 startAng（弧度）开始的圆弧路径 */
const arcPath = (r: number, startAng: number, sweepAng: number) => {
  const sx = CIRCLE_CX + r * Math.cos(startAng);
  const sy = CIRCLE_CY + r * Math.sin(startAng);
  const ex = CIRCLE_CX + r * Math.cos(startAng + sweepAng);
  const ey = CIRCLE_CY + r * Math.sin(startAng + sweepAng);
  const large = Math.abs(sweepAng) > Math.PI ? 1 : 0;
  const sweepFlag = sweepAng > 0 ? 1 : 0;
  return `M ${sx.toFixed(2)} ${sy.toFixed(2)} A ${r.toFixed(2)} ${r.toFixed(2)} 0 ${large} ${sweepFlag} ${ex.toFixed(2)} ${ey.toFixed(2)}`;
};

export const AgentOrbit: React.FC<{ f: number }> = ({ f }) => {
  const raw = useId();
  const uid = raw.replace(/[^a-zA-Z0-9]/g, "");
  const fps = BASE_FPS;

  if (f < RING_FIRST) return null;
  if (f >= COLLAPSE_START + COLLAPSE_DUR) return null;

  const maskId = `om${uid}`;
  const shadowId = `os${uid}`;
  /* 20.0s 起所有环与子 Agent 一起缩回核心，被圆标遮住吸收 */
  const collapse = ramp(f, COLLAPSE_START, COLLAPSE_START + COLLAPSE_DUR, easeIn);
  const collapseFade = 1 - ramp(f, COLLAPSE_START + 6, COLLAPSE_START + COLLAPSE_DUR, easeIn);

  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: "absolute" }}>
        <defs>
          <mask id={maskId}>
            <rect x="0" y="0" width="1920" height="1080" fill="#fff" />
            <circle cx={CIRCLE_CX} cy={CIRCLE_CY} r={EMBLEM_HIDE_R} fill="#000" />
          </mask>
          <filter id={shadowId} x="-60%" y="-60%" width="220%" height="220%">
            <feDropShadow dx="0" dy="3" stdDeviation="4" floodColor="#0f172a" floodOpacity="0.16" />
          </filter>
        </defs>

        <g mask={`url(#${maskId})`}>
          {RINGS.map((targetR, k) => {
            const fk = RING_FIRST + k * RING_BEAT;
            const tt = f - fk;
            if (tt < 0) return null;
            const rGrow = ringRadiusAt(k, tt);
            const r = rGrow * (1 - collapse);
            const dir = RING_DIRS[k];

            /* 环身：快速弹出 + 踩拍脉冲（变亮变粗后回落）；20.0s 起缩回核心 */
            const growOp = ramp(tt, 0, 3, easeOutExpo);
            const thump = Math.exp(-tt / 4.2);
            const ringOp = Math.min(0.72, growOp * RING_OPACITY[k] + 0.3 * thump * growOp) * collapseFade;
            const ringW = RING_WIDTHS[k] + 1.8 * thump;

            /* 蓝色光弧：出现瞬间沿环快速绕行一周 */
            const sweepP = tt / SWEEP_DUR;
            let sweep: React.ReactNode = null;
            if (sweepP < 1) {
              const sweepFade = Math.pow(1 - sweepP, 0.7);
              const rSweep = r;
              const headAng = -Math.PI / 2 + dir * Math.PI * 2 * sweepP;
              const arcAng = (dir * Math.PI * 2) / 5.5;
              const dArc = arcPath(rSweep, headAng - arcAng, arcAng);
              sweep = (
                <path
                  d={dArc}
                  fill="none"
                  stroke="#2563eb"
                  strokeWidth={4.6}
                  strokeLinecap="round"
                  opacity={0.85 * sweepFade}
                />
              );
            }

            /* 光环：踩拍瞬间向外扩散并淡出 */
            let halo: React.ReactNode = null;
            const haloP = tt / 14;
            if (haloP < 1) {
              const haloEase = 1 - Math.pow(1 - haloP, 3);
              halo = (
                <circle
                  cx={CIRCLE_CX}
                  cy={CIRCLE_CY}
                  r={targetR * (1 + 0.06 * haloEase)}
                  fill="none"
                  stroke="#2563eb"
                  strokeWidth={5 * (1 - haloP) + 1.2}
                  opacity={0.48 * Math.pow(1 - haloP, 1.6)}
                />
              );
            }

            return (
              <g key={k}>
                {halo}
                <circle
                  cx={CIRCLE_CX}
                  cy={CIRCLE_CY}
                  r={r}
                  fill="none"
                  stroke="#0f172a"
                  strokeOpacity={ringOp}
                  strokeWidth={ringW}
                />
                {sweep}
              </g>
            );
          })}

          {/* 子 Agent 图形：随所在环一起出现，依次弹入后沿环轨迹绕 Agent V4 旋转 */}
          {RING_TOKENS.map((tokens, k) =>
            tokens.map((tok, j) => {
              const fk = RING_FIRST + k * RING_BEAT;
              const tt = f - fk;
              const tStart = TOKEN_START_DELAY + j * TOKEN_STAGGER;
              const ts = tt - tStart;
              if (ts < 0) return null;
              const r = ringRadiusAt(k, tt) * (1 - collapse);
              const omegaRad = (RING_OMEGA[k] * Math.PI) / 180;
              const ang =
                ((tok.a0 + RING_DIRS[k] * ((orbitDist(tt, omegaRad) * 180) / Math.PI)) * Math.PI) / 180;
              const cx = CIRCLE_CX + r * Math.cos(ang);
              const cy = CIRCLE_CY + r * Math.sin(ang);
              const sc =
                spring({
                  frame: ts,
                  fps,
                  config: { damping: 10, mass: 0.45, stiffness: 220 },
                  durationInFrames: 16,
                }) *
                (1 - 0.5 * collapse);
              const op = ramp(ts, 0, 3, easeOutExpo) * collapseFade;
              return (
                <g key={`${k}-${j}`} transform={`translate(${cx.toFixed(2)} ${cy.toFixed(2)})`} opacity={op}>
                  <g transform={`scale(${Math.max(0, sc).toFixed(4)})`} filter={`url(#${shadowId})`}>
                    <circle r={TOKEN_R} fill="#ffffff" stroke={tok.color} strokeWidth={2.4} />
                    <Icon kind={tok.icon} color={tok.color} />
                  </g>
                </g>
              );
            }),
          )}
        </g>
      </svg>
    </AbsoluteFill>
  );
};

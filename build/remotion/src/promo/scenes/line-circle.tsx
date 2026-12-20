import React from "react";
import { AbsoluteFill, spring } from "remotion";
import { BASE_FPS, FONT_EN, LogoMark, SOFT_BG, easeIn, easeInOut, easeOutExpo, ramp, usePromoFrame } from "../lib";
import { AgentOrbit } from "./agent-orbit";
import { FiveSteps } from "./five-steps";
import { TaskList } from "./task-list";
import {
  CIRCLE_CX,
  CIRCLE_CY,
  CIRCLE_R,
  HEAD_S,
  LINE_LEN,
  LOCK_FRAME,
  PATH_DS,
  PATH_PTS,
  PATH_S_MIN,
} from "./line-head-path";

/**
 * 接在 build everything 转场之后的下一画面「线 → 圆 → Agent V4」：
 * 线头沿手绘轨迹前进：左侧匀速入场 → 向下拐弯 → 加速绕圆一整圈闭合成圆；
 * 线身是等长的尾迹，紧跟在线头后方（长度恒为 LINE_LEN = 2πR）。
 * 0–16 帧  水平入场（速度均匀）
 * 16–48 帧 向下拐弯并绕圆，速度逐渐加快，48 帧（15.6s 拍点）成圆锁定
 * 46 帧后  成圆瞬间：主圆弹性放大回弹 + 蓝色光环扩散；圆内浮出 Nexus 徽标与 “Agent V4”
 * 96 帧起  成圆后留一拍小节，踩强拍快速展开 3 圈轨道环（17.2/18.0/18.8s），每圈 3–4 个子 Agent 沿环绕 Agent V4 旋转
 * 180 帧   20.0s 整：所有圆环与子 Agent 收回核心里；194–208 帧 Agent V4 圆标缩小移到左上角
 * 216 帧起 踩拍介绍五步流程：Think / Plan / Build / Review / Deliver（21.2–22.8s）
 * 276–288 帧 五步流程退场；288 帧起（23.6s）浮现 TASK 列表：模型自主规划 5 项任务（24.0–25.6s），随后依次打勾完成（25.8–26.7s）
 * 396–408 帧 淡出（场景总长 408 帧，全局 14.0–27.6s），随后接白色电脑画面
 */
const POINT_COUNT = PATH_PTS.length / 2;
const STROKE = 10;

const pointAt = (k: number): [number, number] => {
  const i = Math.max(0, Math.min(POINT_COUNT - 1, k));
  const i0 = Math.floor(i);
  const i1 = Math.min(POINT_COUNT - 1, i0 + 1);
  const u = i - i0;
  return [
    PATH_PTS[i0 * 2] + (PATH_PTS[i1 * 2] - PATH_PTS[i0 * 2]) * u,
    PATH_PTS[i0 * 2 + 1] + (PATH_PTS[i1 * 2 + 1] - PATH_PTS[i0 * 2 + 1]) * u,
  ];
};

const Ripple: React.FC<{
  t: number;
  delay: number;
  dur: number;
  strength?: number;
  spread?: number;
}> = ({ t, delay, dur, strength = 0.5, spread = 0.42 }) => {
  const tt = t - delay;
  if (tt < 0 || tt > dur) return null;
  const p = tt / dur;
  const ease = 1 - Math.pow(1 - p, 3);
  return (
    <circle
      cx={CIRCLE_CX}
      cy={CIRCLE_CY}
      r={CIRCLE_R * (1.02 + spread * ease)}
      fill="none"
      stroke="#2563eb"
      strokeWidth={6 * (1 - p) + 1.5}
      opacity={strength * Math.pow(1 - p, 1.6)}
    />
  );
};

/* 三圈轨道环出现的拍点（对齐音乐强拍：17.2 / 18.0 / 18.8s，间隔 0.8s）：
   核心圆标在这些拍点上跟着节奏放大回弹，并向外扩散光环 */
const RING_BEATS = [96, 120, 144];
const ABSORB_BEAT = 192; // 20.4s 拍点：圆环被核心吸收完毕的一下轻微回弹
const MOVE_START = 194; // 20.47s 起：Agent V4 圆标缩小移向左上角
const MOVE_END = 208; // 20.93s 落位
const BADGE_X = 132;
const BADGE_Y = 128;
const BADGE_SCALE = 0.3;

export const LineCircle: React.FC = () => {
  const f = usePromoFrame();
  const fps = BASE_FPS;

  const fadeOut = ramp(f, 396, 408, easeIn);

  /* 线头沿路径的弧长位置（入场匀速 → 拐弯成圆加速） */
  const fi = Math.max(0, Math.min(LOCK_FRAME, f));
  const k0 = Math.floor(fi);
  const k1 = Math.min(LOCK_FRAME, k0 + 1);
  const fu = fi - k0;
  const sHead = HEAD_S[k0] + (HEAD_S[k1] - HEAD_S[k0]) * fu;
  const sTail = sHead - LINE_LEN;

  /* 截取路径上 [sTail, sHead] 这一段作为当前线段 */
  const idxStart = (sTail - PATH_S_MIN) / PATH_DS;
  const idxEnd = (sHead - PATH_S_MIN) / PATH_DS;
  let d = "";
  if (idxEnd > 0 && idxStart < POINT_COUNT - 1) {
    const start = Math.max(0, idxStart);
    const end = Math.min(POINT_COUNT - 1, idxEnd);
    const ps = pointAt(start);
    const pe = pointAt(end);
    const parts: string[] = [`M ${ps[0].toFixed(2)} ${ps[1].toFixed(2)}`];
    const jStart = Math.ceil(start);
    const jEnd = Math.floor(end);
    for (let j = jStart; j <= jEnd; j++) {
      parts.push(`L ${PATH_PTS[j * 2].toFixed(2)} ${PATH_PTS[j * 2 + 1].toFixed(2)}`);
    }
    parts.push(`L ${pe[0].toFixed(2)} ${pe[1].toFixed(2)}`);
    d = parts.join(" ");
  }

  /* 成圆瞬间（LOCK_FRAME）：主圆弹性放大回弹 + 向外扩散的光环 */
  const t = f - LOCK_FRAME;
  const formPop = t > 0 ? 0.16 * Math.exp(-t / 9) * Math.sin(t * 0.34) : 0;
  /* 三圈轨道环出现拍点：核心（圆标 + 徽标 + Agent V4）跟着节奏放大回弹 */
  const beatPop = RING_BEATS.reduce((acc, fk) => {
    const d = f - fk;
    if (d <= 0) return acc;
    return acc + 0.22 * Math.exp(-d / 5) * Math.sin((Math.PI * d) / 9);
  }, 0);
  const absorbPop =
    f > ABSORB_BEAT ? 0.11 * Math.exp(-(f - ABSORB_BEAT) / 5) * Math.sin((Math.PI * (f - ABSORB_BEAT)) / 9) : 0;
  const coreScale = 1 + formPop + beatPop + absorbPop;

  /* 20.0s 之后：核心圆标缩小并飞到左上角变成小徽章 */
  const moveP = ramp(f, MOVE_START, MOVE_END, easeInOut);
  const wrapperScale = 1 - (1 - BADGE_SCALE) * moveP;
  const tx = (BADGE_X - CIRCLE_CX) * moveP;
  const ty = (BADGE_Y - CIRCLE_CY) * moveP;
  const textFade = ramp(f, MOVE_START, MOVE_START + 9, easeIn); // 圆内文字淡出，改由角标文字承担
  const markBoost = 1 + 0.32 * moveP;
  const headP = ramp(f, 205, 215, easeOutExpo); // 左上角 "Agent V4" 文字（徽章基本落位后再出现）

  /* 圆内：Nexus 徽标 + Agent V4 */
  const markOp = ramp(f, 45, 51, easeOutExpo);
  const ringDraw = ramp(f, 46, 59, easeOutExpo);
  const dotPop = f >= 52 ? spring({ frame: f - 52, fps, config: { damping: 9, mass: 0.45, stiffness: 240 }, durationInFrames: 16 }) : 0;
  const markScale = 0.88 + 0.12 * ramp(f, 46, 57, easeOutExpo);
  const txtP = ramp(f, 50, 61, easeOutExpo);

  return (
    <AbsoluteFill style={{ background: SOFT_BG, overflow: "hidden", opacity: 1 - fadeOut }}>
      {/* 轨道环与子 Agent：在圆标后面一层（20.0s 收回核心） */}
      <AgentOrbit f={f} />

      {/* 核心圆标整组：20.47s 起缩小并移动到左上角 */}
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          width: 1920,
          height: 1080,
          transformOrigin: `${CIRCLE_CX}px ${CIRCLE_CY}px`,
          transform: `translate(${tx}px, ${ty}px) scale(${wrapperScale})`,
        }}
      >
      <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: "absolute" }}>
        <g
          transform={`translate(${CIRCLE_CX} ${CIRCLE_CY}) scale(${coreScale}) translate(${-CIRCLE_CX} ${-CIRCLE_CY})`}
        >
          {d && (
            <path
              d={d}
              fill="none"
              stroke="#0c0c0e"
              strokeWidth={STROKE}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}
        </g>
        {t > 0 && <Ripple t={t} delay={0} dur={20} />}
        {t > 0 && <Ripple t={t} delay={5} dur={24} />}
        {/* 每个环拍点上，核心也像成圆瞬间一样扩散光环 */}
        {RING_BEATS.map((fk) => {
          const tb = f - fk;
          if (tb <= 0) return null;
          return (
            <React.Fragment key={fk}>
              <Ripple t={tb} delay={0} dur={17} strength={0.42} spread={0.32} />
              <Ripple t={tb} delay={4} dur={21} strength={0.28} spread={0.38} />
            </React.Fragment>
          );
        })}
      </svg>

      {/* 圆内中心图案：Nexus 徽标 + Agent V4 */}
      <div
        style={{
          position: "absolute",
          left: CIRCLE_CX,
          top: CIRCLE_CY,
          transform: `translate(-50%, -50%) scale(${coreScale})`,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          pointerEvents: "none",
        }}
      >
        {/* 缩小成左上角徽章时，圆内文字淡出，徽标从“徽标+文字”组合的位置滑到圆环正中心 */}
        <div
          style={{
            opacity: markOp,
            transform: `translateY(${36 * moveP}px) scale(${markScale * markBoost})`,
          }}
        >
          <LogoMark
            size={140}
            color="#0c0c0e"
            accent="#2563eb"
            draw={ringDraw}
            dot={markOp}
            dotScale={Math.max(0, dotPop)}
            spin={Math.max(0, f - LOCK_FRAME) * 0.32}
            strokeWidth={8.2}
          />
        </div>
        <div
          style={{
            marginTop: 12,
            fontFamily: FONT_EN,
            fontWeight: 600,
            fontSize: 60,
            letterSpacing: "-0.012em",
            lineHeight: 1,
            whiteSpace: "nowrap",
            color: "#0c0c0e",
            opacity: txtP * (1 - textFade),
            transform: `translateY(${(1 - txtP) * 14}px)`,
            filter: txtP > 0.995 ? undefined : `blur(${(1 - txtP) * 8}px)`,
          }}
        >
          Agent <span style={{ color: "#2563eb" }}>V4</span>
        </div>
      </div>
      </div>

      {/* 左上角：小徽章旁的 Agent V4 标题 */}
      <div
        style={{
          position: "absolute",
          left: 238,
          top: BADGE_Y,
          transform: `translateY(-50%) translateX(${(1 - headP) * 14}px)`,
          opacity: headP,
          fontFamily: FONT_EN,
          fontWeight: 600,
          fontSize: 46,
          letterSpacing: "-0.012em",
          lineHeight: 1,
          color: "#0c0c0e",
          whiteSpace: "nowrap",
        }}
      >
        Agent <span style={{ color: "#2563eb" }}>V4</span>
      </div>

      {/* 五步流程介绍 */}
      <FiveSteps f={f} />

      {/* 模型自主规划的 TASK 列表 */}
      <TaskList f={f} />
    </AbsoluteFill>
  );
};

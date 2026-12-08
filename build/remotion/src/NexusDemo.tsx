import React from "react";
import {
  AbsoluteFill,
  Easing,
  OffthreadVideo,
  interpolate,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { DEMO } from "./demo-meta";
import { DEMO_EN } from "./demo-meta-en";

const ease = Easing.bezier(0.16, 1, 0.3, 1);
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

const C = {
  text: "#0f1115",
  text2: "#61666b",
  text3: "#adb2b8",
  accent: "#4176e6",
  bg: "#ffffff",
};

const FONT =
  '"Microsoft YaHei", "PingFang SC", "Segoe UI", system-ui, sans-serif';

const STRIP = 60;
const OUTRO = 76;

type Meta = { width: number; height: number; fps: number; frames: number };
type Caption = { from: number; to: number; text: string };

const Mark: React.FC<{ size: number }> = ({ size }) => (
  <span
    style={{
      position: "relative",
      width: size,
      height: size,
      borderRadius: "50%",
      border: `${Math.max(2, size * 0.07)}px solid ${C.text}`,
      display: "inline-block",
      boxSizing: "border-box",
    }}
  >
    <span
      style={{
        position: "absolute",
        right: -size * 0.04,
        bottom: -size * 0.02,
        width: size * 0.24,
        height: size * 0.24,
        borderRadius: "50%",
        background: C.accent,
        boxShadow: `0 0 0 ${Math.max(2, size * 0.06)}px ${C.bg}`,
      }}
    />
  </span>
);

const CaptionBar: React.FC<{
  frame: number;
  captions: Caption[];
  width: number;
  height: number;
  fps: number;
}> = ({ frame, captions, width, height, fps }) => (
  <div
    style={{
      position: "absolute",
      left: 0,
      top: height,
      width,
      height: STRIP,
      background: C.bg,
      borderTop: "1px solid rgba(16,24,40,0.07)",
      display: "flex",
      alignItems: "center",
      paddingLeft: 44,
      boxSizing: "border-box",
    }}
  >
    {captions.map((c) => {
      const f0 = Math.round(c.from * fps);
      const f1 = Math.round(c.to * fps);
      const a = Math.min(
        interpolate(frame, [f0, f0 + 9], [0, 1], { ...clamp, easing: ease }),
        interpolate(frame, [f1 - 9, f1], [1, 0], { ...clamp, easing: ease })
      );
      if (a <= 0) return null;
      return (
        <div
          key={c.text}
          style={{
            position: "absolute",
            left: 44,
            display: "flex",
            alignItems: "center",
            gap: 10,
            fontSize: 21,
            color: C.text2,
            letterSpacing: 0.3,
            opacity: a,
            translate: `0 ${(1 - a) * 6}px`,
          }}
        >
          <span
            style={{
              width: 7,
              height: 7,
              borderRadius: "50%",
              background: C.accent,
            }}
          />
          {c.text}
        </div>
      );
    })}
  </div>
);

const EndCard: React.FC<{
  frame: number;
  start: number;
  tagline: string;
  footnote: string;
}> = ({ frame, start, tagline, footnote }) => {
  const a = interpolate(frame, [start, start + 20], [0, 1], {
    ...clamp,
    easing: ease,
  });
  if (a <= 0) return null;
  return (
    <AbsoluteFill
      style={{
        background: C.bg,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: 30,
        opacity: a,
      }}
    >
      <div
        style={{
          opacity: interpolate(frame, [start + 2, start + 24], [0, 1], {
            ...clamp,
            easing: ease,
          }),
          translate: `0 ${interpolate(frame, [start + 2, start + 24], [16, 0], {
            ...clamp,
            easing: ease,
          })}px`,
        }}
      >
        <Mark size={92} />
      </div>
      <div
        style={{
          fontSize: 116,
          fontWeight: 700,
          letterSpacing: -2,
          lineHeight: 1,
          color: C.text,
          opacity: interpolate(frame, [start + 8, start + 30], [0, 1], {
            ...clamp,
            easing: ease,
          }),
          translate: `0 ${interpolate(frame, [start + 8, start + 30], [14, 0], {
            ...clamp,
            easing: ease,
          })}px`,
        }}
      >
        Nexus
      </div>
      <div
        style={{
          fontSize: 42,
          color: C.text2,
          letterSpacing: 2,
          opacity: interpolate(frame, [start + 16, start + 38], [0, 1], {
            ...clamp,
            easing: ease,
          }),
        }}
      >
        {tagline}
      </div>
      <div
        style={{
          fontSize: 24,
          color: C.text3,
          letterSpacing: 4,
          fontFamily: '"JetBrains Mono", Consolas, monospace',
          opacity: interpolate(frame, [start + 24, start + 46], [0, 1], {
            ...clamp,
            easing: ease,
          }),
        }}
      >
        {footnote}
      </div>
    </AbsoluteFill>
  );
};

const Demo: React.FC<{
  meta: Meta;
  video: string;
  captions: Caption[];
  tagline: string;
  footnote: string;
}> = ({ meta, video, captions, tagline, footnote }) => {
  const frame = useCurrentFrame();
  const fade = interpolate(frame, [0, 10], [0, 1], { ...clamp, easing: ease });
  const W = meta.width;
  const H = meta.height;

  return (
    <AbsoluteFill style={{ background: C.bg, fontFamily: FONT, overflow: "hidden" }}>
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          width: W,
          height: H,
          opacity: fade,
        }}
      >
        <OffthreadVideo
          src={staticFile(video)}
          muted
          style={{ width: "100%", height: "100%", objectFit: "cover" }}
        />
      </div>

      <CaptionBar
        frame={frame}
        captions={captions}
        width={W}
        height={H}
        fps={meta.fps}
      />
      <EndCard
        frame={frame}
        start={meta.frames - 6}
        tagline={tagline}
        footnote={footnote}
      />
    </AbsoluteFill>
  );
};

const ZH_CAPTIONS: Caption[] = [
  { from: 0.3, to: 3.3, text: "一句需求：统一 fetch 签名、跑测试、独立审查" },
  { from: 3.3, to: 3.9, text: "先规划，再动手" },
  { from: 3.9, to: 6.3, text: "声明计划，再拆成可勾选的待办" },
  { from: 6.3, to: 7.8, text: "搜索全部调用点，逐个改签名" },
  { from: 7.8, to: 9.3, text: "并行派发两个子代理：审查 + 查资料" },
  { from: 9.3, to: 11.0, text: "独立审查与测试一起过，阻塞项 0" },
  { from: 11.0, to: 13.5, text: "按需求逐条核对，改动一目了然" },
  { from: 13.5, to: 15.4, text: "Agent 循环 V4：会规划，也会独立审查" },
];

const EN_CAPTIONS: Caption[] = [
  { from: 0.3, to: 3.7, text: "One ask: unify fetch calls, green tests, independent review" },
  { from: 3.7, to: 4.2, text: "Plan first, then act" },
  { from: 4.2, to: 7.7, text: "Declare the plan, then split it into todos" },
  { from: 7.7, to: 9.2, text: "Find every call site, then update the signature" },
  { from: 9.2, to: 10.8, text: "Two sub-agents in parallel: review + docs check" },
  { from: 10.8, to: 12.4, text: "Review and tests pass with zero blockers" },
  { from: 12.4, to: 15.5, text: "Check every requirement, then deliver with a change summary" },
  { from: 15.5, to: 17.4, text: "Agent loop V4: plans ahead and reviews itself" },
];

export const NexusDemo: React.FC = () => (
  <Demo
    meta={DEMO}
    video="demo.mp4"
    captions={ZH_CAPTIONS}
    tagline="会规划，也会独立审查。"
    footnote="WINDOWS · AGENT LOOP V4 · LOCAL ENCRYPTION · MIT"
  />
);

export const NexusDemoEN: React.FC = () => (
  <Demo
    meta={DEMO_EN}
    video="demo-en.mp4"
    captions={EN_CAPTIONS}
    tagline="Plans ahead. Reviews itself."
    footnote="WINDOWS · AGENT LOOP V4 · LOCAL ENCRYPTION · MIT"
  />
);

export const durationOf = (meta: Meta) => meta.frames + OUTRO;

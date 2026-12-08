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
  { from: 13.5, to: 16.3, text: "另一个标签：模型电脑，模型专属的一次性沙箱" },
  { from: 16.3, to: 20.1, text: "独立桌面里跑命令、开浏览器、读界面树" },
  { from: 20.1, to: 24.0, text: "全过程实时可见，键鼠操作不抢宿主" },
  { from: 24.0, to: 25.9, text: "只导出需要的产物，关闭即清空" },
  { from: 25.9, to: 28.7, text: "插件系统：九个入口，点开就用" },
  { from: 28.7, to: 32.0, text: "用量与费用，按真实 Token 统计" },
  { from: 32.0, to: 35.1, text: "插件创作：说一句需求，生成可运行插件" },
  { from: 35.1, to: 38.25, text: "系统监控：CPU、内存、磁盘与网络" },
  { from: 38.25, to: 39.7, text: "便签、翻译、文件预览都可以是插件" },
  { from: 39.7, to: 41.6, text: "Nexus 0.4.0：Agent V4 + 插件 + 模型电脑" },
];

const EN_CAPTIONS: Caption[] = [
  { from: 0.3, to: 3.7, text: "One ask: unify fetch calls, green tests, independent review" },
  { from: 3.7, to: 4.2, text: "Plan first, then act" },
  { from: 4.2, to: 7.7, text: "Declare the plan, then split it into todos" },
  { from: 7.7, to: 9.2, text: "Find every call site, then update the signature" },
  { from: 9.2, to: 10.7, text: "Two sub-agents in parallel: review + docs check" },
  { from: 10.7, to: 12.4, text: "Review and tests pass with zero blockers" },
  { from: 12.4, to: 15.5, text: "Check every requirement, deliver a change summary" },
  { from: 15.5, to: 18.2, text: "Another tab: the model computer, a disposable sandbox" },
  { from: 18.2, to: 22.0, text: "Run commands, open a browser, inspect the UI tree — live" },
  { from: 22.0, to: 26.0, text: "No host mouse or keyboard capture; watch it all happen" },
  { from: 26.0, to: 27.8, text: "Export what you need; closing wipes the rest" },
  { from: 27.8, to: 30.6, text: "Plugin system: nine entries, open and use" },
  { from: 30.6, to: 34.0, text: "Usage and cost from real token counts" },
  { from: 34.0, to: 37.1, text: "Plugin Creator: one ask, a runnable plugin" },
  { from: 37.1, to: 40.2, text: "System Monitor: CPU, memory, disk, network" },
  { from: 40.2, to: 41.6, text: "Notes, translation, preview — all plugins" },
  { from: 41.6, to: 43.7, text: "Nexus 0.4.0: Agent V4 + plugins + model computer" },
];

export const NexusDemo: React.FC = () => (
  <Demo
    meta={DEMO}
    video="demo.mp4"
    captions={ZH_CAPTIONS}
    tagline="会规划、会审查，也有自己的电脑。"
    footnote="WINDOWS · AGENT LOOP V4 · PLUGINS · MODEL COMPUTER · MIT"
  />
);

export const NexusDemoEN: React.FC = () => (
  <Demo
    meta={DEMO_EN}
    video="demo-en.mp4"
    captions={EN_CAPTIONS}
    tagline="Plans, reviews, and has its own computer."
    footnote="WINDOWS · AGENT LOOP V4 · PLUGINS · MODEL COMPUTER · MIT"
  />
);

export const durationOf = (meta: Meta) => meta.frames + OUTRO;

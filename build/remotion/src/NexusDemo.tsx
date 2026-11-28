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
  { from: 0.3, to: 2.9, text: "插件系统：能力不再写死，可以自己长出来" },
  { from: 2.9, to: 4.35, text: "问一句「我装了哪些插件」，答案就在左上角的 + 里" },
  { from: 4.35, to: 5.4, text: "九个插件面板，点开就能用" },
  { from: 5.4, to: 8.1, text: "用量、费用与缓存命中，一眼看清" },
  { from: 8.1, to: 10.9, text: "插件创作：AI 按规范写文件，保存即热加载" },
  { from: 10.9, to: 13.4, text: "系统监控：CPU、内存、磁盘与进程实时刷新" },
  { from: 13.4, to: 15.8, text: "便签这类小工具，也可以做成插件" },
  { from: 15.8, to: 19.4, text: "多个插件同时运行，标签切换、窗口缩放" },
  { from: 19.4, to: 24, text: "插件文件夹或 ZIP 放进 Plugins，几秒内自动启用" },
];

const EN_CAPTIONS: Caption[] = [
  { from: 0.3, to: 2.6, text: "The plugin system: capabilities are no longer hard-coded" },
  { from: 2.6, to: 5.2, text: "Ask what plugins you have — they live under the + button" },
  { from: 5.2, to: 6.2, text: "Nine plugin panels, ready to open" },
  { from: 6.2, to: 9.0, text: "Usage, cost and cache hits at a glance" },
  { from: 9.0, to: 11.8, text: "Plugin Creator: the AI writes the files and hot-loads them" },
  { from: 11.8, to: 14.3, text: "System Monitor: CPU, memory, disk and processes live" },
  { from: 14.3, to: 16.8, text: "Even a small notes tool can be a plugin" },
  { from: 16.8, to: 20.4, text: "Run several plugins together; switch tabs, resize windows" },
  { from: 20.4, to: 25, text: "Drop a folder or ZIP into Plugins — it loads in seconds" },
];

export const NexusDemo: React.FC = () => (
  <Demo
    meta={DEMO}
    video="demo.mp4"
    captions={ZH_CAPTIONS}
    tagline="能力，可以自己长出来。"
    footnote="WINDOWS · PLUGIN SYSTEM · LOCAL ENCRYPTION · MIT"
  />
);

export const NexusDemoEN: React.FC = () => (
  <Demo
    meta={DEMO_EN}
    video="demo-en.mp4"
    captions={EN_CAPTIONS}
    tagline="Capabilities that grow."
    footnote="WINDOWS · PLUGIN SYSTEM · LOCAL ENCRYPTION · MIT"
  />
);

export const durationOf = (meta: Meta) => meta.frames + OUTRO;

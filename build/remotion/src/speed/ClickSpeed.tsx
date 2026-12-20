import React from "react";
import {
  AbsoluteFill,
  Easing,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Audio } from "@remotion/media";
import { SPEED } from "./data";

const FONT =
  "'Segoe UI Variable Display','Segoe UI','Microsoft YaHei UI','Microsoft YaHei',system-ui,sans-serif";
const MONO = "'Cascadia Mono','Consolas','SFMono-Regular',monospace";

const C = {
  bg: "#05070d",
  panel: "rgba(13,21,36,0.82)",
  panel2: "rgba(8,14,26,0.9)",
  border: "rgba(108,164,255,0.2)",
  text: "#eef5ff",
  muted: "#8194b2",
  accent: "#4ca3ff",
  cyan: "#6ce6ff",
  red: "#ff3b2f",
  green: "#3ce191",
  amber: "#ffb454",
};

const CLICKS = SPEED.clicks;

// 视频分段（60fps）
const FPS = 60;
const INTRO = 84;
const REAL_FRAMES = 540;
const SLOW_FRAMES = 372;
const OUTRO_FRAMES = 330;
const REAL_OFFSET = -0.55; // 首击前 0.55s 入场
const SLOW_T0 = 1.0; // 慢放区间：1.0s – 2.55s
const SLOW_RATE = 0.25;
const SLOW_T1 = 2.55;

export const CLICK_SPEED_DURATION =
  INTRO + REAL_FRAMES + SLOW_FRAMES + OUTRO_FRAMES;

const clamp = (v: number, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
const easeOut = (t: number) => 1 - Math.pow(1 - clamp(t), 3);
const easeInOut = (t: number) => {
  const x = clamp(t);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
};
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const pad2 = (n: number) => String(n).padStart(2, "0");

const formatTime = (sec: number) => {
  const s = Math.max(0, sec);
  const mm = Math.floor(s / 60);
  const ss = Math.floor(s % 60);
  const cs = Math.floor((s * 100) % 100);
  return `${pad2(mm)}:${pad2(ss)}.${pad2(cs)}`;
};

// 网格几何
const GRID_SIZE = 760;
const GRID_PAD = 18;
const GRID_GAP = 12;
const CELL = (GRID_SIZE - GRID_PAD * 2 - GRID_GAP * 4) / 5;

const cellRect = (cellNumber: number) => {
  const idx = cellNumber - 1;
  const row = Math.floor(idx / 5);
  const col = idx % 5;
  return {
    x: GRID_PAD + col * (CELL + GRID_GAP),
    y: GRID_PAD + row * (CELL + GRID_GAP),
    w: CELL,
    h: CELL,
  };
};
const cellCenter = (cellNumber: number) => {
  const r = cellRect(cellNumber);
  return { x: r.x + r.w / 2, y: r.y + r.h / 2 };
};

const activeCellAt = (t: number): number | null => {
  for (let i = 0; i < CLICKS.length; i++) {
    if (t < CLICKS[i].t) return CLICKS[i].cell;
  }
  // 最后一次命中后不再有新数据，尾部保留命中格直到淡出
  return CLICKS[CLICKS.length - 1].cell;
};

const hitCountAt = (t: number) => {
  let n = 0;
  for (const c of CLICKS) {
    if (c.t <= t + 0.0001) n += 1;
  }
  return n;
};

const lastHitAt = (t: number) => {
  let hit: (typeof CLICKS)[number] | null = null;
  for (const c of CLICKS) {
    if (c.t <= t + 0.0001) hit = c;
  }
  return hit;
};

const cursorAt = (t: number) => {
  const first = cellCenter(CLICKS[0].cell);
  if (t < CLICKS[0].t) {
    const writeStart = -0.52;
    const writeEnd = -0.10;
    const p = easeOut((t - writeStart) / (writeEnd - writeStart));
    return {
      x: lerp(GRID_SIZE + 34, first.x, p),
      y: lerp(GRID_SIZE + 26, first.y, p),
    };
  }
  for (let i = 1; i < CLICKS.length; i++) {
    const hit = CLICKS[i];
    if (t < hit.t) {
      const prev = cellCenter(CLICKS[i - 1].cell);
      const target = cellCenter(hit.cell);
      const travel = 0.155;
      const start = hit.t - travel;
      if (t < start) return prev;
      const p = easeInOut((t - start) / travel);
      return { x: lerp(prev.x, target.x, p), y: lerp(prev.y, target.y, p) };
    }
  }
  const last = cellCenter(CLICKS[CLICKS.length - 1].cell);
  return { x: last.x, y: last.y };
};

// 背景与通用面板
const Background: React.FC = () => (
  <AbsoluteFill
    style={{
      backgroundColor: C.bg,
      backgroundImage:
        "radial-gradient(1100px 760px at 27% 38%, rgba(28,72,140,0.38) 0%, rgba(8,14,26,0) 64%), " +
        "radial-gradient(900px 700px at 86% 68%, rgba(22,64,128,0.22) 0%, rgba(5,7,13,0) 68%), " +
        "linear-gradient(rgba(90,140,220,0.045) 1px, transparent 1px), " +
        "linear-gradient(90deg, rgba(90,140,220,0.045) 1px, transparent 1px)",
      backgroundSize: "auto, auto, 64px 64px, 64px 64px",
    }}
  />
);

const Header: React.FC<{ frame: number; opacity?: number }> = ({ frame, opacity = 1 }) => {
  const data = [
    "5×5 单亮格 · 首次命中起 60 秒",
    "真实 deepseek-flash 每步决策",
    "无 DOM/JS 亮格读取 · 无本地像素反射",
  ];
  return (
    <div
      style={{
        position: "absolute",
        left: 64,
        top: 30,
        right: 64,
        height: 56,
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        opacity,
        fontFamily: FONT,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
        <div
          style={{
            width: 34,
            height: 34,
            borderRadius: 10,
            background: `linear-gradient(135deg, ${C.accent}, #1b5fd8)`,
            boxShadow: "0 0 28px rgba(76,163,255,0.45)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            color: "#fff",
            fontWeight: 800,
            fontSize: 19,
            letterSpacing: -1,
          }}
        >
          N
        </div>
        <div style={{ display: "flex", alignItems: "baseline", gap: 12 }}>
          <span style={{ color: C.text, fontWeight: 800, fontSize: 24, letterSpacing: 3 }}>
            NEXUS
          </span>
          <span style={{ color: C.muted, fontWeight: 600, fontSize: 17, letterSpacing: 2.4 }}>
            COMPUTER USE · CLICK SPEED
          </span>
        </div>
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
        {data.map((text, i) => (
          <div
            key={text}
            style={{
              padding: "8px 14px",
              borderRadius: 999,
              border: `1px solid ${i === 0 ? "rgba(108,230,255,0.32)" : C.border}`,
              background: i === 0 ? "rgba(76,163,255,0.13)" : "rgba(12,20,34,0.72)",
              color: i === 0 ? C.cyan : "#a9bad4",
              fontSize: 14.5,
              fontWeight: i === 0 ? 700 : 550,
              opacity: interpolate(frame, [0, 18], [0, 1], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              }),
            }}
          >
            {text}
          </div>
        ))}
      </div>
    </div>
  );
};

const GridPanel: React.FC<{
  t: number;
  localFrame: number;
  slow: boolean;
}> = ({ t, localFrame, slow }) => {
  const active = activeCellAt(t);
  const cursor = cursorAt(t);
  const hits = hitCountAt(t);
  const ringLife = slow ? 0.5 : 0.28;

  // 最近一次点击的整体边缘泛光
  let flash = 0;
  for (const c of CLICKS) {
    if (t >= c.t && t - c.t < 0.2) {
      flash = Math.max(flash, 1 - (t - c.t) / 0.2);
    }
  }

  const ringEvents = CLICKS.filter((c) => t >= c.t && t - c.t <= ringLife);
  const cursorScale =
    flash > 0.55 ? 1 - 0.14 * ((flash - 0.55) / 0.45) : 1;

  const gridEntry = interpolate(localFrame, [0, 22], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });

  return (
    <div
      style={{
        position: "absolute",
        left: 72,
        top: 118,
        width: 800,
        height: 840,
        borderRadius: 28,
        background: C.panel,
        border: `1px solid ${C.border}`,
        boxShadow:
          "0 34px 90px rgba(0,0,0,0.5), inset 0 1px 0 rgba(255,255,255,0.05)",
        backdropFilter: "blur(10px)",
        opacity: gridEntry,
        translate: `0px ${(1 - gridEntry) * 18}px`,
      }}
    >
      <div
        style={{
          position: "absolute",
          left: 22,
          top: 18,
          right: 22,
          height: 30,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          fontFamily: FONT,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span
            style={{
              width: 9,
              height: 9,
              borderRadius: 99,
              background: C.red,
              boxShadow: `0 0 14px ${C.red}`,
              opacity: 0.65 + flash * 0.35,
            }}
          />
          <span style={{ color: "#b7c8e2", fontSize: 16.5, fontWeight: 650, letterSpacing: 0.8 }}>
            模型看到的画面
          </span>
        </div>
        <span
          style={{
            color: slow ? C.cyan : C.muted,
            fontSize: 14.5,
            fontFamily: slow ? FONT : MONO,
            fontWeight: slow ? 700 : 500,
            letterSpacing: slow ? 0.6 : 0,
          }}
        >
          {slow ? "0.25× 慢放 · 看清每一次移动与落点" : "160×160 JPEG 帧"}
        </span>
      </div>

      <div
        style={{
          position: "absolute",
          left: 20,
          top: 58,
          width: GRID_SIZE,
          height: GRID_SIZE,
          borderRadius: 22,
          background: "#080c14",
          border: `1px solid rgba(110,150,220,0.12)`,
          overflow: "hidden",
        }}
      >
        {/* 点击波纹 */}
        {ringEvents.map((c) => {
          const r = cellRect(c.cell);
          const p = (t - c.t) / ringLife;
          const scale = 1 + 0.55 * easeOut(p);
          const op = Math.max(0, 1 - p) * 0.9;
          return (
            <div
              key={`ring-${c.t}`}
              style={{
                position: "absolute",
                left: r.x,
                top: r.y,
                width: r.w,
                height: r.h,
                borderRadius: 18,
                border: `3px solid ${C.cyan}`,
                boxShadow: `0 0 28px rgba(108,230,255,0.55)`,
                opacity: op,
                scale,
              }}
            />
          );
        })}

        {Array.from({ length: 25 }).map((_, i) => {
          const cell = i + 1;
          const r = cellRect(cell);
          const on = active === cell;
          const clicked = CLICKS.some(
            (c) => c.cell === cell && t >= c.t && t - c.t < ringLife
          );
          let pop = 0;
          for (const c of CLICKS) {
            if (c.cell === cell && t >= c.t && t - c.t < 0.18) {
              pop = Math.max(pop, 1 - (t - c.t) / 0.18);
            }
          }
          return (
            <div
              key={cell}
              style={{
                position: "absolute",
                left: r.x,
                top: r.y,
                width: r.w,
                height: r.h,
                borderRadius: 16,
                background: on
                  ? "linear-gradient(145deg, #ff5348 0%, #ff2d20 52%, #e81b17 100%)"
                  : "linear-gradient(160deg, #172030 0%, #101725 100%)",
                border: on
                  ? "1px solid rgba(255,180,170,0.85)"
                  : "1px solid rgba(110,145,200,0.14)",
                boxShadow: on
                  ? `0 0 55px rgba(255,59,47,0.55), 0 0 120px rgba(255,59,47,0.22), inset 0 2px 0 rgba(255,255,255,0.22)`
                  : "inset 0 1px 0 rgba(255,255,255,0.025)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontFamily: FONT,
                fontSize: 56,
                fontWeight: 800,
                color: on ? "#ffffff" : "#64728a",
                textShadow: on ? "0 3px 14px rgba(120,0,0,0.35)" : "none",
                scale: on ? 1 + pop * 0.055 : clicked ? 0.985 : 1,
                opacity: on ? 1 : 0.88,
              }}
            >
              {cell}
            </div>
          );
        })}

        {/* 光标 */}
        <div
          style={{
            position: "absolute",
            left: cursor.x - 5,
            top: cursor.y - 4,
            width: 52,
            height: 52,
            pointerEvents: "none",
            scale: cursorScale,
            filter: "drop-shadow(0 5px 8px rgba(0,0,0,0.65))",
          }}
        >
          <svg viewBox="0 0 32 32" width="52" height="52">
            <path
              d="M5 3.5 26.5 15.4l-9.3 2.6-4.6 9.5L5 3.5Z"
              fill="#ffffff"
              stroke="#1769e0"
              strokeWidth="2.2"
              strokeLinejoin="round"
            />
          </svg>
        </div>

        {/* 命中红晕 */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            pointerEvents: "none",
            background:
              "radial-gradient(circle at 50% 50%, rgba(255,59,47,0.12), transparent 70%)",
            opacity: flash * 0.75,
          }}
        />
      </div>

      <div
        style={{
          position: "absolute",
          left: 22,
          bottom: 14,
          color: C.muted,
          fontFamily: FONT,
          fontSize: 14,
        }}
      >
        命中 {hits} / {SPEED.hits} · 光标由点击坐标回放
      </div>
    </div>
  );
};

const StatCard: React.FC<{
  label: string;
  value: string;
  unit?: string;
  sub?: string;
  accent?: string;
  width?: number | string;
  opacity?: number;
  translateY?: number;
  children?: React.ReactNode;
}> = ({
  label,
  value,
  unit,
  sub,
  accent = C.text,
  width = "100%",
  opacity = 1,
  translateY = 0,
  children,
}) => (
  <div
    style={{
      width,
      borderRadius: 22,
      padding: "20px 24px",
      background: C.panel2,
      border: `1px solid ${C.border}`,
      boxShadow: "inset 0 1px 0 rgba(255,255,255,0.04)",
      opacity,
      translate: `0px ${translateY}px`,
      fontFamily: FONT,
      boxSizing: "border-box",
    }}
  >
    <div
      style={{
        color: C.muted,
        fontSize: 15,
        fontWeight: 650,
        letterSpacing: 1.8,
      }}
    >
      {label}
    </div>
    <div style={{ display: "flex", alignItems: "baseline", gap: 10, marginTop: 2 }}>
      <span
        style={{
          color: accent,
          fontFamily: MONO,
          fontWeight: 800,
          fontSize: 74,
          lineHeight: 1.08,
          letterSpacing: -2,
          fontVariantNumeric: "tabular-nums",
        }}
      >
        {value}
      </span>
      {unit ? (
        <span style={{ color: "#9fb2ce", fontSize: 21, fontWeight: 650 }}>{unit}</span>
      ) : null}
    </div>
    {sub ? (
      <div style={{ color: C.muted, fontSize: 15, marginTop: 4 }}>{sub}</div>
    ) : null}
    {children}
  </div>
);

const HudPanel: React.FC<{
  t: number;
  localFrame: number;
  slow: boolean;
}> = ({ t, localFrame, slow }) => {
  const hits = hitCountAt(t);
  const last = lastHitAt(t);
  const elapsed = clamp(t, 0, SPEED.durationS);
  const entry = interpolate(localFrame, [4, 26], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const barFill = interpolate(localFrame, [10, 48], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const maxBar = 340;
  const barPct = (SPEED.ratePerMin / maxBar) * 100 * barFill;
  const targetPct = (257.6 / maxBar) * 100;
  const fastPct = (322 / maxBar) * 100;

  return (
    <div
      style={{
        position: "absolute",
        left: 920,
        top: 118,
        width: 928,
        height: 840,
        display: "flex",
        flexDirection: "column",
        gap: 16,
        opacity: entry,
        translate: `0px ${(1 - entry) * 16}px`,
      }}
    >
      <div style={{ display: "flex", gap: 16, height: 190 }}>
        <StatCard
          label="实时命中"
          value={String(hits).padStart(2, "0")}
          unit="/ 36"
          width={390}
          accent={C.text}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 12,
              marginTop: 8,
              fontFamily: MONO,
              fontSize: 18,
              color: C.cyan,
            }}
          >
            <span>{formatTime(elapsed)}</span>
            <span style={{ color: "#3d4b61" }}>|</span>
            <span style={{ color: C.muted, fontFamily: FONT, fontSize: 15.5 }}>
              {slow ? "慢放回放" : "实时演示"}
            </span>
          </div>
        </StatCard>
        <StatCard
          label="最近一次反应"
          value={last ? String(Math.round(last.r)) : "--"}
          unit="ms"
          width={522}
          accent={last && last.r <= 222.5 ? C.green : C.amber}
          sub={`平均 ${Math.round(SPEED.avgReactionMs)} ms · 最快 ${Math.round(
            SPEED.minReactionMs
          )} ms · 最慢 ${Math.round(SPEED.maxReactionMs)} ms`}
        />
      </div>

      <div
        style={{
          borderRadius: 22,
          padding: "20px 26px 22px",
          background: C.panel2,
          border: `1px solid ${C.border}`,
          boxShadow: "inset 0 1px 0 rgba(255,255,255,0.04)",
          fontFamily: FONT,
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end" }}>
          <div>
            <div style={{ color: C.muted, fontSize: 15, fontWeight: 650, letterSpacing: 1.8 }}>
              点击速度 · CLICKS PER MINUTE
            </div>
            <div style={{ display: "flex", alignItems: "baseline", gap: 14, marginTop: 2 }}>
              <span
                style={{
                  fontFamily: MONO,
                  fontSize: 122,
                  lineHeight: 0.98,
                  fontWeight: 800,
                  letterSpacing: -5,
                  color: C.text,
                  textShadow: "0 0 42px rgba(76,163,255,0.25)",
                  fontVariantNumeric: "tabular-nums",
                }}
              >
                {SPEED.ratePerMin.toFixed(1)}
              </span>
              <span style={{ color: "#9fb2ce", fontSize: 25, fontWeight: 650 }}>次 / 分钟</span>
            </div>
          </div>
          <div
            style={{
              padding: "10px 16px",
              borderRadius: 14,
              background: "rgba(60,225,145,0.1)",
              border: "1px solid rgba(60,225,145,0.28)",
              color: C.green,
              fontWeight: 750,
              fontSize: 19,
              lineHeight: 1.3,
              textAlign: "center",
            }}
          >
            准确率 {SPEED.accuracy.toFixed(0)}%
            <div style={{ fontSize: 14, color: "#8fd9b8", fontWeight: 550 }}>
              误点 {SPEED.misses} / 命中 {SPEED.hits}
            </div>
          </div>
        </div>

        <div style={{ position: "relative", marginTop: 22, height: 64 }}>
          <div
            style={{
              position: "absolute",
              left: 0,
              right: 0,
              top: 10,
              height: 16,
              borderRadius: 99,
              background: "rgba(90,120,170,0.18)",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                width: `${barPct}%`,
                height: "100%",
                borderRadius: 99,
                background: `linear-gradient(90deg, #2b6fe0 0%, ${C.accent} 55%, ${C.cyan} 100%)`,
                boxShadow: "0 0 22px rgba(108,230,255,0.5)",
              }}
            />
          </div>
          <div
            style={{
              position: "absolute",
              left: `${targetPct}%`,
              top: 1,
              height: 34,
              borderLeft: `2px dashed rgba(255,180,84,0.85)`,
            }}
          />
          <div
            style={{
              position: "absolute",
              left: `${targetPct}%`,
              top: 38,
              translate: "-50% 0",
              color: C.amber,
              fontSize: 12.5,
              fontWeight: 650,
              whiteSpace: "nowrap",
            }}
          >
            极速档 80% 目标 258
          </div>
          <div
            style={{
              position: "absolute",
              left: `${fastPct}%`,
              top: 1,
              height: 34,
              borderLeft: "2px solid rgba(160,185,220,0.55)",
            }}
          />
          <div
            style={{
              position: "absolute",
              left: `${fastPct}%`,
              top: -14,
              translate: "-100% 0",
              color: "#a9bad4",
              fontSize: 12.5,
              fontWeight: 600,
              whiteSpace: "nowrap",
            }}
          >
            Skydive 极速 322
          </div>
        </div>
      </div>

      <div style={{ display: "flex", gap: 16, flex: 1, minHeight: 0 }}>
        <div
          style={{
            flex: 1,
            borderRadius: 22,
            padding: "20px 24px",
            background: C.panel2,
            border: `1px solid ${C.border}`,
            fontFamily: FONT,
            display: "flex",
            flexDirection: "column",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ color: C.muted, fontSize: 15, fontWeight: 650, letterSpacing: 1.8 }}>
              逐次反应时间 / ms
            </span>
            <span style={{ color: C.muted, fontSize: 13.5 }}>
              每次点击实时记录
            </span>
          </div>
          <div
            style={{
              flex: 1,
              display: "flex",
              alignItems: "flex-end",
              gap: 5,
              marginTop: 18,
              height: 190,
              borderBottom: "1px solid rgba(110,150,210,0.18)",
              paddingBottom: 4,
            }}
          >
            {CLICKS.map((c, i) => {
              const shown = i < hits;
              const h = clamp((c.r - 140) / 190, 0.12, 1) * 100;
              const isLast = shown && i === hits - 1;
              return (
                <div
                  key={i}
                  style={{
                    flex: 1,
                    height: `${h}%`,
                    borderRadius: "4px 4px 2px 2px",
                    background: isLast
                      ? `linear-gradient(180deg, ${C.cyan}, #2b7fe6)`
                      : shown
                      ? "linear-gradient(180deg, rgba(76,163,255,0.9), rgba(44,100,190,0.7))"
                      : "rgba(70,95,135,0.14)",
                    boxShadow: isLast ? "0 0 18px rgba(108,230,255,0.55)" : "none",
                    opacity: shown ? 1 : 0.55,
                  }}
                />
              );
            })}
          </div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              color: C.muted,
              fontSize: 13,
              marginTop: 8,
              fontFamily: MONO,
            }}
          >
            <span>0</span>
            <span>{CLICKS.length} clicks</span>
            <span>max {Math.round(SPEED.maxReactionMs)} ms</span>
          </div>
        </div>

        <div style={{ width: 286, display: "flex", flexDirection: "column", gap: 16 }}>
          <StatCard
            label="平均步长"
            value={SPEED.avgReactionMs.toFixed(1)}
            unit="ms"
            accent={C.cyan}
            sub="帧等待 0.6ms + 点击 1–2ms"
          />
          <div
            style={{
              flex: 1,
              borderRadius: 22,
              padding: "18px 22px",
              background: C.panel2,
              border: `1px solid ${C.border}`,
              fontFamily: FONT,
              display: "flex",
              flexDirection: "column",
              justifyContent: "space-between",
            }}
          >
            <div style={{ color: C.muted, fontSize: 14.5, fontWeight: 650, letterSpacing: 1.6 }}>
              请求链路
            </div>
            <div>
              <div style={{ color: C.text, fontFamily: MONO, fontSize: 46, fontWeight: 800, lineHeight: 1 }}>
                {SPEED.hedge}×
              </div>
              <div style={{ color: C.muted, fontSize: 14, marginTop: 6 }}>
                同请求并行对冲 · {SPEED.pool} 条长连接
              </div>
            </div>
            <div style={{ color: "#93a6c2", fontSize: 13.5, lineHeight: 1.55 }}>
              流式首 token 即点击
              <br />
              deepseek-flash · thinking off
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const DemoPhase: React.FC<{ slow: boolean }> = ({ slow }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = slow
    ? SLOW_T0 + (frame / fps) * SLOW_RATE
    : REAL_OFFSET + frame / fps;
  const fadeIn = interpolate(frame, [0, 8], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const total = slow ? SLOW_FRAMES : REAL_FRAMES;
  const fadeOut = interpolate(frame, [total - 12, total], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return (
    <AbsoluteFill style={{ opacity: fadeIn * fadeOut }}>
      <Background />
      <Header frame={frame} />
      <GridPanel t={t} localFrame={frame} slow={slow} />
      <HudPanel t={t} localFrame={frame} slow={slow} />
      <div
        style={{
          position: "absolute",
          left: 72,
          bottom: 20,
          fontFamily: FONT,
          color: "#5d6e88",
          fontSize: 14,
          letterSpacing: 0.6,
        }}
      >
        模型每步只依据当前 JPEG 帧输出格号；点击经 CDP 真实输入管线（无头 Edge，不移动宿主光标）
      </div>
      <div
        style={{
          position: "absolute",
          right: 72,
          bottom: 20,
          fontFamily: MONO,
          color: "#5d6e88",
          fontSize: 14,
        }}
      >
        {slow ? `SLOW MOTION 0.25× · ${SLOW_T0.toFixed(2)}s–${SLOW_T1.toFixed(2)}s` : "REAL-TIME 1.00×"}
      </div>
    </AbsoluteFill>
  );
};

const Intro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const titleIn = spring({
    frame,
    fps,
    config: { damping: 200, mass: 0.8, stiffness: 120 },
  });
  const subIn = interpolate(frame, [18, 42], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const out = interpolate(frame, [INTRO - 12, INTRO], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <Background />
      {/* 装饰格 */}
      <div
        style={{
          position: "absolute",
          left: 1150,
          top: 210,
          width: 520,
          height: 520,
          opacity: 0.35 * titleIn,
          display: "grid",
          gridTemplateColumns: "repeat(5, 1fr)",
          gridTemplateRows: "repeat(5, 1fr)",
          gap: 10,
        }}
      >
        {Array.from({ length: 25 }).map((_, i) => (
          <div
            key={i}
            style={{
              borderRadius: 12,
              background: i === 17 ? "rgba(255,59,47,0.9)" : "rgba(70,105,160,0.14)",
              border: "1px solid rgba(110,150,210,0.14)",
            }}
          />
        ))}
      </div>
      <div
        style={{
          position: "absolute",
          left: 112,
          top: 300,
          fontFamily: FONT,
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 12,
            padding: "9px 16px",
            borderRadius: 999,
            border: `1px solid rgba(108,230,255,0.35)`,
            background: "rgba(76,163,255,0.13)",
            color: C.cyan,
            fontWeight: 700,
            fontSize: 19,
            letterSpacing: 2,
            opacity: subIn,
          }}
        >
          SKYDIVE 公平协议 · 真实模型实测
        </div>
        <div
          style={{
            marginTop: 26,
            color: C.text,
            fontWeight: 850,
            fontSize: 118,
            letterSpacing: -4,
            lineHeight: 1.04,
            opacity: titleIn,
            translate: `0px ${(1 - titleIn) * 34}px`,
          }}
        >
          点击速度实测
        </div>
        <div
          style={{
            marginTop: 20,
            color: "#b7c8e2",
            fontSize: 34,
            fontWeight: 550,
            opacity: subIn,
            translate: `0px ${(1 - subIn) * 18}px`,
          }}
        >
          5×5 单亮红格 · 每步模型独立识别并点击
        </div>
        <div
          style={{
            marginTop: 26,
            display: "flex",
            gap: 16,
            opacity: subIn,
          }}
        >
          {["真实 deepseek-flash", "24–48 路请求对冲", "100% 准确率"].map((x, i) => (
            <div
              key={x}
              style={{
                padding: "10px 18px",
                borderRadius: 12,
                background: "rgba(14,24,40,0.85)",
                border: `1px solid ${C.border}`,
                color: i === 2 ? C.green : "#b9cbe6",
                fontSize: 21,
                fontWeight: 650,
              }}
            >
              {x}
            </div>
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const Outro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const count = interpolate(frame, [0, 52], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const fadeIn = interpolate(frame, [0, 14], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const card1 = spring({ frame: frame - 10, fps, config: { damping: 200, mass: 0.8 } });
  const card2 = spring({ frame: frame - 18, fps, config: { damping: 200, mass: 0.8 } });
  const card3 = spring({ frame: frame - 26, fps, config: { damping: 200, mass: 0.8 } });
  const bar = interpolate(frame, [30, 78], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const rate = SPEED.ratePerMin * count;
  const pctOfFast = (SPEED.ratePerMin / 322) * 100;
  const outFade = interpolate(frame, [OUTRO_FRAMES - 14, OUTRO_FRAMES], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ opacity: fadeIn * outFade }}>
      <Background />
      <Header frame={frame} />
      <div
        style={{
          position: "absolute",
          left: 112,
          top: 168,
          width: 1696,
          fontFamily: FONT,
        }}
      >
        <div style={{ color: C.cyan, fontSize: 22, fontWeight: 700, letterSpacing: 4 }}>
          8 秒实测片段 · 36 次命中 · 0 误点
        </div>
        <div style={{ display: "flex", alignItems: "baseline", gap: 28, marginTop: 8 }}>
          <span
            style={{
              color: C.text,
              fontFamily: MONO,
              fontSize: 304,
              lineHeight: 0.92,
              fontWeight: 850,
              letterSpacing: -14,
              fontVariantNumeric: "tabular-nums",
              textShadow: "0 0 80px rgba(76,163,255,0.26)",
            }}
          >
            {rate.toFixed(1)}
          </span>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <span style={{ color: "#b7c8e2", fontSize: 56, fontWeight: 700 }}>次 / 分钟</span>
            <span
              style={{
                padding: "10px 18px",
                borderRadius: 12,
                background: "rgba(60,225,145,0.12)",
                border: "1px solid rgba(60,225,145,0.32)",
                color: C.green,
                fontSize: 26,
                fontWeight: 750,
              }}
            >
              准确率 {SPEED.accuracy.toFixed(0)}% · 误点 0
            </span>
          </div>
        </div>

        <div style={{ display: "flex", gap: 24, marginTop: 18 }}>
          {[
            { label: "平均反应", value: `${SPEED.avgReactionMs.toFixed(1)} ms`, color: C.cyan, s: card1 },
            {
              label: "最快 / 最慢",
              value: `${Math.round(SPEED.minReactionMs)} / ${Math.round(SPEED.maxReactionMs)} ms`,
              color: C.text,
              s: card2,
            },
            {
              label: "每次请求对冲",
              value: `${SPEED.hedge}× · ${SPEED.pool} 长连接`,
              color: C.text,
              s: card3,
            },
          ].map((it) => (
            <div
              key={it.label}
              style={{
                flex: 1,
                padding: "22px 26px",
                borderRadius: 20,
                background: C.panel2,
                border: `1px solid ${C.border}`,
                opacity: it.s,
                translate: `0px ${(1 - it.s) * 22}px`,
              }}
            >
              <div style={{ color: C.muted, fontSize: 18, fontWeight: 650, letterSpacing: 1.5 }}>
                {it.label}
              </div>
              <div style={{ color: it.color, fontFamily: MONO, fontSize: 42, fontWeight: 800, marginTop: 4 }}>
                {it.value}
              </div>
            </div>
          ))}
        </div>

        {/* 对比条 */}
        <div
          style={{
            marginTop: 34,
            padding: "26px 30px",
            borderRadius: 22,
            background: C.panel,
            border: `1px solid ${C.border}`,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
            <span style={{ color: C.text, fontSize: 28, fontWeight: 750 }}>
              相对 Skydive 极速版 322 次/分钟
            </span>
            <span style={{ color: C.cyan, fontFamily: MONO, fontSize: 34, fontWeight: 800 }}>
              { (pctOfFast * bar).toFixed(1) }%
            </span>
          </div>
          <div style={{ position: "relative", height: 30, marginTop: 18 }}>
            <div
              style={{
                position: "absolute",
                inset: 0,
                borderRadius: 99,
                background: "rgba(90,120,170,0.18)",
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  width: `${pctOfFast * bar}%`,
                  height: "100%",
                  borderRadius: 99,
                  background: `linear-gradient(90deg, #2b6fe0, ${C.accent} 60%, ${C.cyan})`,
                  boxShadow: "0 0 24px rgba(108,230,255,0.45)",
                }}
              />
            </div>
            <div
              style={{
                position: "absolute",
                left: "80%",
                top: -8,
                bottom: -8,
                borderLeft: `2px dashed ${C.amber}`,
              }}
            />
            <div
              style={{
                position: "absolute",
                left: "80%",
                top: 38,
                translate: "-50% 0",
                color: C.amber,
                fontSize: 16,
                fontWeight: 650,
                whiteSpace: "nowrap",
              }}
            >
              80% 目标 · 258 次/分钟
            </div>
          </div>
          <div style={{ color: C.muted, fontSize: 18, marginTop: 34 }}>
            60 秒完整实测：<span style={{ color: C.text, fontWeight: 700 }}>287.9 次/分钟</span> · 平均{" "}
            <span style={{ color: C.text, fontWeight: 700 }}>208.7 ms</span> · 准确率{" "}
            <span style={{ color: C.text, fontWeight: 700 }}>100%</span>（达到极速版约 89.4% / 85.3%）
          </div>
        </div>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginTop: 26,
            color: "#6d7f9a",
            fontSize: 17,
          }}
        >
          <span>
            模型每步只看当前 JPEG 帧自行判断 · 不读取 DOM/JS 亮格状态 · 无本地像素反射
          </span>
          <span style={{ fontFamily: MONO, letterSpacing: 1.5 }}>NEXUS · COMPUTER USE · 0.5.0</span>
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const ClickSpeed: React.FC = () => {
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      <Audio src={staticFile("speed/clicks.wav")} volume={0.65} />
      <Sequence from={0} durationInFrames={INTRO} name="Intro">
        <Intro />
      </Sequence>
      <Sequence from={INTRO} durationInFrames={REAL_FRAMES} name="Real-time">
        <DemoPhase slow={false} />
      </Sequence>
      <Sequence
        from={INTRO + REAL_FRAMES}
        durationInFrames={SLOW_FRAMES}
        name="Slow-motion"
      >
        <DemoPhase slow={true} />
      </Sequence>
      <Sequence
        from={INTRO + REAL_FRAMES + SLOW_FRAMES}
        durationInFrames={OUTRO_FRAMES}
        name="Outro"
      >
        <Outro />
      </Sequence>
    </AbsoluteFill>
  );
};

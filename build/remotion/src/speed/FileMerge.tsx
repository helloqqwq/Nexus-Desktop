import React from "react";
import {
  AbsoluteFill,
  Easing,
  Sequence,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { FILE_RUN } from "./file-data";

const FONT =
  "'Segoe UI Variable Display','Segoe UI','Microsoft YaHei UI','Microsoft YaHei',system-ui,sans-serif";
const MONO = "'Cascadia Mono','Consolas','SFMono-Regular',monospace";
const C = {
  bg: "#05070d",
  panel: "rgba(13,21,36,0.84)",
  panel2: "rgba(8,14,26,0.92)",
  border: "rgba(108,164,255,0.2)",
  text: "#eef5ff",
  muted: "#8194b2",
  accent: "#4ca3ff",
  cyan: "#6ce6ff",
  green: "#3ce191",
};

const clamp = (v: number, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
const easeInOut = (t: number) => {
  const x = clamp(t);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
};
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

const FILES: string[] = [];
for (let q = 1; q <= 3; q++) {
  for (let i = 1; i <= 4; i++) {
    FILES.push(`HT_Q${q}_0${i}.txt`);
    FILES.push(`FP_Q${q}_0${i}.txt`);
  }
}
for (let i = 1; i <= 4; i++) FILES.push(`BG_0${i}.txt`);
for (let i = 1; i <= 4; i++) FILES.push(`SJ_0${i}.txt`);
for (let i = 1; i <= 4; i++) FILES.push(`IMG_0${i}.jpg`);
for (let i = 1; i <= 4; i++) FILES.push(`MISC_0${i}.txt`);

type TreeRow = { label: string; level: number; dest?: string };
const TREE: TreeRow[] = [
  { label: "归档", level: 0 },
  { label: "2026", level: 1 },
  { label: "Q1", level: 2 },
  { label: "合同", level: 3, dest: "归档 / 2026 / Q1 / 合同" },
  { label: "发票", level: 3, dest: "归档 / 2026 / Q1 / 发票" },
  { label: "Q2", level: 2 },
  { label: "合同", level: 3, dest: "归档 / 2026 / Q2 / 合同" },
  { label: "发票", level: 3, dest: "归档 / 2026 / Q2 / 发票" },
  { label: "Q3", level: 2 },
  { label: "合同", level: 3, dest: "归档 / 2026 / Q3 / 合同" },
  { label: "发票", level: 3, dest: "归档 / 2026 / Q3 / 发票" },
  { label: "内部", level: 0 },
  { label: "报告", level: 1, dest: "内部 / 报告" },
  { label: "设计", level: 1, dest: "内部 / 设计" },
  { label: "个人", level: 0 },
  { label: "照片", level: 1, dest: "个人 / 照片" },
  { label: "待归档", level: 0 },
  { label: "其他", level: 1, dest: "待归档 / 其他" },
];

const LEFT = { x: 64, y: 126, w: 770, h: 830 };
const RIGHT = { x: 866, y: 126, w: 990, h: 830 };
const FILE_GRID = { x: LEFT.x + 26, y: LEFT.y + 100, w: LEFT.w - 52, rowH: 35 };
const CHIP_W = (FILE_GRID.w - 14) / 2;
const CHIP_H = 28;
const TREE_TOP = RIGHT.y + 86;
const TREE_ROW_H = 31;

const fileCenter = (name: string) => {
  const idx = Math.max(0, FILES.indexOf(name));
  const col = idx % 2;
  const row = Math.floor(idx / 2);
  return {
    x: FILE_GRID.x + col * (CHIP_W + 14) + CHIP_W / 2,
    y: FILE_GRID.y + row * FILE_GRID.rowH + CHIP_H / 2,
  };
};
const folderCenter = (dest: string) => {
  const idx = TREE.findIndex((r) => r.dest === dest);
  const row = TREE[idx] || { level: 1 };
  return {
    x: RIGHT.x + 96 + row.level * 28 + 170,
    y: TREE_TOP + idx * TREE_ROW_H + TREE_ROW_H / 2 - 2,
  };
};

type Ev = { t: number; kind: "select" | "move"; dest: string; file?: string };
const EVENTS: Ev[] = [
  ...FILE_RUN.selects.map((s) => ({ t: s.t, kind: "select" as const, dest: s.dest })),
  ...FILE_RUN.moves.map((m) => ({
    t: m.t, kind: "move" as const, dest: m.dest, file: m.file,
  })),
].sort((a, b) => a.t - b.t);

const eventTarget = (ev: Ev) =>
  ev.kind === "select" ? folderCenter(ev.dest) : fileCenter(ev.file || FILES[0]);

const INTRO = 72;
const MAIN = Math.ceil(FILE_RUN.elapsedS * 60); // 1× 真实时长 53.93s
const OUTRO = 270;
export const FILE_MERGE_DURATION = INTRO + MAIN + OUTRO;

const formatTime = (t: number) => {
  const s = Math.max(0, t);
  const mm = Math.floor(s / 60);
  const ss = Math.floor(s % 60);
  const cs = Math.floor((s * 100) % 100);
  return `${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}.${String(cs).padStart(2, "0")}`;
};

const Background: React.FC = () => (
  <AbsoluteFill
    style={{
      backgroundColor: C.bg,
      backgroundImage:
        "radial-gradient(1100px 760px at 25% 35%, rgba(28,72,140,0.36) 0%, rgba(8,14,26,0) 64%), " +
        "radial-gradient(900px 680px at 88% 65%, rgba(20,74,118,0.25) 0%, rgba(5,7,13,0) 68%), " +
        "linear-gradient(rgba(90,140,220,0.045) 1px, transparent 1px), " +
        "linear-gradient(90deg, rgba(90,140,220,0.045) 1px, transparent 1px)",
      backgroundSize: "auto, auto, 64px 64px, 64px 64px",
    }}
  />
);

const Header: React.FC = () => (
  <div
    style={{
      position: "absolute", left: 64, top: 30, right: 64, height: 56,
      display: "flex", alignItems: "center", justifyContent: "space-between",
      fontFamily: FONT,
    }}
  >
    <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
      <div
        style={{
          width: 34, height: 34, borderRadius: 10,
          background: `linear-gradient(135deg, ${C.accent}, #1b5fd8)`,
          boxShadow: "0 0 28px rgba(76,163,255,0.45)",
          display: "flex", alignItems: "center", justifyContent: "center",
          color: "#fff", fontWeight: 800, fontSize: 19,
        }}
      >
        N
      </div>
      <div style={{ display: "flex", alignItems: "baseline", gap: 12 }}>
        <span style={{ color: C.text, fontWeight: 800, fontSize: 24, letterSpacing: 3 }}>NEXUS</span>
        <span style={{ color: C.muted, fontWeight: 600, fontSize: 17, letterSpacing: 2.2 }}>
          COMPUTER USE · FILE MERGE
        </span>
      </div>
    </div>
    <div style={{ display: "flex", gap: 12 }}>
      {["树状检索 · 目标树", "并列批量点击 · click_many", "1× 实时 · 无时间压缩"].map((t, i) => (
        <div
          key={t}
          style={{
            padding: "8px 14px", borderRadius: 999,
            border: `1px solid ${i === 2 ? "rgba(60,225,145,0.35)" : i === 0 ? "rgba(108,230,255,0.32)" : C.border}`,
            background: i === 2 ? "rgba(60,225,145,0.1)" : i === 0 ? "rgba(76,163,255,0.13)" : "rgba(12,20,34,0.72)",
            color: i === 2 ? C.green : i === 0 ? C.cyan : "#a9bad4",
            fontSize: 14.5, fontWeight: i <= 1 ? 700 : 650,
          }}
        >
          {t}
        </div>
      ))}
    </div>
  </div>
);

const MainPhase: React.FC = () => {
  const frame = useCurrentFrame();
  const t = frame / 60;
  const fadeIn = interpolate(frame, [0, 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fadeOut = interpolate(frame, [MAIN - 14, MAIN], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  const movedByFile = new Map<string, number>();
  for (const ev of EVENTS) {
    if (ev.kind === "move" && ev.file) movedByFile.set(ev.file, ev.t);
  }
  let movedCount = 0;
  const counts: Record<string, number> = {};
  FILES.forEach((f) => {
    const mt = movedByFile.get(f);
    if (mt !== undefined && t >= mt) movedCount += 1;
  });
  for (const ev of EVENTS) {
    if (ev.kind === "move" && t >= ev.t) counts[ev.dest] = (counts[ev.dest] || 0) + 1;
  }
  let selectedDest: string | null = null;
  for (const ev of EVENTS) {
    if (ev.kind === "select" && t >= ev.t) selectedDest = ev.dest;
  }

  // 光标：在实际点击前 0.18s 移动到目标并落点（点击时刻与实测一致）
  let cursor = { x: 250, y: 982 };
  for (let i = 0; i < EVENTS.length; i++) {
    const ev = EVENTS[i];
    if (t < ev.t - 0.18) continue;
    const target = eventTarget(ev);
    const prev = i === 0 ? { x: 250, y: 982 } : eventTarget(EVENTS[i - 1]);
    if (t < ev.t) {
      const p = easeInOut((t - (ev.t - 0.18)) / 0.18);
      cursor = { x: lerp(prev.x, target.x, p), y: lerp(prev.y, target.y, p) };
    } else {
      cursor = target;
    }
    if (t < ev.t) break;
  }

  const rings: { x: number; y: number; p: number; color: string }[] = [];
  for (const ev of EVENTS) {
    if (t >= ev.t && t - ev.t < 0.22) {
      const pos = eventTarget(ev);
      rings.push({ x: pos.x, y: pos.y, p: (t - ev.t) / 0.22, color: ev.kind === "select" ? C.cyan : C.cyan });
    }
  }

  const nextEv = EVENTS.find((e) => e.t > t + 1.0e-6);
  const thinking = nextEv ? nextEv.t - t > 0.8 : true;

  return (
    <AbsoluteFill style={{ opacity: fadeIn * fadeOut }}>
      <Background />
      <Header />

      {/* 左：收件箱 */}
      <div
        style={{
          position: "absolute", left: LEFT.x, top: LEFT.y, width: LEFT.w, height: LEFT.h,
          borderRadius: 26, background: C.panel, border: `1px solid ${C.border}`,
          boxShadow: "0 30px 80px rgba(0,0,0,0.46)", fontFamily: FONT,
        }}
      >
        <div
          style={{
            position: "absolute", left: 26, top: 22, right: 26,
            display: "flex", alignItems: "baseline", justifyContent: "space-between",
          }}
        >
          <div>
            <div style={{ color: C.text, fontSize: 24, fontWeight: 760 }}>
              收件箱 <span style={{ color: C.cyan, fontFamily: MONO }}>({40 - movedCount})</span>
            </div>
            <div style={{ color: C.muted, fontSize: 14, marginTop: 4 }}>
              原生页面 40 个文件 · 树状目标 10 个 · 40/40 正确
            </div>
          </div>
          <div style={{ textAlign: "right" }}>
            <div style={{ color: C.muted, fontSize: 13.5, letterSpacing: 1.4 }}>已归并</div>
            <div style={{ color: C.text, fontFamily: MONO, fontSize: 42, fontWeight: 800, lineHeight: 1 }}>
              {movedCount}
              <span style={{ color: C.muted, fontSize: 22, fontWeight: 600 }}> / 40</span>
            </div>
          </div>
        </div>

        {FILES.map((name) => {
          const idx = FILES.indexOf(name);
          const col = idx % 2;
          const row = Math.floor(idx / 2);
          const moveT = movedByFile.get(name);
          const moved = moveT !== undefined && t >= moveT;
          const hit = moveT !== undefined && t >= moveT && t < moveT + 0.16;
          return (
            <div
              key={name}
              style={{
                position: "absolute",
                left: 26 + col * (CHIP_W + 14),
                top: 100 + row * FILE_GRID.rowH,
                width: CHIP_W, height: CHIP_H, borderRadius: 7,
                background: moved ? "rgba(60,225,145,0.08)" : hit ? "rgba(76,163,255,0.28)" : "#101927",
                border: `1px solid ${moved ? "rgba(60,225,145,0.32)" : hit ? C.cyan : "#22334b"}`,
                color: moved ? "#6f8f86" : hit ? "#ffffff" : "#c7d8ef",
                fontFamily: MONO, fontSize: 13.5,
                display: "flex", alignItems: "center", justifyContent: "space-between",
                padding: "0 10px", boxSizing: "border-box",
                textDecoration: moved ? "line-through" : "none",
                opacity: moved ? 0.62 : 1,
                boxShadow: hit ? "0 0 16px rgba(108,230,255,0.35)" : "none",
              }}
            >
              <span>{name}</span>
              {moved ? <span style={{ color: C.green, fontFamily: FONT }}>✓</span> : null}
            </div>
          );
        })}
      </div>

      {/* 右：目标文件夹树 */}
      <div
        style={{
          position: "absolute", left: RIGHT.x, top: RIGHT.y, width: RIGHT.w, height: RIGHT.h,
          borderRadius: 26, background: C.panel, border: `1px solid ${C.border}`,
          boxShadow: "0 30px 80px rgba(0,0,0,0.46)", fontFamily: FONT,
        }}
      >
        <div
          style={{
            position: "absolute", left: 28, top: 22, right: 28,
            display: "flex", alignItems: "center", justifyContent: "space-between",
          }}
        >
          <div>
            <div style={{ color: C.text, fontSize: 24, fontWeight: 760 }}>目标文件夹树</div>
            <div style={{ color: C.muted, fontSize: 14, marginTop: 4 }}>
              选中目标文件夹 → 并列批量点击 4 个文件
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            {thinking ? (
              <div
                style={{
                  display: "flex", alignItems: "center", gap: 8,
                  color: C.cyan, fontSize: 16, fontWeight: 650,
                  opacity: 0.55 + 0.45 * Math.abs(Math.sin(t * 2.2)),
                }}
              >
                <span style={{ width: 9, height: 9, borderRadius: 99, background: C.cyan, boxShadow: `0 0 12px ${C.cyan}` }} />
                模型思考 / 读取页面
              </div>
            ) : null}
            <div
              style={{
                padding: "8px 14px", borderRadius: 12,
                background: "rgba(60,225,145,0.1)", border: "1px solid rgba(60,225,145,0.3)",
                color: C.green, fontSize: 16, fontWeight: 700, fontFamily: MONO,
              }}
            >
              {formatTime(t)} / {formatTime(FILE_RUN.elapsedS)}
            </div>
          </div>
        </div>

        {TREE.map((row, idx) => {
          const isFolder = !!row.dest;
          const selected = isFolder && row.dest === selectedDest;
          const count = isFolder ? counts[row.dest!] || 0 : 0;
          const flash =
            isFolder &&
            EVENTS.some(
              (ev) => ev.kind === "move" && ev.dest === row.dest && t >= ev.t && t < ev.t + 0.25
            );
          return (
            <div
              key={`${idx}-${row.label}`}
              style={{
                position: "absolute",
                left: 28 + row.level * 28,
                top: 86 + idx * TREE_ROW_H,
                height: TREE_ROW_H - 3,
                display: "flex", alignItems: "center",
                color: isFolder ? "#d8e7fa" : row.level === 0 ? "#9db3d2" : "#7f94b3",
                fontSize: isFolder ? 15.5 : 15,
                fontWeight: isFolder ? 650 : 600,
              }}
            >
              {isFolder ? (
                <div
                  style={{
                    display: "flex", alignItems: "center", gap: 8,
                    padding: "3px 12px", borderRadius: 8,
                    background: selected ? "rgba(76,163,255,0.2)" : flash ? "rgba(60,225,145,0.13)" : "#101927",
                    border: `1px solid ${selected ? C.cyan : flash ? "rgba(60,225,145,0.45)" : "#22334b"}`,
                    boxShadow: selected ? "0 0 20px rgba(108,230,255,0.25)" : "none",
                  }}
                >
                  <span>{row.label}</span>
                  <span style={{ color: selected ? C.cyan : flash ? C.green : C.muted, fontFamily: MONO, fontSize: 14.5 }}>
                    ({count})
                  </span>
                </div>
              ) : (
                <span>{row.label}</span>
              )}
            </div>
          );
        })}

        <div style={{ position: "absolute", left: 28, right: 28, bottom: 22, display: "flex", gap: 16 }}>
          {[
            ["批量点击", "10 批 × 4 个"],
            ["点击次数", "50 次"],
            ["工具调用", "34 次"],
            ["总 Tokens", "535,713"],
          ].map(([k, v]) => (
            <div
              key={k}
              style={{
                flex: 1, padding: "12px 16px", borderRadius: 14,
                background: C.panel2, border: `1px solid ${C.border}`,
              }}
            >
              <div style={{ color: C.muted, fontSize: 13.5 }}>{k}</div>
              <div style={{ color: C.text, fontFamily: MONO, fontSize: 22, fontWeight: 760, marginTop: 2 }}>{v}</div>
            </div>
          ))}
        </div>
      </div>

      {rings.map((r, i) => (
        <div
          key={i}
          style={{
            position: "absolute", left: r.x - 52, top: r.y - 20, width: 104, height: 40,
            borderRadius: 22, border: `2.5px solid ${r.color}`,
            opacity: (1 - clamp(r.p)) * 0.9, scale: 1 + clamp(r.p) * 0.55,
          }}
        />
      ))}
      <div
        style={{
          position: "absolute", left: cursor.x - 5, top: cursor.y - 4,
          width: 48, height: 48, pointerEvents: "none",
          filter: "drop-shadow(0 5px 8px rgba(0,0,0,0.65))",
        }}
      >
        <svg viewBox="0 0 32 32" width="48" height="48">
          <path d="M5 3.5 26.5 15.4l-9.3 2.6-4.6 9.5L5 3.5Z" fill="#fff" stroke="#1769e0" strokeWidth="2.2" strokeLinejoin="round" />
        </svg>
      </div>

      <div style={{ position: "absolute", left: 64, bottom: 20, color: "#5d6e88", fontFamily: FONT, fontSize: 14 }}>
        1× 实时回放 · 无时间压缩 · 点击时刻与等待时间均来自实测 · 光标与波纹为点击可视化叠加
      </div>
      <div style={{ position: "absolute", right: 64, bottom: 20, color: "#5d6e88", fontFamily: MONO, fontSize: 14 }}>
        ELAPSED {formatTime(t)}
      </div>
    </AbsoluteFill>
  );
};

const Intro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const inP = spring({ frame, fps, config: { damping: 200, mass: 0.8, stiffness: 120 } });
  const subP = interpolate(frame, [16, 38], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const out = interpolate(frame, [INTRO - 10, INTRO], [1, 0], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <Background />
      <Header />
      <div style={{ position: "absolute", left: 112, top: 300, fontFamily: FONT }}>
        <div
          style={{
            display: "inline-flex", padding: "9px 16px", borderRadius: 999,
            border: "1px solid rgba(108,230,255,0.35)", background: "rgba(76,163,255,0.13)",
            color: C.cyan, fontSize: 19, fontWeight: 700, letterSpacing: 2, opacity: subP,
          }}
        >
          真实任务 · 文件归并 · 隔离沙箱实测
        </div>
        <div
          style={{
            marginTop: 24, color: C.text, fontSize: 126, fontWeight: 850, letterSpacing: -4,
            lineHeight: 1.04, opacity: inP, translate: `0px ${(1 - inP) * 32}px`,
          }}
        >
          文件归并
        </div>
        <div style={{ marginTop: 18, color: "#b7c8e2", fontSize: 34, fontWeight: 550, opacity: subP }}>
          40 个文件 · 10 个树状目标 · 1× 实时全流程
        </div>
      </div>
    </AbsoluteFill>
  );
};

const Outro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const count = interpolate(frame, [0, 42], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const cards = [
    { label: "实测耗时", value: `${FILE_RUN.elapsedS.toFixed(2)} s`, color: C.cyan },
    { label: "归并速度", value: `${FILE_RUN.filesPerMinute.toFixed(1)} 文件/分钟`, color: C.text },
    { label: "准确率", value: `${FILE_RUN.accuracy.toFixed(0)}% · 0 错放`, color: C.green },
    { label: "批量点击", value: "10 批 × 4 个", color: C.text },
  ];
  const out = interpolate(frame, [OUTRO - 12, OUTRO], [1, 0], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  const fadeIn = interpolate(frame, [0, 12], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  return (
    <AbsoluteFill style={{ opacity: fadeIn * out }}>
      <Background />
      <Header />
      <div style={{ position: "absolute", left: 112, top: 170, width: 1696, fontFamily: FONT }}>
        <div style={{ color: C.cyan, fontSize: 22, fontWeight: 700, letterSpacing: 4 }}>
          真实模型运行 · 40 个文件全部归并完成
        </div>
        <div style={{ display: "flex", alignItems: "baseline", gap: 24, marginTop: 6 }}>
          <span
            style={{
              color: C.text, fontFamily: MONO, fontSize: 280, lineHeight: 0.92,
              fontWeight: 850, letterSpacing: -12, fontVariantNumeric: "tabular-nums",
            }}
          >
            {Math.round(40 * count)}
            <span style={{ color: C.muted, fontSize: 140, letterSpacing: -4 }}> / 40</span>
          </span>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <span style={{ color: "#b7c8e2", fontSize: 46, fontWeight: 700 }}>文件正确归并</span>
            <span style={{ color: C.muted, fontSize: 22 }}>10 个目标文件夹计数均为 4 · 无时间压缩</span>
          </div>
        </div>
        <div style={{ display: "flex", gap: 20, marginTop: 22 }}>
          {cards.map((c, i) => {
            const s = spring({ frame: frame - 8 - i * 6, fps, config: { damping: 200, mass: 0.8 } });
            return (
              <div
                key={c.label}
                style={{
                  flex: 1, padding: "20px 24px", borderRadius: 18,
                  background: C.panel2, border: `1px solid ${C.border}`,
                  opacity: s, translate: `0px ${(1 - s) * 20}px`,
                }}
              >
                <div style={{ color: C.muted, fontSize: 17, fontWeight: 650, letterSpacing: 1.4 }}>{c.label}</div>
                <div style={{ color: c.color, fontFamily: MONO, fontSize: 40, fontWeight: 800, marginTop: 4 }}>
                  {c.value}
                </div>
              </div>
            );
          })}
        </div>
        <div
          style={{
            marginTop: 28, padding: "20px 24px", borderRadius: 18,
            background: C.panel, border: `1px solid ${C.border}`, color: C.muted, fontSize: 19, lineHeight: 1.7,
          }}
        >
          工具调用 34 次（snapshot 13 / click 10 / click_many 10）· 页面点击 50 次 · 平均 2,600+ 次/分钟批量点击 · Tokens 535,713
          <br />
          隔离隐藏桌面 Windows Sandbox 实测 · 宿主桌面沙箱窗口 0 · 树状目标 + 并列批量点击
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const FileMerge: React.FC = () => (
  <AbsoluteFill style={{ backgroundColor: C.bg }}>
    <Sequence from={0} durationInFrames={INTRO} name="Intro">
      <Intro />
    </Sequence>
    <Sequence from={INTRO} durationInFrames={MAIN} name="Merge-Realtime">
      <MainPhase />
    </Sequence>
    <Sequence from={INTRO + MAIN} durationInFrames={OUTRO} name="Outro">
      <Outro />
    </Sequence>
  </AbsoluteFill>
);

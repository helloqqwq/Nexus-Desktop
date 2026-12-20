import React from "react";
import { FONT_EN, FONT_MONO, easeIn, easeInOut, easeOutExpo, ramp } from "../lib";
import { Motif, getVariant, type Variant } from "./page-variants";

/**
 * 「模型电脑（Model computer）」界面：按 app/web 的 rightpanel / vdesktop 结构与英文文案用代码构建。
 * - ModelComputerDesktop：一次性 Windows 沙盒桌面（代码构建，非录屏），逻辑尺寸 1096×684，按容器缩放。
 * - ModelComputerPanel：应用右侧面板（标签栏 + 模型电脑标题栏 + 视频舞台），宽 456。
 * - ModelComputerFull：全屏展示（顶部深色标题栏 + 大画面桌面）。
 */

const S = {
  fill: "none",
  stroke: "currentColor",
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

/* ---------------- 面板/全屏用图标 ---------------- */
const IcoMonitor = ({ s = 16 }: { s?: number }) => (
  <svg width={s} height={s} viewBox="0 0 16 16" strokeWidth={1.4} {...S}>
    <rect x="2" y="2.8" width="12" height="9.2" rx="1.6" />
    <path d="M5.4 14h5.2M8 12v2M6.2 6l2.1 1.6L6.2 9.2" />
  </svg>
);
const IcoClose = ({ s = 13 }: { s?: number }) => (
  <svg width={s} height={s} viewBox="0 0 16 16" strokeWidth={1.7} {...S}>
    <path d="M4.5 4.5l7 7M11.5 4.5l-7 7" />
  </svg>
);
const IcoPlus = ({ s = 15 }: { s?: number }) => (
  <svg width={s} height={s} viewBox="0 0 16 16" strokeWidth={1.7} {...S}>
    <path d="M8 3.4v9.2M3.4 8h9.2" />
  </svg>
);
const IcoFullscreen = ({ s = 16 }: { s?: number }) => (
  <svg width={s} height={s} viewBox="0 0 24 24" strokeWidth={1.9} {...S}>
    <path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5" />
  </svg>
);

/* ---------------- 桌面内工具 ---------------- */
const pathAt = (f: number, keys: [number, number, number][]): [number, number] => {
  if (f <= keys[0][0]) return [keys[0][1], keys[0][2]];
  for (let i = 0; i < keys.length - 1; i++) {
    const [t0, x0, y0] = keys[i];
    const [t1, x1, y1] = keys[i + 1];
    if (f <= t1) {
      const u = (f - t0) / Math.max(0.0001, t1 - t0);
      const e = u * u * (3 - 2 * u);
      return [x0 + (x1 - x0) * e, y0 + (y1 - y0) * e];
    }
  }
  const last = keys[keys.length - 1];
  return [last[1], last[2]];
};

type TermTok = { t: string; c?: string; b?: boolean; u?: boolean };
const TERM_LINES: { toks: TermTok[]; plain: string; at: number; dur: number }[] = [
  {
    at: 150,
    dur: 5,
    plain: "PS C:\\nexus\\landing> npm install",
    toks: [
      { t: "PS ", c: "#f0c674" },
      { t: "C:\\nexus\\landing> ", c: "#f0c674" },
      { t: "npm install", c: "#f2f2f2" },
    ],
  },
  { at: 155, dur: 0, plain: "added 148 packages in 3.4s", toks: [{ t: "added 148 packages in 3.4s", c: "#9aa2b1" }] },
  {
    at: 157,
    dur: 5,
    plain: "PS C:\\nexus\\landing> npm run dev",
    toks: [
      { t: "PS ", c: "#f0c674" },
      { t: "C:\\nexus\\landing> ", c: "#f0c674" },
      { t: "npm run dev", c: "#f2f2f2" },
    ],
  },
  {
    at: 162,
    dur: 0,
    plain: "VITE v6.0.2  ready in 412 ms",
    toks: [
      { t: "VITE ", c: "#41d392", b: true },
      { t: "v6.0.2", c: "#56b6f0" },
      { t: "  ready in ", c: "#9aa2b1" },
      { t: "412", c: "#e8ecf2" },
      { t: " ms", c: "#9aa2b1" },
    ],
  },
  {
    at: 165,
    dur: 0,
    plain: "  ➜  Local:   http://localhost:5173/",
    toks: [
      { t: "  ➜  ", c: "#41d392", b: true },
      { t: "Local", c: "#e8ecf2", b: true },
      { t: ":   ", c: "#9aa2b1" },
      { t: "http://localhost:5173/", c: "#63b3ed", u: true },
    ],
  },
  {
    at: 167,
    dur: 0,
    plain: "  ➜  Network: use --host to expose",
    toks: [
      { t: "  ➜  ", c: "#41d392", b: true },
      { t: "Network", c: "#9aa2b1" },
      { t: ": use ", c: "#6b7280" },
      { t: "--host", c: "#9aa2b1" },
      { t: " to expose", c: "#6b7280" },
    ],
  },
  {
    at: 226,
    dur: 5,
    plain: "PS C:\\nexus\\landing> npm run preview",
    toks: [
      { t: "PS ", c: "#f0c674" },
      { t: "C:\\nexus\\landing> ", c: "#f0c674" },
      { t: "npm run preview", c: "#f2f2f2" },
    ],
  },
  {
    at: 231,
    dur: 0,
    plain: "  ➜  Local:   http://localhost:4173/",
    toks: [
      { t: "  ➜  ", c: "#41d392", b: true },
      { t: "Local", c: "#e8ecf2", b: true },
      { t: ":   ", c: "#9aa2b1" },
      { t: "http://localhost:4173/", c: "#63b3ed", u: true },
    ],
  },
];
const renderTermLine = (toks: TermTok[], n: number) => {
  let left = n;
  return toks.map((tk, i) => {
    if (left <= 0) return null;
    const s = tk.t.slice(0, left);
    left -= tk.t.length;
    return (
      <span key={i} style={{ color: tk.c, fontWeight: tk.b ? 600 : 400, textDecoration: tk.u ? "underline" : undefined, textUnderlineOffset: 2 }}>
        {s}
      </span>
    );
  });
};

const MC_CSS = `
.mc-desk { width: 1096px; height: 684px; position: relative; overflow: hidden; font-family: "Nexus En","Segoe UI",sans-serif;
  background:
    radial-gradient(ellipse 96% 96% at 50% 50%, rgba(0,4,22,0) 42%, rgba(0,4,22,0.52) 100%),
    radial-gradient(ellipse 36% 42% at 51% 52%, rgba(205,242,255,0.55) 0%, rgba(100,172,255,0.38) 40%, rgba(20,70,170,0) 72%),
    radial-gradient(ellipse 34% 40% at 58% 60%, rgba(70,140,255,0.40) 0%, rgba(10,40,120,0) 70%),
    linear-gradient(128deg, rgba(28,70,180,0.50) 0%, rgba(6,20,60,0) 46%),
    radial-gradient(ellipse 58% 62% at 8% 4%, rgba(30,74,186,0.60) 0%, rgba(4,14,44,0) 62%),
    radial-gradient(ellipse 52% 58% at 94% 92%, rgba(60,66,214,0.48) 0%, rgba(6,15,50,0) 66%),
    linear-gradient(158deg, #020a20 0%, #051c52 42%, #09307f 100%); }
.mc-bloom { position: absolute; pointer-events: none; }
.mc-grain { position: absolute; inset: 0; pointer-events: none; opacity: 0.06; mix-blend-mode: overlay; background-size: 180px 180px;
  background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='180' height='180'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/><feColorMatrix type='saturate' values='0'/></filter><rect width='100%' height='100%' filter='url(%23n)' opacity='0.7'/></svg>"); }
.mc-dicon { position: absolute; width: 64px; display: flex; flex-direction: column; align-items: center; gap: 5px; color: #fff;
  font-size: 11px; text-shadow: 0 1px 3px rgba(0,0,0,.55); }
.mc-dicon-box { width: 40px; height: 40px; border-radius: 9px; display: grid; place-items: center; }
.mc-win { position: absolute; border-radius: 11px; overflow: hidden; box-sizing: border-box; }
.mc-term { background: #0c0c0c; border: 1px solid rgba(255,255,255,0.16); box-shadow: 0 28px 64px rgba(0,0,0,.55), 0 6px 16px rgba(0,0,0,.35), 0 0 0 1px rgba(0,0,0,0.5); }
.mc-brow { background: #ffffff; box-shadow: 0 32px 74px rgba(2,10,35,.58), 0 8px 22px rgba(0,0,0,.30), 0 0 0 1px rgba(0,0,0,0.18); }
.mc-tabstrip { height: 38px; background: linear-gradient(180deg, #e8eaef 0%, #dde0e6 100%); display: flex; align-items: flex-end; padding: 0 8px; gap: 4px; box-sizing: border-box; position: relative; }
.mc-tab { height: 30px; width: 238px; background: #ffffff; border-radius: 10px 10px 0 0; display: flex; align-items: center; gap: 8px;
  padding: 0 8px 0 11px; box-sizing: border-box; font-size: 11.5px; color: #1f2937; font-weight: 500; box-shadow: 0 -1px 2px rgba(0,0,0,.06); }
.mc-winctl { margin-left: auto; align-self: flex-start; display: flex; height: 32px; }
.mc-winctl span { width: 38px; height: 32px; display: grid; place-items: center; color: #3c4043; }
.mc-toolbar { height: 40px; background: #ffffff; border-bottom: 1px solid #e6e8ec; display: flex; align-items: center; gap: 7px;
  padding: 0 12px; box-sizing: border-box; color: #5f6368; }
.mc-addr { flex: 1; height: 28px; border-radius: 999px; background: #f1f3f4; display: flex; align-items: center; gap: 8px;
  padding: 0 10px 0 12px; color: #202124; font-size: 12.5px; box-sizing: border-box; }
.mc-page { position: relative; height: 402px; background: #fbf8f4; overflow: hidden; }
.mc-taskbar { position: absolute; left: 0; right: 0; bottom: 0; height: 46px; background: rgba(16,24,44,0.64);
  backdrop-filter: blur(28px) saturate(140%); border-top: 1px solid rgba(255,255,255,0.14);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.07); display: flex; align-items: center; justify-content: center; gap: 11px; }
.mc-tb-ico { width: 28px; height: 28px; border-radius: 7px; display: grid; place-items: center; }
.mc-tb-right { position: absolute; right: 14px; top: 0; height: 46px; display: flex; align-items: center; gap: 11px; color: #fff; }
.mc-badge { position: absolute; display: inline-flex; align-items: center; gap: 7px; padding: 5px 12px; border-radius: 999px;
  background: rgba(8,14,26,0.62); border: 1px solid rgba(255,255,255,0.16); color: rgba(255,255,255,0.88);
  font-size: 12.5px; font-family: "Nexus Mono","JetBrains Mono",monospace; letter-spacing: 0.02em; }
.mc-panel { width: 456px; height: 100%; display: flex; flex-direction: column; background: #ffffff; position: relative; }
.mc-tabs { height: 46px; flex: 0 0 46px; border-bottom: 1px solid rgba(0,0,0,.05); display: flex; align-items: center;
  padding: 0 10px; gap: 6px; box-sizing: border-box; }
.mc-tab-pill { height: 32px; border-radius: 9px; background: #f1f3f5; display: inline-flex; align-items: center; gap: 8px;
  padding: 0 10px 0 11px; font-size: 14px; color: #0f1115; font-weight: 500; white-space: nowrap; }
.mc-tabs-add { margin-left: auto; width: 30px; height: 30px; border-radius: 8px; display: grid; place-items: center; color: #61666b; }
.mc-head { height: 58px; flex: 0 0 58px; display: flex; align-items: center; justify-content: space-between;
  padding: 0 14px; box-sizing: border-box; }
.mc-head-l { display: flex; align-items: center; gap: 9px; min-width: 0; }
.mc-dot { width: 9px; height: 9px; border-radius: 50%; background: #22c55e; box-shadow: 0 0 0 4px rgba(34,197,94,0.14); flex: 0 0 auto; }
.mc-head-l b { display: block; font-size: 15.5px; font-weight: 600; color: #0f1115; line-height: 1.2; }
.mc-head-l span { display: block; font-size: 12.5px; color: #61666b; margin-top: 1px; white-space: nowrap; }
.mc-head-r { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; }
.mc-fsbtn { width: 34px; height: 34px; border-radius: 9px; border: 1.5px solid rgba(0,0,0,.10); background: #ffffff;
  display: grid; place-items: center; color: #61666b; box-sizing: border-box; }
.mc-ghost { height: 32px; border-radius: 8px; border: 1.5px solid rgba(0,0,0,.10); background: #ffffff; font-size: 12.5px;
  color: #61666b; display: grid; place-items: center; box-sizing: border-box; white-space: nowrap; }
.mc-danger { border-color: rgba(220,38,38,0.22); color: #dc2626; background: rgba(220,38,38,0.035); }
.mc-stage { flex: 1; min-height: 0; position: relative; background: #0b111c; display: flex; align-items: center;
  justify-content: center; overflow: hidden; }
.mc-screen { border-radius: 11px; overflow: hidden; border: 1px solid rgba(255,255,255,0.12);
  box-shadow: 0 22px 54px rgba(0,0,0,0.55), 0 4px 12px rgba(0,0,0,0.3); position: relative; }
.mc-full { position: absolute; inset: 0; background: #0a0f18; display: flex; flex-direction: column; }
.mc-fullbar { height: 54px; flex: 0 0 54px; display: flex; align-items: center; justify-content: space-between;
  padding: 0 18px; box-sizing: border-box; background: linear-gradient(180deg, #101828 0%, #0b1220 100%);
  border-bottom: 1px solid rgba(255,255,255,0.08); }
.mc-fullbar-l { display: flex; align-items: center; gap: 10px; color: #ffffff; }
.mc-fullbar-l b { font-size: 17.5px; font-weight: 600; letter-spacing: 0.1px; }
.mc-fullbar-l span { font-size: 12.5px; color: rgba(255,255,255,0.55); margin-left: 2px; }
.mc-live { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px;
  border: 1px solid rgba(65,118,230,0.5); background: rgba(65,118,230,0.16); color: #9cdbc6;
  font-family: "Nexus Mono","JetBrains Mono",monospace; font-size: 11px; letter-spacing: 0.14em; }
.mc-fullbar-r { display: flex; align-items: center; gap: 8px; }
.mc-darkbtn { height: 32px; padding: 0 12px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.16);
  background: rgba(255,255,255,0.05); color: rgba(255,255,255,0.82); font-size: 12.5px; display: inline-flex;
  align-items: center; gap: 7px; white-space: nowrap; }
.mc-darkbtn.danger { border-color: rgba(248,113,113,0.32); color: #fca5a5; background: rgba(248,113,113,0.07); }
.mc-darkbtn.exit { background: rgba(255,255,255,0.10); color: #ffffff; }
.mc-fullstage { flex: 1; min-height: 0; position: relative; display: flex; align-items: center; justify-content: center;
  padding: 16px 30px; box-sizing: border-box; }
.mc-fullscreen-wrap { border-radius: 14px; overflow: hidden; border: 1px solid rgba(255,255,255,0.12);
  box-shadow: 0 34px 90px rgba(0,0,0,0.6); position: relative; }
`;

export const ModelComputerDesktop: React.FC<{ f: number; transparentBg?: boolean; hideTaskbar?: boolean }> = ({
  f,
  transparentBg,
  hideTaskbar,
}) => {
  /* 桌面内模型指针（白底蓝描边，同应用 vdesktop-pointer 样式）：全屏后快速连续操控界面 */
  const P_KEYS: [number, number, number][] = [
    [148, 660, 330],
    [154, 566, 374],
    [160, 469, 411],
    [166, 469, 411],
    [174, 476, 416],
    [192, 476, 416],
    [198, 858, 197],
    [201, 858, 197],
    [209, 998, 197],
    [212, 998, 197],
    [220, 235, 350],
    [224, 235, 350],
    [276, 250, 352],
  ];
  const [px, py] = pathAt(f, P_KEYS);
  const pulseAt = (t: number, w = 5.5) => {
    const u = (f - (t - 0.5)) / w;
    return u >= 0 && u <= 1 ? Math.sin(Math.PI * u) : 0;
  };
  const CLICKS = [162, 198, 210, 222].map((t) => {
    const [x, y] = pathAt(t, P_KEYS);
    return { t, x, y };
  });
  const clickPulse = Math.max(...CLICKS.map((c) => pulseAt(c.t)));
  const ctaPress = pulseAt(162);
  const orderPress = pulseAt(210);
  const menuOpen = f >= 198;
  const termFocus = f >= 222;
  const pageIn = ramp(f, 153, 163, easeOutExpo);
  const toastIn = ramp(f, 165, 171, easeOutExpo);
  const toast2In = ramp(f, 210, 216, easeOutExpo);
  const caretOn = Math.floor(f / 3.2) % 2 === 0;

  return (
    <div className="mc-desk" style={transparentBg ? { background: "transparent" } : undefined}>
      {/* 壁纸：Windows 11 风格 Bloom 花瓣光晕 */}
      <div className="mc-bloom" style={{ width: 330, height: 250, left: 380, top: 210, borderRadius: "50%", filter: "blur(26px)",
        background: "radial-gradient(closest-side, rgba(215,245,255,0.88), rgba(110,185,255,0.38) 55%, rgba(40,100,220,0) 78%)" }} />
      {[
        { w: 480, h: 200, l: 300, t: 220, r: -28, g: "linear-gradient(90deg, rgba(140,210,255,0), rgba(175,232,255,0.55), rgba(90,160,255,0))" },
        { w: 460, h: 190, l: 350, t: 150, r: 44, g: "linear-gradient(90deg, rgba(90,160,255,0), rgba(130,200,255,0.46), rgba(60,110,230,0))" },
        { w: 440, h: 190, l: 380, t: 320, r: -78, g: "linear-gradient(90deg, rgba(70,120,240,0), rgba(110,175,255,0.42), rgba(50,90,210,0))" },
        { w: 420, h: 180, l: 330, t: 280, r: 104, g: "linear-gradient(90deg, rgba(80,120,235,0), rgba(120,170,255,0.38), rgba(60,90,210,0))" },
        { w: 380, h: 170, l: 360, t: 140, r: 12, g: "linear-gradient(90deg, rgba(120,110,255,0), rgba(150,160,255,0.34), rgba(80,90,220,0))" },
      ].map((p, i) => (
        <div key={i} className="mc-bloom" style={{ width: p.w, height: p.h, left: p.l, top: p.t, borderRadius: "50%",
          background: p.g, transform: `rotate(${p.r}deg)`, filter: "blur(22px)", mixBlendMode: "screen" }} />
      ))}
      <div className="mc-bloom" style={{ width: 620, height: 460, left: 240, top: 120, borderRadius: "50%",
        background: "radial-gradient(ellipse at center, rgba(150,210,255,0.16) 0%, rgba(60,120,240,0) 70%)", filter: "blur(20px)" }} />
      <div className="mc-grain" />

      {/* 桌面图标 */}
      {[
        { label: "Recycle Bin", top: 16, icon: (
          <svg width="40" height="40" viewBox="0 0 48 48">
            <defs>
              <linearGradient id="binBody" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#e8f2ff" stopOpacity="0.92" />
                <stop offset="55%" stopColor="#b9cfe8" stopOpacity="0.82" />
                <stop offset="100%" stopColor="#8aa6c8" stopOpacity="0.78" />
              </linearGradient>
              <linearGradient id="binRim" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#ffffff" stopOpacity="0.95" />
                <stop offset="100%" stopColor="#b9cbe0" stopOpacity="0.9" />
              </linearGradient>
            </defs>
            <ellipse cx="24" cy="42" rx="14" ry="2.6" fill="rgba(0,0,0,0.28)" />
            <path d="M11 15h26l-2.6 24.2a3 3 0 0 1-3 2.8H16.6a3 3 0 0 1-3-2.8z" fill="url(#binBody)" stroke="rgba(255,255,255,0.75)" strokeWidth="1.2" />
            <path d="M17 20v16M24 20v16M31 20v16" stroke="rgba(255,255,255,0.55)" strokeWidth="1.6" strokeLinecap="round" />
            <rect x="9" y="11" width="30" height="5.4" rx="2.7" fill="url(#binRim)" stroke="rgba(120,150,190,0.5)" strokeWidth="0.7" />
            <path d="M19.5 8.6a2 2 0 0 1 2-1.6h5a2 2 0 0 1 2 1.6" fill="none" stroke="#cbd9ea" strokeWidth="2" strokeLinecap="round" />
            <path d="M21.5 26.5l2.5 2.5 3-3.2M28 26.5l-6 5" stroke="#2f6fe0" strokeWidth="0" />
            <path d="M24 22.5a0 0 0 0 0 0 0" fill="none" />
            <g transform="translate(24 29)" stroke="#2c7be5" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round">
              <path d="M-4.6 -1.2a5.2 5.2 0 0 1 8.6 -1.8" />
              <path d="M4.2 1.2a5.2 5.2 0 0 1 -8.6 1.8" />
              <path d="M4.2 -4.6v2.6h-2.6M-4.2 4.6v-2.6h2.6" />
            </g>
          </svg>
        ) },
        { label: "landing-page", top: 100, icon: (
          <svg width="40" height="40" viewBox="0 0 48 48">
            <defs>
              <linearGradient id="fldBack" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#ffd76a" />
                <stop offset="100%" stopColor="#e9a428" />
              </linearGradient>
              <linearGradient id="fldFront" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#ffe59a" />
                <stop offset="100%" stopColor="#f2b23c" />
              </linearGradient>
            </defs>
            <ellipse cx="24" cy="43" rx="15" ry="2.5" fill="rgba(0,0,0,0.28)" />
            <path d="M6 13a3 3 0 0 1 3-3h9l3.4 3.4H39a3 3 0 0 1 3 3V19H6z" fill="url(#fldBack)" stroke="rgba(255,255,255,0.55)" strokeWidth="0.8" />
            <path d="M6 18h36a2.6 2.6 0 0 1 2.6 2.6v16.8A3.6 3.6 0 0 1 41 41H7a3 3 0 0 1-3-3V19.6A1.6 1.6 0 0 1 6 18z" fill="url(#fldFront)" stroke="rgba(255,255,255,0.7)" strokeWidth="0.9" />
            <rect x="13" y="22" width="22" height="3" rx="1.5" fill="rgba(120,70,0,0.24)" />
            <rect x="13" y="28" width="14" height="3" rx="1.5" fill="rgba(120,70,0,0.16)" />
          </svg>
        ) },
        { label: "Windows Terminal", top: 184, icon: (
          <svg width="40" height="40" viewBox="0 0 48 48">
            <defs>
              <linearGradient id="wtBg" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#3a3d44" />
                <stop offset="100%" stopColor="#16181d" />
              </linearGradient>
            </defs>
            <ellipse cx="24" cy="43" rx="14" ry="2.5" fill="rgba(0,0,0,0.30)" />
            <rect x="5" y="7" width="38" height="34" rx="6" fill="url(#wtBg)" stroke="rgba(255,255,255,0.22)" strokeWidth="1" />
            <rect x="5" y="7" width="38" height="8" rx="6" fill="rgba(255,255,255,0.08)" />
            <circle cx="11" cy="11" r="1.4" fill="#ff6b6b" />
            <circle cx="15.5" cy="11" r="1.4" fill="#ffd166" />
            <circle cx="20" cy="11" r="1.4" fill="#4cd97b" />
            <path d="M12.5 21l5 4.6-5 4.6" stroke="#e8f0ff" strokeWidth="2.4" fill="none" strokeLinecap="round" strokeLinejoin="round" />
            <rect x="21" y="27.4" width="12" height="2.6" rx="1.3" fill="#7dd3fc" />
          </svg>
        ) },
      ].map((d) => (
        <div key={d.label} className="mc-dicon" style={{ left: 10, top: d.top }}>
          <div className="mc-dicon-box" style={{ width: 42, height: 42 }}>{d.icon}</div>
          <span style={{ fontSize: 11, letterSpacing: "0.01em" }}>{d.label}</span>
        </div>
      ))}

      {/* 终端窗口（Windows Terminal 风格） */}
      <div className="mc-win mc-term" style={{ left: 94, top: 124, width: 464, height: 294,
        ...(termFocus ? { boxShadow: "0 0 0 2px rgba(84,146,255,0.75), 0 0 0 6px rgba(65,118,230,0.22), 0 28px 64px rgba(0,0,0,0.55)" } : null) }}>
        <div style={{ height: 36, display: "flex", alignItems: "flex-end", background: "#1f1f1f", boxSizing: "border-box", position: "relative" }}>
          <div style={{ height: 30, width: 226, marginLeft: 10, background: "#2b2b2b", borderRadius: "6px 6px 0 0", display: "flex", alignItems: "center", gap: 8, padding: "0 8px 0 9px", boxSizing: "border-box" }}>
            <span style={{ width: 15, height: 15, borderRadius: 3.5, background: "linear-gradient(135deg,#3a3d44,#16181d)", border: "1px solid rgba(255,255,255,0.18)", display: "grid", placeItems: "center" }}>
              <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="#7dd3fc" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
                <path d="M5 8l4 4-4 4M11.5 16h7" />
              </svg>
            </span>
            <span style={{ flex: 1, fontSize: 11.5, color: "#e8e8e8", fontFamily: '"Nexus En","Segoe UI",sans-serif', whiteSpace: "nowrap", overflow: "hidden" }}>
              Windows PowerShell
            </span>
            <span style={{ color: "#b9b9b9", fontSize: 11 }}>×</span>
          </div>
          <span style={{ color: "#d0d0d0", fontSize: 16, marginLeft: 8, marginBottom: 5, lineHeight: 1 }}>+</span>
          <div style={{ marginLeft: "auto", display: "flex", height: 32, alignSelf: "flex-start" }}>
            {["min", "max", "close"].map((k) => (
              <span key={k} style={{ width: 38, height: 32, display: "grid", placeItems: "center", color: "#c8c8c8" }}>
                {k === "min" && <span style={{ width: 10, height: 1.3, background: "currentColor" }} />}
                {k === "max" && <span style={{ width: 9, height: 9, border: "1.3px solid currentColor", boxSizing: "border-box" }} />}
                {k === "close" && (
                  <svg width="10" height="10" viewBox="0 0 10 10" stroke="currentColor" strokeWidth="1.2">
                    <path d="M1 1l8 8M9 1L1 9" />
                  </svg>
                )}
              </span>
            ))}
          </div>
        </div>
        <div style={{ padding: "10px 14px", fontFamily: '"Cascadia Mono","Consolas","Nexus Mono","JetBrains Mono",monospace', fontSize: 12.2, lineHeight: "20px", whiteSpace: "pre" }}>
          {TERM_LINES.map((l, i) => {
            if (f < l.at) return null;
            const n = l.dur > 0 ? Math.min(l.plain.length, Math.floor(((f - l.at) / l.dur) * l.plain.length)) : l.plain.length;
            return (
              <div key={i} style={{ opacity: ramp(f, l.at, l.at + 2, easeOutExpo) }}>
                {renderTermLine(l.toks, n)}
              </div>
            );
          })}
          {f >= 168 && (
            <span style={{ display: "inline-block", width: 7.5, height: 14, background: "#e6e6e6", opacity: caretOn ? 1 : 0, verticalAlign: "middle" }} />
          )}
        </div>
      </div>

      {/* 浏览器窗口 + 落地页 */}
      <div className="mc-win mc-brow" style={{ left: 384, top: 96, width: 660, height: 480 }}>
        {/* 标签栏（Chrome 风格） */}
        <div className="mc-tabstrip">
          <div className="mc-tab" style={{ border: "1px solid #e3e6ec", borderBottom: "none" }}>
            <span style={{ width: 14, height: 14, borderRadius: 4, background: "linear-gradient(140deg,#c2713a,#6e3518)", display: "grid", placeItems: "center", color: "#fff3e2", fontSize: 8.5, fontFamily: "Georgia, serif", fontWeight: 700 }}>
              L
            </span>
            <span style={{ flex: 1, overflow: "hidden", whiteSpace: "nowrap", textOverflow: "ellipsis" }}>Lumen — Slow mornings</span>
            <span style={{ color: "#80868b", fontSize: 11 }}>×</span>
          </div>
          <span style={{ color: "#4d5156", fontSize: 15, marginLeft: 4, marginBottom: 5 }}>+</span>
          <div className="mc-winctl">
            {["min", "max", "close"].map((k) => (
              <span key={k} style={{ width: 34, height: 32 }}>
                {k === "min" && <span style={{ width: 10, height: 1.2, background: "currentColor" }} />}
                {k === "max" && <span style={{ width: 9, height: 9, border: "1.2px solid currentColor", boxSizing: "border-box" }} />}
                {k === "close" && (
                  <svg width="10" height="10" viewBox="0 0 10 10" stroke="currentColor" strokeWidth="1.2">
                    <path d="M1 1l8 8M9 1L1 9" />
                  </svg>
                )}
              </span>
            ))}
          </div>
        </div>
        {/* 工具栏 */}
        <div className="mc-toolbar">
          <svg width="16" height="16" viewBox="0 0 24 24" {...S} strokeWidth={2}><path d="M19 12H5M11 6l-6 6 6 6" /></svg>
          <svg width="16" height="16" viewBox="0 0 24 24" {...S} strokeWidth={2} stroke="#c3c7cc"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
          <svg width="15" height="15" viewBox="0 0 24 24" {...S} strokeWidth={2}><path d="M19 12a7 7 0 1 1-2-4.9M19 4v4h-4" /></svg>
          <div className="mc-addr">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#5f6368" strokeWidth="2">
              <rect x="5" y="10.5" width="14" height="10" rx="2" />
              <path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" />
            </svg>
            <span style={{ flex: 1, overflow: "hidden", whiteSpace: "nowrap" }}>localhost:5173</span>
            <svg width="14" height="14" viewBox="0 0 24 24" {...S} strokeWidth={1.8} stroke="#5f6368">
              <path d="M12 4l2.4 5 5.6.7-4.1 3.9 1 5.6L12 16.6 7.1 19.2l1-5.6L4 9.7 9.6 9z" />
            </svg>
          </div>
          <svg width="16" height="16" viewBox="0 0 24 24" {...S} strokeWidth={1.8} stroke="#5f6368">
            <path d="M9 4h6a2 2 0 0 1 2 2v3h1.5a1.5 1.5 0 0 1 0 3H17v3a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2v-3H5.5a1.5 1.5 0 0 1 0-3H7V6a2 2 0 0 1 2-2z" />
            <circle cx="10.4" cy="4" r="1.2" fill="#5f6368" stroke="none" />
          </svg>
          <span style={{ width: 19, height: 19, borderRadius: 10, background: "linear-gradient(140deg,#f6b26b,#b45309)", color: "#fff", fontSize: 9.5, display: "grid", placeItems: "center", fontWeight: 700 }}>
            A
          </span>
          <svg width="15" height="15" viewBox="0 0 24 24" fill="#5f6368">
            <circle cx="12" cy="5.5" r="1.7" />
            <circle cx="12" cy="12" r="1.7" />
            <circle cx="12" cy="18.5" r="1.7" />
          </svg>
        </div>

        {/* 页面 */}
        <div className="mc-page">
          <div style={{ opacity: pageIn, transform: `translateY(${(1 - pageIn) * 8}px)` }}>
            {/* 导航 */}
            <div style={{ height: 46, display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 22px", boxSizing: "border-box" }}>
              <div style={{ fontSize: 16.5, fontWeight: 700, color: "#1c1917", letterSpacing: "-0.01em" }}>
                lumen<span style={{ color: "#d97706" }}>.</span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 16, fontSize: 11.5, color: "#57534e" }}>
                <span style={{ color: menuOpen ? "#1c1917" : "#57534e", fontWeight: menuOpen ? 600 : 400, textDecoration: menuOpen ? "underline" : undefined, textUnderlineOffset: 4 }}>Menu</span>
                <span>Story</span>
                <span>Visit</span>
                <span style={{ height: 25, padding: "0 12px", borderRadius: 999, background: "#1c1917", color: "#ffffff", display: "inline-flex", alignItems: "center", fontSize: 11, fontWeight: 500, transform: `scale(${1 - 0.08 * orderPress})`, boxShadow: orderPress > 0.15 ? "0 0 0 4px rgba(217,119,6,0.25)" : undefined }}>
                  Order
                </span>
              </div>
            </div>

            {/* 点击 Menu 后展开的下拉菜单 */}
            {menuOpen && (() => {
              const dp = ramp(f, 198, 204, easeOutExpo);
              return (
                <div style={{ position: "absolute", right: 22, top: 46, width: 212, background: "#ffffff", borderRadius: 12, border: "1px solid #ece4da", boxShadow: "0 16px 34px rgba(60,35,10,0.18)", padding: "8px 10px", zIndex: 6, opacity: dp, transform: `translateY(${(1 - dp) * 6}px)`, boxSizing: "border-box" }}>
                  {[["Espresso", "$3.50"], ["Flat white", "$4.80"], ["Cold brew", "$5.20"]].map(([n, p], i) => (
                    <div key={n} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "5px 4px", fontSize: 10.5, color: "#231f1c", borderBottom: i < 2 ? "1px solid #f3ece2" : undefined }}>
                      <span style={{ fontWeight: n === "Flat white" ? 700 : 500 }}>{n}</span>
                      <span style={{ fontFamily: "Georgia, serif", color: "#6b4a2e" }}>{p}</span>
                    </div>
                  ))}
                </div>
              );
            })()}

            {/* Hero */}
            <div style={{ display: "flex", gap: 18, padding: "12px 22px 0 22px", boxSizing: "border-box" }}>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontFamily: 'Georgia, "Times New Roman", serif', fontSize: 10, letterSpacing: "0.18em", color: "#b45309", fontWeight: 600, height: 12, lineHeight: "12px" }}>
                  SPECIALTY COFFEE · EST. 2026
                </div>
                <div style={{ fontFamily: 'Georgia, "Times New Roman", serif', fontSize: 32, fontWeight: 500, letterSpacing: "-0.02em", lineHeight: "35px", height: 70, color: "#231f1c", marginTop: 7 }}>
                  Slow mornings,
                  <br />
                  <span style={{ fontStyle: "italic", color: "#9a5b2a" }}>made bright.</span>
                </div>
                <div style={{ fontSize: 11.8, lineHeight: "18.3px", height: 55, color: "#78716c", marginTop: 7, maxWidth: 262 }}>
                  Small-batch roasts and a sunlit room. Pull up a chair — we saved you a seat.
                </div>
                <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
                  <span
                    style={{
                      height: 34,
                      padding: "0 16px",
                      borderRadius: 999,
                      background: "#1c1917",
                      color: "#ffffff",
                      display: "inline-flex",
                      alignItems: "center",
                      fontSize: 11.5,
                      fontWeight: 500,
                      transform: `scale(${1 - 0.06 * ctaPress})`,
                      boxShadow: ctaPress > 0.1 ? "0 0 0 4px rgba(217,119,6,0.25)" : undefined,
                    }}
                  >
                    Explore the menu
                  </span>
                  <span style={{ height: 34, padding: "0 14px", borderRadius: 999, border: "1px solid #d6d3d1", display: "inline-flex", alignItems: "center", fontSize: 11.5, color: "#1c1917" }}>
                    Our story
                  </span>
                </div>
              </div>

              {/* 右侧视觉：暖调咖啡摄影感画面 */}
              <div
                style={{
                  width: 250,
                  height: 204,
                  borderRadius: 16,
                  position: "relative",
                  overflow: "hidden",
                  flex: "0 0 auto",
                  background: "linear-gradient(155deg,#4a2c18 0%,#7a4523 30%,#c07a44 58%,#e8b27a 82%,#f6d7ae 100%)",
                  boxShadow: "0 10px 24px rgba(70,35,10,0.25), inset 0 0 0 1px rgba(255,255,255,0.25)",
                }}
              >
                <div style={{ position: "absolute", width: 220, height: 220, borderRadius: "50%", right: -70, top: -90, background: "radial-gradient(circle, rgba(255,240,210,0.85), rgba(255,220,170,0) 68%)", filter: "blur(6px)" }} />
                <div style={{ position: "absolute", width: 120, height: 120, borderRadius: "50%", left: -30, top: 70, background: "radial-gradient(circle, rgba(255,190,120,0.35), rgba(255,190,120,0) 70%)", filter: "blur(8px)" }} />
                <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 76, background: "linear-gradient(180deg, rgba(40,20,8,0) 0%, rgba(40,20,8,0.42) 100%)" }} />
                <div style={{ position: "absolute", left: -10, right: -10, bottom: 26, height: 2, background: "rgba(255,225,190,0.16)", transform: "rotate(-3deg)" }} />
                {/* 杯碟与投影 */}
                <div style={{ position: "absolute", left: 32, bottom: 26, width: 172, height: 30, borderRadius: "50%", background: "radial-gradient(ellipse at 50% 40%, #fff6e8 0%, #e8d3b8 60%, #c9a97f 100%)", boxShadow: "0 10px 18px rgba(30,12,2,0.42)" }} />
                <div style={{ position: "absolute", left: 52, bottom: 34, width: 112, height: 22, borderRadius: "50%", background: "rgba(60,30,10,0.35)", filter: "blur(5px)" }} />
                {/* 陶瓷杯身 */}
                <div style={{ position: "absolute", left: 56, bottom: 40, width: 100, height: 78, borderRadius: "12px 12px 42px 42px", background: "linear-gradient(100deg,#fffaf1 0%,#f7ead8 40%,#e6cfb2 78%,#cfb28d 100%)", boxShadow: "inset -10px 0 16px rgba(120,80,40,0.18), inset 8px 0 12px rgba(255,255,255,0.65), 0 14px 22px rgba(40,18,4,0.38)" }} />
                <div style={{ position: "absolute", left: 54, bottom: 106, width: 104, height: 26, borderRadius: "50%", background: "linear-gradient(180deg,#fffaf2 0%,#f2e2cc 100%)", boxShadow: "0 2px 4px rgba(80,45,15,0.2)" }} />
                <div style={{ position: "absolute", left: 61, bottom: 109, width: 90, height: 20, borderRadius: "50%", background: "radial-gradient(ellipse at 45% 40%, #c98f58 0%, #9a5f30 45%, #5d3417 100%)", boxShadow: "inset 0 2px 4px rgba(40,18,4,0.55)" }} />
                {/* 拉花 */}
                <div style={{ position: "absolute", left: 88, bottom: 113, width: 36, height: 12, borderRadius: "50%", border: "2.6px solid rgba(250,238,220,0.9)", borderColor: "rgba(250,238,220,0.9) transparent rgba(250,238,220,0.9) transparent", transform: "rotate(-18deg)", opacity: 0.9 }} />
                <div style={{ position: "absolute", left: 96, bottom: 118, width: 20, height: 6, borderRadius: "50%", background: "rgba(250,238,220,0.85)" }} />
                {/* 杯把 */}
                <div style={{ position: "absolute", left: 148, bottom: 62, width: 34, height: 40, borderRadius: "50%", border: "9px solid #f3e4cf", borderLeftColor: "rgba(0,0,0,0)", boxShadow: "6px 4px 10px rgba(40,18,4,0.28)" }} />
                {/* 热气 */}
                <div style={{ position: "absolute", left: 82, bottom: 134, width: 4, height: 24, borderRadius: 3, background: "linear-gradient(180deg, rgba(255,255,255,0), rgba(255,255,255,0.55))", transform: "rotate(-7deg)", filter: "blur(1px)" }} />
                <div style={{ position: "absolute", left: 100, bottom: 140, width: 4, height: 32, borderRadius: 3, background: "linear-gradient(180deg, rgba(255,255,255,0), rgba(255,255,255,0.48))", transform: "rotate(5deg)", filter: "blur(1px)" }} />
                <div style={{ position: "absolute", left: 118, bottom: 132, width: 4, height: 20, borderRadius: 3, background: "linear-gradient(180deg, rgba(255,255,255,0), rgba(255,255,255,0.4))", transform: "rotate(10deg)", filter: "blur(1px)" }} />
                {/* 咖啡豆 */}
                <div style={{ position: "absolute", left: 28, bottom: 46, width: 16, height: 11, borderRadius: "50%", background: "radial-gradient(ellipse at 35% 35%, #7a4a25, #3a1f0c)", transform: "rotate(-24deg)", boxShadow: "0 3px 6px rgba(0,0,0,0.4)" }} />
                <div style={{ position: "absolute", left: 44, bottom: 34, width: 15, height: 10, borderRadius: "50%", background: "radial-gradient(ellipse at 35% 35%, #6b3f1e, #2e1808)", transform: "rotate(18deg)", boxShadow: "0 3px 6px rgba(0,0,0,0.4)" }} />
                {/* 暗角与颗粒 */}
                <div style={{ position: "absolute", inset: 0, background: "radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 55%, rgba(20,8,0,0.38) 100%)" }} />
                <div className="mc-grain" style={{ opacity: 0.16, mixBlendMode: "overlay" }} />
                <div style={{ position: "absolute", left: 12, top: 12, padding: "4px 10px", borderRadius: 999, background: "rgba(255,250,242,0.9)", fontSize: 9.5, fontWeight: 600, color: "#6b3410", letterSpacing: "0.01em", boxShadow: "0 4px 10px rgba(0,0,0,0.18)" }}>
                  Today's roast · Yirgacheffe
                </div>
                <div style={{ position: "absolute", right: 12, bottom: 10, fontFamily: 'Georgia, "Times New Roman", serif', fontStyle: "italic", fontSize: 10.5, color: "rgba(255,244,228,0.92)", textShadow: "0 1px 3px rgba(0,0,0,0.5)" }}>
                  house blend · no. 04
                </div>
              </div>
            </div>

            {/* 底部风味条 */}
            <div style={{ display: "flex", gap: 10, padding: "14px 22px 0 22px", boxSizing: "border-box" }}>
              {[
                { name: "Espresso", sub: "Single origin · cocoa & cherry", price: "$3.50", g: "radial-gradient(circle at 35% 30%, #8a5a35, #3b1f0e)" },
                { name: "Flat white", sub: "Silky microfoam · 6oz", price: "$4.80", g: "radial-gradient(circle at 35% 30%, #d9b58c, #8a5b33)" },
                { name: "Cold brew", sub: "18-hour slow steep", price: "$5.20", g: "radial-gradient(circle at 35% 30%, #7c5a3a, #2a1608)" },
              ].map((m) => (
                <div key={m.name} style={{ flex: 1, background: "#ffffff", border: "1px solid #eae1d4", borderRadius: 12, padding: "8px 10px", display: "flex", alignItems: "center", gap: 9, boxSizing: "border-box", boxShadow: "0 3px 10px rgba(60,35,10,0.05)" }}>
                  <span style={{ width: 28, height: 28, borderRadius: "50%", background: m.g, flex: "0 0 auto", boxShadow: "inset 0 0 0 1px rgba(255,255,255,0.25), 0 3px 7px rgba(40,20,5,0.3)" }} />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontSize: 11.5, fontWeight: 600, color: "#231f1c", lineHeight: 1.25 }}>{m.name}</div>
                    <div style={{ fontSize: 9.3, color: "#a39a90", marginTop: 1, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{m.sub}</div>
                  </div>
                  <span style={{ fontFamily: "Georgia, serif", fontSize: 12, color: "#6b4a2e", fontWeight: 600 }}>{m.price}</span>
                </div>
              ))}
            </div>

            {/* 底部营业信息 */}
            <div style={{ marginTop: 10, padding: "0 22px", display: "flex", alignItems: "center", justifyContent: "space-between", fontSize: 9.2, color: "#a39a90", letterSpacing: "0.04em" }}>
              <span>OPEN DAILY · 7:00 — 18:00</span>
              <span>12 Maple Street · Portland</span>
            </div>
          </div>

          {/* 点击后的轻提示 */}
          {f >= 210
            ? toast2In > 0.01 && (
                <div style={{ position: "absolute", left: "50%", bottom: 14, transform: `translateX(-50%) translateY(${(1 - toast2In) * 8}px)`, opacity: toast2In,
                  background: "#1c1917", color: "#ffffff", fontSize: 11.5, padding: "7px 14px", borderRadius: 999, display: "inline-flex", alignItems: "center", gap: 7, boxShadow: "0 10px 24px rgba(28,25,23,0.3)", whiteSpace: "nowrap" }}>
                  <span style={{ width: 6, height: 6, borderRadius: 3, background: "#34d399" }} />
                  Flat white added to order · $4.80
                </div>
              )
            : toastIn > 0.01 && (
                <div style={{ position: "absolute", left: "50%", bottom: 14, transform: `translateX(-50%) translateY(${(1 - toastIn) * 8}px)`, opacity: toastIn,
                  background: "#1c1917", color: "#ffffff", fontSize: 11.5, padding: "7px 14px", borderRadius: 999, display: "inline-flex", alignItems: "center", gap: 7, boxShadow: "0 10px 24px rgba(28,25,23,0.3)", whiteSpace: "nowrap" }}>
                  <span style={{ width: 6, height: 6, borderRadius: 3, background: "#34d399" }} />
                  Menu opened · 12 items
                </div>
              )}
        </div>
      </div>

      {/* 桌面内模型指针 + 多个点击波纹 */}
      {f >= 148 && (
        <>
          {CLICKS.map((c) => {
            if (f < c.t || f > c.t + 10) return null;
            const p = ramp(f, c.t, c.t + 10, (u) => 1 - Math.pow(1 - u, 3));
            return (
              <div
                key={c.t}
                style={{ position: "absolute", left: c.x - 8, top: c.y - 8, width: 16, height: 16, borderRadius: "50%",
                  border: "2px solid rgba(65,118,230,0.9)", transform: `scale(${1 + 2.8 * p})`, opacity: (1 - p) * 0.95, pointerEvents: "none" }}
              />
            );
          })}
          <svg
            width={30}
            height={30}
            viewBox="0 0 24 24"
            style={{ position: "absolute", left: px - 6.5, top: py - 5, pointerEvents: "none",
              filter: "drop-shadow(0 3px 6px rgba(0,0,0,0.35))", transform: `scale(${1 - 0.14 * clickPulse})`, transformOrigin: "22% 16%" }}
          >
            <path d="M5 3.8 19 12l-6.3 1.8L9.5 20 5 3.8Z" fill="#ffffff" stroke="#1769e0" strokeWidth={1.7} strokeLinejoin="round" />
          </svg>
        </>
      )}

      {/* 任务栏 */}
      {!hideTaskbar && (
      <div className="mc-taskbar">
        {/* Start */}
        <div className="mc-tb-ico">
          <svg width="21" height="21" viewBox="0 0 24 24">
            <rect x="3" y="3" width="8.2" height="8.2" rx="1.2" fill="#60a5fa" />
            <rect x="12.8" y="3" width="8.2" height="8.2" rx="1.2" fill="#60a5fa" />
            <rect x="3" y="12.8" width="8.2" height="8.2" rx="1.2" fill="#60a5fa" />
            <rect x="12.8" y="12.8" width="8.2" height="8.2" rx="1.2" fill="#60a5fa" />
          </svg>
        </div>
        {/* Search */}
        <div className="mc-tb-ico">
          <svg width="20" height="20" viewBox="0 0 24 24" {...S} strokeWidth={2} stroke="rgba(255,255,255,0.82)">
            <circle cx="10.5" cy="10.5" r="5.5" />
            <path d="M15 15l4 4" />
          </svg>
        </div>
        {/* Explorer */}
        <div className="mc-tb-ico" style={{ background: "rgba(255,255,255,0.10)" }}>
          <svg width="21" height="21" viewBox="0 0 24 24">
            <path d="M3.5 7.2a1.7 1.7 0 0 1 1.7-1.7h4.1l1.7 1.8h7.8a1.7 1.7 0 0 1 1.7 1.7v8.3a1.7 1.7 0 0 1-1.7 1.7H5.2a1.7 1.7 0 0 1-1.7-1.7z" fill="#fbbf24" />
          </svg>
        </div>
        {/* Edge */}
        <div className="mc-tb-ico">
          <div style={{ width: 21, height: 21, borderRadius: "50% 50% 50% 50% / 60% 60% 40% 40%", background: "conic-gradient(from 210deg, #34d399, #38bdf8 45%, #2563eb 80%, #34d399)" }} />
        </div>
        {/* Code */}
        <div className="mc-tb-ico" style={{ background: "rgba(56,189,248,0.16)" }}>
          <svg width="20" height="20" viewBox="0 0 24 24" {...S} strokeWidth={2} stroke="#7dd3fc">
            <path d="M8.5 7.5L4 12l4.5 4.5M15.5 7.5L20 12l-4.5 4.5" />
          </svg>
        </div>
        {/* Terminal active */}
        <div className="mc-tb-ico" style={{ background: "rgba(255,255,255,0.14)", position: "relative" }}>
          <svg width="20" height="20" viewBox="0 0 24 24" {...S} strokeWidth={2} stroke="#e2e8f0">
            <path d="M5 7.5l4 4-4 4M11.5 16h7" />
          </svg>
          <span style={{ position: "absolute", bottom: -4.5, left: "50%", transform: "translateX(-50%)", width: 13, height: 2.6, borderRadius: 2, background: "#7aa7ff" }} />
        </div>
        <div className="mc-tb-right">
          <svg width="14" height="14" viewBox="0 0 24 24" {...S} strokeWidth={1.9} stroke="rgba(255,255,255,0.82)">
            <path d="M2.5 9.5a14 14 0 0 1 19 0M6 13a9 9 0 0 1 12 0M9.5 16.5a4 4 0 0 1 5 0" />
            <circle cx="12" cy="19.5" r="1" fill="rgba(255,255,255,0.82)" />
          </svg>
          <svg width="14" height="14" viewBox="0 0 24 24" {...S} strokeWidth={1.9} stroke="rgba(255,255,255,0.82)">
            <path d="M4 9.5v5h3.2l4.6 3.8V5.7L7.2 9.5zM15.5 9a4 4 0 0 1 0 6" />
          </svg>
          <svg width="17" height="14" viewBox="0 0 24 24" {...S} strokeWidth={1.9} stroke="rgba(255,255,255,0.82)">
            <rect x="2.5" y="8" width="16.5" height="8" rx="2" />
            <path d="M21 11v2" />
            <rect x="4.5" y="10" width="10" height="4" rx="0.8" fill="rgba(255,255,255,0.82)" stroke="none" />
          </svg>
          <div style={{ textAlign: "right", lineHeight: 1.15 }}>
            <div style={{ fontSize: 11.5, fontWeight: 500 }}>10:24 AM</div>
            <div style={{ fontSize: 10.5, opacity: 0.72 }}>2026/12/17</div>
          </div>
        </div>
      </div>
      )}
    </div>
  );
};

/* ================= 应用右侧面板（宽 456） ================= */
export const ModelComputerPanel: React.FC<{ f: number }> = ({ f }) => {
  const pulse = 0.65 + 0.35 * Math.sin(f / 3);
  const fsHover = f >= 162 && f < 169.5;
  const fsPressed = f >= 169.5 && f < 172;
  const panelScale = 430 / 1096;
  return (
    <div className="mc-panel">
      <style>{MC_CSS}</style>
      {/* 面板标签栏 */}
      <div className="mc-tabs">
        <div className="mc-tab-pill">
          <IcoMonitor s={15} />
          <span>Model computer</span>
          <span style={{ color: "#9aa0a6", display: "inline-flex" }}>
            <IcoClose s={13} />
          </span>
        </div>
        <div className="mc-tabs-add">
          <IcoPlus s={15} />
        </div>
      </div>

      {/* 模型电脑标题栏 */}
      <div className="mc-head">
        <div className="mc-head-l">
          <span className="mc-dot" />
          <div>
            <b>Model computer</b>
            <span>Model computer ready</span>
          </div>
        </div>
        <div className="mc-head-r">
          <div
            className="mc-fsbtn"
            style={{
              background: fsHover || fsPressed ? "#eef3fd" : "#ffffff",
              borderColor: fsHover || fsPressed ? "rgba(65,118,230,0.5)" : "rgba(0,0,0,.10)",
              color: fsHover || fsPressed ? "#4176e6" : "#61666b",
              transform: `scale(${fsPressed ? 0.92 : 1})`,
            }}
          >
            <IcoFullscreen s={16} />
          </div>
          <div className="mc-ghost" style={{ width: 96 }}>Export output</div>
          <div className="mc-ghost mc-danger" style={{ width: 104 }}>Stop and erase</div>
        </div>
      </div>

      {/* 舞台 */}
      <div className="mc-stage">
        <div className="mc-screen" style={{ width: 430, height: 684 * panelScale }}>
          <div style={{ width: 1096, height: 684, transform: `scale(${panelScale})`, transformOrigin: "0 0" }}>
            <ModelComputerDesktop f={f} />
          </div>
        </div>
        <div className="mc-badge" style={{ left: 20, bottom: 16, fontSize: 11.5, padding: "4px 10px" }}>
          <span style={{ width: 6, height: 6, borderRadius: 3, background: "#34d399", opacity: pulse }} />
          One-time sandbox · host untouched
        </div>
        <div className="mc-badge" style={{ right: 20, top: 14, fontSize: 11.5, padding: "4px 10px" }}>
          1280 × 800
        </div>
      </div>
    </div>
  );
};

/* ================= 全屏展示：铺满整个画面 1920×1080 ================= */
export const ModelComputerFullCanvas: React.FC<{ f: number }> = ({ f }) => {
  const pulse = 0.65 + 0.35 * Math.sin(f / 3);
  const stageH = 1022;
  const s = stageH / 684; // 桌面按高度铺满，宽度居中
  const offX = (1920 - 1096 * s) / 2;

  const WALLPAPER =
    "radial-gradient(ellipse 96% 96% at 50% 50%, rgba(0,4,22,0) 42%, rgba(0,4,22,0.5) 100%)," +
    "radial-gradient(ellipse 34% 40% at 51% 52%, rgba(205,242,255,0.55) 0%, rgba(100,172,255,0.38) 40%, rgba(20,70,170,0) 72%)," +
    "radial-gradient(ellipse 32% 40% at 58% 60%, rgba(70,140,255,0.40) 0%, rgba(10,40,120,0) 70%)," +
    "radial-gradient(ellipse 55% 60% at 8% 4%, rgba(30,74,186,0.60) 0%, rgba(4,14,44,0) 62%)," +
    "radial-gradient(ellipse 50% 56% at 94% 92%, rgba(60,66,214,0.48) 0%, rgba(6,15,50,0) 66%)," +
    "linear-gradient(158deg, #020a20 0%, #051c52 42%, #09307f 100%)";

  return (
    <div className="mc-full">
      <style>{MC_CSS}</style>
      <div className="mc-fullbar" style={{ height: 58, flex: "0 0 58px", padding: "0 24px" }}>
        <div className="mc-fullbar-l" style={{ gap: 12 }}>
          <span className="mc-dot" style={{ width: 11, height: 11, opacity: 0.75 + 0.25 * pulse }} />
          <b style={{ fontSize: 20 }}>Model computer</b>
          <span style={{ fontSize: 14 }}>Model computer ready</span>
          <span className="mc-live" style={{ marginLeft: 10, fontSize: 12.5, padding: "5px 12px" }}>
            <span style={{ width: 7, height: 7, borderRadius: 3.5, background: "#4ade80", opacity: pulse }} />
            LIVE
          </span>
        </div>
        <div className="mc-fullbar-r" style={{ gap: 10 }}>
          <span className="mc-darkbtn" style={{ height: 36, padding: "0 14px", fontSize: 14 }}>Export output</span>
          <span className="mc-darkbtn danger" style={{ height: 36, padding: "0 14px", fontSize: 14 }}>Stop and erase</span>
          <span className="mc-darkbtn exit" style={{ height: 36, padding: "0 14px", fontSize: 14 }}>
            <IcoFullscreen s={16} />
            Exit fullscreen
          </span>
        </div>
      </div>

      <div style={{ flex: 1, position: "relative", overflow: "hidden", background: WALLPAPER }}>
        {/* 全幅壁纸：Windows 11 Bloom 花瓣光晕 */}
        <div className="mc-bloom" style={{ width: 660, height: 500, left: 630, top: 250, borderRadius: "50%", filter: "blur(34px)",
          background: "radial-gradient(closest-side, rgba(215,245,255,0.85), rgba(110,185,255,0.35) 55%, rgba(40,100,220,0) 78%)" }} />
        {[
          { w: 980, h: 380, l: 470, t: 330, r: -26, g: "linear-gradient(90deg, rgba(140,210,255,0), rgba(175,232,255,0.5), rgba(90,160,255,0))" },
          { w: 940, h: 360, l: 520, t: 190, r: 42, g: "linear-gradient(90deg, rgba(90,160,255,0), rgba(130,200,255,0.42), rgba(60,110,230,0))" },
          { w: 900, h: 360, l: 560, t: 520, r: -76, g: "linear-gradient(90deg, rgba(70,120,240,0), rgba(110,175,255,0.38), rgba(50,90,210,0))" },
          { w: 860, h: 340, l: 500, t: 430, r: 104, g: "linear-gradient(90deg, rgba(80,120,235,0), rgba(120,170,255,0.34), rgba(60,90,210,0))" },
        ].map((p, i) => (
          <div key={i} className="mc-bloom" style={{ width: p.w, height: p.h, left: p.l, top: p.t, borderRadius: "50%",
            background: p.g, transform: `rotate(${p.r}deg)`, filter: "blur(30px)", mixBlendMode: "screen" }} />
        ))}
        <div className="mc-grain" />

        {/* Windows 桌面内容（放大铺满高度） */}
        <div style={{ position: "absolute", left: offX, top: 0, width: 1096, height: 684, transform: `scale(${s})`, transformOrigin: "0 0" }}>
          <ModelComputerDesktop f={f} transparentBg hideTaskbar />
        </div>

        {/* 全宽任务栏 */}
        <div className="mc-taskbar" style={{ height: 64, gap: 18 }}>
          <div className="mc-tb-ico" style={{ width: 38, height: 38 }}>
            <svg width="29" height="29" viewBox="0 0 24 24">
              <rect x="3" y="3" width="8.2" height="8.2" rx="1.2" fill="#60a5fa" />
              <rect x="12.8" y="3" width="8.2" height="8.2" rx="1.2" fill="#60a5fa" />
              <rect x="3" y="12.8" width="8.2" height="8.2" rx="1.2" fill="#60a5fa" />
              <rect x="12.8" y="12.8" width="8.2" height="8.2" rx="1.2" fill="#60a5fa" />
            </svg>
          </div>
          <div className="mc-tb-ico" style={{ width: 38, height: 38 }}>
            <svg width="27" height="27" viewBox="0 0 24 24" {...S} strokeWidth={2} stroke="rgba(255,255,255,0.82)">
              <circle cx="10.5" cy="10.5" r="5.5" />
              <path d="M15 15l4 4" />
            </svg>
          </div>
          <div className="mc-tb-ico" style={{ width: 38, height: 38, background: "rgba(255,255,255,0.10)" }}>
            <svg width="29" height="29" viewBox="0 0 24 24">
              <path d="M3.5 7.2a1.7 1.7 0 0 1 1.7-1.7h4.1l1.7 1.8h7.8a1.7 1.7 0 0 1 1.7 1.7v8.3a1.7 1.7 0 0 1-1.7 1.7H5.2a1.7 1.7 0 0 1-1.7-1.7z" fill="#fbbf24" />
            </svg>
          </div>
          <div className="mc-tb-ico" style={{ width: 38, height: 38 }}>
            <div style={{ width: 29, height: 29, borderRadius: "50% 50% 50% 50% / 60% 60% 40% 40%", background: "conic-gradient(from 210deg, #34d399, #38bdf8 45%, #2563eb 80%, #34d399)" }} />
          </div>
          <div className="mc-tb-ico" style={{ width: 38, height: 38, background: "rgba(56,189,248,0.16)" }}>
            <svg width="27" height="27" viewBox="0 0 24 24" {...S} strokeWidth={2} stroke="#7dd3fc">
              <path d="M8.5 7.5L4 12l4.5 4.5M15.5 7.5L20 12l-4.5 4.5" />
            </svg>
          </div>
          <div className="mc-tb-ico" style={{ width: 38, height: 38, background: "rgba(255,255,255,0.16)" }}>
            <svg width="27" height="27" viewBox="0 0 24 24" {...S} strokeWidth={2} stroke="#e2e8f0">
              <path d="M5 7.5l4 4-4 4M11.5 16h7" />
            </svg>
          </div>
          <div className="mc-tb-right" style={{ height: 64, right: 26, gap: 16 }}>
            <svg width="19" height="19" viewBox="0 0 24 24" {...S} strokeWidth={1.9} stroke="rgba(255,255,255,0.82)">
              <path d="M2.5 9.5a14 14 0 0 1 19 0M6 13a9 9 0 0 1 12 0M9.5 16.5a4 4 0 0 1 5 0" />
              <circle cx="12" cy="19.5" r="1" fill="rgba(255,255,255,0.82)" />
            </svg>
            <svg width="19" height="19" viewBox="0 0 24 24" {...S} strokeWidth={1.9} stroke="rgba(255,255,255,0.82)">
              <path d="M4 9.5v5h3.2l4.6 3.8V5.7L7.2 9.5zM15.5 9a4 4 0 0 1 0 6" />
            </svg>
            <svg width="23" height="19" viewBox="0 0 24 24" {...S} strokeWidth={1.9} stroke="rgba(255,255,255,0.82)">
              <rect x="2.5" y="8" width="16.5" height="8" rx="2" />
              <path d="M21 11v2" />
              <rect x="4.5" y="10" width="10" height="4" rx="0.8" fill="rgba(255,255,255,0.82)" stroke="none" />
            </svg>
            <div style={{ textAlign: "right", lineHeight: 1.16 }}>
              <div style={{ fontSize: 15, fontWeight: 500 }}>10:24 AM</div>
              <div style={{ fontSize: 13, opacity: 0.72 }}>2026/12/17</div>
            </div>
          </div>
        </div>

        {/* 屏幕角标 */}
        <div className="mc-badge" style={{ left: 28, bottom: 86, fontSize: 15, padding: "7px 15px" }}>
          <span style={{ width: 7, height: 7, borderRadius: 3.5, background: "#34d399", opacity: pulse }} />
          One-time sandbox · host untouched
        </div>
        <div className="mc-badge" style={{ right: 28, top: 20, fontSize: 15, padding: "7px 15px" }}>
          1280 × 800
        </div>
      </div>
    </div>
  );
};

/* ================= 迷你页面的独立设计渲染器（6 套版式 × 12 组配色 × 12 种主视觉） ================= */
const MiniVariantPage: React.FC<{ v: Variant; press: number }> = ({ v, press }) => {
  const p = v.palette;
  const ff = v.serif ? 'Georgia, "Times New Roman", serif' : '"Nexus En","Segoe UI",sans-serif';
  const nav = (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", height: 8, flex: "0 0 8px" }}>
      <span style={{ fontFamily: ff, fontSize: 6, fontWeight: 700, color: p.ink, letterSpacing: "-0.01em" }}>
        {v.brand}
        <span style={{ color: p.accent }}>.</span>
      </span>
      <div style={{ display: "flex", alignItems: "center", gap: 3.4 }}>
        <span style={{ width: 11, height: 1.7, borderRadius: 1, background: p.muted, opacity: 0.8 }} />
        <span style={{ width: 10, height: 1.7, borderRadius: 1, background: p.muted, opacity: 0.55 }} />
        <span style={{ width: 9, height: 1.7, borderRadius: 1, background: p.muted, opacity: 0.55 }} />
        <span style={{ width: 15, height: 6.4, borderRadius: 3.2, background: p.accent }} />
      </div>
    </div>
  );
  const vis = (w: number, h: number, mw: number, mh: number, radius = 5) => (
    <div style={{ width: w, height: h, borderRadius: radius, background: `linear-gradient(150deg, ${p.hero[0]} 0%, ${p.hero[1]} 55%, ${p.hero[2]} 100%)`, position: "relative", overflow: "hidden", flex: "0 0 auto", boxShadow: "0 2px 6px rgba(0,0,0,0.18)" }}>
      <div style={{ position: "absolute", inset: 0, background: "radial-gradient(ellipse at 72% 18%, rgba(255,255,255,0.34), transparent 55%)" }} />
      <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center" }}>
        <Motif kind={v.motif} p={p} w={mw} h={mh} />
      </div>
    </div>
  );
  const cardsRow = (h: number) => (
    <div style={{ display: "flex", gap: 3, flex: "0 0 auto" }}>
      {[0, 1, 2].map((i) => (
        <div key={i} style={{ flex: 1, height: h, borderRadius: 3, background: p.card, border: `0.7px solid ${p.border}`, display: "flex", alignItems: "center", gap: 2.4, padding: "0 2.6px", boxSizing: "border-box" }}>
          <span style={{ width: 6.5, height: 6.5, borderRadius: "50%", background: i === 0 ? p.accent : i === 1 ? p.accent2 : p.muted, flex: "0 0 auto" }} />
          <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 1.3 }}>
            <span style={{ width: "74%", height: 1.7, borderRadius: 1, background: p.ink, opacity: 0.78 }} />
            <span style={{ width: "48%", height: 1.3, borderRadius: 1, background: p.muted, opacity: 0.6 }} />
          </div>
          <span style={{ width: 9, height: 1.8, borderRadius: 1, background: p.muted, opacity: 0.75 }} />
        </div>
      ))}
    </div>
  );
  const subBars = (
    <div style={{ display: "flex", flexDirection: "column", gap: 1.7, marginTop: 3 }}>
      <span style={{ width: 76, height: 1.6, borderRadius: 1, background: p.muted, opacity: 0.65 }} />
      <span style={{ width: 56, height: 1.6, borderRadius: 1, background: p.muted, opacity: 0.48 }} />
    </div>
  );
  const title2 = (size: number, lh: number, align?: "center") => (
    <div style={{ fontFamily: ff, fontSize: size, lineHeight: `${lh}px`, fontWeight: 600, color: p.ink, textAlign: align, letterSpacing: v.serif ? "-0.02em" : "-0.03em", marginTop: 3 }}>
      {v.h1}
      <br />
      <span style={{ color: p.accent, fontStyle: v.serif ? "italic" : "normal" }}>{v.h2}</span>
    </div>
  );

  const root: React.CSSProperties = { height: "100%", display: "flex", flexDirection: "column", color: p.ink };

  /* 版式 2：左右分屏 */
  if (v.layout === 2) {
    return (
      <div style={{ ...root, flexDirection: "row", gap: 5 }}>
        <div style={{ width: 86, flex: "0 0 86px", borderRadius: 5, background: `linear-gradient(155deg, ${p.hero[0]}, ${p.hero[1]} 58%, ${p.hero[2]})`, position: "relative", overflow: "hidden" }}>
          <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center" }}>
            <Motif kind={v.motif} p={p} w={56} h={44} />
          </div>
          <span style={{ position: "absolute", left: 5, top: 5, fontFamily: ff, fontSize: 5.6, fontWeight: 700, color: p.card }}>{v.brand}.</span>
          <span style={{ position: "absolute", right: 5, bottom: 5, width: 18, height: 6.5, borderRadius: 3.2, background: p.card, opacity: 0.9 }} />
        </div>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
          {nav}
          {title2(8.2, 8.8)}
          {subBars}
          <div style={{ display: "flex", gap: 3, marginTop: 4 }}>
            <span style={{ width: 27, height: 7.6, borderRadius: 4, background: p.accent, transform: `scale(${1 - 0.1 * press})` }} />
            <span style={{ width: 20, height: 7.6, borderRadius: 4, border: `0.8px solid ${p.border}`, boxSizing: "border-box" }} />
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 2.6, marginTop: 5 }}>
            {[0, 1].map((i) => (
              <div key={i} style={{ height: 13, borderRadius: 3, background: p.card, border: `0.7px solid ${p.border}`, display: "flex", alignItems: "center", gap: 2.6, padding: "0 3px", boxSizing: "border-box" }}>
                <span style={{ width: 6.5, height: 6.5, borderRadius: 2, background: i === 0 ? p.accent2 : p.accent }} />
                <span style={{ flex: 1, height: 1.7, borderRadius: 1, background: p.ink, opacity: 0.7 }} />
                <span style={{ width: 10, height: 1.7, borderRadius: 1, background: p.muted, opacity: 0.7 }} />
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  /* 版式 4：应用仪表盘 */
  if (v.layout === 4) {
    return (
      <div style={{ ...root, flexDirection: "row", gap: 3.4 }}>
        <div style={{ width: 21, flex: "0 0 21px", borderRadius: 4, background: p.accent, display: "flex", flexDirection: "column", alignItems: "center", padding: "4px 0", gap: 4.6, boxSizing: "border-box" }}>
          <span style={{ width: 5.5, height: 5.5, borderRadius: "50%", background: p.card }} />
          {[0, 1, 2, 3].map((i) => (
            <span key={i} style={{ width: 8, height: 2, borderRadius: 1, background: p.card, opacity: i === 1 ? 0.95 : 0.48 }} />
          ))}
        </div>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 3.2 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", height: 7 }}>
            <span style={{ fontFamily: ff, fontSize: 5.8, fontWeight: 700, color: p.ink }}>{v.brand} dashboard</span>
            <div style={{ display: "flex", gap: 2.4, alignItems: "center" }}>
              <span style={{ width: 16, height: 5.6, borderRadius: 3, background: p.accent }} />
              <span style={{ width: 6.6, height: 6.6, borderRadius: "50%", background: p.accent2 }} />
            </div>
          </div>
          <div style={{ display: "flex", gap: 3 }}>
            {[0, 1].map((i) => (
              <div key={i} style={{ flex: 1, height: 28, borderRadius: 4, background: p.card, border: `0.7px solid ${p.border}`, padding: "3px 4px", boxSizing: "border-box" }}>
                <span style={{ display: "block", width: 16, height: 1.5, borderRadius: 1, background: p.muted, opacity: 0.75, marginBottom: 3 }} />
                <span style={{ display: "block", width: 26, height: 4.2, borderRadius: 2, background: i === 0 ? p.ink : p.accent, opacity: 0.92, marginBottom: 2.4 }} />
                <span style={{ display: "block", width: 12, height: 1.4, borderRadius: 1, background: p.accent2, opacity: 0.8 }} />
              </div>
            ))}
          </div>
          <div style={{ flex: 1, minHeight: 26, borderRadius: 4, background: p.card, border: `0.7px solid ${p.border}`, padding: "4px 5px", boxSizing: "border-box", display: "flex", flexDirection: "column" }}>
            <span style={{ width: 22, height: 1.5, borderRadius: 1, background: p.muted, opacity: 0.7, marginBottom: 3 }} />
            <div style={{ flex: 1, display: "flex", alignItems: "flex-end", gap: 3 }}>
              {[42, 68, 52, 86, 62, 96, 74].map((bh, i) => (
                <span key={i} style={{ flex: 1, height: `${bh}%`, borderRadius: 1.5, background: i % 2 === 0 ? p.accent : p.accent2, opacity: 0.9 }} />
              ))}
            </div>
          </div>
          <div style={{ display: "flex", gap: 3 }}>
            {[0, 1, 2].map((i) => (
              <div key={i} style={{ flex: 1, height: 9, borderRadius: 2.5, background: p.card, border: `0.7px solid ${p.border}`, display: "flex", alignItems: "center", gap: 2, padding: "0 2.4px", boxSizing: "border-box" }}>
                <span style={{ width: 3.6, height: 3.6, borderRadius: 2, background: i === 1 ? p.accent : p.muted }} />
                <span style={{ flex: 1, height: 1.5, borderRadius: 1, background: p.ink, opacity: 0.6 }} />
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  /* 版式 3：海报式 */
  if (v.layout === 3) {
    return (
      <div style={root}>
        {nav}
        <div style={{ marginTop: 3 }}>{title2(10, 9.6)}</div>
        <div style={{ display: "flex", gap: 4, marginTop: 4, flex: 1, minHeight: 0 }}>
          {vis(114, 60, 74, 52)}
          <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 3 }}>
            {[0, 1].map((i) => (
              <div key={i} style={{ flex: 1, borderRadius: 4, background: p.card, border: `0.7px solid ${p.border}`, display: "flex", flexDirection: "column", justifyContent: "center", gap: 2.4, padding: "0 4px", boxSizing: "border-box" }}>
                <span style={{ width: "64%", height: 2, borderRadius: 1, background: p.ink, opacity: 0.8 }} />
                <span style={{ width: "42%", height: 1.6, borderRadius: 1, background: i === 0 ? p.accent : p.accent2, opacity: 0.85 }} />
              </div>
            ))}
          </div>
        </div>
        <div style={{ height: 9, borderRadius: 3, background: p.accent, marginTop: 4, display: "flex", alignItems: "center", justifyContent: "center", gap: 5 }}>
          <span style={{ width: 26, height: 1.7, borderRadius: 1, background: p.card, opacity: 0.9 }} />
          <span style={{ width: 16, height: 1.7, borderRadius: 1, background: p.card, opacity: 0.6 }} />
          <span style={{ width: 22, height: 1.7, borderRadius: 1, background: p.card, opacity: 0.8 }} />
        </div>
      </div>
    );
  }

  /* 版式 5：编辑式网格 */
  if (v.layout === 5) {
    return (
      <div style={root}>
        {nav}
        <div style={{ display: "flex", gap: 5, marginTop: 4, flex: 1, minHeight: 0 }}>
          <div style={{ width: 86, flex: "0 0 86px", display: "flex", flexDirection: "column" }}>
            {title2(8.4, 9)}
            {subBars}
            <span style={{ marginTop: "auto", width: 34, height: 7.4, borderRadius: 4, background: p.accent, transform: `scale(${1 - 0.1 * press})` }} />
          </div>
          <div style={{ flex: 1, display: "grid", gridTemplateColumns: "1fr 1fr", gridTemplateRows: "1fr 1fr", gap: 2.6 }}>
            {[
              { g: `linear-gradient(150deg,${p.hero[0]},${p.hero[1]})`, m: v.motif },
              { g: p.accent, m: v.motif + 3 },
              { g: p.ink, m: v.motif + 6 },
              { g: `linear-gradient(150deg,${p.hero[1]},${p.hero[2]})`, m: v.motif + 9 },
            ].map((t, i) => (
              <div key={i} style={{ borderRadius: 4, background: t.g, position: "relative", overflow: "hidden", display: "grid", placeItems: "center" }}>
                <Motif kind={t.m} p={p} w={36} h={28} />
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  /* 版式 1：居中 Hero */
  if (v.layout === 1) {
    return (
      <div style={root}>
        {nav}
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", marginTop: 4 }}>
          <span style={{ width: 24, height: 1.8, borderRadius: 1, background: p.accent2, opacity: 0.9 }} />
        </div>
        {title2(8.6, 9.2, "center")}
        <div style={{ display: "flex", justifyContent: "center", marginTop: 3 }}>
          <span style={{ width: 66, height: 1.6, borderRadius: 1, background: p.muted, opacity: 0.6 }} />
        </div>
        <div style={{ display: "flex", justifyContent: "center", marginTop: 3.4 }}>
          <span style={{ width: 30, height: 7.8, borderRadius: 4, background: p.accent, transform: `scale(${1 - 0.1 * press})` }} />
        </div>
        <div style={{ marginTop: 4, borderRadius: 5, height: 36, background: `linear-gradient(150deg,${p.hero[0]},${p.hero[1]} 55%,${p.hero[2]})`, position: "relative", overflow: "hidden", display: "grid", placeItems: "center" }}>
          <div style={{ position: "absolute", inset: 0, background: "radial-gradient(ellipse at 70% 20%, rgba(255,255,255,0.32), transparent 55%)" }} />
          <Motif kind={v.motif} p={p} w={48} h={34} />
        </div>
        <div style={{ marginTop: 4 }}>{cardsRow(13)}</div>
      </div>
    );
  }

  /* 版式 0：左文右图 */
  return (
    <div style={root}>
      {nav}
      <div style={{ display: "flex", gap: 5, marginTop: 4, flex: 1, minHeight: 0 }}>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
          <span style={{ width: 32, height: 1.8, borderRadius: 1, background: p.accent2, opacity: 0.9 }} />
          {title2(8.4, 9)}
          {subBars}
          <div style={{ display: "flex", gap: 3, marginTop: 4 }}>
            <span style={{ width: 28, height: 7.8, borderRadius: 4, background: p.accent, transform: `scale(${1 - 0.1 * press})` }} />
            <span style={{ width: 19, height: 7.8, borderRadius: 4, border: `0.8px solid ${p.border}`, boxSizing: "border-box" }} />
          </div>
        </div>
        {vis(76, 56, 52, 42)}
      </div>
      <div style={{ marginTop: 4 }}>{cardsRow(15)}</div>
    </div>
  );
};

/* 轻量迷你页面的独立设计渲染器（4 套版式） */
const MicroVariantPage: React.FC<{ v: Variant; press: number }> = ({ v, press }) => {
  const p = v.palette;
  const ff = v.serif ? 'Georgia, "Times New Roman", serif' : '"Nexus En","Segoe UI",sans-serif';
  const nav = (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", height: 8, flex: "0 0 8px" }}>
      <span style={{ width: 24, height: 3.6, borderRadius: 1.5, background: p.ink, opacity: 0.85 }} />
      <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
        <span style={{ width: 9, height: 1.9, borderRadius: 1, background: p.muted, opacity: 0.75 }} />
        <span style={{ width: 8, height: 1.9, borderRadius: 1, background: p.muted, opacity: 0.5 }} />
        <span style={{ width: 13, height: 6, borderRadius: 3, background: p.accent }} />
      </div>
    </div>
  );
  const heroGrad = `linear-gradient(150deg,${p.hero[0]} 0%,${p.hero[1]} 55%,${p.hero[2]} 100%)`;
  const bars = (
    <>
      <div style={{ width: 44, height: 5.4, borderRadius: 2, background: p.ink, opacity: 0.9, marginBottom: 2.4 }} />
      <div style={{ width: 36, height: 5.4, borderRadius: 2, background: p.accent, marginBottom: 3.6 }} />
    </>
  );
  const cards = (
    <div style={{ display: "flex", gap: 3, marginTop: 4 }}>
      {[0, 1, 2].map((i) => (
        <div key={i} style={{ flex: 1, height: 15, borderRadius: 3, background: p.card, border: `0.7px solid ${p.border}`, display: "flex", alignItems: "center", gap: 2.4, padding: "0 2.6px", boxSizing: "border-box" }}>
          <span style={{ width: 6.6, height: 6.6, borderRadius: "50%", background: i === 0 ? p.accent : i === 1 ? p.accent2 : p.muted, flex: "0 0 auto" }} />
          <span style={{ flex: 1, height: 2.1, borderRadius: 1, background: p.ink, opacity: 0.7 }} />
          <span style={{ width: 8, height: 1.9, borderRadius: 1, background: p.muted, opacity: 0.7 }} />
        </div>
      ))}
    </div>
  );

  /* 仪表盘式 */
  if (v.layout % 4 === 3) {
    return (
      <div style={{ height: "100%", display: "flex", gap: 4, color: p.ink }}>
        <div style={{ width: 20, flex: "0 0 20px", borderRadius: 4, background: p.accent, display: "flex", flexDirection: "column", alignItems: "center", gap: 5, paddingTop: 5, boxSizing: "border-box" }}>
          <span style={{ width: 6, height: 6, borderRadius: "50%", background: p.card }} />
          {[0, 1, 2].map((i) => (
            <span key={i} style={{ width: 9, height: 2.2, borderRadius: 1, background: p.card, opacity: i === 0 ? 0.9 : 0.45 }} />
          ))}
        </div>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 3.4 }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span style={{ width: 32, height: 3.6, borderRadius: 1.5, background: p.ink, opacity: 0.85 }} />
            <span style={{ width: 16, height: 6, borderRadius: 3, background: p.accent }} />
          </div>
          <div style={{ display: "flex", gap: 3 }}>
            {[0, 1].map((i) => (
              <div key={i} style={{ flex: 1, height: 28, borderRadius: 4, background: p.card, border: `0.7px solid ${p.border}`, padding: "4px 4px", boxSizing: "border-box" }}>
                <span style={{ display: "block", width: 14, height: 2, borderRadius: 1, background: p.muted, opacity: 0.7, marginBottom: 3.6 }} />
                <span style={{ display: "block", width: 26, height: 4.6, borderRadius: 2, background: i === 0 ? p.ink : p.accent, marginBottom: 2.6 }} />
                <span style={{ display: "block", width: 12, height: 1.8, borderRadius: 1, background: p.accent2 }} />
              </div>
            ))}
          </div>
          <div style={{ flex: 1, minHeight: 26, borderRadius: 4, background: p.card, border: `0.7px solid ${p.border}`, padding: "4px 5px", boxSizing: "border-box", display: "flex", alignItems: "flex-end", gap: 3 }}>
            {[44, 70, 54, 88, 64, 96, 76].map((bh, i) => (
              <span key={i} style={{ flex: 1, height: `${bh}%`, borderRadius: 1.5, background: i % 2 === 0 ? p.accent : p.accent2, opacity: 0.9 }} />
            ))}
          </div>
          {cards}
        </div>
      </div>
    );
  }

  /* 居中 Hero */
  if (v.layout % 4 === 1) {
    return (
      <div style={{ height: "100%", display: "flex", flexDirection: "column", color: p.ink }}>
        {nav}
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", marginTop: 4 }}>
          <div style={{ width: 46, height: 5.6, borderRadius: 2, background: p.ink, opacity: 0.9, marginBottom: 2.6 }} />
          <div style={{ width: 38, height: 5.6, borderRadius: 2, background: p.accent, marginBottom: 4 }} />
          <span style={{ width: 30, height: 8, borderRadius: 4, background: p.ink, transform: `scale(${1 - 0.1 * press})` }} />
        </div>
        <div style={{ marginTop: 4, height: 44, borderRadius: 5, background: heroGrad, position: "relative", overflow: "hidden", display: "grid", placeItems: "center" }}>
          <div style={{ position: "absolute", inset: 0, background: "radial-gradient(ellipse at 70% 20%, rgba(255,255,255,0.32), transparent 55%)" }} />
          <Motif kind={v.motif} p={p} w={56} h={40} />
        </div>
        <div style={{ marginTop: 4 }}>{cards}</div>
      </div>
    );
  }

  /* 左图右文分屏 */
  if (v.layout % 4 === 2) {
    return (
      <div style={{ height: "100%", display: "flex", gap: 5, color: p.ink }}>
        <div style={{ width: 84, flex: "0 0 84px", borderRadius: 5, background: heroGrad, position: "relative", overflow: "hidden", display: "grid", placeItems: "center" }}>
          <div style={{ position: "absolute", inset: 0, background: "radial-gradient(ellipse at 72% 18%, rgba(255,255,255,0.32), transparent 55%)" }} />
          <Motif kind={v.motif} p={p} w={56} h={44} />
        </div>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
          {nav}
          <div style={{ marginTop: 4 }}>{bars}</div>
          <div style={{ width: 52, height: 2.2, borderRadius: 1, background: p.muted, opacity: 0.6, marginBottom: 2 }} />
          <div style={{ width: 42, height: 2.2, borderRadius: 1, background: p.muted, opacity: 0.45, marginBottom: 5 }} />
          <span style={{ width: 30, height: 8, borderRadius: 4, background: p.accent, marginBottom: 5, transform: `scale(${1 - 0.1 * press})` }} />
          {[0, 1].map((i) => (
            <div key={i} style={{ height: 14, borderRadius: 3, background: p.card, border: `0.7px solid ${p.border}`, display: "flex", alignItems: "center", gap: 2.6, padding: "0 3px", boxSizing: "border-box", marginBottom: 3 }}>
              <span style={{ width: 7, height: 7, borderRadius: 2, background: i === 0 ? p.accent2 : p.accent }} />
              <span style={{ flex: 1, height: 2.2, borderRadius: 1, background: p.ink, opacity: 0.65 }} />
            </div>
          ))}
        </div>
      </div>
    );
  }

  /* 左文右图 */
  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column", color: p.ink }}>
      {nav}
      <div style={{ display: "flex", gap: 5, marginTop: 4, flex: 1, minHeight: 0 }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          {bars}
          <div style={{ width: 52, height: 2.2, borderRadius: 1, background: p.muted, opacity: 0.6, marginBottom: 2 }} />
          <div style={{ width: 42, height: 2.2, borderRadius: 1, background: p.muted, opacity: 0.45, marginBottom: 5 }} />
          <div style={{ display: "flex", gap: 3 }}>
            <span style={{ width: 28, height: 8, borderRadius: 4, background: p.accent, transform: `scale(${1 - 0.1 * press})` }} />
            <span style={{ width: 19, height: 8, borderRadius: 4, border: `0.8px solid ${p.border}`, boxSizing: "border-box" }} />
          </div>
        </div>
        <div style={{ width: 78, height: 58, borderRadius: 5, background: heroGrad, position: "relative", overflow: "hidden", flex: "0 0 auto", display: "grid", placeItems: "center" }}>
          <div style={{ position: "absolute", inset: 0, background: "radial-gradient(ellipse at 72% 18%, rgba(255,255,255,0.32), transparent 55%)" }} />
          <Motif kind={v.motif} p={p} w={52} h={42} />
        </div>
      </div>
      {cards}
    </div>
  );
};

/* ================= 多模型阵列中的迷你屏幕（450×253，独立指针节奏） ================= */
const MODEL_COLORS = ["#4d8dff", "#a78bfa", "#f472b6", "#34d399", "#fbbf24", "#22d3ee", "#fb7185"];
const MINI_KEYS: [number, number, number][] = [
  [0, 332, 96],
  [7, 205, 158],
  [12, 205, 158],
  [20, 118, 136],
  [24, 118, 136],
  [32, 382, 82],
  [35, 382, 82],
  [40, 332, 96],
];

export const MiniModelScreen: React.FC<{ f: number; index: number }> = ({ f, index }) => {
  const col = MODEL_COLORS[index % MODEL_COLORS.length];
  const label = `M·${String(index + 1).padStart(2, "0")}`;
  const v = getVariant(index);
  const p = v.palette;
  const speed = 0.86 + (index % 4) * 0.12;
  const tau = ((((f * speed + index * 6.7) % 40) + 40) % 40);
  const [ptx, pty] = pathAt(tau, MINI_KEYS);
  const tri = (ct: number, w: number) => {
    const u = (tau - ct) / w;
    return u >= 0 && u <= 1 ? Math.sin(Math.PI * u) : 0;
  };
  const press = Math.max(tri(10, 4), tri(22, 4), tri(33, 4));
  let ripple: { x: number; y: number; p: number } | null = null;
  for (const ct of [10, 22, 33]) {
    if (tau >= ct && tau <= ct + 6) {
      const [rx, ry] = pathAt(ct, MINI_KEYS);
      ripple = { x: rx, y: ry, p: (tau - ct) / 6 };
    }
  }
  const termFocus = tau >= 22 && tau < 31;
  const caret = Math.floor((f + index * 1.7) / 3) % 2 === 0;

  return (
    <div style={{ width: 450, height: 253, position: "relative", overflow: "hidden", background: "#04070e", fontFamily: '"Nexus En","Segoe UI",sans-serif' }}>
      {/* 迷你顶栏 */}
      <div style={{ height: 16, display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 6px", background: "linear-gradient(180deg,#101828,#0b1220)", borderBottom: "1px solid rgba(255,255,255,0.08)", boxSizing: "border-box" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 3.5 }}>
          <span style={{ width: 4, height: 4, borderRadius: 2, background: "#22c55e", opacity: 0.7 + 0.3 * Math.sin((f + index * 5) / 4) }} />
          <span style={{ color: "#eef2fa", fontSize: 6.4, fontWeight: 600, letterSpacing: 0.2 }}>Model computer</span>
          <span style={{ color: "rgba(255,255,255,0.45)", fontSize: 5.7 }}>ready</span>
          <span style={{ marginLeft: 3, color: "#7dd3fc", fontSize: 5.6, fontFamily: '"Nexus Mono",monospace', letterSpacing: 0.3, opacity: 0.9 }}>LIVE</span>
        </div>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 2.6, padding: "1px 4px", borderRadius: 4, background: "rgba(255,255,255,0.09)", border: "1px solid rgba(255,255,255,0.14)" }}>
          <span style={{ width: 3.4, height: 3.4, borderRadius: 2, background: col }} />
          <span style={{ fontFamily: '"Nexus Mono",monospace', fontSize: 5.8, color: "#f1f5f9", letterSpacing: 0.4 }}>{label}</span>
        </span>
      </div>

      {/* 迷你桌面（同一套 Windows 壁纸） */}
      <div style={{ position: "absolute", top: 16, left: 0, right: 0, bottom: 0, overflow: "hidden",
        background:
          "radial-gradient(ellipse 96% 96% at 50% 50%, rgba(0,4,22,0) 45%, rgba(0,4,22,0.45) 100%)," +
          "radial-gradient(ellipse 44% 46% at 52% 56%, rgba(190,232,255,0.62) 0%, rgba(86,152,250,0.40) 38%, rgba(12,45,120,0) 72%)," +
          "radial-gradient(ellipse 55% 60% at 10% 6%, rgba(34,78,190,0.6) 0%, rgba(4,14,44,0) 62%)," +
          "linear-gradient(158deg,#020a20 0%,#051c52 42%,#09307f 100%)" }}>
        <div style={{ position: "absolute", width: 180, height: 120, left: 120, top: 44, borderRadius: "50%", background: "radial-gradient(closest-side, rgba(200,240,255,0.5), rgba(100,170,255,0) 75%)", filter: "blur(8px)", mixBlendMode: "screen" }} />
        <div style={{ position: "absolute", width: 150, height: 100, left: 70, top: 80, borderRadius: "50%", background: "linear-gradient(90deg, rgba(140,210,255,0), rgba(150,210,255,0.35), rgba(90,160,255,0))", transform: "rotate(-24deg)", filter: "blur(7px)", mixBlendMode: "screen" }} />
        <div className="mc-grain" style={{ opacity: 0.08 }} />

        {/* 迷你桌面图标 */}
        <div style={{ position: "absolute", left: 6, top: 8, display: "flex", flexDirection: "column", alignItems: "center", gap: 8 }}>
          {[
            { g: "linear-gradient(135deg,#e8f2ff,#9eb7d4)" },
            { g: "linear-gradient(135deg,#ffe59a,#e9a428)" },
            { g: "linear-gradient(135deg,#3a3d44,#14161b)" },
          ].map((b, i) => (
            <div key={i} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 2 }}>
              <div style={{ width: 15, height: 14, borderRadius: 3, background: b.g, boxShadow: "0 2px 4px rgba(0,0,0,0.35), inset 0 0 0 0.6px rgba(255,255,255,0.4)" }} />
              <span style={{ width: 17, height: 1.8, borderRadius: 1, background: "rgba(255,255,255,0.55)" }} />
            </div>
          ))}
        </div>

        {/* 迷你终端 */}
        <div style={{ position: "absolute", left: 65, top: 53, width: 178, height: 97, borderRadius: 4, background: "#0c0c0c",
          border: termFocus ? "1px solid rgba(90,150,255,0.85)" : "0.6px solid rgba(255,255,255,0.16)",
          boxShadow: termFocus ? "0 0 0 2.5px rgba(65,118,230,0.25), 0 10px 20px rgba(0,0,0,0.5)" : "0 10px 20px rgba(0,0,0,0.45)", overflow: "hidden", boxSizing: "border-box" }}>
          <div style={{ height: 8.5, background: "#1f1f1f", display: "flex", alignItems: "center", gap: 2.5, padding: "0 3px" }}>
            <span style={{ width: 16, height: 6, borderRadius: "2px 2px 0 0", background: "#2c2c2c", display: "grid", placeItems: "center" }}>
              <span style={{ width: 2.6, height: 2.6, borderRadius: 1, background: "#7dd3fc" }} />
            </span>
            <span style={{ width: 22, height: 1.6, borderRadius: 1, background: "rgba(255,255,255,0.26)" }} />
          </div>
          <div style={{ padding: "4px 5px", display: "flex", flexDirection: "column", gap: 2.3 }}>
            <div style={{ display: "flex", gap: 2, alignItems: "center" }}><span style={{ width: 8, height: 2, borderRadius: 1, background: "#f0c674" }} /><span style={{ width: 40, height: 2, borderRadius: 1, background: "#e4e4e4" }} /></div>
            <span style={{ width: 33, height: 1.7, borderRadius: 1, background: "#7d8594" }} />
            <div style={{ display: "flex", gap: 2, alignItems: "center" }}><span style={{ width: 8, height: 2, borderRadius: 1, background: "#f0c674" }} /><span style={{ width: 36, height: 2, borderRadius: 1, background: "#e4e4e4" }} /></div>
            <span style={{ width: 42, height: 1.7, borderRadius: 1, background: "#41d392" }} />
            <span style={{ width: 38, height: 1.7, borderRadius: 1, background: "#63b3ed" }} />
            <div style={{ display: "flex", gap: 2, alignItems: "center" }}><span style={{ width: 8, height: 2, borderRadius: 1, background: "#f0c674" }} /><span style={{ width: 27, height: 2, borderRadius: 1, background: "#e4e4e4" }} /><span style={{ width: 3, height: 4.5, background: "#f0f0f0", opacity: caret ? 1 : 0 }} /></div>
          </div>
        </div>

        {/* 迷你浏览器：每个屏幕独立设计的页面 */}
        <div style={{ position: "absolute", left: 168, top: 44, width: 228, height: 157, borderRadius: 4, background: "#ffffff", boxShadow: "0 12px 26px rgba(2,10,35,0.58), 0 0 0 0.6px rgba(0,0,0,0.28)", overflow: "hidden" }}>
          <div style={{ height: 8, background: "linear-gradient(180deg,#e8eaef,#dde0e6)", display: "flex", alignItems: "flex-end", padding: "0 3px", gap: 2 }}>
            <div style={{ width: 63, height: 6.5, background: "#fff", borderRadius: "2px 2px 0 0", display: "flex", alignItems: "center", gap: 2, padding: "0 3px", boxSizing: "border-box" }}>
              <span style={{ width: 3.4, height: 3.4, borderRadius: 1, background: p.accent }} />
              <span style={{ width: 30, height: 1.7, borderRadius: 1, background: "#6b7280" }} />
            </div>
          </div>
          <div style={{ height: 8, background: "#ffffff", borderBottom: "0.6px solid #e6e8ec", display: "flex", alignItems: "center", gap: 2, padding: "0 4px", boxSizing: "border-box" }}>
            <span style={{ width: 3, height: 3, borderRadius: "50%", border: "0.6px solid #6b7280", flex: "0 0 auto" }} />
            <span style={{ flex: 1, height: 4.4, borderRadius: 3, background: "#f1f3f4", display: "flex", alignItems: "center", padding: "0 2px", boxSizing: "border-box" }}>
              <span style={{ width: 22, height: 1.6, borderRadius: 1, background: "#9aa0a6" }} />
            </span>
            <span style={{ width: 3.4, height: 3.4, borderRadius: "50%", background: p.accent, flex: "0 0 auto" }} />
          </div>
          <div style={{ position: "relative", height: 140.5, background: p.bg, padding: "4px 7px", boxSizing: "border-box", overflow: "hidden" }}>
            <MiniVariantPage v={v} press={press} />
          </div>
        </div>

        {/* 迷你任务栏 */}
        <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 16, background: "rgba(14,22,42,0.68)", borderTop: "0.6px solid rgba(255,255,255,0.14)", display: "flex", alignItems: "center", justifyContent: "center", gap: 4 }}>
          {["#60a5fa", "#fbbf24", "#38bdf8", "#e2e8f0", "#23262d"].map((c, i) => (
            <span key={i} style={{ width: 7.5, height: 7.5, borderRadius: 2, background: c, opacity: i === 3 ? 0.5 : 0.92 }} />
          ))}
          <div style={{ position: "absolute", right: 5, display: "flex", alignItems: "center", gap: 2.4 }}>
            <span style={{ width: 15, height: 1.7, borderRadius: 1, background: "rgba(255,255,255,0.78)" }} />
            <span style={{ width: 4, height: 1.7, borderRadius: 1, background: "rgba(255,255,255,0.5)" }} />
          </div>
        </div>

        {/* 该模型自己的指针与点击波纹 */}
        <svg width={13} height={13} viewBox="0 0 24 24" style={{ position: "absolute", left: ptx - 2.9, top: pty - 2.2, pointerEvents: "none", filter: "drop-shadow(0 1.5px 2px rgba(0,0,0,0.45))", transform: `scale(${1 - 0.15 * press})`, transformOrigin: "22% 16%", zIndex: 7 }}>
          <path d="M5 3.8 19 12l-6.3 1.8L9.5 20 5 3.8Z" fill="#ffffff" stroke={col} strokeWidth={2} strokeLinejoin="round" />
        </svg>
        {ripple && (
          <div style={{ position: "absolute", left: ripple.x - 3, top: ripple.y - 3, width: 6, height: 6, borderRadius: "50%", border: `1.5px solid ${col}`, transform: `scale(${1 + 3.2 * ripple.p})`, opacity: 1 - ripple.p, pointerEvents: "none", zIndex: 6 }} />
        )}
      </div>
    </div>
  );
};

/* ================= 超大量阵列专用的轻量迷你屏幕（页面同样独立设计） ================= */
export const MicroModelScreen: React.FC<{ f: number; index: number }> = ({ f, index }) => {
  const col = MODEL_COLORS[index % MODEL_COLORS.length];
  const v = getVariant(index);
  const p = v.palette;
  const speed = 0.82 + (index % 5) * 0.09;
  const tau = ((((f * speed + index * 5.3) % 40) + 40) % 40);
  const [ptx, pty] = pathAt(tau, MINI_KEYS);
  const press =
    tau >= 9 && tau < 13
      ? Math.sin((Math.PI * (tau - 9)) / 4)
      : tau >= 21 && tau < 25
        ? Math.sin((Math.PI * (tau - 21)) / 4)
        : tau >= 32 && tau < 36
          ? Math.sin((Math.PI * (tau - 32)) / 4)
          : 0;
  let ripple: { x: number; y: number; p: number } | null = null;
  for (const ct of [10, 22, 33]) {
    if (tau >= ct && tau <= ct + 6) {
      const [rx, ry] = pathAt(ct, MINI_KEYS);
      ripple = { x: rx, y: ry, p: (tau - ct) / 6 };
    }
  }
  const caret = Math.floor((f + index * 1.9) / 3.5) % 2 === 0;

  return (
    <div
      style={{
        width: 450,
        height: 253,
        position: "relative",
        overflow: "hidden",
        fontFamily: '"Nexus En","Segoe UI",sans-serif',
        background:
          "radial-gradient(ellipse 46% 48% at 52% 56%, rgba(180,228,255,0.6) 0%, rgba(80,145,245,0.36) 40%, rgba(12,45,120,0) 74%)," +
          "radial-gradient(ellipse 58% 62% at 8% 6%, rgba(32,76,188,0.62) 0%, rgba(4,14,44,0) 64%)," +
          "linear-gradient(158deg,#020a20 0%,#051c52 42%,#09307f 100%)",
      }}
    >
      {/* 顶栏 */}
      <div style={{ position: "absolute", left: 0, top: 0, right: 0, height: 16, background: "linear-gradient(180deg,#101828,#0b1220)", borderBottom: "1px solid rgba(255,255,255,0.08)", display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 6px", boxSizing: "border-box" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 3.4 }}>
          <span style={{ width: 4, height: 4, borderRadius: 2, background: "#22c55e" }} />
          <span style={{ width: 40, height: 2.6, borderRadius: 2, background: "rgba(232,238,250,0.88)" }} />
          <span style={{ width: 13, height: 2, borderRadius: 1, background: "rgba(255,255,255,0.36)" }} />
        </div>
        <span style={{ width: 24, height: 9, borderRadius: 3, background: "rgba(255,255,255,0.08)", border: "1px solid rgba(255,255,255,0.16)", display: "flex", alignItems: "center", justifyContent: "center", gap: 2 }}>
          <span style={{ width: 3.4, height: 3.4, borderRadius: 2, background: col }} />
          <span style={{ width: 11, height: 1.8, borderRadius: 1, background: "rgba(255,255,255,0.75)" }} />
        </span>
      </div>

      {/* 桌面图标 */}
      <div style={{ position: "absolute", left: 8, top: 24, width: 15, height: 14, borderRadius: 3, background: "#cfe2f7", boxShadow: "0 2px 4px rgba(0,0,0,0.3)" }} />
      <div style={{ position: "absolute", left: 8, top: 60, width: 15, height: 14, borderRadius: 3, background: "#f3b93c", boxShadow: "0 2px 4px rgba(0,0,0,0.3)" }} />

      {/* 终端 */}
      <div style={{ position: "absolute", left: 65, top: 53, width: 178, height: 97, borderRadius: 4, background: "#0c0c0c", boxShadow: "0 8px 18px rgba(0,0,0,0.45)", overflow: "hidden" }}>
        <div style={{ height: 9, background: "#1f1f1f", display: "flex", alignItems: "center", gap: 3, padding: "0 4px", boxSizing: "border-box" }}>
          <span style={{ width: 16, height: 5, borderRadius: 2, background: "#2e2e2e" }} />
          <span style={{ width: 22, height: 1.8, borderRadius: 1, background: "rgba(255,255,255,0.24)" }} />
        </div>
        <div style={{ padding: "5px 6px", display: "flex", flexDirection: "column", gap: 3 }}>
          <div style={{ display: "flex", gap: 2.5 }}><span style={{ width: 10, height: 2.2, borderRadius: 1, background: "#f0c674" }} /><span style={{ width: 44, height: 2.2, borderRadius: 1, background: "#e4e4e4" }} /></div>
          <span style={{ width: 34, height: 2, borderRadius: 1, background: "#7d8594" }} />
          <div style={{ display: "flex", gap: 2.5 }}><span style={{ width: 10, height: 2.2, borderRadius: 1, background: "#f0c674" }} /><span style={{ width: 38, height: 2.2, borderRadius: 1, background: "#e4e4e4" }} /></div>
          <span style={{ width: 46, height: 2, borderRadius: 1, background: "#41d392" }} />
          <span style={{ width: 40, height: 2, borderRadius: 1, background: "#63b3ed" }} />
          <div style={{ display: "flex", gap: 2.5, alignItems: "center" }}><span style={{ width: 10, height: 2.2, borderRadius: 1, background: "#f0c674" }} /><span style={{ width: 28, height: 2.2, borderRadius: 1, background: "#e4e4e4" }} /><span style={{ width: 3.4, height: 5, background: "#fff", opacity: caret ? 1 : 0 }} /></div>
        </div>
      </div>

      {/* 浏览器：独立设计的页面 */}
      <div style={{ position: "absolute", left: 168, top: 44, width: 228, height: 157, borderRadius: 4, background: "#ffffff", boxShadow: "0 12px 26px rgba(2,10,35,0.55)", overflow: "hidden" }}>
        <div style={{ height: 9, background: "#dfe3ea", display: "flex", alignItems: "flex-end", padding: "0 4px", boxSizing: "border-box" }}>
          <span style={{ width: 52, height: 7, borderRadius: "2px 2px 0 0", background: "#ffffff", display: "flex", alignItems: "center", gap: 2, padding: "0 3px", boxSizing: "border-box" }}>
            <span style={{ width: 3.4, height: 3.4, borderRadius: 1, background: p.accent }} />
            <span style={{ width: 24, height: 1.8, borderRadius: 1, background: "#6b7280" }} />
          </span>
        </div>
        <div style={{ height: 9, background: "#ffffff", borderBottom: "0.6px solid #e6e8ec", display: "flex", alignItems: "center", gap: 3, padding: "0 4px", boxSizing: "border-box" }}>
          <span style={{ width: 5, height: 5, borderRadius: "50%", border: "0.8px solid #6b7280", boxSizing: "border-box", flex: "0 0 auto" }} />
          <span style={{ flex: 1, height: 5, borderRadius: 3, background: "#f1f3f4", display: "flex", alignItems: "center", padding: "0 2px", boxSizing: "border-box" }}>
            <span style={{ width: 24, height: 2, borderRadius: 1, background: "#9aa0a6" }} />
          </span>
          <span style={{ width: 4.4, height: 4.4, borderRadius: "50%", background: p.accent, flex: "0 0 auto" }} />
        </div>
        <div style={{ height: 139, background: p.bg, padding: "4px 7px", boxSizing: "border-box", overflow: "hidden" }}>
          <MicroVariantPage v={v} press={press} />
        </div>
      </div>

      {/* 任务栏 */}
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 16, background: "rgba(14,22,42,0.66)", borderTop: "0.6px solid rgba(255,255,255,0.14)", display: "flex", alignItems: "center", justifyContent: "center", gap: 4 }}>
        {["#60a5fa", "#fbbf24", "#38bdf8", "#23262d"].map((c, i) => (
          <span key={i} style={{ width: 7, height: 7, borderRadius: 2, background: c, opacity: 0.9 }} />
        ))}
        <span style={{ position: "absolute", right: 5, width: 16, height: 2, borderRadius: 1, background: "rgba(255,255,255,0.7)" }} />
      </div>

      {/* 该模型的独立指针与点击波纹 */}
      <svg width={13} height={13} viewBox="0 0 24 24" style={{ position: "absolute", left: ptx - 2.9, top: pty - 2.2, pointerEvents: "none", filter: "drop-shadow(0 1.5px 2px rgba(0,0,0,0.45))", transform: `scale(${1 - 0.15 * press})`, transformOrigin: "22% 16%", zIndex: 7 }}>
        <path d="M5 3.8 19 12l-6.3 1.8L9.5 20 5 3.8Z" fill="#ffffff" stroke={col} strokeWidth={2} strokeLinejoin="round" />
      </svg>
      {ripple && (
        <div style={{ position: "absolute", left: ripple.x - 3, top: ripple.y - 3, width: 6, height: 6, borderRadius: "50%", border: `1.5px solid ${col}`, transform: `scale(${1 + 3.2 * ripple.p})`, opacity: 1 - ripple.p, pointerEvents: "none", zIndex: 6 }} />
      )}
    </div>
  );
};

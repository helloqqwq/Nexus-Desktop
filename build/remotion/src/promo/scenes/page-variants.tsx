import React from "react";

/**
 * 多模型阵列中「独立设计」的页面变体生成器：
 * 每个 index 确定性生成一套独有的品牌、配色、版式、Hero 主视觉与文案，
 * 让阵列里的每一块屏幕展示不同模型做出的不同网页。
 */
export type Palette = {
  bg: string;
  ink: string;
  muted: string;
  accent: string;
  accent2: string;
  hero: [string, string, string];
  card: string;
  border: string;
  dark?: boolean;
};

export type Variant = {
  brand: string;
  h1: string;
  h2: string;
  sub: string;
  cta: string;
  palette: Palette;
  layout: number; // 0..5
  motif: number; // 0..11
  serif: boolean;
  nav: [string, string, string];
  cards: { title: string; sub: string; price?: string }[];
};

const PALETTES: Palette[] = [
  { bg: "#fbf8f4", ink: "#231f1c", muted: "#a39a90", accent: "#9a5b2a", accent2: "#1c1917", hero: ["#4a2c18", "#7a4523", "#e8b27a"], card: "#ffffff", border: "#eae1d4" },
  { bg: "#f4f8f3", ink: "#14261c", muted: "#7d937f", accent: "#2f7d4f", accent2: "#173d2a", hero: ["#173d2a", "#2f7d4f", "#8fd0a4"], card: "#ffffff", border: "#dce8dd" },
  { bg: "#0d1117", ink: "#f2f5fa", muted: "#8b95a5", accent: "#5b8cff", accent2: "#b388ff", hero: ["#141b2d", "#24335c", "#5b8cff"], card: "#161d2b", border: "#263145", dark: true },
  { bg: "#fff6f3", ink: "#2a1614", muted: "#b08b85", accent: "#e8563f", accent2: "#ff8a5c", hero: ["#3a1310", "#e8563f", "#ffb08a"], card: "#ffffff", border: "#f3ddd7" },
  { bg: "#f8f5ff", ink: "#221a38", muted: "#9288ae", accent: "#7c5cff", accent2: "#c084fc", hero: ["#241a4d", "#7c5cff", "#d9c2ff"], card: "#ffffff", border: "#e6ddfb" },
  { bg: "#f2f8fb", ink: "#102a3a", muted: "#7f99a8", accent: "#0e7ea8", accent2: "#38bdf8", hero: ["#062c40", "#0e7ea8", "#7dd3fc"], card: "#ffffff", border: "#d5e7ef" },
  { bg: "#fffaf0", ink: "#2e2110", muted: "#a9977a", accent: "#d98a1c", accent2: "#f6b93b", hero: ["#5a3008", "#d98a1c", "#ffd98a"], card: "#ffffff", border: "#f3e6cf" },
  { bg: "#fff5f8", ink: "#33141f", muted: "#b08b98", accent: "#d6336c", accent2: "#f783ac", hero: ["#4a1026", "#d6336c", "#ffc2d4"], card: "#ffffff", border: "#f6dbe4" },
  { bg: "#f6f6f7", ink: "#141416", muted: "#8e8e95", accent: "#141416", accent2: "#6b6bff", hero: ["#1b1b1f", "#3c3c46", "#9b9ba8"], card: "#ffffff", border: "#e4e4e8" },
  { bg: "#f1fbf9", ink: "#0f2e2a", muted: "#7ea39d", accent: "#0d9488", accent2: "#5eead4", hero: ["#053b36", "#0d9488", "#99f6e4"], card: "#ffffff", border: "#cfeae6" },
  { bg: "#f4f6ff", ink: "#131a3a", muted: "#8790b3", accent: "#3b5bdb", accent2: "#74c0fc", hero: ["#0e1640", "#3b5bdb", "#a5d8ff"], card: "#ffffff", border: "#dbe1f5" },
  { bg: "#0a0a0f", ink: "#f5f5f7", muted: "#9a9aa8", accent: "#d946ef", accent2: "#22d3ee", hero: ["#1a0a26", "#7c1fa8", "#22d3ee"], card: "#17141f", border: "#2c2438", dark: true },
];

const BRANDS = [
  "atlas", "nori", "kite", "sable", "pico", "halo", "verve", "terra", "orion", "mint", "mono", "echo",
  "flora", "pulse", "drift", "onyx", "cobalt", "amber", "vireo", "quill", "ember", "solis", "nimbus", "tidal",
  "aero", "plume", "juniper", "lucid", "nova", "zenith", "pixel", "sprout", "harbor", "cinder", "bloom", "koda",
  "linen", "mosaic", "orbit", "opal", "pebble", "relay", "summit", "tandem", "violet", "willow", "yuzu", "zephyr",
];

const HEADLINES: [string, string][] = [
  ["Design that", "feels alive."],
  ["Build faster,", "ship calmer."],
  ["Ideas into", "interfaces."],
  ["Quiet tools", "for loud work."],
  ["Space to", "think bigger."],
  ["Simple plans,", "bold outcomes."],
  ["Data that", "tells stories."],
  ["Craft every", "pixel."],
  ["Ship with", "confidence."],
  ["Sound made", "visible."],
  ["Stories in", "motion."],
  ["Money made", "simple."],
  ["Less noise,", "more signal."],
  ["Small team,", "big leaps."],
  ["Future of", "everyday."],
  ["Rooted in", "craft."],
  ["Light, fast,", "yours."],
  ["Open doors,", "open minds."],
  ["Good things", "take shape."],
  ["Made for", "the moment."],
  ["Playful by", "design."],
  ["Clear paths,", "bright days."],
  ["New ways", "to gather."],
  ["Time well", "spent."],
  ["Built to", "last."],
  ["Fresh takes,", "daily."],
  ["Every detail,", "considered."],
  ["Move with", "intent."],
  ["A calmer", "internet."],
  ["Tools that", "disappear."],
  ["Ideas worth", "sharing."],
  ["Small moves,", "big shifts."],
];

const SUBS = [
  "Small-batch roasts and a sunlit room.",
  "A calmer space for ambitious work.",
  "Fast pages, clear stories, zero noise.",
  "Everything you need. Nothing you don't.",
  "Made with care, measured in detail.",
  "Turn rough sparks into real products.",
];

const NAVS: [string, string, string][] = [
  ["Work", "Studio", "Contact"],
  ["Menu", "Story", "Visit"],
  ["Product", "Pricing", "Docs"],
  ["Shop", "Journal", "About"],
  ["Explore", "Cases", "Contact"],
  ["Features", "Company", "Login"],
];

const CARDSET: { title: string; sub: string; price?: string }[][] = [
  [
    { title: "Espresso", sub: "Cocoa & cherry", price: "$3.50" },
    { title: "Flat white", sub: "Silky microfoam", price: "$4.80" },
    { title: "Cold brew", sub: "18-hour steep", price: "$5.20" },
  ],
  [
    { title: "Starter", sub: "For personal sites", price: "$12" },
    { title: "Studio", sub: "For growing teams", price: "$48" },
    { title: "Scale", sub: "For platforms", price: "$120" },
  ],
  [
    { title: "Sprout", sub: "Desktop plants", price: "$24" },
    { title: "Grove", sub: "Full indoor kit", price: "$58" },
    { title: "Bloom", sub: "Seasonal box", price: "$76" },
  ],
  [
    { title: "Essays", sub: "Monthly essays", price: "$4" },
    { title: "Projects", sub: "Open build logs", price: "$9" },
    { title: "Letters", sub: "Weekly notes", price: "$6" },
  ],
  [
    { title: "Fast UI", sub: "Ready components", price: "$19" },
    { title: "Motion", sub: "Loops & easings", price: "$29" },
    { title: "Sound", sub: "Tiny SFX pack", price: "$15" },
  ],
];

/* 每个页面确定性生成独立的品牌 / 配色 / 版式 / 主视觉 / 文案 */
export const getVariant = (index: number): Variant => {
  const wrap = (n: number, m: number) => ((n % m) + m) % m;
  const cycle = Math.floor(index / 48);
  const brand = BRANDS[wrap(index, BRANDS.length)];
  const head = HEADLINES[wrap(index * 7 + cycle * 11, HEADLINES.length)];
  const palette = PALETTES[wrap(index * 5 + cycle * 3 + Math.floor(index / 11), PALETTES.length)];
  const layout = wrap(index * 3 + cycle, 6);
  const motif = wrap(index * 5 + cycle * 2, 12);
  const serif = (index + cycle) % 2 === 0;
  const nav = NAVS[wrap(index * 2 + cycle, NAVS.length)];
  const cards = CARDSET[wrap(index * 2 + Math.floor(index / 7), CARDSET.length)];
  return {
    brand,
    h1: head[0],
    h2: head[1],
    sub: SUBS[wrap(index * 3 + cycle, SUBS.length)],
    cta: ["Get started", "Explore", "Try free", "Shop now", "Join in", "View work"][wrap(index, 6)],
    palette,
    layout,
    motif,
    serif,
    nav,
    cards,
  };
};

/* ---------------- 主视觉图形（按变体 motif 切换，配色跟随调色板） ---------------- */
export const Motif: React.FC<{ kind: number; p: Palette; w?: number; h?: number; soft?: boolean }> = ({
  kind,
  p,
  w = 64,
  h = 48,
  soft,
}) => {
  const a1 = p.accent;
  const a2 = p.accent2;
  const cream = soft ? "#ffffff" : p.card;
  const baseSvg = (children: React.ReactNode) => (
    <svg width={w} height={h} viewBox="0 0 64 48" style={{ display: "block" }}>
      {children}
    </svg>
  );
  switch (kind % 12) {
    case 0: // 咖啡杯
      return baseSvg(
        <>
          <ellipse cx="32" cy="40" rx="22" ry="4" fill="rgba(0,0,0,0.16)" />
          <ellipse cx="32" cy="36" rx="21" ry="4.4" fill={cream} />
          <path d="M20 17h24l-3 17a5 5 0 0 1-5 4H28a5 5 0 0 1-5-4z" fill={cream} />
          <ellipse cx="32" cy="17" rx="12" ry="4" fill={a2} opacity={0.55} />
          <path d="M44 21c6 0 8 4 7 8-1 3-4 5-8 5" stroke={cream} strokeWidth="3.4" fill="none" strokeLinecap="round" />
          <path d="M26 11c1-3 3-3 3-6M34 10c1-3 3-3 3-6" stroke={cream} strokeWidth="1.8" fill="none" strokeLinecap="round" opacity={0.7} />
        </>,
      );
    case 1: // 植物叶片
      return baseSvg(
        <>
          <path d="M32 42V20" stroke={cream} strokeWidth="2.4" strokeLinecap="round" />
          <path d="M32 30C22 30 14 24 12 14c10 0 18 5 20 14z" fill={a1} />
          <path d="M32 24c8 0 14-4 17-12-8 0-14 4-17 10z" fill={a2} opacity={0.9} />
          <ellipse cx="32" cy="42" rx="13" ry="3" fill={cream} opacity={0.85} />
        </>,
      );
    case 2: // 山与太阳
      return baseSvg(
        <>
          <circle cx="45" cy="14" r="7" fill={a2} />
          <path d="M4 40l16-24 12 17 7-9 19 16z" fill={a1} />
          <path d="M14 31l6-9 5 7-5 4z" fill={cream} opacity={0.7} />
          <rect x="4" y="40" width="56" height="3" rx="1.5" fill={cream} opacity={0.55} />
        </>,
      );
    case 3: // 几何圆
      return baseSvg(
        <>
          <circle cx="24" cy="24" r="17" fill={a1} opacity={0.9} />
          <circle cx="40" cy="24" r="17" fill={a2} opacity={0.75} />
          <circle cx="32" cy="16" r="7" fill={cream} opacity={0.85} />
          <circle cx="32" cy="36" r="5" fill={a2} />
        </>,
      );
    case 4: // 日出弧线
      return baseSvg(
        <>
          <circle cx="32" cy="30" r="14" fill={a2} />
          <path d="M2 34h60M10 40h44M18 45h28" stroke={cream} strokeWidth="2.4" strokeLinecap="round" opacity={0.85} />
          <path d="M18 30a14 14 0 0 1 28 0" stroke={a1} strokeWidth="3" fill="none" />
        </>,
      );
    case 5: // 音频柱
      return baseSvg(
        <>
          {[10, 22, 14, 34, 24, 40, 18, 30, 12].map((bh, i) => (
            <rect key={i} x={6 + i * 6} y={38 - bh} width="4" height={bh} rx="2" fill={i % 3 === 0 ? a2 : a1} />
          ))}
          <rect x="4" y="41" width="56" height="2.4" rx="1.2" fill={cream} opacity={0.7} />
        </>,
      );
    case 6: // 代码括号
      return baseSvg(
        <>
          <rect x="6" y="8" width="52" height="32" rx="5" fill="rgba(0,0,0,0.25)" />
          <path d="M22 17l-7 7 7 7M42 17l7 7-7 7M35 15l-6 18" stroke={a2} strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          <circle cx="13" cy="13" r="1.8" fill={a1} />
        </>,
      );
    case 7: // 火箭
      return baseSvg(
        <>
          <path d="M32 6c9 6 12 16 10 26l-10 5-10-5c-2-10 1-20 10-26z" fill={cream} />
          <circle cx="32" cy="21" r="4" fill={a1} />
          <path d="M22 27l-8 7 9 1M42 27l8 7-9 1" fill={a2} />
          <path d="M32 37v7" stroke={a2} strokeWidth="3" strokeLinecap="round" />
        </>,
      );
    case 8: // 行星
      return baseSvg(
        <>
          <circle cx="32" cy="24" r="14" fill={a1} />
          <ellipse cx="32" cy="24" rx="25" ry="8" fill="none" stroke={a2} strokeWidth="3" transform="rotate(-18 32 24)" />
          <circle cx="27" cy="19" r="4" fill={cream} opacity={0.55} />
        </>,
      );
    case 9: // 波浪
      return baseSvg(
        <>
          <path d="M4 18c8-8 16 8 24 0s16 8 24 0 8 0 8 0" stroke={a2} strokeWidth="3" fill="none" strokeLinecap="round" />
          <path d="M4 28c8-8 16 8 24 0s16 8 24 0 8 0 8 0" stroke={a1} strokeWidth="3" fill="none" strokeLinecap="round" />
          <path d="M4 38c8-8 16 8 24 0s16 8 24 0 8 0 8 0" stroke={cream} strokeWidth="2.4" fill="none" strokeLinecap="round" opacity={0.75} />
        </>,
      );
    case 10: // 盾牌对勾
      return baseSvg(
        <>
          <path d="M32 5l19 7v13c0 12-8 19-19 23-11-4-19-11-19-23V12z" fill={a1} />
          <path d="M22 24l7 7 13-14" stroke={cream} strokeWidth="4" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </>,
      );
    default: // 花朵
      return baseSvg(
        <>
          {[0, 60, 120, 180, 240, 300].map((deg) => (
            <ellipse key={deg} cx="32" cy="14" rx="8" ry="12" fill={a2} opacity={0.85} transform={`rotate(${deg} 32 26)`} />
          ))}
          <circle cx="32" cy="26" r="7" fill={a1} />
          <circle cx="32" cy="26" r="3" fill={cream} />
        </>,
      );
  }
};

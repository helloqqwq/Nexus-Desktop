import React from "react";
import { AbsoluteFill, spring } from "remotion";
import { BASE_FPS, FONT_MONO, easeIn, easeInOut, easeOutExpo, ramp, usePromoFrame } from "../lib";
import { NexusAppUI } from "./nexus-app-ui";
import { MicroModelScreen, MiniModelScreen, ModelComputerFullCanvas } from "./model-computer-ui";
import { EndingLogo } from "./ending-logo";
import { SEC_DUR, SecurityScene } from "./security-scene";

/**
 * 27.6–35.2s（228 帧）：TASK 列表淡出之后，一段长的、有设计艺术感的过场：
 *   A 0–96   白底上展开蓝/墨色几何构成：同心环线、旋转圆弧色块、点阵、环绕排版标签、彗星光弧
 *   B 40–112 平板的线框蓝图自绘展开，四周浮动的小型 UI 组件碎片依次弹入，随后被吸向中心
 *   C 108→   平板以弹性 3D 效果“弹进来”（缩放回弹 + 旋转 + 去模糊），屏幕内为代码复刻的 Nexus 主界面
 *   D 132    音乐 drop（32.0s）处：平板脉冲 + 蓝色涟漪光环扩散
 * 之后（本地 132 = 全局 32.0s）：转场完成，鼠标秒接操控，轻柔运镜（1.18×）跟随鼠标；
 *   点击侧边栏「模型电脑」图标 → 右侧面板滑入；点击面板「全屏」按钮 → 模型电脑自面板位置
 *   展开并接管整幅 1920×1080 画面（大幅全屏桌面）；
 * 全屏后（本地 190–238）：模型指针快速连续操控界面（Menu 下拉、下单、切终端输入命令）；
 * 本地 240–276：跟随三拍节拍连续三段缩小画面（约 2×2 → 约 5×5 → 约 11×11），
 *   最终露出 17×11 超大量同屏阵列（每块屏幕独立设计不同页面，由不同模型各自操控）。
 * 本地 324–360：撕页转场——裂纹自左向右撕开，整页被撕成上下两半飞散，露出下一页浅色舞台；
 * 本地 360–528：安全防护介绍（输入 12 位密码 → 点击按钮 → 整屏高斯模糊 → 文件夹被锁上
 *   → 带箭头的线头引导文件夹离开画面）；
 * 本地 528–690：收尾主标动画（圆环自绘 → 蓝点弹出 → NEXUS 字标逐字升起 → V 4.1 点题），
 *   随后切换为独立二维码尾页（两个大二维码 + 标注 + 本片由 NEXUS 制作），至 50.6s。
 *   本地 690 帧（全局 27.6–50.6s）。
 */
const TABLET = { left: 362, top: 126, w: 1196, h: 828, r: 55 };

/* ---------- 撕页转场几何：横穿画面的锯齿撕线（左低右高） ---------- */
const TEAR_PTS: [number, number][] = (() => {
  const pts: [number, number][] = [];
  const N = 28;
  for (let i = 0; i <= N; i++) {
    const u = i / N;
    const x = -30 + 1980 * u;
    const base = 574 + (462 - 574) * u;
    const wob = Math.sin(i * 2.35) * 13 + Math.sin(i * 5.3 + 0.8) * 7 + (i % 2 === 0 ? 9 : -11);
    pts.push([x, base + wob]);
  }
  return pts;
})();
const TEAR_PATH = "M " + TEAR_PTS.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join(" L ");
const TEAR_POLY_TOP = `polygon(0px 0px, 1920px 0px, ${TEAR_PTS.slice()
  .reverse()
  .map(([x, y]) => `${x.toFixed(1)}px ${y.toFixed(1)}px`)
  .join(", ")})`;
const TEAR_POLY_BOTTOM = `polygon(${TEAR_PTS.map(([x, y]) => `${x.toFixed(1)}px ${y.toFixed(1)}px`).join(
  ", ",
)}, 1920px 1080px, 0px 1080px)`;

/* ---------- 几何工具 ---------- */
const pol = (r: number, deg: number): [number, number] => {
  const a = (deg * Math.PI) / 180;
  return [Math.cos(a) * r, Math.sin(a) * r];
};
const arcPath = (r: number, a0: number, a1: number): string => {
  const [x0, y0] = pol(r, a0);
  const [x1, y1] = pol(r, a1);
  const large = Math.abs(a1 - a0) > 180 ? 1 : 0;
  return `M ${x0} ${y0} A ${r} ${r} 0 ${large} 1 ${x1} ${y1}`;
};

/* 点阵（中心区域，随距离做波浪呼吸） */
const DOTS: { dx: number; dy: number; d: number }[] = [];
for (let iy = -3; iy <= 3; iy++) {
  for (let ix = -5; ix <= 5; ix++) {
    DOTS.push({ dx: ix * 64, dy: iy * 64, d: Math.hypot(ix * 64, iy * 64) });
  }
}

/* 环绕排版标签 */
const LABELS: [string, number][] = [
  ["NEXUS", -90],
  ["INTERFACE SYSTEM", -30],
  ["AGENT V4", 30],
  ["COMPONENTS", 90],
  ["DESIGN · BUILD · SHIP", 150],
  ["ONE LINE", 210],
];

/* 浮动的 UI 组件碎片（角度、轨道半径比例、类型） */
const FRAGMENTS: { a: number; rx: number; ry: number; kind: number; rot: number }[] = [
  { a: -150, rx: 710, ry: 350, kind: 0, rot: -8 },
  { a: -100, rx: 660, ry: 385, kind: 1, rot: 6 },
  { a: -55, rx: 730, ry: 350, kind: 2, rot: -5 },
  { a: 18, rx: 735, ry: 380, kind: 3, rot: 7 },
  { a: 62, rx: 690, ry: 360, kind: 4, rot: -6 },
  { a: 118, rx: 700, ry: 375, kind: 5, rot: 5 },
  { a: 158, rx: 690, ry: 345, kind: 0, rot: 8 },
  { a: 205, rx: 725, ry: 360, kind: 1, rot: -7 },
];

const FragmentCard: React.FC<{ kind: number }> = ({ kind }) => {
  const base: React.CSSProperties = {
    background: "#ffffff",
    border: "1.5px solid rgba(15,23,42,0.10)",
    boxShadow: "0 12px 30px rgba(15,23,42,0.10), 0 2px 6px rgba(15,23,42,0.05)",
    boxSizing: "border-box",
  };
  if (kind === 0) {
    // 迷你对话气泡
    return (
      <div style={{ ...base, width: 176, height: 72, borderRadius: 22, padding: "12px 18px", display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ width: 96, height: 9, borderRadius: 5, background: "rgba(15,23,42,0.55)" }} />
        <div style={{ width: 60, height: 9, borderRadius: 5, background: "rgba(15,23,42,0.16)" }} />
      </div>
    );
  }
  if (kind === 1) {
    // 迷你工具标签
    return (
      <div style={{ ...base, height: 44, borderRadius: 14, padding: "0 16px", display: "flex", alignItems: "center", gap: 9 }}>
        <span style={{ width: 9, height: 9, borderRadius: 5, background: "#4176e6" }} />
        <span style={{ width: 84, height: 8, borderRadius: 4, background: "rgba(15,23,42,0.22)" }} />
        <span style={{ width: 30, height: 8, borderRadius: 4, background: "rgba(65,118,230,0.55)" }} />
      </div>
    );
  }
  if (kind === 2) {
    // 迷你输入胶囊
    return (
      <div style={{ ...base, width: 224, height: 58, borderRadius: 29, padding: "0 12px 0 20px", display: "flex", alignItems: "center", gap: 12 }}>
        <span style={{ flex: 1, height: 9, borderRadius: 5, background: "rgba(15,23,42,0.18)" }} />
        <span style={{ width: 34, height: 34, borderRadius: 17, background: "#4176e6", display: "grid", placeItems: "center" }}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 19V6M6.5 11.5L12 6l5.5 5.5" />
          </svg>
        </span>
      </div>
    );
  }
  if (kind === 3) {
    // 迷你代码卡片
    return (
      <div style={{ ...base, width: 200, height: 128, borderRadius: 18, padding: "18px 20px", display: "flex", flexDirection: "column", gap: 11 }}>
        <div style={{ display: "flex", gap: 7 }}>
          <span style={{ width: 8, height: 8, borderRadius: 4, background: "rgba(15,23,42,0.18)" }} />
          <span style={{ width: 8, height: 8, borderRadius: 4, background: "rgba(15,23,42,0.18)" }} />
          <span style={{ width: 8, height: 8, borderRadius: 4, background: "rgba(15,23,42,0.18)" }} />
        </div>
        <div style={{ width: 116, height: 8, borderRadius: 4, background: "rgba(65,118,230,0.65)" }} />
        <div style={{ width: 146, height: 8, borderRadius: 4, background: "rgba(15,23,42,0.20)" }} />
        <div style={{ width: 86, height: 8, borderRadius: 4, background: "rgba(15,23,42,0.12)" }} />
      </div>
    );
  }
  if (kind === 4) {
    // 迷你开关
    return (
      <div style={{ ...base, width: 96, height: 48, borderRadius: 24, padding: "0 7px", display: "flex", alignItems: "center", justifyContent: "flex-end" }}>
        <span style={{ width: 34, height: 34, borderRadius: 17, background: "#4176e6" }} />
      </div>
    );
  }
  // 迷你头像与状态环
  return (
    <div style={{ ...base, width: 68, height: 68, borderRadius: 34, display: "grid", placeItems: "center" }}>
      <span style={{ width: 28, height: 28, borderRadius: 14, border: "3px solid #0f1115", position: "relative" }}>
        <span style={{ position: "absolute", right: -5, bottom: -4, width: 9, height: 9, borderRadius: 5, background: "#4176e6" }} />
      </span>
    </div>
  );
};

export const ComputerScene: React.FC = () => {
  const f = usePromoFrame();
  const fps = BASE_FPS;

  /* ---------- A：艺术构成层 ---------- */
  const artIn = ramp(f, 0, 12, easeOutExpo);
  const artOut = ramp(f, 92, 114, easeIn);
  const artOp = artIn * (1 - artOut);

  const ringDraw = ramp(f, 0, 34, easeOutExpo);
  const arcRot = f * 0.85 + 18;
  const arcRot2 = -f * 0.55 + 140;
  const cometRot = f * 2.6;

  /* ---------- B：蓝图与浮动组件 ---------- */
  const bpIn = ramp(f, 34, 46, easeOutExpo);
  const bpDraw = ramp(f, 40, 84, easeInOut);
  const bpOut = ramp(f, 104, 118, easeIn);
  const bpOp = bpIn * (1 - bpOut);
  const bpScale = 0.94 + 0.06 * ramp(f, 40, 84, easeOutExpo);
  const BP_PERIM = 3990;

  /* ---------- C：平板弹入（spring） ---------- */
  const POP = 108;
  const popFrame = Math.max(0, f - POP);
  const sp = spring({
    frame: popFrame,
    fps,
    config: { damping: 9.5, mass: 0.72, stiffness: 132 },
    durationInFrames: 44,
  });
  const tabletOp = f >= POP ? ramp(f, POP, POP + 5, easeOutExpo) : 0;
  const tabletScale = 0.22 + 0.78 * sp;
  const tabletRotZ = -7 * (1 - sp);
  const tabletRotY = -17 * (1 - sp);
  const tabletRotX = 9 * (1 - sp);
  const tabletTy = 42 * (1 - sp);
  const tabletBlur = Math.max(0, 1 - sp) * 16;

  /* ---------- D：drop 拍点（32.0s = 本地 132）脉冲 ---------- */
  const DROP = 132;
  const d = f - DROP;
  const dropPulse = d >= 0 ? 0.026 * Math.exp(-d / 4.5) * Math.cos(d * 0.55) : 0;
  const impactGlow = d >= 0 ? Math.exp(-d / 7) : 0;

  /* ---------- E：32.0s（本地 132）转场完成，秒接鼠标操控 + 运镜 ---------- */
  /* 鼠标轨迹（画布坐标）：出现 → 点侧边栏「模型电脑」→ 点右侧面板「全屏」→ 全屏画面内停驻 */
  const CUR_KEYS: [number, number, number, number][] = [
    [132, 1040, 650, 0],
    [143, 426, 496, -26],
    [150, 426, 496, 0],
    [164, 1289, 223, 42],
    [168, 1289, 223, 0],
    [196, 1830, 850, 0],
    [275, 1830, 850, 0],
  ];
  const cursorPosAt = (ff: number): [number, number] => {
    if (ff <= CUR_KEYS[0][0]) return [CUR_KEYS[0][1], CUR_KEYS[0][2]];
    for (let i = 0; i < CUR_KEYS.length - 1; i++) {
      const [t0, x0, y0] = CUR_KEYS[i];
      const [t1, x1, y1, bow] = CUR_KEYS[i + 1];
      if (ff <= t1) {
        const u = (ff - t0) / Math.max(0.0001, t1 - t0);
        const e = u * u * (3 - 2 * u);
        const dx = x1 - x0;
        const dy = y1 - y0;
        const len = Math.hypot(dx, dy) || 1;
        const bowOff = Math.sin(Math.PI * e) * bow;
        return [
          x0 + dx * e + (-dy / len) * bowOff,
          y0 + dy * e + (dx / len) * bowOff,
        ];
      }
    }
    const last = CUR_KEYS[CUR_KEYS.length - 1];
    return [last[1], last[2]];
  };
  const cur = cursorPosAt(f);
  const curAppear = ramp(f, 132, 136, easeOutExpo);
  const clickPulseAt = (t: number) => {
    const u = (f - (t - 0.5)) / 5.5;
    return u >= 0 && u <= 1 ? Math.sin(Math.PI * u) : 0;
  };
  const press = Math.max(clickPulseAt(144), clickPulseAt(167));

  /* 运镜：轻柔聚焦跟随鼠标（缩放仅 1.18、跟随权重 0.22）→ 全屏接管时缓回正位 */
  const cameraAt = (ff: number): { fx: number; fy: number; z: number } => {
    const lag = cursorPosAt(Math.max(132, ff - 2));
    const on = ramp(ff, 132, 143, easeInOut);
    const back = ramp(ff, 167, 190, easeInOut);
    const fx0 = 960 + (lag[0] - 960) * 0.22 * on;
    const fy0 = 540 + (lag[1] - 540) * 0.22 * on;
    const z0 = 1 + 0.18 * ramp(ff, 132, 143, easeInOut);
    return {
      fx: fx0 + (960 - fx0) * back,
      fy: fy0 + (540 - fy0) * back,
      z: z0 + (1 - z0) * back,
    };
  };
  const cam = cameraAt(f);
  const camStyle: React.CSSProperties = {
    position: "absolute",
    left: 0,
    top: 0,
    width: 1920,
    height: 1080,
    transformOrigin: "0 0",
    transform: `translate(${960 - cam.fx * cam.z}px, ${540 - cam.fy * cam.z}px) scale(${cam.z})`,
  };

  /* 鼠标/点击点投影到画布（屏幕）坐标 */
  const proj = (wx: number, wy: number): [number, number] => [
    960 + (wx - cam.fx) * cam.z,
    540 + (wy - cam.fy) * cam.z,
  ];
  const curScreen = proj(cur[0], cur[1]);

  /* 全屏接管：自面板在画面中的位置展开到整幅画面（1920×1080） */
  const camS = cameraAt(168);
  const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
  const panelL = clamp(960 + (1080 - camS.fx) * camS.z, 0, 1920);
  const panelR = clamp(960 + (1536 - camS.fx) * camS.z, 0, 1920);
  const panelT = clamp(540 + (148 - camS.fy) * camS.z, 0, 1080);
  const panelB = clamp(540 + (932 - camS.fy) * camS.z, 0, 1080);
  const fsExpand = ramp(f, 167.5, 183, easeInOut);
  const sheetOp = ramp(f, 167, 171, easeOutExpo);
  const fsIn = ramp(f, 175, 189, easeOutExpo);

  /* ---------- G：模型快速操控后，跟随节拍连续三段缩小 → 超大量多模型阵列 ---------- */
  const TILE_W = 450;
  const TILE_H = 253;
  const GAP = 20;
  const COLS = 17;
  const ROWS = 11;
  const GRID_W = COLS * TILE_W + (COLS - 1) * GAP; // 7970
  const GRID_H = ROWS * TILE_H + (ROWS - 1) * GAP; // 2983
  const S0 = 1920 / TILE_W; // 4.267：单屏铺满画面
  const S1 = 1.95; // 第一段（36.0s 拍点）：约 2×2 屏
  const S2 = 0.88; // 第二段（36.4s 拍点）：约 5×5 屏
  const S3 = 0.37; // 第三段（36.8s 拍点）：约 11×11 大量阵列
  const zoomP1 = ramp(f, 240, 252, easeInOut);
  const zoomP2 = ramp(f, 252, 264, easeInOut);
  const zoomP3 = ramp(f, 264, 276, easeInOut);
  const Sbase =
    f < 252 ? S0 + (S1 - S0) * zoomP1 : f < 264 ? S1 + (S2 - S1) * zoomP2 : S2 + (S3 - S2) * zoomP3;
  const settleAt = (b: number) => (f >= b ? Math.exp(-(f - b) / 4) : 0);
  const gridS = Sbase * (1 - 0.01 * (settleAt(252) + settleAt(264) + settleAt(276)));
  const gridTX = 960 - (GRID_W / 2) * gridS;
  const gridTY = 540 - (GRID_H / 2) * gridS;
  const gridOp = ramp(f, 238, 242, easeOutExpo);
  const cursorFade = 1 - ramp(f, 232, 239, easeInOut);

  /* ---------- H：撕页转场（本地 324 裂开 → 336 撕成两半飞走 → 360 完成） ---------- */
  const RIP_START = 324;
  const SPLIT_START = 336;
  const TEAR_END = 360;
  const ripP = ramp(f, RIP_START, SPLIT_START, easeInOut);
  const splitP = ramp(f, SPLIT_START, TEAR_END, (t) => t * t);
  const tearFade = 1 - ramp(f, 350, TEAR_END, easeInOut);

  const gridCanvas = (
    <div
      style={{
        position: "absolute",
        left: 0,
        top: 0,
        width: GRID_W,
        height: GRID_H,
        transformOrigin: "0 0",
        transform: `translate(${gridTX}px, ${gridTY}px) scale(${gridS})`,
      }}
    >
      {Array.from({ length: ROWS }).map((_, r) =>
        Array.from({ length: COLS }).map((__, c) => {
          const idx = r * COLS + c;
          const isCenter = r === 5 && c === 8;
          const near = Math.abs(r - 5) <= 2 && Math.abs(c - 8) <= 2;
          return (
            <div
              key={idx}
              style={{
                position: "absolute",
                left: c * (TILE_W + GAP),
                top: r * (TILE_H + GAP),
                width: TILE_W,
                height: TILE_H,
                borderRadius: 9,
                overflow: "hidden",
                background: "#0a0f18",
                boxShadow: "0 10px 28px rgba(0,0,0,0.55), 0 0 0 1px rgba(255,255,255,0.10)",
              }}
            >
              {isCenter ? (
                <div style={{ width: 1920, height: 1080, transform: `scale(${TILE_W / 1920})`, transformOrigin: "0 0" }}>
                  <ModelComputerFullCanvas f={f} />
                </div>
              ) : near ? (
                <MiniModelScreen f={f} index={idx} />
              ) : (
                <MicroModelScreen f={f} index={idx} />
              )}
            </div>
          );
        })
      )}
    </div>
  );

  return (
    <AbsoluteFill style={{ background: "#ffffff", overflow: "hidden" }}>
      {/* 极淡的环境光 */}
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(ellipse at 50% 45%, rgba(37,99,235,0.04) 0%, rgba(255,255,255,0) 62%)",
        }}
      />

      {/* ==================== A：几何艺术构成 ==================== */}
      {artOp > 0.001 && (
        <>
          <AbsoluteFill style={{ opacity: artOp }}>
            <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0 }}>
              <defs>
                <linearGradient id="arcGrad" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stopColor="#6f9bf2" />
                  <stop offset="100%" stopColor="#2f63d9" />
                </linearGradient>
              </defs>

              {/* 点阵：从中心向外波浪亮起 */}
              <g transform="translate(960 540)">
                {DOTS.map((p, i) => {
                  const distP = ramp(f, 4 + p.d * 0.03, 16 + p.d * 0.03, easeOutExpo);
                  const wave = 0.5 + 0.5 * Math.sin(f * 0.12 - p.d * 0.012);
                  const isBlue = (Math.abs(Math.round(p.dx / 64) + Math.round(p.dy / 64)) % 5) === 0;
                  return (
                    <circle
                      key={i}
                      cx={p.dx}
                      cy={p.dy}
                      r={isBlue ? 2.8 : 2.1}
                      fill={isBlue ? "#4176e6" : "#0f1115"}
                      opacity={distP * (0.10 + 0.22 * wave) * (isBlue ? 1 : 0.55)}
                    />
                  );
                })}
              </g>

              {/* 同心细环 */}
              <g transform="translate(960 540)">
                <circle
                  r={392}
                  fill="none"
                  stroke="rgba(65,118,230,0.30)"
                  strokeWidth={1.6}
                  strokeDasharray={2463}
                  strokeDashoffset={2463 * (1 - ringDraw)}
                  transform="rotate(-90)"
                />
                <circle
                  r={448}
                  fill="none"
                  stroke="rgba(15,23,42,0.10)"
                  strokeWidth={1.4}
                  strokeDasharray="3 11"
                  transform={`rotate(${f * 0.35})`}
                  opacity={ringDraw}
                />
                <circle
                  r={286}
                  fill="none"
                  stroke="rgba(65,118,230,0.16)"
                  strokeWidth={1.4}
                  strokeDasharray={1797}
                  strokeDashoffset={1797 * (1 - ramp(f, 6, 40, easeOutExpo))}
                  transform="rotate(120)"
                />
              </g>

              {/* 旋转圆弧色块（包豪斯式构成） */}
              <g transform={`translate(960 540) rotate(${arcRot})`} opacity={ringDraw}>
                <path
                  d={arcPath(300, -36, 62)}
                  fill="none"
                  stroke="url(#arcGrad)"
                  strokeWidth={46}
                  opacity={0.95}
                />
                <path
                  d={arcPath(212, 92, 188)}
                  fill="none"
                  stroke="#c9d9f8"
                  strokeWidth={26}
                  opacity={0.85}
                />
              </g>
              <g transform={`translate(960 540) rotate(${arcRot2})`} opacity={ringDraw}>
                <path
                  d={arcPath(300, -18, 58)}
                  fill="none"
                  stroke="#0f1115"
                  strokeWidth={11}
                  opacity={0.82}
                />
                <circle cx={0} cy={-300} r={9} fill="#4176e6" />
              </g>

              {/* 彗星光弧：绕环运动 */}
              <g transform={`translate(960 540) rotate(${cometRot})`} opacity={ringDraw}>
                <path
                  d={arcPath(392, -34, 0)}
                  fill="none"
                  stroke="#4176e6"
                  strokeWidth={3}
                  strokeLinecap="round"
                  opacity={0.85}
                />
                <circle cx={392} cy={0} r={6} fill="#4176e6" />
                <circle cx={392} cy={0} r={13} fill="none" stroke="rgba(65,118,230,0.35)" strokeWidth={1.6} />
              </g>
            </svg>

            {/* 环绕排版标签（缓慢公转、保持正立） */}
            <div
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                width: 1920,
                height: 1080,
                transform: `rotate(${f * 0.5}deg)`,
                transformOrigin: "960px 540px",
              }}
            >
              {LABELS.map(([text, ang], i) => {
                const a = (ang * Math.PI) / 180;
                const x = 960 + Math.cos(a) * 452;
                const y = 540 + Math.sin(a) * 452;
                const opIn = ramp(f, 10 + i * 4, 20 + i * 4, easeOutExpo);
                return (
                  <div
                    key={text}
                    style={{
                      position: "absolute",
                      left: x,
                      top: y,
                      transform: `translate(-50%, -50%) rotate(${-f * 0.5}deg)`,
                      opacity: opIn,
                      fontFamily: FONT_MONO,
                      fontSize: 16,
                      letterSpacing: "0.22em",
                      color: i % 2 === 0 ? "#0f1115" : "#4176e6",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {text}
                  </div>
                );
              })}
            </div>
          </AbsoluteFill>
        </>
      )}

      {/* ==================== B：蓝图线框 ==================== */}
      {bpOp > 0.001 && (
        <AbsoluteFill style={{ opacity: bpOp }}>
          <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0 }}>
            <g transform={`translate(960 540) scale(${bpScale}) translate(-960 -540)`}>
              <rect
                x={TABLET.left}
                y={TABLET.top}
                width={TABLET.w}
                height={TABLET.h}
                rx={TABLET.r}
                fill="rgba(65,118,230,0.025)"
                stroke="#4176e6"
                strokeWidth={2.6}
                strokeDasharray={BP_PERIM}
                strokeDashoffset={BP_PERIM * (1 - bpDraw)}
              />
              {/* 内缩细虚线框 */}
              <rect
                x={TABLET.left + 26}
                y={TABLET.top + 26}
                width={TABLET.w - 52}
                height={TABLET.h - 52}
                rx={TABLET.r - 20}
                fill="none"
                stroke="rgba(65,118,230,0.30)"
                strokeWidth={1.4}
                strokeDasharray="4 10"
                opacity={ramp(f, 52, 68)}
              />
              {/* 四角定位记号 */}
              {[
                [TABLET.left - 34, TABLET.top + 28],
                [TABLET.left + TABLET.w + 34, TABLET.top + 28],
                [TABLET.left - 34, TABLET.top + TABLET.h - 28],
                [TABLET.left + TABLET.w + 34, TABLET.top + TABLET.h - 28],
              ].map(([x, y], i) => (
                <g key={i} opacity={ramp(f, 44 + i * 3, 54 + i * 3, easeOutExpo)} stroke="#4176e6" strokeWidth={2}>
                  <path d={`M ${x - 12} ${y} H ${x + 12} M ${x} ${y - 12} V ${y + 12}`} />
                </g>
              ))}
            </g>
          </svg>
          {/* 蓝图文字标注 */}
          <div
            style={{
              position: "absolute",
              left: TABLET.left,
              top: TABLET.top - 46,
              opacity: ramp(f, 46, 60, easeOutExpo),
              fontFamily: FONT_MONO,
              fontSize: 17,
              letterSpacing: "0.2em",
              color: "#4176e6",
              display: "flex",
              alignItems: "center",
              gap: 14,
            }}
          >
            <span>NEXUS DISPLAY · 01</span>
            <span style={{ height: 1.5, width: 64 + 90 * bpDraw, background: "rgba(65,118,230,0.55)" }} />
            <span style={{ color: "#61666b" }}>1196 × 828</span>
          </div>
        </AbsoluteFill>
      )}

      {/* 浮动 UI 组件碎片：弹入 → 漂浮 → 被吸向中心 */}
      {f >= 44 && f < 118 && (
        <AbsoluteFill>
          {FRAGMENTS.map((fr, i) => {
            const inP = ramp(f, 46 + i * 3, 58 + i * 3, easeOutExpo);
            const suck = ramp(f, 96, 112, easeIn);
            const a = (fr.a * Math.PI) / 180;
            const ox = Math.cos(a) * fr.rx;
            const oy = Math.sin(a) * fr.ry;
            const bob = Math.sin(f / 9 + i * 1.7) * 7;
            const x = 960 + ox * (1 - suck) + Math.sin(f / 11 + i) * 5 * (1 - suck);
            const y = 540 + oy * (1 - suck) + bob * (1 - suck);
            const sc = (0.55 + 0.45 * inP) * (1 - 0.62 * suck);
            const op = inP * (1 - suck);
            return (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: x,
                  top: y,
                  opacity: op,
                  transform: `translate(-50%, -50%) scale(${sc}) rotate(${(fr.rot + Math.sin(f / 13 + i) * 2.5) * inP}deg)`,
                  filter: suck > 0.01 ? `blur(${suck * 4}px)` : undefined,
                }}
              >
                <FragmentCard kind={fr.kind} />
              </div>
            );
          })}
        </AbsoluteFill>
      )}

      {/* ==================== C/D/E：世界层（运镜统一变换：平板 + 涟漪 + 鼠标） ==================== */}
      <div style={camStyle}>
      {/* ==================== D：drop 拍点涟漪与光晕 ==================== */}
      {d >= 0 && (
        <AbsoluteFill style={{ pointerEvents: "none" }}>
          {[0, 7].map((delay) => {
            const p = ramp(d, delay, delay + 30, (t) => 1 - Math.pow(1 - t, 3));
            if (d < delay) return null;
            return (
              <div
                key={delay}
                style={{
                  position: "absolute",
                  left: TABLET.left,
                  top: TABLET.top,
                  width: TABLET.w,
                  height: TABLET.h,
                  borderRadius: TABLET.r,
                  border: "3px solid rgba(65,118,230,0.55)",
                  boxSizing: "border-box",
                  transform: `scale(${1 + 0.14 * p})`,
                  transformOrigin: "50% 50%",
                  opacity: (1 - p) * 0.75,
                }}
              />
            );
          })}
        </AbsoluteFill>
      )}
      {impactGlow > 0.01 && (
        <div
          style={{
            position: "absolute",
            left: 960 - 760,
            top: 540 - 540,
            width: 1520,
            height: 1080,
            borderRadius: "50%",
            background: "radial-gradient(ellipse at center, rgba(65,118,230,0.20) 0%, rgba(65,118,230,0) 65%)",
            opacity: impactGlow,
          }}
        />
      )}

      {/* ==================== C：平板弹入 + 屏内 Nexus 主界面 ==================== */}
      <div style={{ position: "absolute", inset: 0, perspective: 1900 }}>
        <div
          style={{
            position: "absolute",
            left: TABLET.left,
            top: TABLET.top,
            width: TABLET.w,
            height: TABLET.h,
            boxSizing: "border-box",
            padding: 9,
            borderRadius: TABLET.r,
            background: "linear-gradient(150deg, #f8f9fb 0%, #e4e8ef 42%, #ccd3dd 100%)",
            boxShadow:
              "0 52px 110px rgba(15,23,42,0.18), 0 16px 36px rgba(15,23,42,0.10), inset 0 1.5px 0 rgba(255,255,255,0.95), inset 0 -2px 4px rgba(15,23,42,0.10)",
            opacity: tabletOp,
            transform: `translateY(${tabletTy}px) rotateY(${tabletRotY}deg) rotateX(${tabletRotX}deg) rotate(${tabletRotZ}deg) scale(${tabletScale + dropPulse})`,
            transformOrigin: "50% 50%",
            filter: tabletBlur > 0.05 ? `blur(${tabletBlur}px)` : undefined,
          }}
        >
          {/* 石墨色窄边框 */}
          <div
            style={{
              width: "100%",
              height: "100%",
              boxSizing: "border-box",
              padding: 13,
              borderRadius: 47,
              background: "linear-gradient(160deg, #1a1e25 0%, #0b0d11 100%)",
              position: "relative",
              boxShadow: "inset 0 0 0 1px rgba(255,255,255,0.06)",
            }}
          >
            {/* 顶部居中摄像头 */}
            <div
              style={{
                position: "absolute",
                left: "50%",
                top: 4,
                transform: "translateX(-50%)",
                width: 7,
                height: 7,
                borderRadius: "50%",
                background: "#1f2a3a",
                boxShadow: "inset 0 0 0 1px rgba(255,255,255,0.08)",
              }}
            />
            {/* 屏幕：1152×784，内部为代码复刻的 Nexus 主界面 */}
            <div
              style={{
                width: "100%",
                height: "100%",
                borderRadius: 34,
                background: "#ffffff",
                overflow: "hidden",
                position: "relative",
              }}
            >
              <NexusAppUI f={f} />
            </div>
          </div>
        </div>
      </div>
      </div>

      {/* ==================== F：全屏接管（自面板位置展开铺满整幅画面） ==================== */}
      {f >= 167 && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            zIndex: 57,
            background: "#ffffff",
            opacity: sheetOp,
            pointerEvents: "none",
            clipPath: `inset(${panelT * (1 - fsExpand)}px ${(1920 - panelR) * (1 - fsExpand)}px ${
              (1080 - panelB) * (1 - fsExpand)
            }px ${panelL * (1 - fsExpand)}px)`,
            boxShadow: fsExpand < 0.999 ? "-18px 0 48px rgba(15,23,42,0.18)" : undefined,
          }}
        />
      )}
      {f >= 175 && f < 244 && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            zIndex: 61,
            opacity: fsIn,
            transform: `scale(${0.97 + 0.03 * fsIn})`,
            transformOrigin: "50% 50%",
          }}
        >
          <ModelComputerFullCanvas f={f} />
        </div>
      )}

      {/* ==================== G：跟随节拍缩小 → 大量独立设计的页面阵列 ==================== */}
      {f >= 238 && f < SPLIT_START && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            zIndex: 62,
            overflow: "hidden",
            opacity: gridOp,
            background: "radial-gradient(ellipse at 50% 50%, #0b1424 0%, #04070e 72%)",
          }}
        >
          {gridCanvas}
        </div>
      )}

      {/* ==================== H：撕页转场 → 露出下一页（浅色新舞台） ==================== */}
      {f >= RIP_START && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            zIndex: 58,
            background: "radial-gradient(ellipse at 50% 42%, #ffffff 0%, #f3f6fc 68%, #e9eef8 100%)",
          }}
        />
      )}
      {/* 裂纹自左向右撕开（324–336） */}
      {f >= RIP_START && f < SPLIT_START && (
        <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0, zIndex: 63, pointerEvents: "none" }}>
          <path d={TEAR_PATH} fill="none" stroke="rgba(15,23,42,0.35)" strokeWidth={7} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - ripP} strokeLinecap="round" />
          <path d={TEAR_PATH} fill="none" stroke="#ffffff" strokeWidth={3.6} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - ripP} strokeLinecap="round" />
        </svg>
      )}
      {/* 撕成上下两半并飞散（336–360） */}
      {f >= SPLIT_START && f < TEAR_END && (
        <>
          {/* 上半页飞向左上 */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              zIndex: 62,
              overflow: "hidden",
              opacity: gridOp * tearFade,
              clipPath: TEAR_POLY_TOP,
              transform: `translate(${-90 * splitP}px, ${-660 * splitP}px) rotate(${-7 * splitP}deg)`,
              transformOrigin: "50% 45%",
            }}
          >
            {gridCanvas}
            <div style={{ position: "absolute", inset: 0, pointerEvents: "none", background: `linear-gradient(180deg, rgba(0,0,0,0) 60%, rgba(15,23,42,${0.22 * splitP}) 100%)` }} />
            <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
              <path d={TEAR_PATH} fill="none" stroke="#fdfdfa" strokeWidth={16} strokeLinejoin="round" />
              <path d={TEAR_PATH} fill="none" stroke="rgba(15,23,42,0.12)" strokeWidth={2} strokeLinejoin="round" transform="translate(0 -6)" strokeDasharray="14 9" />
            </svg>
          </div>
          {/* 下半页飞向右下 */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              zIndex: 62,
              overflow: "hidden",
              opacity: gridOp * tearFade,
              clipPath: TEAR_POLY_BOTTOM,
              transform: `translate(${110 * splitP}px, ${640 * splitP}px) rotate(${5.5 * splitP}deg)`,
              transformOrigin: "50% 55%",
            }}
          >
            {gridCanvas}
            <div style={{ position: "absolute", inset: 0, pointerEvents: "none", background: `linear-gradient(0deg, rgba(0,0,0,0) 60%, rgba(15,23,42,${0.20 * splitP}) 100%)` }} />
            <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
              <path d={TEAR_PATH} fill="none" stroke="#f8f7f2" strokeWidth={16} strokeLinejoin="round" />
              <path d={TEAR_PATH} fill="none" stroke="rgba(15,23,42,0.10)" strokeWidth={2} strokeLinejoin="round" transform="translate(0 6)" strokeDasharray="12 10" />
            </svg>
          </div>
          {/* 撕开的纸屑 */}
          {Array.from({ length: 10 }).map((_, i) => {
            const bx = 140 + i * 176 + Math.sin(i * 2.1) * 60;
            const by = 574 + (462 - 574) * (i / 9) + Math.sin(i * 3.3) * 26;
            const dir = i % 2 === 0 ? -1 : 1;
            const op = 1 - ramp(f, SPLIT_START + 4, TEAR_END - 2, easeInOut);
            return (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: bx + (i % 2 ? 120 : -90) * splitP,
                  top: by + dir * (150 + (i % 3) * 40) * splitP,
                  width: 10 + (i % 4) * 5,
                  height: 6 + (i % 3) * 3,
                  borderRadius: 2,
                  background: i % 3 === 0 ? "#fdfdfa" : "rgba(255,255,255,0.92)",
                  boxShadow: "0 4px 8px rgba(15,23,42,0.18)",
                  transform: `rotate(${splitP * (i % 2 ? 180 : -160) + i * 20}deg)`,
                  opacity: op * gridOp,
                  zIndex: 63,
                  pointerEvents: "none",
                }}
              />
            );
          })}
        </>
      )}

      {/* ==================== I：撕页后的安全防护介绍（输入 12 位密码 → 点击 → 高斯模糊 → 锁上） ==================== */}
      {f >= 360 && f < 360 + SEC_DUR && (
        <div style={{ position: "absolute", inset: 0, zIndex: 59, pointerEvents: "none" }}>
          <SecurityScene t={f - 360} />
        </div>
      )}

      {/* ==================== J：收尾主标 + 二维码尾页 ==================== */}
      {f >= 360 + SEC_DUR && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            zIndex: 59,
            pointerEvents: "none",
            opacity: ramp(f, 360 + SEC_DUR, 360 + SEC_DUR + 10, easeInOut),
          }}
        >
          <EndingLogo f={f - SEC_DUR} />
        </div>
      )}

      {/* ==================== E：鼠标指针 + 点击波纹（32.0s 起，投影到画布坐标） ==================== */}
      {f >= 132 && (
        <>
          {[
            { t: 144, x: 426, y: 496 },
            { t: 167, x: 1289, y: 223 },
          ].map(({ t, x, y }) => {
            if (f < t || f > t + 13) return null;
            const p = ramp(f, t, t + 13, (u) => 1 - Math.pow(1 - u, 3));
            const [px, py] = proj(x, y);
            return (
              <div
                key={t}
                style={{
                  position: "absolute",
                  left: px - 8,
                  top: py - 8,
                  width: 16,
                  height: 16,
                  borderRadius: "50%",
                  border: "2.5px solid rgba(65,118,230,0.85)",
                  transform: `scale(${1 + 3.2 * p})`,
                  opacity: (1 - p) * 0.8,
                  pointerEvents: "none",
                  zIndex: 70,
                }}
              />
            );
          })}
          <svg
            width={42}
            height={42}
            viewBox="0 0 24 24"
            style={{
              position: "absolute",
              left: curScreen[0] - (42 * 5) / 24,
              top: curScreen[1] - (42 * 3.8) / 24,
              pointerEvents: "none",
              filter: "drop-shadow(0 4px 10px rgba(15,23,42,0.30))",
              transform: `scale(${(0.82 + 0.18 * curAppear) * (1 - 0.14 * press)})`,
              transformOrigin: "21% 16%",
              opacity: cursorFade,
              zIndex: 70,
            }}
          >
            <path d="M5 3.8 19 12l-6.3 1.8L9.5 20 5 3.8Z" fill="#ffffff" stroke="#1769e0" strokeWidth={1.7} strokeLinejoin="round" />
          </svg>
        </>
      )}
    </AbsoluteFill>
  );
};

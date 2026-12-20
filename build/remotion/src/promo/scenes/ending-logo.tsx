import React from "react";
import { AbsoluteFill, spring } from "remotion";
import { BASE_FPS, FONT_CN, FONT_EN, FONT_MONO, LogoMark, easeInOut, easeOutExpo, ramp } from "../lib";
import { QR_GITHUB, QR_SITE } from "./qr-data";

/**
 * 撕页之后的收尾主标动画（本地 360 起，即 39.6s）：
 * 第一页：圆环自绘 → 蓝点弹出 → NEXUS 字标逐字升起 → V 4.1 小字点题；
 * 本地 432（42.0s）切换为独立的二维码尾页：两个大二维码（GitHub / 官网）+ 下方标注，
 * 底部一行小字「本片由 NEXUS 制作」，停留至 45.0s 结束。
 */
const L0 = 361;
const WORD = "NEXUS";
const MARK_CENTER_Y = 446;
const SWAP_AT = 432;

/* 按 0/1 矩阵程序化绘制二维码（crispEdges 保证边缘锐利） */
const QrSvg: React.FC<{ data: string[]; size: number }> = ({ data, size }) => {
  const n = data.length;
  const cell = size / n;
  const rects: React.ReactNode[] = [];
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      if (data[y][x] === "1") {
        rects.push(
          <rect
            key={`${x}-${y}`}
            x={x * cell}
            y={y * cell}
            width={cell + 0.25}
            height={cell + 0.25}
            fill="#0b1220"
          />,
        );
      }
    }
  }
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} shapeRendering="crispEdges">
      {rects}
    </svg>
  );
};

const QrCard: React.FC<{ data: string[]; label: string; p: number; fromX: number }> = ({
  data,
  label,
  p,
  fromX,
}) => (
  <div
    style={{
      display: "flex",
      flexDirection: "column",
      alignItems: "center",
      opacity: p,
      transform: `translate(${(1 - p) * fromX}px, ${(1 - p) * 22}px) scale(${0.94 + 0.06 * p})`,
      filter: p < 0.999 ? `blur(${(1 - p) * 8}px)` : undefined,
    }}
  >
    <div
      style={{
        padding: 30,
        borderRadius: 34,
        background: "#ffffff",
        boxShadow: "0 32px 78px rgba(15,23,42,0.13), 0 5px 14px rgba(15,23,42,0.05)",
        border: "1px solid rgba(15,23,42,0.06)",
        lineHeight: 0,
      }}
    >
      <QrSvg data={data} size={320} />
    </div>
    <div
      style={{
        marginTop: 28,
        fontFamily: FONT_MONO,
        fontSize: 23,
        letterSpacing: "0.36em",
        paddingLeft: "0.36em",
        color: "#4b5563",
      }}
    >
      {label}
    </div>
  </div>
);

export const EndingLogo: React.FC<{ f: number }> = ({ f }) => {
  const fps = BASE_FPS;
  if (f < 360) return null;

  /* 主标入场 */
  const markIn = ramp(f, L0, L0 + 17, easeOutExpo);
  const ringDraw = ramp(f, L0 + 1, L0 + 33, easeOutExpo);
  const dotFrame = f - (L0 + 19);
  const dotPop = spring({
    frame: Math.max(0, dotFrame),
    fps,
    config: { damping: 9, mass: 0.5, stiffness: 200 },
    durationInFrames: 26,
  });
  const spin = Math.max(0, f - L0) * 0.85;
  const glowFlash = dotFrame >= 0 ? Math.exp(-dotFrame / 7) : 0;

  /* 字标：逐字升起 + 字距收拢 */
  const wSpacing = 0.27 - 0.07 * ramp(f, L0 + 25, L0 + 56, easeOutExpo);

  /* 小字点题 */
  const tagIn = ramp(f, L0 + 38, L0 + 54, easeOutExpo);
  const lineIn = ramp(f, L0 + 32, L0 + 48, easeOutExpo);

  /* 42.0s 整页切换：主标页淡出，独立二维码尾页进入 */
  const swapOut = ramp(f, SWAP_AT, SWAP_AT + 8, easeInOut);
  const swapIn = ramp(f, SWAP_AT + 2, SWAP_AT + 12, easeOutExpo);
  const qr1 = ramp(f, SWAP_AT + 4, SWAP_AT + 18, easeOutExpo);
  const qr2 = ramp(f, SWAP_AT + 10, SWAP_AT + 24, easeOutExpo);
  const footIn = ramp(f, SWAP_AT + 18, SWAP_AT + 30, easeOutExpo);

  /* 拍点呼吸与声纳环（从 384 起每拍一次，仅主标页） */
  let pulse = 0;
  const rings: { r: number; op: number }[] = [];
  for (let b = 384; b <= SWAP_AT; b += 12) {
    const age = f - b;
    if (age >= 0 && age < 26) {
      pulse += Math.exp(-age / 5);
      rings.push({ r: 154 + (age / 26) * 230, op: (1 - age / 26) * 0.3 });
    }
  }

  return (
    <AbsoluteFill>
      {/* ==================== 第一页：主标 ==================== */}
      {f < SWAP_AT + 10 && (
        <AbsoluteFill
          style={{
            alignItems: "center",
            justifyContent: "center",
            opacity: 1 - swapOut,
            transform: `translateY(${-18 * swapOut}px) scale(${1 - 0.03 * swapOut})`,
          }}
        >
          {/* 柔光背景 */}
          <div
            style={{
              position: "absolute",
              left: 960 - 560,
              top: 520 - 420,
              width: 1120,
              height: 840,
              borderRadius: "50%",
              background: "radial-gradient(ellipse at center, rgba(37,99,235,0.06) 0%, rgba(37,99,235,0) 66%)",
              opacity: markIn,
            }}
          />

          {/* 声纳环（伴随节拍从主标向外扩散） */}
          {rings.map((rg, i) => (
            <div
              key={i}
              style={{
                position: "absolute",
                left: 960 - rg.r,
                top: MARK_CENTER_Y - rg.r,
                width: rg.r * 2,
                height: rg.r * 2,
                borderRadius: "50%",
                border: "2px solid rgba(65,118,230,1)",
                opacity: rg.op,
              }}
            />
          ))}

          {/* 整体呼吸缩放容器 */}
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              transform: `scale(${1 + 0.012 * pulse})`,
              transformOrigin: "50% 44%",
            }}
          >
            {/* Nexus 主标图形 */}
            <div
              style={{
                opacity: markIn,
                transform: `translateY(${(1 - markIn) * 24}px) scale(${0.9 + 0.1 * markIn})`,
                filter: `drop-shadow(0 0 ${14 + 34 * glowFlash}px rgba(37,99,235,${0.22 + 0.42 * glowFlash}))`,
              }}
            >
              <LogoMark
                size={196}
                color="#0b1220"
                accent="#2563eb"
                draw={ringDraw}
                dot={1}
                dotScale={dotFrame >= 0 ? dotPop : 0}
                spin={spin}
                strokeWidth={8.4}
              />
            </div>

            {/* NEXUS 字标：逐字升起 */}
            <div
              style={{
                marginTop: 26,
                display: "flex",
                alignItems: "baseline",
                fontFamily: FONT_EN,
                fontWeight: 800,
                fontSize: 122,
                lineHeight: 1,
                color: "#0b1220",
              }}
            >
              {Array.from(WORD).map((ch, i) => {
                const st = L0 + 25 + i * 3.2;
                const p = ramp(f, st, st + 13, easeOutExpo);
                return (
                  <span
                    key={i}
                    style={{
                      display: "inline-block",
                      marginLeft: i === 0 ? 0 : `${wSpacing}em`,
                      opacity: p,
                      filter: p < 0.999 ? `blur(${(1 - p) * 9}px)` : undefined,
                      transform: `translateY(${(1 - p) * 28}px) scale(${0.94 + 0.06 * p})`,
                      transformOrigin: "50% 80%",
                    }}
                  >
                    {ch}
                  </span>
                );
              })}
            </div>

            {/* 蓝色短线 */}
            <div
              style={{
                marginTop: 24,
                width: 52 * lineIn,
                height: 3,
                borderRadius: 2,
                background: "linear-gradient(90deg, #2563eb, #6b9bf5)",
              }}
            />

            {/* V 4.1 小字 */}
            <div
              style={{
                marginTop: 20,
                opacity: tagIn,
                transform: `translateY(${(1 - tagIn) * 10}px)`,
                fontFamily: FONT_MONO,
                fontSize: 22,
                letterSpacing: "0.42em",
                color: "#61666b",
                paddingLeft: "0.42em",
              }}
            >
              V 4.1
            </div>
          </div>
        </AbsoluteFill>
      )}

      {/* ==================== 尾页：两个大二维码 + 标注 + 制作署名 ==================== */}
      {f >= SWAP_AT + 2 && (
        <AbsoluteFill
          style={{
            alignItems: "center",
            justifyContent: "center",
            opacity: swapIn,
            transform: `translateY(${(1 - swapIn) * 26}px)`,
          }}
        >
          {/* 柔光背景 */}
          <div
            style={{
              position: "absolute",
              left: 960 - 620,
              top: 500 - 440,
              width: 1240,
              height: 880,
              borderRadius: "50%",
              background: "radial-gradient(ellipse at center, rgba(37,99,235,0.055) 0%, rgba(37,99,235,0) 66%)",
            }}
          />

          {/* 主标图标保留，缩小固定在左上角 */}
          <div style={{ position: "absolute", left: 86, top: 70 }}>
            <LogoMark
              size={78}
              color="#0b1220"
              accent="#2563eb"
              draw={1}
              dot={1}
              dotScale={1}
              spin={0}
              strokeWidth={8.4}
            />
          </div>

          <div style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
            <div style={{ display: "flex", alignItems: "flex-start", gap: 104 }}>
              <QrCard data={QR_GITHUB} label="GITHUB" p={qr1} fromX={-26} />
              <QrCard data={QR_SITE} label="WEBSITE" p={qr2} fromX={26} />
            </div>

            {/* 底部小字署名 */}
            <div
              style={{
                marginTop: 62,
                opacity: footIn,
                transform: `translateY(${(1 - footIn) * 12}px)`,
                fontFamily: FONT_CN,
                fontSize: 21,
                letterSpacing: "0.26em",
                color: "#8a9099",
                display: "flex",
                alignItems: "baseline",
                gap: "0.42em",
              }}
            >
              <span>本片由</span>
              <span style={{ fontFamily: FONT_EN, fontWeight: 800, fontSize: 23, letterSpacing: "0.08em", color: "#4b5563" }}>
                NEXUS
              </span>
              <span>制作</span>
            </div>
          </div>
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};

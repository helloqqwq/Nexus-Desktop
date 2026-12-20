import React, { useId } from "react";
import { AbsoluteFill } from "remotion";
import { FONT_EN, easeIn, easeOutExpo, ramp } from "../lib";

/**
 * “build everything → i 无限复制 → 镜头跟随 + 运动模糊转场”效果。
 * 紧凑版：build 入场 → 12 帧后 everything 入场 → 36 帧起 i 指数复制
 * → 42–102 帧镜头跟随 + 运动模糊 → 102–108 帧淡出，共 9 拍（108 帧）。
 */
const BODY_FONT: React.CSSProperties = {
  fontFamily: FONT_EN,
  fontWeight: 500,
  fontSize: 76,
  letterSpacing: "-0.012em",
  lineHeight: 1,
  color: "#0c0c0e",
};

const WORD_GAP = 24;

const wordIn = (f: number, start: number): React.CSSProperties => {
  const p = ramp(f, start - 1, start + 7);
  return {
    opacity: f >= start ? p : 0,
    filter: `blur(${(1 - p) * 9}px)`,
    transform: `translateY(${(1 - p) * 12}px)`,
  };
};

const addTail = (f: number, start: number, halfAddedW: number) => {
  if (f < start) return 0;
  return halfAddedW * 0.3 * Math.exp(-0.52 * (f - start));
};

const DUPE_START = 96; // 相对 build 入场 36 帧（3 拍）开始复制
const DUPE_PLATEAU = 0; // 稳定期直接并入 DUPE_START 前的等待
const GROWTH_F = 16; // 指数增长时间常数（越小越快）

export const BuildEverythingTransition: React.FC<{ f: number }> = ({ f }) => {
  const rawId = useId();
  const uid = rawId.replace(/[^a-zA-Z0-9]/g, "");

  /* "build" 入场，"everything" 入场并整行重新居中 */
  const recenter = addTail(f, 72, 195.5);
  const st = Math.max(0, f - DUPE_START);
  const u = Math.max(0, st - DUPE_PLATEAU);

  /* i 的复制数量：先稳定（u=0 时仍只有 1 个 i），随后指数级爆发增长 */
  const nRaw = u <= 0 ? 1 : 1 + 1.9 * (Math.exp(u / GROWTH_F) - 1);
  const nFull = Math.min(140, Math.floor(nRaw));

  /* 镜头跟随：随 i 的爆发逐渐推近并向右跟随复制前沿（本地 102–162，共 60 帧） */
  const camT = Math.min(1, Math.max(0, (f - 102) / 60));
  const cam = Math.pow(camT, 1.85);

  /* 运动模糊逐渐模糊掉，最后淡出转场（前期保持文字可读，后段陡增） */
  const blurX = 0.2 + 32 * Math.pow(cam, 3.4);
  const blurY = 4 * Math.pow(cam, 3);
  const fadeOut = ramp(f, 162, 168, easeIn);

  return (
    <AbsoluteFill style={{ opacity: 1 - fadeOut }}>
      <svg width={0} height={0} style={{ position: "absolute" }}>
        <defs>
          <filter id={`mb${uid}`} x="-15%" y="-15%" width="130%" height="130%">
            <feGaussianBlur stdDeviation={`${blurX} ${blurY}`} />
          </filter>
        </defs>
      </svg>

      <AbsoluteFill
        style={{
          transform: `translateX(${-430 * cam}px) scale(${1 + 0.85 * cam})`,
          transformOrigin: "50% 50%",
          filter: cam > 0.001 ? `url(#mb${uid})` : undefined,
        }}
      >
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
          <div
            style={{
              display: "flex",
              alignItems: "baseline",
              gap: WORD_GAP,
              transform: `translateX(${recenter}px)`,
              whiteSpace: "nowrap",
            }}
          >
            <span style={{ ...BODY_FONT, display: "inline-block", ...wordIn(f, 60) }}>build</span>
            <span style={{ ...BODY_FONT, display: "inline-block", ...wordIn(f, 72) }}>
              everyth
              {/* i 逐个复制：出生时刻由增长曲线反解，保证与数量曲线一致 */}
              {Array.from({ length: nFull }).map((_, k) => {
                const birth = k === 0 ? DUPE_START : DUPE_START + DUPE_PLATEAU + GROWTH_F * Math.log(1 + k / 1.9);
                const pp = ramp(f, birth, birth + 1.6, easeOutExpo);
                return (
                  <span
                    key={k}
                    style={{
                      display: "inline-block",
                      opacity: k === 0 ? 1 : pp,
                      transform: k === 0 ? undefined : `scale(${0.82 + 0.18 * pp})`,
                      transformOrigin: "50% 80%",
                    }}
                  >
                    i
                  </span>
                );
              })}
              ng
            </span>
          </div>
        </AbsoluteFill>
      </AbsoluteFill>

      {/* 镜头运动时的横向速度线，强化运动模糊感 */}
      {cam > 0.01 && (
        <AbsoluteFill style={{ opacity: Math.min(1, cam * 0.75), pointerEvents: "none" }}>
          {Array.from({ length: 14 }).map((_, i) => {
            const y = 140 + ((i * 197) % 800);
            const h = 4 + ((i * 37) % 14);
            const w = 520 + ((i * 311) % 900);
            const x = ((i * 421) % 1700) - cam * (900 + (i % 5) * 180);
            return (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: x,
                  top: y,
                  width: w,
                  height: h,
                  borderRadius: h / 2,
                  background: i % 2 === 0 ? "rgba(255,255,255,0.85)" : "rgba(190,215,255,0.75)",
                  filter: `blur(${3 + cam * 8}px)`,
                }}
              />
            );
          })}
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};

import React from "react";
import { AbsoluteFill, random, spring } from "remotion";
import { SearchStage } from "./open-search";
import { BuildLogStage } from "./build-logs";
import { BuildEverythingTransition } from "./build-transition";
import {
  BASE_FPS,
  FONT_EN,
  LogoMark,
  SOFT_BG,
  easeIn,
  easeInOut,
  easeOutExpo,
  ramp,
  usePromoFrame,
} from "../lib";

/* 与 Gemini 参考片一致的正文字体规格：Figtree Medium 500，40.5px@576p → 76px@1080p */
const BODY_FONT: React.CSSProperties = {
  fontFamily: FONT_EN,
  fontWeight: 500,
  fontSize: 76,
  letterSpacing: "-0.012em",
  lineHeight: 1,
  color: "#0c0c0e",
};

/** Gemini 参考片同款逐词入场曲线：淡入 + 上浮 + 去模糊（8 帧） */
const wordIn = (f: number, start: number): React.CSSProperties => {
  const p = ramp(f, start - 1, start + 7);
  return {
    opacity: f >= start ? p : 0,
    filter: `blur(${(1 - p) * 9}px)`,
    transform: `translateY(${(1 - p) * 12}px)`,
  };
};

/** 新词加入时整行重新居中：布局瞬时靠拢后，用参考片的指数缓动尾巴滑到正中 */
const WORD_GAP = 24;
const addTail = (f: number, start: number, halfAddedW: number) => {
  if (f < start) return 0;
  return halfAddedW * 0.3 * Math.exp(-0.52 * (f - start));
};

/* ---------------- Design：Gemini 参考片同款“逐字母行波跳动” ---------------- */
const WAVE_T = 24; // 2 拍（150 BPM）
const WAVE_LAG = 2.2; // 相邻字母相位滞后（帧）
const WAVE_AMP = 19; // 稳态振幅（px，按参考片振幅随字号等比缩放）
const WAVE_CENTER = 7; // 平衡位置略低于基线
const GHOST_LAG_B = 2.4;
const GHOST_LAG_P = 3.8;

const designY = (i: number, f: number) =>
  WAVE_CENTER + WAVE_AMP * Math.cos((2 * Math.PI * (f - 36 - WAVE_LAG * i)) / WAVE_T);

const JumpWord: React.FC<{
  f: number;
  text: string;
  start: number;
}> = ({ f, text, start }) => {
  return (
    <span style={{ ...BODY_FONT, display: "inline-flex", alignItems: "baseline" }}>
      {Array.from(text).map((ch, i) => {
        const op = f < start ? 0 : ramp(f, start + 0.2 * i, start + 0.2 * i + 1.6, easeOutExpo);
        const y = designY(i, f);
        const yB = designY(i, f - GHOST_LAG_B);
        const yP = designY(i, f - GHOST_LAG_P);
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              position: "relative",
              opacity: op,
            }}
          >
            <span
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                display: "inline-block",
                color: "#7479e8",
                opacity: 0.46,
                filter: "blur(3.8px)",
                transform: `translate(-1.2px, ${yB}px)`,
              }}
            >
              {ch}
            </span>
            <span
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                display: "inline-block",
                color: "#d06cb8",
                opacity: 0.34,
                filter: "blur(3.8px)",
                transform: `translate(1.2px, ${yP}px)`,
              }}
            >
              {ch}
            </span>
            <span
              style={{
                display: "inline-block",
                position: "relative",
                transform: `translateY(${y}px)`,
              }}
            >
              {ch}
            </span>
          </span>
        );
      })}
    </span>
  );
};

/** 1.5s (f45) 起：NEXUS 图标立刻弹出，2.0s (f60) 前退下 */
const LogoReveal: React.FC<{ f: number }> = ({ f }) => {
  const fps = BASE_FPS;
  const t0 = 45;
  const local = f - t0;

  /* 图标：f45 立即弹出（起跳带提前量，保证切画面当帧就可见），轻微回弹与旋转落位 */
  const pop = spring({
    frame: local + 3,
    fps,
    config: { damping: 11, mass: 0.55, stiffness: 230 },
    durationInFrames: 22,
  });
  const iconScale = 0.18 + 0.82 * pop;
  const iconRot = (1 - pop) * -42;
  const ringDraw = ramp(f, t0 - 2, t0 + 5, easeOutExpo);
  const dotPop = spring({
    frame: local,
    fps,
    config: { damping: 9, mass: 0.45, stiffness: 260 },
    durationInFrames: 18,
  });
  const glowFlash = f >= t0 ? Math.exp(-local / 5) : 0;
  /* 每拍轻脉冲，保持 150 BPM 节奏 */
  const beat = f >= t0 + 3 ? Math.exp(-(((f - t0 - 3) % 12) / 3)) : 0;

  /* 字标：紧随图标弹出 */
  const wordT = t0;
  const wPop = spring({
    frame: f - wordT + 2,
    fps,
    config: { damping: 15, mass: 0.6, stiffness: 190 },
    durationInFrames: 20,
  });
  const wOp = ramp(f, wordT - 1, wordT + 4, easeOutExpo);

  /* 2.0s (f60) 图标立刻退下：f57–60 快速下沉、缩小并淡出，f60 当帧完全消失 */
  const exit = ramp(f, 57, 60, easeIn);

  return (
    <AbsoluteFill
      style={{
        opacity: 1 - exit,
        transform: `translateY(${150 * exit}px) scale(${1 - 0.55 * exit})`,
        transformOrigin: "960px 540px",
        filter: exit > 0.01 ? `blur(${exit * 10}px)` : undefined,
      }}
    >
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", flexDirection: "column" }}>
        <div
          style={{
            transform: `scale(${iconScale * (1 + 0.025 * beat)}) rotate(${iconRot}deg)`,
            filter: `drop-shadow(0 0 ${18 + 30 * glowFlash}px rgba(37,99,235,${0.25 + 0.45 * glowFlash}))`,
          }}
        >
          <LogoMark
            size={200}
            color="#0b1220"
            accent="#2563eb"
            draw={ringDraw}
            dot={1}
            dotScale={Math.max(0, dotPop)}
            spin={local * 1.1}
            strokeWidth={8.6}
          />
        </div>
        <div
          style={{
            marginTop: 42,
            fontFamily: FONT_EN,
            fontWeight: 800,
            fontSize: 112,
            letterSpacing: `${0.24 - 0.06 * wPop}em`,
            lineHeight: 1,
            color: "#0b1220",
            opacity: wOp,
            transform: `translateY(${(1 - wPop) * 34}px) scale(${0.86 + 0.14 * wPop})`,
          }}
        >
          NEXUS
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/** 2.0s 起：打字机 "to" → 退格 → 打出 "complete work"；4.5s 放大；5.0s 单词重组为 "Building projects" */
const CW_TEXT = "complete work";
const CW_CHARS = Array.from(CW_TEXT);
const CW_AT = CW_CHARS.map((_, i) => 90 + i * 3); // 每个字符的出现帧

/* 放大与重组参数（按 1024×576 → 1920×1080 等比 ×1.875） */
const SCALE = 1.875;
const MORPH_OUT = "complete work";
const MORPH_IN = "Building projects";
const MORPH_START = 150; // 5.0s
const ENLARGE_START = 135; // 4.5s
const MORPH_SIZE = 102;
const MORPH_FONT: React.CSSProperties = {
  ...BODY_FONT,
  fontSize: MORPH_SIZE,
  letterSpacing: "-0.012em",
};

const Caret: React.FC<{ on: boolean }> = ({ on }) => (
  <span
    style={{
      position: "absolute",
      left: "100%",
      top: "50%",
      width: 4.5,
      height: 98,
      marginLeft: 14,
      borderRadius: 2,
      background: "#0e111e",
      opacity: on ? 1 : 0,
      transform: "translateY(-50%)",
    }}
  />
);

const CompleteWorkStage: React.FC<{ f: number }> = ({ f }) => {
  const fps = BASE_FPS;

  /* ---- 阶段 1a：打字机 ---- */
  if (f < ENLARGE_START) {
    let text = "";
    if (f >= 64 && f < 80) {
      text = f >= 68 ? "to" : "t";
    } else if (f >= 80 && f < 83) {
      text = "t";
    } else if (f >= 83 && f < 90) {
      text = "";
    } else if (f >= 90) {
      const n = CW_AT.filter((t) => f >= t).length;
      text = CW_CHARS.slice(0, n).join("");
    }

    const doneTyping = f >= CW_AT[CW_AT.length - 1];
    const idle = f < 64 || (f >= 70 && f < 79) || (f >= 83 && f < 90) || doneTyping;
    const caretOn = idle ? Math.floor(f / 13) % 2 === 0 : true;

    return (
      <AbsoluteFill
        style={{
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <div style={{ position: "relative", display: "inline-block", whiteSpace: "pre" }}>
          <span style={{ ...BODY_FONT, display: "inline-block" }}>{text}</span>
          <Caret on={caretOn} />
        </div>
      </AbsoluteFill>
    );
  }

  /* 放大进度：f135 起持续加速，跨越 f150 重组起点后继续平滑收尾到 f156，避免任何停顿/跳变 */
  const envSf = (ff: number) =>
    (76 + (MORPH_SIZE - 76) * ramp(ff, ENLARGE_START, MORPH_START + 6, easeInOut)) / MORPH_SIZE;

  /* ---- 阶段 1b：f135 (4.5s) 起放大 76 → 102，easeInOut 平滑衔接进重组 ---- */
  if (f < MORPH_START) {
    return (
      <AbsoluteFill
        style={{
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <span
          style={{
            ...MORPH_FONT,
            display: "inline-block",
            whiteSpace: "pre",
            transform: `scale(${envSf(f)})`,
            transformOrigin: "50% 50%",
          }}
        >
          {CW_TEXT}
        </span>
      </AbsoluteFill>
    );
  }

  /* ---- 阶段 2：f150 (5.0s) 起单词重组：旧字母四散 + 新字母汇聚 ---- */
  const outLetters = Array.from(MORPH_OUT);
  const inLetters = Array.from(MORPH_IN);

  const outRow =
    f <= MORPH_START + 14 ? (
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div
          style={{
            ...MORPH_FONT,
            display: "flex",
            alignItems: "baseline",
            whiteSpace: "nowrap",
            transform: `scale(${envSf(f)})`,
            transformOrigin: "50% 50%",
          }}
        >
          {outLetters.map((ch, i) => {
            if (ch === " ") {
              return <span key={i} style={{ display: "inline-block", width: "0.28em" }} />;
            }
            const st = MORPH_START + i * 0.3;
            const p = ramp(f, st, st + 14, easeOutExpo);
            const ang = random(`mo-a-${i}`) * Math.PI * 2;
            const rad = (180 + random(`mo-r-${i}`) * 260) * SCALE;
            const dx = Math.cos(ang) * rad * p;
            const dy = Math.sin(ang) * rad * 0.78 * p - 10 * SCALE * p;
            const rot = (random(`mo-rot-${i}`) - 0.5) * 80 * p;
            const sc = 1 + 0.75 * p;
            const op =
              1 -
              Math.min(
                1,
                Math.max(0, (f - (MORPH_START + 3 + i * 0.15)) / 7),
              );
            const tint = random(`mo-t-${i}`) > 0.5 ? "#e272ad" : "#7580ea";
            return (
              <span
                key={i}
                style={{
                  display: "inline-block",
                  position: "relative",
                  transform: `translate(${dx}px, ${dy}px) rotate(${rot}deg) scale(${sc})`,
                  opacity: op,
                  filter: `blur(${p * 2.5 * SCALE}px)`,
                }}
              >
                <span
                  style={{
                    position: "absolute",
                    left: 0,
                    top: 0,
                    color: tint,
                    opacity: 0.65 * p,
                    filter: `blur(${4 * SCALE}px)`,
                    transform: `translate(${-8 * SCALE * p}px, ${-5 * SCALE * p}px)`,
                  }}
                >
                  {ch}
                </span>
                <span style={{ position: "relative" }}>{ch}</span>
              </span>
            );
          })}
        </div>
      </AbsoluteFill>
    ) : null;

  const inStart = MORPH_START + 4;
  const inRow =
    f >= inStart ? (
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div
          style={{
            ...MORPH_FONT,
            display: "flex",
            alignItems: "baseline",
            whiteSpace: "nowrap",
          }}
        >
          {inLetters.map((ch, i) => {
            if (ch === " ") {
              return <span key={i} style={{ display: "inline-block", width: "0.28em" }} />;
            }
            const st = inStart + i * 0.72;
            const p = spring({
              frame: f - st,
              fps,
              config: { damping: 18, mass: 0.7, stiffness: 95 },
              durationInFrames: 22,
            });
            const ang = random(`mi-a-${i}`) * Math.PI * 2;
            const rad = (190 + random(`mi-r-${i}`) * 190) * SCALE;
            const dx = Math.cos(ang) * rad * (1 - p);
            const dy = Math.sin(ang) * rad * 0.78 * (1 - p);
            const rot = (random(`mi-rot-${i}`) - 0.5) * 90 * (1 - p);
            const sc = 1 + 0.95 * (1 - p);
            const op = ramp(f, st, st + 5, easeOutExpo);
            const tint = random(`mi-t-${i}`) > 0.5 ? "#e272ad" : "#7580ea";
            const ghost = Math.max(0, 1 - p);
            return (
              <span
                key={i}
                style={{
                  display: "inline-block",
                  position: "relative",
                  transform: `translate(${dx}px, ${dy}px) rotate(${rot}deg) scale(${sc})`,
                  opacity: op,
                  filter: `blur(${ghost * 1.8 * SCALE}px)`,
                }}
              >
                <span
                  style={{
                    position: "absolute",
                    left: 0,
                    top: 0,
                    color: tint,
                    opacity: 0.62 * ghost,
                    filter: `blur(${3.5 * SCALE}px)`,
                    transform: `translate(${-7 * SCALE * ghost}px, ${-4 * SCALE * ghost}px)`,
                  }}
                >
                  {ch}
                </span>
                <span style={{ position: "relative" }}>{ch}</span>
              </span>
            );
          })}
        </div>
      </AbsoluteFill>
    ) : null;

  return (
    <AbsoluteFill>
      {outRow}
      {inRow}
    </AbsoluteFill>
  );
};

/** 0 – 1.5s: "Code Work Design Done with" streams in on four beats; f45 NEXUS mark pops in; f60 "complete work". */
export const OpenScene: React.FC = () => {
  const f = usePromoFrame();

  /* 四个拍点 f0 / f12 / f24 / f36，各出一个词；新词加入时整行重新居中的缓动尾巴 */
  const recenter =
    addTail(f, 12, 102.5) + // Work
    addTail(f, 24, 130.5) + // Design
    addTail(f, 36, 205); // Done + with 一起出现

  return (
    <AbsoluteFill style={{ background: SOFT_BG, overflow: "hidden" }}>
      {/* 0 – 1.5s: Code Work Design Done with */}
      {f < 45 && (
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
            {f >= 0 && (
              <span style={{ ...BODY_FONT, display: "inline-block", ...wordIn(f, 0) }}>Code</span>
            )}
            {f >= 12 && (
              <span style={{ ...BODY_FONT, display: "inline-block", ...wordIn(f, 12) }}>Work</span>
            )}
            {f >= 24 && (
              <span style={{ ...BODY_FONT, display: "inline-block", ...wordIn(f, 24) }}>
                <JumpWord f={f} text="Design" start={24} />
              </span>
            )}
            {f >= 36 && (
              <>
                <span style={{ ...BODY_FONT, display: "inline-block", ...wordIn(f, 36) }}>Done</span>
                <span style={{ ...BODY_FONT, display: "inline-block", ...wordIn(f, 36) }}>with</span>
              </>
            )}
          </div>
        </AbsoluteFill>
      )}

      {/* 1.5s 起：NEXUS 图标立刻跳出；2.0s 退下 */}
      {f >= 45 && f < 61 && <LogoReveal f={f} />}

      {/* 2.0s 起：complete work → Building projects */}
      {f >= 60 && f < 228 && <CompleteWorkStage f={f} />}

      {/* 6.8s 起：Building projects 下方快速输出终端绿色构建日志（2 拍） */}
      {f >= 204 && f < 228 && <BuildLogStage f={f} />}

      {/* 7.6s 起：Building projects 融入词云 + 四站寻词 → Design Amzing page */}
      {f >= 228 && f < 312 && <SearchStage f={f - 24} />}

      {/* 10.4s 起：Design Amzing page 之后紧接 build everything → i 无限拉长转场（9 拍） */}
      {f >= 312 && <BuildEverythingTransition f={f - 252} />}
    </AbsoluteFill>
  );
};

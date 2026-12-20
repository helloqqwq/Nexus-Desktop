import React from "react";
import {
  AbsoluteFill,
  interpolate,
  random,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { LightBackdrop } from "../bits";
import { Grad } from "../fx";
import { FONT, clamp, easeIn, easeInOut, easeOut, ramp } from "../theme";

/* ------------------------------------------------------------------ */
/* 通用小工具：关键帧表插值 / 颜色插值 / 渐变                */
/* ------------------------------------------------------------------ */
const kf = (f: number, pts: [number, number][]) => {
  if (f <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) {
    if (f <= pts[i][0]) {
      const [f0, v0] = pts[i - 1];
      const [f1, v1] = pts[i];
      return v0 + ((v1 - v0) * (f - f0)) / (f1 - f0);
    }
  }
  return pts[pts.length - 1][1];
};

const hex2rgb = (h: string): [number, number, number] => [
  parseInt(h.slice(1, 3), 16),
  parseInt(h.slice(3, 5), 16),
  parseInt(h.slice(5, 7), 16),
];

const mixHex = (a: string, b: string, t: number) => {
  const A = hex2rgb(a);
  const B = hex2rgb(b);
  const c = A.map((v, i) => Math.round(v + (B[i] - v) * t));
  return `#${c.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
};

type GradKey = { f: number; cols: string[] };

/** 按关键帧在两组颜色之间插值，生成当前帧的线性渐变字符串 */
const gradAt = (f: number, keys: GradKey[], angle = 92) => {
  let a = keys[0];
  let b = keys[keys.length - 1];
  let t = 0;
  if (f <= keys[0].f) {
    a = b = keys[0];
  } else if (f >= keys[keys.length - 1].f) {
    a = b = keys[keys.length - 1];
  } else {
    for (let i = 1; i < keys.length; i++) {
      if (f <= keys[i].f) {
        a = keys[i - 1];
        b = keys[i];
        t = (f - a.f) / (b.f - a.f);
        break;
      }
    }
  }
  const cols = a.cols.map((c, i) => mixHex(c, b.cols[i], t));
  return `linear-gradient(${angle}deg, ${cols
    .map((c, i) => `${c} ${((i / (cols.length - 1)) * 100).toFixed(1)}%`)
    .join(", ")})`;
};

/** 基础正文字体：40px / 500 / 轻微收紧字距 */
const BODY: React.CSSProperties = {
  fontFamily: FONT,
  fontSize: 40.5,
  fontWeight: 500,
  letterSpacing: "-0.012em",
  lineHeight: 1,
  whiteSpace: "nowrap",
};

/** 绝对定位的居中行容器（以屏幕中心为基准，dy 微调垂直基线） */
const CenterRow: React.FC<{
  dx?: number;
  dy?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ dx = 0, dy = -4, children, style }) => (
  <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
    <div
      style={{
        display: "flex",
        alignItems: "center",
        transform: `translate(${dx}px, ${dy}px)`,
        ...style,
      }}
    >
      {children}
    </div>
  </AbsoluteFill>
);

/* ------------------------------------------------------------------ */
/* 1) 首行：You’ve been experimenting with                              */
/* ------------------------------------------------------------------ */
/** 整行水平位置（相对满行居中位，f0–61）：开场居中滑入 → 词出现时整行左移 */
const LINE1_DX: [number, number][] = [
  [0, 255], [1, 255], [2, 238], [3, 232], [4, 228], [5, 226], [6, 224], [7, 223],
  [11, 223], [12, 197], [13, 191], [14, 188], [15, 186], [16, 185], [17, 184],
  [19, 183], [22, 183], [23, 181], [24, 67], [25, 56], [26, 50], [27, 45], [28, 42],
  [29, 40], [30, 39], [34, 38], [35, 24], [36, 18], [37, 14], [38, 11], [39, 9],
  [40, 7], [41, 6], [42, 5], [43, 4], [52, 4], [53, 3], [56, 3], [57, 2], [58, 1],
  [59, -1], [60, -4], [61, -12],
];

/** experimenting：逐字母水平微调（字距差）与竖直跳动轨迹（每 2 帧采样，线性插值） */
const EXP_RELX = [-2.3, -2.1, -2.1, -1.2, -0.4, 0.4, 0.8, 1.2, 3.0, 2.0, 0.9, 1.0, 1.8];
const EXP_F0 = 23;
const EXP_F1 = 61;
const EXP_DY: number[][] = [
  [-5.4, 0.0, 6.7, 7.0, 3.7, 1.3, -0.2, -0.9, -0.8, 0.1, 1.9, 4.7, 8.1, 8.5, 6.9, 5.7, 4.8, 4.4, 4.4, 4.7],
  [-9.9, -6.3, -1.2, 5.5, 8.2, 4.8, 2.1, 0.4, -0.6, -0.7, -0.0, 1.6, 4.0, 7.3, 8.8, 7.5, 6.2, 5.1, 4.6, 4.6],
  [-11.5, -10.5, -7.4, -2.7, 3.4, 8.5, 5.4, 2.6, 0.5, -0.7, -0.9, -0.3, 1.1, 3.3, 6.3, 9.0, 7.6, 6.1, 5.1, 4.5],
  [-10.4, -11.6, -10.9, -8.4, -4.2, 1.6, 7.9, 5.9, 2.8, 0.8, -0.4, -0.9, -0.6, 0.5, 2.5, 5.4, 8.6, 8.1, 6.7, 5.6],
  [-7.3, -10.7, -12.0, -11.8, -9.8, -5.9, -0.6, 6.0, 6.3, 3.0, 0.6, -0.9, -1.5, -1.5, -0.5, 1.5, 4.2, 7.4, 7.8, 6.2],
  [-1.2, -6.3, -9.8, -11.9, -12.0, -10.4, -7.2, -2.3, 4.6, 7.3, 4.1, 1.7, -0.2, -1.2, -1.5, -0.7, 0.8, 3.2, 6.6, 8.5],
  [7.2, 0.2, -5.3, -9.3, -11.6, -12.1, -10.8, -7.9, -3.4, 2.8, 8.1, 4.8, 1.9, -0.1, -1.3, -1.6, -1.1, 0.2, 2.4, 5.3],
  [8.0, 8.0, 2.3, -3.8, -8.1, -10.7, -11.7, -11.0, -8.5, -4.4, 1.2, 7.5, 6.0, 2.9, 0.8, -0.5, -1.1, -0.8, 0.3, 2.1],
  [-10.3, -10.3, 3.2, 3.4, -3.3, -8.3, -11.0, -12.3, -12.1, -10.0, -6.1, -0.7, 5.7, 6.4, 3.2, 0.7, -1.0, -1.7, -1.7, -0.9],
  [-22.3, -22.3, -12.5, 0.7, 5.9, -1.0, -6.2, -9.4, -11.2, -11.5, -9.9, -6.2, -1.4, 5.0, 8.2, 4.8, 2.0, 0.1, -0.9, -1.0],
  [-32.0, -32.0, -25.9, -16.7, -4.3, 5.7, 0.3, -5.6, -10.0, -12.0, -12.6, -11.3, -8.7, -4.0, 2.2, 7.5, 4.8, 1.8, -0.6, -1.9],
  [-33.6, -33.6, -31.9, -26.8, -18.5, -7.1, 5.9, 1.9, -4.5, -8.9, -11.3, -12.2, -11.7, -9.1, -4.9, 0.5, 7.2, 5.9, 2.7, 0.3],
  [-29.4, -29.4, -31.9, -31.3, -27.6, -20.2, -9.6, 4.0, 5.2, -1.6, -6.3, -9.5, -10.6, -10.4, -8.6, -5.1, 0.2, 6.9, 8.1, 4.4],
];

/** 取第 i 个字母在 frame 帧的竖直偏移（f0 附近用线性外推得到入场拖影） */
const expDyAt = (i: number, frame: number) => {
  const row = EXP_DY[i];
  const u = (Math.min(EXP_F1, frame) - EXP_F0) / 2;
  if (u <= 0) return row[0] + u * (row[1] - row[0]) * 2;
  const k = Math.floor(u);
  if (k >= row.length - 1) return row[row.length - 1];
  return row[k] + (row[k + 1] - row[k]) * (u - k);
};

const EXP_PINK = [0.05, 0.09, 0.13, 0.2, 0.4, 0.38, 0.36, 0.52, 0.78, 0.45, 0.62, 0.46, 0.06];
const GHOST_COLS = EXP_PINK.map((w) => mixHex("#7479e8", "#d06cb8", w));

/** 行波跳动单词：每个字母按阻尼行波节奏上下跳动，并带一帧延迟的彩色残影 */
const ScrambleWord: React.FC<{ text: string; start: number; fontSize: number }> = ({
  text,
  start,
  fontSize,
}) => {
  const frame = useCurrentFrame();
  const letters = Array.from(text);
  const GHOST_LAG = 2.4;
  return (
    <span style={{ display: "inline-block", whiteSpace: "nowrap" }}>
      {letters.map((ch, i) => {
        const t0 = 21.8 + 0.24 * i;
        const op = frame < start ? 0 : Math.min(1, Math.max(0, (frame - t0) / 1.2));
        const curY = expDyAt(i, frame);
        const lagY = expDyAt(i, frame - GHOST_LAG);
        const gOff = lagY - curY;
        const blur = (1 - op) * 2.0;
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              position: "relative",
              fontSize,
              opacity: op,
            }}
          >
            <span
              style={{
                position: "absolute",
                left: 0,
                top: 0,
                color: GHOST_COLS[i],
                opacity: 0.62,
                filter: "blur(2.1px)",
                transform: `translate(${EXP_RELX[i] - 0.5}px, ${curY - 2 + gOff}px)`,
              }}
            >
              {ch}
            </span>
            <span
              style={{
                display: "inline-block",
                position: "relative",
                transform: `translate(${EXP_RELX[i]}px, ${curY - 2}px)`,
                filter: blur > 0.05 ? `blur(${blur}px)` : undefined,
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

const LineOne: React.FC = () => {
  const frame = useCurrentFrame();
  const wordIn = (start: number): React.CSSProperties => {
    const p = ramp(frame, start - 1, start + 7);
    return {
      display: "inline-block",
      opacity: frame >= start ? p : 0,
      filter: `blur(${(1 - p) * 5}px)`,
      transform: `translateY(${(1 - p) * 7}px)`,
    };
  };
  return (
    <CenterRow dx={kf(frame, LINE1_DX)} dy={-4}>
      <div style={{ ...BODY, display: "flex", alignItems: "baseline", gap: "0.31em" }}>
        <span style={wordIn(0)}>You’ve</span>
        <span style={wordIn(12)}>been</span>
        <span style={{ display: "inline-block" }}>
          <ScrambleWord text="experimenting" start={23} fontSize={40.5} />
        </span>
        <span style={wordIn(36)}>with</span>
      </div>
    </CenterRow>
  );
};

/* ------------------------------------------------------------------ */
/* 2) Bard 渐变大字                                                     */
/* ------------------------------------------------------------------ */
const BARD_GRAD: GradKey[] = [
  { f: 62, cols: ["#7f6ad6", "#9668bc", "#b25f9d", "#c65b7f", "#c25c82"] },
  { f: 64, cols: ["#846acd", "#9b6ab5", "#b45f99", "#c45c80", "#bf5e84"] },
  { f: 68, cols: ["#bb5f96", "#c35b86", "#b46091", "#9968ad", "#846ac1"] },
  { f: 72, cols: ["#b3639e", "#9a67b2", "#826cca", "#6a77da", "#4c7ee3"] },
  { f: 76, cols: ["#7177d9", "#6976d1", "#557ee3", "#676ed1", "#6e5db4"] },
  { f: 79, cols: ["#5a79dc", "#6572ca", "#7263bc", "#724f91", "#633c68"] },
  { f: 81, cols: ["#6473d2", "#7064bf", "#754f96", "#6c3a67", "#4e283e"] },
  { f: 83, cols: ["#7066b4", "#735aa8", "#673e75", "#512445", "#411930"] },
  { f: 85, cols: ["#3f3260", "#3d2f58", "#33243f", "#2a1c33", "#221626"] },
];
const BARD_X: [number, number][] = [
  [62, 16], [63, 11], [64, 6], [66, 4], [68, 3], [72, 2], [76, 1], [80, 0],
];
const BARD_SCALE: [number, number][] = [
  [79, 1], [80, 1], [81, 0.985], [82, 0.96], [83, 0.93], [84, 0.84], [85, 0.74],
];
const BARD_OP: [number, number][] = [
  [62, 0], [63, 0.85], [64, 1], [80, 0.96], [82, 0.82], [84, 0.45], [85, 0.06],
];

const BardWord: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div
        style={{
          transform: `translate(${kf(frame, BARD_X) - 4.5}px, 0.5px) scale(${kf(frame, BARD_SCALE)})`,
          opacity: kf(frame, BARD_OP),
          filter: `blur(${frame >= 83 ? (frame - 82) * 2.2 : 0}px)`,
        }}
      >
        <Grad
          gradient={gradAt(frame, BARD_GRAD, 92)}
          size="100% 100%"
          pos={0}
          style={{
            fontFamily: FONT,
            fontSize: 87.5,
            fontWeight: 500,
            letterSpacing: "-0.03em",
            lineHeight: 1,
            textShadow: "0 0 26px rgba(140,90,230,0.22)",
          }}
        >
          Bard
        </Grad>
      </div>
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ */
/* 3) 打字机阶段：to → 退格 → Write 渐变 → emails 高亮块                  */
/* ------------------------------------------------------------------ */
const WRITE_LETTERS = ["W", "r", "i", "t", "e"];
const WRITE_AT = [104, 107, 111, 114, 119];
const EMAILS_AT = [122, 123, 124, 125, 126, 127];
const BLOCK_W: [number, number][] = [
  [122, 14], [123, 34], [124, 66], [125, 93], [126, 109], [127, 116],
  [128, 121], [129, 124], [130, 127], [132, 131], [134, 134], [140, 134],
];
const WRITE_GRAD =
  "linear-gradient(92deg, #6f7ce4 0%, #8c71d0 30%, #ae6ab6 60%, #cf5f8c 90%, #d65c82 100%)";
const BLOCK_GRAD = "linear-gradient(118deg, #bb5ba4 0%, #a25fba 45%, #5f7ee2 100%)";

const Caret: React.FC<{ style?: React.CSSProperties }> = ({ style }) => (
  <span
    style={{
      display: "inline-block",
      width: 2.4,
      height: 54,
      marginLeft: 8,
      borderRadius: 1,
      background: "#0e111e",
      ...style,
    }}
  />
);

const TypePhase: React.FC = () => {
  const frame = useCurrentFrame();

  /* ---- 3a: to / 退格 / 空光标 ---- */
  if (frame <= 103) {
    let text = "";
    let caret = false;
    let dx = 0;
    if (frame <= 89) {
      text = "to";
    } else if (frame <= 93) {
      text = "to";
      caret = true;
    } else if (frame <= 98) {
      text = "t";
      caret = true;
    } else if (frame <= 102) {
      caret = true;
      dx = -26;
    } else {
      caret = true;
      dx = 1;
    }
    const dy = frame <= 98 ? 4 : -4;
    return (
      <CenterRow dx={dx} dy={dy}>
        {text ? <span style={{ ...BODY, color: "#0c0c0e" }}>{text}</span> : null}
        {caret ? <Caret /> : null}
      </CenterRow>
    );
  }

  /* ---- 3b: 输入 Write（蓝紫粉渐变） ---- */
  if (frame <= 121) {
    const n = WRITE_AT.filter((f) => frame >= f).length;
    const text = WRITE_LETTERS.slice(0, n).join("");
    return (
      <CenterRow dy={-4}>
        <Grad
          gradient={WRITE_GRAD}
          size="100% 100%"
          pos={0}
          style={{ ...BODY, lineHeight: 1 }}
        >
          {text}
        </Grad>
        <Caret />
      </CenterRow>
    );
  }

  /* ---- 3c: emails 高亮块逐字出现 ---- */
  if (frame <= 140) {
    const typed = EMAILS_AT.filter((f) => frame >= f).length;
    const bw = kf(frame, BLOCK_W);
    return (
      <CenterRow dy={-4}>
        <span style={{ ...BODY, color: "#0c0c0e" }}>Write</span>
        <span
          style={{
            display: "inline-block",
            position: "relative",
            width: bw,
            height: 52,
            marginLeft: 8,
            borderRadius: 7,
            backgroundImage: BLOCK_GRAD,
            overflow: "hidden",
            transform: "translateY(1.5px)",
          }}
        >
          <span
            style={{
              position: "absolute",
              left: 10,
              top: 0,
              ...BODY,
              lineHeight: "52px",
              color: "#ffffff",
            }}
          >
            {"emails".slice(0, typed)}
          </span>
        </span>
      </CenterRow>
    );
  }

  /* ---- 3d: 过渡到 54px 纯文字 Write emails ---- */
  const size = interpolate(frame, [141, 147], [41, 54.5], clamp);
  return (
    <CenterRow dy={-4 - (size - 41) * 0.12}>
      <span
        style={{
          ...BODY,
          fontSize: size,
          letterSpacing: "-0.018em",
          color: "#0c0c0e",
        }}
      >
        Write emails
      </span>
    </CenterRow>
  );
};

/* ------------------------------------------------------------------ */
/* 4) 散开变形：Write emails → Solve problems                          */
/* ------------------------------------------------------------------ */
const MORPH_OUT = "Write emails";
const MORPH_IN = "Solve problems";

const MorphPhase: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const outLetters = Array.from(MORPH_OUT);
  const inLetters = Array.from(MORPH_IN);

  /* 4a: 54px 纯文字停留 */
  if (frame <= 155) {
    return (
      <CenterRow dy={-4}>
        <span
          style={{
            ...BODY,
            fontSize: 54.5,
            letterSpacing: "-0.018em",
            color: "#0c0c0e",
          }}
        >
          {MORPH_OUT}
        </span>
      </CenterRow>
    );
  }

  /* 4b: 旧词字母四散 + 新词字母汇聚 */
  const outRow =
    frame <= 168 ? (
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div
          style={{
            ...BODY,
            fontSize: 54.5,
            letterSpacing: "-0.018em",
            color: "#0c0c0e",
            display: "flex",
            alignItems: "baseline",
            transform: "translateY(-4px)",
          }}
        >
          {outLetters.map((ch, i) => {
            if (ch === " ") {
              return <span key={i} style={{ display: "inline-block", width: "0.28em" }} />;
            }
            const st = 155 + i * 0.3;
            const p = interpolate(frame, [st, st + 14], [0, 1], {
              ...clamp,
              easing: easeOut,
            });
            const ang = random(`mo-a-${i}`) * Math.PI * 2;
            const rad = 180 + random(`mo-r-${i}`) * 260;
            const dx = Math.cos(ang) * rad * p;
            const dy = Math.sin(ang) * rad * 0.78 * p - 10 * p;
            const rot = (random(`mo-rot-${i}`) - 0.5) * 80 * p;
            const sc = 1 + 0.75 * p;
            const op = 1 - interpolate(frame, [158 + i * 0.15, 165 + i * 0.15], [0, 1], clamp);
            const tint = random(`mo-t-${i}`) > 0.5 ? "#e272ad" : "#7580ea";
            return (
              <span
                key={i}
                style={{
                  display: "inline-block",
                  position: "relative",
                  transform: `translate(${dx}px, ${dy}px) rotate(${rot}deg) scale(${sc})`,
                  opacity: op,
                  filter: `blur(${p * 2.5}px)`,
                }}
              >
                <span
                  style={{
                    position: "absolute",
                    left: 0,
                    top: 0,
                    color: tint,
                    opacity: 0.65 * p,
                    filter: "blur(4px)",
                    transform: `translate(${-8 * p}px, ${-5 * p}px)`,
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

  const inRow =
    frame >= 161 ? (
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div
          style={{
            ...BODY,
            color: "#0c0c0e",
            display: "flex",
            alignItems: "baseline",
            transform: "translateY(-4px)",
          }}
        >
          {inLetters.map((ch, i) => {
            if (ch === " ") {
              return <span key={i} style={{ display: "inline-block", width: "0.28em" }} />;
            }
            const st = 161 + i * 0.85;
            const p = spring({
              frame: frame - st,
              fps,
              config: { damping: 18, mass: 0.7, stiffness: 95 },
              durationInFrames: 24,
            });
            const ang = random(`mi-a-${i}`) * Math.PI * 2;
            const rad = 190 + random(`mi-r-${i}`) * 190;
            const dx = Math.cos(ang) * rad * (1 - p);
            const dy = Math.sin(ang) * rad * 0.78 * (1 - p);
            const rot = (random(`mi-rot-${i}`) - 0.5) * 90 * (1 - p);
            const sc = 1 + 0.95 * (1 - p);
            const op = interpolate(frame, [st, st + 5], [0, 1], clamp);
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
                  filter: `blur(${ghost * 1.8}px)`,
                }}
              >
                <span
                  style={{
                    position: "absolute",
                    left: 0,
                    top: 0,
                    color: tint,
                    opacity: 0.62 * ghost,
                    filter: "blur(3.5px)",
                    transform: `translate(${-7 * ghost}px, ${-4 * ghost}px)`,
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

  const dropY = kf(frame, [
    [202, 0], [203, 6], [204, 20], [205, 46], [206, 99], [207, 259],
  ]);

  return (
    <AbsoluteFill style={{ transform: `translateY(${dropY}px)` }}>
      {outRow}
      {inRow}
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ */
/* 5) 词云 → Brainstorm ideas 标题 → 穿越放大转场                        */
/* ------------------------------------------------------------------ */
type CloudWord = {
  text: string;
  x: number;
  y: number;
  size: number;
  cols: [string, string];
  blur: number;
  at: number;
  ph: number;
};

const CLOUD_WORDS: CloudWord[] = [
  { text: "ideas", x: 108, y: 278, size: 44, cols: ["#9fb0f0", "#93a3ec"], blur: 0.5, at: 206.4, ph: 0.3 },
  { text: "Brainstorm", x: 510, y: 199, size: 36, cols: ["#bba9e0", "#ad94d8"], blur: 3.4, at: 206.0, ph: 1.1 },
  { text: "ideas", x: 720, y: 228, size: 30, cols: ["#dfb0d8", "#d6a2cd"], blur: 2.6, at: 206.8, ph: 2.0 },
  { text: "Brainstorm", x: 584, y: 291, size: 31, cols: ["#a7a7ae", "#9a9aa1"], blur: 6.0, at: 206.2, ph: 2.8 },
  { text: "ideas", x: 508, y: 352, size: 58, cols: ["#9b8ae8", "#8a78e4"], blur: 0.3, at: 205.8, ph: 3.4 },
  { text: "Brainstorm", x: 805, y: 368, size: 43, cols: ["#dc93ba", "#d27fae"], blur: 0.3, at: 206.0, ph: 4.1 },
  { text: "Brainstorm", x: 450, y: 513, size: 32, cols: ["#cbb9ea", "#bfa9e4"], blur: 5.2, at: 206.6, ph: 5.0 },
  { text: "ideas", x: 190, y: 508, size: 26, cols: ["#c6caec", "#b9bfe8"], blur: 3.8, at: 206.4, ph: 5.7 },
];

const CAPTION_GRAD: GradKey[] = [
  { f: 321, cols: ["#6b80d8", "#6f84da", "#6a7fd8", "#6f85dc", "#5f7bd8"] },
  { f: 326, cols: ["#6b80d8", "#6f84da", "#6a7fd8", "#6f85dc", "#5f7bd8"] },
  { f: 330, cols: ["#1b1a1e", "#1b1a1e", "#3b2836", "#8e6375", "#b65171"] },
  { f: 335, cols: ["#1b1a1e", "#1b1a1e", "#1b1a1e", "#221c24", "#2a2028"] },
  { f: 340, cols: ["#1b1a1e", "#1b1a1e", "#1b1a1e", "#1b1a1e", "#1b1a1e"] },
];

const CAPTION_X: [number, number][] = [
  [321, 458], [322, 426], [323, 412], [324, 404], [325, 398], [326, 395],
  [327, 392], [328, 389], [329, 387], [330, 384], [331, 382], [332, 381],
  [333, 379], [334, 377], [335, 375], [336, 373], [337, 372], [338, 371],
  [339, 370], [340, 369], [341, 367], [342, 366], [343, 366], [344, 365],
  [345, 364], [346, 363], [347, 363], [348, 362], [349, 361], [350, 360],
  [351, 360], [352, 359],
];
const CAPTION_CHARS: [number, number][] = [
  [321, 3], [322, 5], [323, 6], [324, 7], [325, 8], [326, 8], [327, 9],
  [328, 10], [329, 10], [330, 11], [331, 12], [332, 13], [333, 14], [334, 14], [335, 16],
];

const CloudPhase: React.FC = () => {
  const frame = useCurrentFrame();

  /* ---- 5a: 词云 f207–238（与标题入场交叠） ---- */
  const burst = ramp(frame, 234, 238, easeIn);
  const cloudLayer =
    frame <= 238 ? (
      <AbsoluteFill>
        {/* 左侧坠入的巨型词：从上方落下停驻，再向下坠出 */}
        {frame >= 208 && frame <= 219 ? (
          <div
            style={{
              position: "absolute",
              left: kf(frame, [
                [208, 48], [215, 46], [216, 43], [217, 36], [218, 26], [219, 6],
              ]),
              top: kf(frame, [
                [208, 60], [209, 312], [210, 421], [211, 483], [212, 518],
                [213, 534], [214, 538], [215, 539], [216, 545], [217, 559],
                [218, 578], [219, 625],
              ]),
              transform: "translate(-50%, -50%)",
              filter: "blur(1px)",
              whiteSpace: "nowrap",
            }}
          >
            <Grad
              gradient="linear-gradient(95deg, #9aa0ec 0%, #8a92ea 60%, #7f8dec 100%)"
              size="100% 100%"
              pos={0}
              style={{ fontFamily: FONT, fontSize: 82, fontWeight: 500, letterSpacing: "-0.02em", lineHeight: 1 }}
            >
              Brainstorm
            </Grad>
          </div>
        ) : null}

        {CLOUD_WORDS.map((w, i) => {
          // 入场：由小变大、由虚变实、淡入（交错）
          const t0 = 204.4 + i * 0.35;
          const raw = ramp(frame, t0, 222.5, (t) => t);
          const p = raw * raw * (3 - 2 * raw);
          const grow = 1 + 0.38 * ramp(frame, 225, 234, easeIn);
          const driftX = Math.sin(frame / 34 + w.ph) * 5;
          const driftY = Math.cos(frame / 29 + w.ph) * 4;
          // 中途镜头推近（整体放大 ~1.38x），末尾沿远离中心的方向飞出并虚化
          const bx = 512 + (w.x + driftX - 512) * grow;
          const by = 288 + (w.y + driftY - 288) * grow;
          const flown = 1 + 2.6 * burst;
          const op = ramp(frame, t0, 220, (t) => t) * (1 - ramp(frame, 235, 238, easeIn));
          return (
            <div
              key={i}
              style={{
                position: "absolute",
                left: 512 + (bx - 512) * flown,
                top: 288 + (by - 288) * flown - 70 * burst - (1 - p) * 16,
                transform: `translate(-50%, -50%) scale(${(0.45 + 0.55 * p) * grow})`,
                opacity: op,
                filter: `blur(${w.blur + (1 - p) * 9 + burst * 12}px)`,
                whiteSpace: "nowrap",
              }}
            >
              <Grad
                gradient={`linear-gradient(95deg, ${w.cols[0]} 0%, ${w.cols[1]} 100%)`}
                size="100% 100%"
                pos={0}
                style={{
                  fontFamily: FONT,
                  fontSize: w.size,
                  fontWeight: 500,
                  letterSpacing: "-0.015em",
                  lineHeight: 1,
                }}
              >
                {w.text}
              </Grad>
            </div>
          );
        })}
      </AbsoluteFill>
    ) : null;
  if (frame <= 233) return cloudLayer;

  /* ---- 5b: 标题 + 残影 + 穿越 'o' 的放大转场 f234–261 ---- */
  const capIn = ramp(frame, 234, 239);
  const zoomScale = kf(frame, [
    [234, 0.6], [235, 0.68], [236, 0.84], [237, 0.91], [238, 0.95],
    [240, 0.985], [242, 0.998], [246, 1.0], [250, 1.03], [252, 1.047],
    [253, 1.057], [254, 1.122], [255, 1.26], [256, 1.514], [257, 1.973],
    [258, 2.919], [259, 5.45], [260, 16.4], [261, 43.66],
  ]);
  const originX = kf(frame, [
    [246, 151.5], [252, 151.5], [253, 151.5], [254, 152], [255, 151],
    [256, 147.6], [257, 145.6], [258, 144.3], [259, 143.4], [260, 141.3], [261, 136.45],
  ]);
  const originY = kf(frame, [
    [246, 19.5], [252, 19.5], [253, 19.8], [254, 20], [255, 19.5],
    [256, 19], [257, 20], [258, 20.5], [259, 22.1], [260, 23.0], [261, 23.66],
  ]);
  const zoomBlur = kf(frame, [
    [253, 0], [256, 0.4], [257, 0.7], [258, 1.2], [259, 1.9], [260, 3.0], [261, 12],
  ]);
  const ghostOp = ramp(frame, 237, 244) * (1 - ramp(frame, 250, 255));

  return (
    <AbsoluteFill>
      {cloudLayer}
      {/* 残影词 */}
      <div
        style={{
          position: "absolute",
          left: 259,
          top: 160 + Math.sin(frame / 30) * 3,
          transform: "translate(-50%, -50%)",
          opacity: ghostOp,
          filter: "blur(4.5px)",
          whiteSpace: "nowrap",
        }}
      >
        <Grad
          gradient="linear-gradient(95deg, #aeb0ea 0%, #9fa6e8 100%)"
          size="100% 100%"
          pos={0}
          style={{ fontFamily: FONT, fontSize: 40, fontWeight: 500, letterSpacing: "-0.015em" }}
        >
          ideas
        </Grad>
      </div>
      <div
        style={{
          position: "absolute",
          left: 512,
          top: 360 + Math.cos(frame / 28) * 2,
          transform: "translate(-50%, -50%)",
          opacity: ghostOp * 0.95,
          filter: "blur(3px)",
          whiteSpace: "nowrap",
        }}
      >
        <Grad
          gradient="linear-gradient(95deg, #d9c4dd 0%, #cfb3d6 100%)"
          size="100% 100%"
          pos={0}
          style={{ fontFamily: FONT, fontSize: 27, fontWeight: 500, letterSpacing: "-0.015em" }}
        >
          ideas
        </Grad>
      </div>

      {/* 标题本体（纯黑，缓慢生长后穿越 'o' 放大）；模糊放在外层以保证按屏幕像素计算 */}
      <div
        style={{
          position: "absolute",
          left: 0,
          top: 0,
          width: 1024,
          height: 576,
          opacity: capIn,
          filter: `blur(${(1 - capIn) * 4 + zoomBlur}px)`,
        }}
      >
        <div
          style={{
            position: "absolute",
            left: 361,
            top: 268,
            width: 297,
            height: 31,
            transformOrigin: `${originX}px ${originY}px`,
            transform: `scale(${zoomScale})`,
          }}
        >
          <span
            style={{
              fontFamily: FONT,
              fontSize: 41.8,
              fontWeight: 500,
              letterSpacing: "-0.02em",
              lineHeight: 1,
              color: "#0a0a0c",
              whiteSpace: "nowrap",
            }}
          >
            Brainstorm ideas
          </span>
        </div>
      </div>
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ */
/* 6) And now it’s time for                                             */
/* ------------------------------------------------------------------ */
const AND_X: [number, number][] = [
  [263, 452], [264, 450], [265, 447], [266, 443], [267, 441], [270, 437],
  [275, 434], [279, 432], [282, 428], [285, 420], [286, 416], [287, 411],
  [288, 401], [289, 358], [290, 351], [291, 346], [292, 343], [294, 338],
  [295, 336], [296, 335], [297, 333], [299, 331], [300, 330], [305, 327],
  [310, 326], [314, 326], [315, 327], [316, 329], [317, 331], [318, 333],
  [319, 337], [320, 339],
];
const AND_WORDS: { t: string; offset: number; at: number }[] = [
  { t: "And", offset: 0, at: 263 },
  { t: "now", offset: 85, at: 267 },
  { t: "it’s", offset: 173, at: 286 },
  { t: "time", offset: 229, at: 289 },
  { t: "for", offset: 320, at: 295 },
];

const AndNowLine: React.FC = () => {
  const frame = useCurrentFrame();
  const scale = kf(frame, [
    [312, 1], [314, 0.99], [315, 0.98], [316, 0.96], [317, 0.93], [318, 0.905], [319, 0.865], [320, 0.83],
  ]);
  const fade = 1 - 0.22 * ramp(frame, 315, 320);
  return (
    <div
      style={{
        position: "absolute",
        left: kf(frame, AND_X),
        top: 288 - 4,
        height: 41,
        transformOrigin: "180px 20px",
        transform: `scale(${scale})`,
        opacity: fade,
        whiteSpace: "nowrap",
      }}
    >
      {AND_WORDS.map((w) => {
        if (frame < w.at) return null;
        const p = ramp(frame, w.at, w.at + 14);
        const op = ramp(frame, w.at, w.at + 5);
        return (
          <span
            key={w.t}
            style={{
              position: "absolute",
              left: w.offset,
              top: 0,
              ...BODY,
              color: "#0c0c0e",
              display: "inline-block",
              transformOrigin: "left center",
              transform: `scale(${0.84 + 0.16 * p})`,
              opacity: op,
              filter: `blur(${(1 - p) * 4}px)`,
            }}
          >
            {w.t}
          </span>
        );
      })}
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* 7) the next chapter 打字（蓝→黑渐变）                                 */
/* ------------------------------------------------------------------ */
const NEXT_TEXT = "the next chapter";

const NextChapter: React.FC = () => {
  const frame = useCurrentFrame();
  const chars = kf(frame, CAPTION_CHARS);
  const text = NEXT_TEXT.slice(0, Math.round(chars));
  return (
    <div
      style={{
        position: "absolute",
        left: kf(frame, CAPTION_X),
        top: 288 - 4,
        height: 41,
        whiteSpace: "nowrap",
      }}
    >
      <Grad
        gradient={gradAt(frame, CAPTION_GRAD, 90)}
        size="100% 100%"
        pos={0}
        style={{ ...BODY, color: "#1b1a1e", display: "inline-block" }}
      >
        {text}
      </Grad>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* S1 主组件                                                            */
/* ------------------------------------------------------------------ */
export const S1Intro: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ fontFamily: FONT, backgroundColor: "#f3f4fa", overflow: "hidden" }}>
      <LightBackdrop frameOffset={0} />
      {frame <= 61 ? <LineOne /> : null}
      {frame >= 62 && frame <= 85 ? <BardWord /> : null}
      {frame >= 85 && frame <= 147 ? <TypePhase /> : null}
      {frame >= 147 && frame <= 207 ? <MorphPhase /> : null}
      {frame >= 208 && frame <= 261 ? <CloudPhase /> : null}
      {frame >= 262 && frame <= 320 ? <AndNowLine /> : null}
      {frame >= 321 ? <NextChapter /> : null}
    </AbsoluteFill>
  );
};

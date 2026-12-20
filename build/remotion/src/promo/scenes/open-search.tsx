import React from "react";
import { AbsoluteFill } from "remotion";
import { FONT_EN, Grad, easeIn, easeInOut, ramp } from "../lib";

/* ------------------------------------------------------------------ */
/* f204 起：Building projects 先缩小退场                               */
/* 镜头同时向后拉，整个视野变大，露出大量单词                          */
/* 镜头依次看过 左上 → 右上 → 左下，整句 "Design Amzing page"          */
/* 就藏在这片词海里；落焦清晰后镜头推近放大到最终字号 102px 居中锁定。 */
/* 全流程用同一台连续相机（焦点 + 缩放），无硬切、无拼接。             */
/* ------------------------------------------------------------------ */

const FOUND_FONT: React.CSSProperties = {
  fontFamily: FONT_EN,
  fontWeight: 500,
  fontSize: 102,
  letterSpacing: "-0.012em",
  lineHeight: 1,
  color: "#0a0a0c",
  whiteSpace: "nowrap",
};

const FOUND_TEXT = "Design Amzing page";

/* 柔彩渐变（参考片 7–8s 色板） */
const PAL: [string, string][] = [
  ["#9fb0f0", "#93a3ec"], // 蓝
  ["#a99be8", "#9a8ae2"], // 紫
  ["#dc93ba", "#d27fae"], // 粉
  ["#bba9e0", "#ad94d8"], // 淡紫
  ["#c6caec", "#b9bfe8"], // 雾蓝
  ["#e0aed0", "#d69bc4"], // 玫粉
  ["#b9b3e8", "#a9a2e0"], // 灰紫
];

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

type Word = {
  text: string;
  x: number; // 世界坐标
  y: number;
  size: number;
  depth: number; // 0 远景虚焦 ~ 1 近景
  cols: [string, string];
  ph: number;
};

const W = (
  text: string,
  x: number,
  y: number,
  size: number,
  depth: number,
  c: number,
): Word => ({ text, x, y, size, depth, cols: PAL[c], ph: (x + y) / 170 });

/* 左上象限（焦点 560, 285） */
const UL_WORDS: Word[] = [
  W("inspiration", 500, 240, 88, 0.95, 0),
  W("idea", 390, 400, 74, 0.9, 1),
  W("design", 790, 330, 66, 0.88, 3),
  W("sketch", 260, 150, 58, 0.8, 2),
  W("palette", 620, 110, 52, 0.8, 4),
  W("art", 820, 470, 52, 0.78, 2),
  W("mood", 420, 520, 46, 0.6, 6),
  W("visual", 600, 470, 46, 0.55, 4),
  W("draft", 180, 320, 42, 0.5, 4),
  W("hue", 900, 270, 40, 0.4, 0),
  W("style", 880, 150, 42, 0.45, 1),
];

/* 右上象限（焦点 1360, 285） */
const UR_WORDS: Word[] = [
  W("creative", 1330, 220, 84, 0.95, 0),
  W("color", 1600, 160, 68, 0.9, 2),
  W("typography", 1560, 410, 58, 0.85, 1),
  W("aesthetic", 1230, 410, 56, 0.82, 3),
  W("canvas", 1120, 330, 50, 0.72, 0),
  W("font", 1660, 300, 54, 0.75, 5),
  W("grid", 1280, 110, 44, 0.55, 4),
  W("brand", 1640, 90, 44, 0.6, 1),
  W("motion", 1420, 500, 44, 0.5, 3),
  W("logo", 1020, 210, 42, 0.42, 0),
  W("icon", 1760, 460, 40, 0.38, 2),
];

/* 左下象限：整句词组藏在这里（另见 PHRASE），周围词排在上下两侧不遮挡 */
const LL_WORDS: Word[] = [
  W("vision", 330, 640, 72, 0.85, 1),
  W("concept", 820, 650, 66, 0.85, 0),
  W("pattern", 930, 555, 56, 0.75, 3),
  W("craft", 170, 555, 52, 0.68, 0),
  W("minimal", 620, 575, 46, 0.55, 6),
  W("shape", 1045, 760, 44, 0.5, 0),
  W("wireframe", 1090, 870, 42, 0.45, 4),
  W("tone", 110, 880, 44, 0.5, 0),
  W("balance", 300, 950, 62, 0.82, 2),
  W("imagination", 560, 1015, 58, 0.75, 2),
  W("curve", 800, 965, 50, 0.65, 1),
  W("texture", 330, 1050, 42, 0.45, 4),
  W("care", 60, 700, 40, 0.35, 4),
];

/* 右下象限（焦点 1360, 805） */
const BR_WORDS: Word[] = [
  W("storyboard", 1300, 730, 76, 0.92, 0),
  W("doodle", 1520, 850, 64, 0.85, 2),
  W("composition", 1700, 640, 58, 0.78, 1),
  W("illustration", 1170, 900, 62, 0.8, 3),
  W("interface", 1420, 1010, 56, 0.72, 0),
  W("wireframe", 1700, 940, 46, 0.6, 4),
  W("layout", 1230, 590, 54, 0.68, 5),
  W("contrast", 1570, 560, 52, 0.64, 0),
  W("form", 1740, 800, 46, 0.55, 1),
  W("rhythm", 1680, 1010, 44, 0.5, 2),
];

const ALL_WORDS: Word[] = [...UL_WORDS, ...UR_WORDS, ...LL_WORDS, ...BR_WORDS];

/* 相机四处停靠焦点：左上 → 右上 → 右下 → 左下 */
const FOCUS_UL: [number, number] = [560, 285];
const FOCUS_UR: [number, number] = [1360, 285];
const FOCUS_BR: [number, number] = [1360, 805];
const FOCUS_LL: [number, number] = [560, 805];

/* 整句词组在左下词海中的位置与字号（78px × 最终缩放 1.3077 = 102px） */
const PHRASE_X = 560;
const PHRASE_Y = 805;
const PHRASE_SIZE = 78;
const FINAL_ZOOM = 102 / PHRASE_SIZE;

/* 镜头参数：基础视野 1.1；后拉起始 2.2；左下抵达 1.14；推近结束 1.3077 */
const ZOOM_START = 2.2;
const ZOOM_BASE = 1.1;
const ZOOM_LL = 1.02;

/* 锁定后的拍点脉冲（264 / 276 / 288） */
const LOCK_FRAME = 264;
const LOCK_BEATS = [264, 276];
const beatPulse = (f: number) => {
  let p = 0;
  for (const b of LOCK_BEATS) {
    const age = f - b;
    if (age >= 0 && age < 9) p += 0.03 * Math.exp(-age / 2.4);
  }
  return p;
};

/* 相机状态：焦点 + 缩放（同一台连续相机） */
const cameraAt = (ff: number): { fx: number; fy: number; z: number } => {
  /* 位置（每个停靠点踩在 12 帧拍点上）：
     UL → 右上（f223–227）→ 右下（f235–239）→ 左下（f247–251） */
  const pan1 = ramp(ff, 223, 227, easeInOut);
  const pan2 = ramp(ff, 235, 239, easeInOut);
  const pan3 = ramp(ff, 247, 251, easeInOut);
  const driftEnv = 1 - ramp(ff, 252, 258);
  const driftX = Math.sin(ff / 6.5) * 5 * driftEnv;
  const driftY = Math.cos(ff / 7.5) * 4 * driftEnv;
  const fx =
    FOCUS_UL[0] +
    (FOCUS_UR[0] - FOCUS_UL[0]) * pan1 +
    (FOCUS_BR[0] - FOCUS_UR[0]) * pan2 +
    (FOCUS_LL[0] - FOCUS_BR[0]) * pan3 +
    driftX;
  const fy =
    FOCUS_UL[1] +
    (FOCUS_UR[1] - FOCUS_UL[1]) * pan1 +
    (FOCUS_BR[1] - FOCUS_UR[1]) * pan2 +
    (FOCUS_LL[1] - FOCUS_BR[1]) * pan3 +
    driftY;

  /* 缩放：f206–220 从 2.2 后拉到 1.1（视野变大） */
  const zoomOut = ramp(ff, 206, 220, (t) => 1 - Math.pow(1 - t, 3));
  let z = ZOOM_START - (ZOOM_START - ZOOM_BASE) * zoomOut;
  /* 横移时轻微拉宽视野（呼吸感） */
  z -= 0.07 * Math.sin(Math.PI * ramp(ff, 223, 227));
  z -= 0.07 * Math.sin(Math.PI * ramp(ff, 235, 239));
  /* 抵达左下时视角再拉宽一点，让整句与周围词一起清晰浮现 */
  z += (ZOOM_LL - ZOOM_BASE) * ramp(ff, 247, 251, easeInOut);
  /* f252–264 推近放大整句到最终字号（102px），f264 拍点锁定 */
  z += (FINAL_ZOOM - ZOOM_LL) * ramp(ff, 252, 264, easeInOut);
  return { fx, fy, z };
};

export const SearchStage: React.FC<{ f: number }> = ({ f }) => {
  const cam = cameraAt(f);
  const camPrev = cameraAt(f - 1);
  const camSpeed = Math.hypot(cam.fx - camPrev.fx, cam.fy - camPrev.fy);
  const zoomSpeed = Math.abs(cam.z - camPrev.z) * 420;
  const camBlur = Math.min(8, camSpeed * 0.035 + zoomSpeed * 0.02);

  /* 词场：f206–214 随镜头后拉出现；f246–258 其余词虚化退场 */
  const fieldIn = ramp(f, 209, 216);
  const fieldOut = ramp(f, 252, 264, easeIn);
  const env = fieldIn * (1 - fieldOut);
  const fieldBlur = ramp(f, 252, 264, easeIn) * 16;

  /* Building projects：从画面中央缩小并飞入词海，变成词云里的一枚普通单词 */
  const START_CAM = cameraAt(204);
  const embed = ramp(f, 204, 220, (t) => 1 - Math.pow(1 - t, 3));
  const bpPh = 1.73;
  const btx = 560 + Math.sin(f / 9 + bpPh) * 5;
  const bty = 22 + Math.cos(f / 8 + bpPh) * 4;
  const bpDepth = 0.85;
  const bdw = Math.hypot(btx - cam.fx, (bty - cam.fy) * 1.05);
  const bpCrisp = 1 - Math.min(1, Math.max(0, (bdw - 190) / 330));
  const bpCloudBlur =
    (1 - bpDepth) * 9.5 +
    (1 - bpCrisp) * 7.5 * bpDepth +
    Math.min(3, camSpeed * 0.012 * (0.5 + 0.5 * bpDepth)) +
    fieldBlur;
  const bpCloudOp = env * (0.26 + 0.74 * bpDepth) * (0.5 + 0.5 * bpCrisp);
  const bpStartSize = 102 / START_CAM.z;
  const bpX = START_CAM.fx + (btx - START_CAM.fx) * embed;
  const bpY = START_CAM.fy + (bty - START_CAM.fy) * embed;
  const bpSize = bpStartSize + (56 - bpStartSize) * embed;
  const bpBlur = bpCloudBlur * embed;
  const bpOp = 1 + (bpCloudOp - 1) * embed;
  const bpColor = mixHex("#0c0c0e", "#93a3ec", embed);

  /* 整句词组：随镜头靠近左下由虚变实，一直保留到锁定 */
  const pwx = PHRASE_X + Math.sin(f / 9 + 1.2) * 5;
  const pwy = PHRASE_Y + Math.cos(f / 8 + 1.2) * 4;
  const pdw = Math.hypot(pwx - cam.fx, (pwy - cam.fy) * 1.05);
  const pCrisp = 1 - Math.min(1, Math.max(0, (pdw - 190) / 330));
  const pBlur = (1 - pCrisp) * 8 + Math.min(3, camSpeed * 0.01);
  const pOp = fieldIn * (0.26 + 0.74 * pCrisp);
  const pColor = mixHex("#8f88e6", "#0a0a0c", pCrisp);
  const pPulse = 1 + beatPulse(f);

  /* 锁定后只保持 1 拍（264–276），再用 1 拍淡出（276–288），不留多余等待 */
  const fadeOut = ramp(f, 276, 288, easeIn);

  return (
    <AbsoluteFill style={{ opacity: 1 - fadeOut }}>
      {/* 粉紫 / 淡蓝柔光底 */}
      <AbsoluteFill
        style={{
          opacity: 0.9 * Math.min(1, ramp(f, 204, 220)) * (1 - ramp(f, 274, 292)),
          background:
            "radial-gradient(ellipse at 78% 62%, rgba(236,196,224,0.42) 0%, rgba(236,196,224,0) 55%), radial-gradient(ellipse at 22% 30%, rgba(196,202,246,0.42) 0%, rgba(196,202,246,0) 55%)",
        }}
      />

      {/* 锁定拍点的柔光（在文字下层，不冲淡字色） */}
      {f >= LOCK_FRAME && (
        <AbsoluteFill
          style={{
            opacity: (1 - ramp(f, LOCK_FRAME, LOCK_FRAME + 16)) * 0.6,
            background:
              "radial-gradient(ellipse at 50% 50%, rgba(255,255,255,0.95) 0%, rgba(255,255,255,0) 55%)",
          }}
        />
      )}

      {/* 单台连续相机：整个世界一起平移 / 缩放 / 运动模糊 */}
      {f >= 204 && (
        <AbsoluteFill
          style={{
            transformOrigin: "0 0",
            transform: `translate(${960 - cam.fx * cam.z}px, ${540 - cam.fy * cam.z}px) scale(${cam.z})`,
            filter: camBlur > 0.01 ? `blur(${camBlur}px)` : undefined,
          }}
        >
          {/* Building projects：缩小并融入词海，落成词云里的一枚蓝色单词 */}
          <div
            style={{
              position: "absolute",
              left: bpX,
              top: bpY,
              transform: "translate(-50%, -50%)",
              opacity: bpOp,
              filter: bpBlur > 0.05 ? `blur(${bpBlur}px)` : undefined,
              whiteSpace: "nowrap",
            }}
          >
            <span
              style={{
                fontFamily: FONT_EN,
                fontWeight: 500,
                fontSize: bpSize,
                letterSpacing: "-0.012em",
                lineHeight: 1,
                color: bpColor,
              }}
            >
              Building projects
            </span>
          </div>

          {ALL_WORDS.map((w, i) => {
            const wx = w.x + Math.sin(f / 9 + w.ph) * 5;
            const wy = w.y + Math.cos(f / 8 + w.ph) * 4;
            const dw = Math.hypot(wx - cam.fx, (wy - cam.fy) * 1.05);
            const crisp = 1 - Math.min(1, Math.max(0, (dw - 190) / 330));

            const baseBlur = (1 - w.depth) * 9.5;
            const focusBlur = (1 - crisp) * 7.5 * w.depth;
            const motionBlur = Math.min(3, camSpeed * 0.012 * (0.5 + 0.5 * w.depth));
            const blur = baseBlur + focusBlur + motionBlur + fieldBlur;

            const op = env * (0.26 + 0.74 * w.depth) * (0.5 + 0.5 * crisp);

            return (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: wx,
                  top: wy,
                  transform: "translate(-50%, -50%)",
                  opacity: op,
                  filter: `blur(${blur}px)`,
                  whiteSpace: "nowrap",
                }}
              >
                <Grad
                  g={`linear-gradient(95deg, ${w.cols[0]} 0%, ${w.cols[1]} 100%)`}
                  style={{
                    fontFamily: FONT_EN,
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

          {/* 藏在左下词海里的整句词组：整体落焦、随后随相机推近放大到 102px 居中 */}
          <div
            style={{
              position: "absolute",
              left: pwx,
              top: pwy,
              transform: `translate(-50%, -50%) scale(${pPulse})`,
              opacity: pOp,
              filter: pBlur > 0.05 ? `blur(${pBlur}px)` : undefined,
              whiteSpace: "nowrap",
            }}
          >
            <span
              style={{
                fontFamily: FONT_EN,
                fontWeight: 500,
                fontSize: PHRASE_SIZE,
                letterSpacing: "-0.012em",
                lineHeight: 1,
                color: pColor,
              }}
            >
              {FOUND_TEXT}
            </span>
          </div>
        </AbsoluteFill>
      )}

    </AbsoluteFill>
  );
};

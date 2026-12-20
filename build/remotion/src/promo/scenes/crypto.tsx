import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import {
  FONT_CN,
  FONT_MONO,
  Grad,
  SOFT_BG,
  StarSpark,
  clamp01,
  decodeText,
  easeIn,
  easeOutExpo,
  enter,
  kf,
  ramp,
  sweepGrad,
} from "../lib";

const ROWS = [
  { file: "config.dat", desc: "设置 · 整体加密", algo: "AES-256-GCM" },
  { file: "secret.key", desc: "主密钥仅存 DPAPI 密文", algo: "WINDOWS DPAPI" },
  { file: "nexus.db", desc: "对话与工具记录 · 逐条加密", algo: "AES-256-GCM" },
];
const TARGET = "对话、设置、API Key —— 全部加密存放";

/** 27.6 – 32s: breakdown — local encryption, text only. */
export const CryptoScene: React.FC = () => {
  const f = useCurrentFrame();

  const b1Out = ramp(f, 42, 54, easeIn);
  const rowsOut = ramp(f, 90, 102, easeIn);
  const b3In = ramp(f, 96, 112, easeOutExpo);
  const b3Out = ramp(f, 122, 132, easeIn);
  const hp1 = kf(f, [
    [4, -0.3],
    [44, 1.3],
  ]);
  const decoded = decodeText(TARGET, f, 58, 22, 7);
  const revealP = ramp(f, 58, 82, easeOutExpo);
  const caretOn = Math.floor(f / 5) % 2 === 0;

  return (
    <AbsoluteFill style={{ background: SOFT_BG, overflow: "hidden" }}>
      {f < 44 && (
        <div style={{ position: "absolute", left: 580, top: 100, width: 760, height: 760, display: "flex", alignItems: "center", justifyContent: "center", opacity: ramp(f, 0, 8, easeOutExpo) * (1 - ramp(f, 30, 42, easeIn)) * 0.8 }}>
          <StarSpark size={760} scale={kf(f, [[0, 0.55], [38, 0.72]])} rotate={f * 1.3} />
        </div>
      )}

      <svg width={1400} height={1400} style={{ position: "absolute", left: 260, top: -160, opacity: 0.75 }}>
        <circle cx="700" cy="700" r="540" fill="none" stroke="rgba(37,99,235,0.11)" strokeWidth="1.6" strokeDasharray="3 16" transform={`rotate(${f * 0.3} 700 700)`} />
      </svg>

      {/* B1 */}
      {f < 56 && (
        <AbsoluteFill style={{ opacity: 1 - b1Out, transform: `translateY(${-50 * b1Out}px) scale(${1 - 0.07 * b1Out})`, filter: b1Out > 0.01 ? `blur(${b1Out * 10}px)` : undefined }}>
          <div style={{ position: "absolute", left: 0, right: 0, top: 286, textAlign: "center", fontFamily: FONT_CN, fontSize: 150, fontWeight: 900, letterSpacing: "-0.04em", color: "#0b1220", lineHeight: 1.1, ...enter(f, 0, 14, { y: 40, blur: 14, scale: 1.08 }) }}>
            你的数据，
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 462, textAlign: "center", fontFamily: FONT_CN, fontSize: 166, fontWeight: 900, letterSpacing: "-0.045em", color: "#0b1220", lineHeight: 1.1, ...enter(f, 6, 16, { y: 50, blur: 14, scale: 1.06 }) }}>
            <span style={{ position: "relative", display: "inline-block" }}>
              <span style={{ position: "absolute", left: -16, right: -16, top: "14%", bottom: "8%", borderRadius: 18, background: "linear-gradient(100deg, rgba(37,99,235,0.14), rgba(120,170,255,0.09))", transform: `scaleX(${ramp(f, 8, 24, easeOutExpo)})`, transformOrigin: "0 50%" }} />
              <Grad g={sweepGrad(0.1, 0.95, hp1, 0.2, 0.85, [29, 78, 216], [96, 150, 255], [178, 212, 255])} style={{ position: "relative" }}>
                只属于你
              </Grad>
            </span>
            。
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 700, textAlign: "center", fontFamily: FONT_MONO, fontSize: 19, letterSpacing: "0.32em", color: "rgba(15,23,42,0.45)", opacity: ramp(f, 16, 28, easeOutExpo) }}>
            LOCAL-FIRST · NO CLOUD ACCOUNT · NO TELEMETRY
          </div>
        </AbsoluteFill>
      )}

      {/* B2 : vault lines */}
      {f >= 52 && f < 104 && (
        <AbsoluteFill style={{ opacity: (1 - rowsOut) * ramp(f, 52, 58, easeOutExpo), transform: `translateY(${-40 * rowsOut}px)`, filter: rowsOut > 0.01 ? `blur(${rowsOut * 8}px)` : undefined }}>
          {ROWS.map((r, i) => {
            const st = 54 + i * 6;
            const p = ramp(f, st, st + 10, easeOutExpo);
            return (
              <div key={r.file} style={{ position: "absolute", left: 160, right: 160, top: 330 + i * 78, height: 62, display: "flex", alignItems: "center", gap: 22, borderBottom: "1px solid rgba(15,23,42,0.08)", opacity: p, transform: `translateX(${(1 - p) * -70}px)`, filter: p < 0.995 ? `blur(${(1 - p) * 8}px)` : undefined, whiteSpace: "nowrap", overflow: "hidden" }}>
                <span style={{ position: "absolute", top: 0, bottom: 0, width: 260, left: `${Math.min(100, (f - st) * 6)}%`, background: "linear-gradient(90deg, rgba(37,99,235,0), rgba(37,99,235,0.12), rgba(37,99,235,0))", opacity: clamp01(1 - (f - st - 5) / 12), pointerEvents: "none" }} />
                <span style={{ fontFamily: FONT_MONO, fontSize: 30, fontWeight: 500, color: "#0b1220", width: 226, flex: "0 0 auto" }}>{r.file}</span>
                <span style={{ fontFamily: FONT_CN, fontSize: 31, color: "#3f4f68", flex: 1 }}>{r.desc}</span>
                <span style={{ fontFamily: FONT_MONO, fontSize: 20, letterSpacing: "0.12em", color: "#2563eb", flex: "0 0 auto" }}>{r.algo}</span>
              </div>
            );
          })}
          <div style={{ position: "absolute", left: 0, right: 0, top: 646, textAlign: "center", fontFamily: FONT_MONO, fontSize: 16, letterSpacing: "0.3em", color: "rgba(15,23,42,0.4)", opacity: ramp(f, 56, 64, easeOutExpo) }}>
            PLAINTEXT ✦ CIPHERTEXT
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 696, textAlign: "center", fontFamily: FONT_MONO, fontSize: 38, fontWeight: 500, letterSpacing: "0.03em", color: revealP > 0.98 ? "#0b1220" : "#2563eb", whiteSpace: "pre", opacity: ramp(f, 56, 62, easeOutExpo) }}>
            {decoded}
            <span style={{ opacity: caretOn ? 0.85 : 0.15, color: "#2563eb" }}>▌</span>
          </div>
        </AbsoluteFill>
      )}

      {/* B3 */}
      {f >= 94 && (
        <AbsoluteFill style={{ opacity: b3In * (1 - b3Out), transform: `translateY(${-36 * b3Out}px)`, filter: b3Out > 0.01 ? `blur(${b3Out * 9}px)` : undefined }}>
          <div style={{ position: "absolute", left: 0, right: 0, top: 292, textAlign: "center", fontFamily: FONT_CN, fontSize: 80, fontWeight: 800, letterSpacing: "-0.02em", color: "#0b1220", lineHeight: 1.2, ...enter(f, 100, 14, { y: 28, blur: 10 }) }}>
            密钥绑定你的 <Grad g="linear-gradient(100deg, #1d4ed8, #2563eb 55%, #5b94ff)">Windows 账户</Grad>。
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 448, textAlign: "center", fontFamily: FONT_CN, fontSize: 146, fontWeight: 900, letterSpacing: "-0.04em", color: "#0b1220", lineHeight: 1.1, opacity: b3In, transform: `scale(${1.22 - 0.22 * b3In})`, filter: b3In < 0.995 ? `blur(${(1 - b3In) * 14}px)` : undefined, whiteSpace: "nowrap" }}>
            <Grad g={sweepGrad(0.1, 0.95, kf(f, [[100, -0.3], [126, 1.3]]), 0.2, 0.86, [29, 78, 216], [96, 150, 255], [178, 212, 255])}>
              拷走文件，也解不开。
            </Grad>
          </div>
        </AbsoluteFill>
      )}

      <AbsoluteFill style={{ background: "#eef4ff", opacity: kf(f, [[120, 0], [132, 0.45]]), pointerEvents: "none" }} />
    </AbsoluteFill>
  );
};

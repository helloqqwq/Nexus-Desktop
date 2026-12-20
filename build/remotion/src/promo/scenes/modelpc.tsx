import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import {
  FONT_CN,
  FONT_MONO,
  Grad,
  SOFT_BG,
  StarSpark,
  clamp01,
  easeIn,
  easeOutExpo,
  enter,
  kf,
  ramp,
  sweepGrad,
} from "../lib";
import { ModelComputerScreen } from "../ui-screens";

const BULLETS = [
  { cn: "独立 Windows 工作区", mono: "COMMANDS · FILES · NODE · PYTHON" },
  { cn: "跑命令、装软件、开浏览器", mono: "REAL DESKTOP · REAL WINDOWS" },
  { cn: "实时画面 · 指针 · 操作记录", mono: "LIVE VIEW · ACTIVITY LOG" },
  { cn: "默认断网 · 不碰宿主键鼠", mono: "OFFLINE · NO HOST INPUT CAPTURE" },
];
const START = [36, 60, 84, 108];

/** 32 – 38.4s: DROP 2 — model computer, with the workspace recreated from source. */
export const ModelPcScene: React.FC = () => {
  const f = useCurrentFrame();

  const b1Out = ramp(f, 24, 36, easeIn);
  const b2Out = ramp(f, 132, 146, easeIn);
  const b3In = ramp(f, 138, 150, easeOutExpo);
  const hp1 = kf(f, [
    [4, -0.3],
    [28, 1.3],
  ]);
  const hp2 = kf(f, [
    [146, -0.3],
    [188, 1.2],
  ]);
  const winIn = ramp(f, 24, 46, easeOutExpo);
  const wipeP = Math.max(0, Math.min(1, (f - 126) / 18));
  const fadeOut = ramp(f, 180, 192, easeIn);

  return (
    <AbsoluteFill style={{ background: SOFT_BG, overflow: "hidden" }}>
      <AbsoluteFill style={{ background: "#dbe8ff", opacity: kf(f, [[0, 0.5], [8, 0]]), pointerEvents: "none" }} />

      {/* title */}
      {f < 38 && (
        <AbsoluteFill style={{ opacity: 1 - b1Out, transform: `translateY(${-34 * b1Out}px) scale(${kf(f, [[0, 1.22], [8, 1]])})`, transformOrigin: "960px 470px", filter: b1Out > 0.01 ? `blur(${b1Out * 10}px)` : f < 16 ? `blur(${kf(f, [[0, 12], [6, 0]])}px)` : undefined }}>
          <div style={{ position: "absolute", left: 560, top: 70, width: 800, height: 800, display: "flex", alignItems: "center", justifyContent: "center", opacity: ramp(f, 0, 5, easeOutExpo) * (1 - ramp(f, 14, 30, easeIn)) * 0.85 }}>
            <StarSpark size={800} scale={kf(f, [[0, 0.55], [26, 0.86]])} rotate={f * 1.6} />
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 348, textAlign: "center", fontFamily: FONT_CN, fontSize: 156, fontWeight: 900, letterSpacing: "-0.04em", color: "#0b1220", lineHeight: 1.1, whiteSpace: "nowrap" }}>
            它，
            <Grad g={sweepGrad(0.06, 0.95, hp1, 0.18, 0.88, [29, 78, 216], [96, 150, 255], [178, 212, 255])}>有自己的电脑</Grad>。
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 566, textAlign: "center", fontFamily: FONT_CN, fontSize: 42, fontWeight: 500, color: "#3f4f68", letterSpacing: "0.03em", ...enter(f, 8, 14, { y: 28, blur: 8 }) }}>
            模型电脑 · 一次性 Windows 工作区
          </div>
        </AbsoluteFill>
      )}

      {/* bullets + workspace */}
      {f >= 24 && f < 148 && (
        <AbsoluteFill style={{ opacity: 1 - b2Out, transform: `translateY(${-26 * b2Out}px)`, filter: b2Out > 0.01 ? `blur(${b2Out * 8}px)` : undefined }}>
          {BULLETS.map((b, i) => {
            const st = START[i];
            const p = ramp(f, st, st + 14, easeOutExpo);
            const active = f >= st && f < st + 24;
            return (
              <div key={b.cn} style={{ position: "absolute", left: 100, top: 232 + i * 136, display: "flex", alignItems: "flex-start", gap: 20, opacity: p, transform: `translateX(${(1 - p) * -56}px)`, filter: p < 0.995 ? `blur(${(1 - p) * 9}px)` : undefined }}>
                <span style={{ width: 10, height: 10, borderRadius: "50%", background: active ? "#2563eb" : "rgba(37,99,235,0.35)", marginTop: 24, display: "block", flex: "0 0 auto", boxShadow: active ? "0 0 0 7px rgba(37,99,235,0.14)" : undefined }} />
                <div>
                  <div style={{ fontFamily: FONT_CN, fontSize: 46, fontWeight: 800, letterSpacing: "-0.025em", color: active ? "#0b1220" : "#2a3a54", lineHeight: 1.15, whiteSpace: "nowrap", textShadow: active ? "0 14px 34px rgba(37,99,235,0.2)" : undefined }}>{b.cn}</div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 15, letterSpacing: "0.2em", color: active ? "#2563eb" : "#8494ac", marginTop: 10 }}>{b.mono}</div>
                </div>
              </div>
            );
          })}

          <div style={{ position: "absolute", left: 806, top: 122, width: 1060, height: 744, borderRadius: 48, background: "linear-gradient(150deg, #1b47c8 0%, #2f6bff 52%, #7aa6ff 100%)", boxShadow: "0 50px 120px rgba(37,99,235,0.28), inset 0 1px 0 rgba(255,255,255,0.28)", overflow: "hidden", opacity: winIn * (1 - wipeP), transform: `translateY(${(1 - winIn) * 60}px) scale(${0.94 + 0.06 * winIn})`, filter: wipeP > 0.01 ? `blur(${wipeP * 6}px)` : undefined }}>
            <div style={{ position: "absolute", inset: 0, background: "radial-gradient(ellipse 56% 46% at 18% 6%, rgba(255,255,255,0.20), transparent 70%)" }} />
            <div style={{ position: "absolute", right: -120, bottom: -160, width: 520, height: 520, borderRadius: "50%", border: "1.5px solid rgba(255,255,255,0.18)" }} />
            <div style={{ position: "absolute", right: -20, bottom: -300, width: 760, height: 760, borderRadius: "50%", border: "1.5px solid rgba(255,255,255,0.10)" }} />
          </div>

          <div style={{ position: "absolute", left: 866, top: 194, perspective: 2600, opacity: winIn * (1 - wipeP), transform: `translateY(${(1 - winIn) * 120 + Math.sin(f / 28) * 6}px) rotateX(${kf(f, [[24, 4.5], [46, 1.2]])}deg) rotateY(${kf(f, [[24, -16], [46, -5]])}deg) rotateZ(${kf(f, [[24, 2.4], [46, 0.8]])}deg) scale(${0.92 + 0.08 * winIn})`, transformOrigin: "60% 50%", filter: winIn < 0.995 || wipeP > 0.01 ? `blur(${(1 - winIn) * 8 + wipeP * 6}px)` : undefined }}>
            <ModelComputerScreen t={f - 24} />
            <div style={{ position: "absolute", inset: 0, borderRadius: 24, background: "linear-gradient(112deg, rgba(255,255,255,0) 36%, rgba(255,255,255,0.42) 50%, rgba(255,255,255,0) 64%)", backgroundSize: "240% 100%", backgroundPosition: `${kf(f, [[46, -70], [92, 170]])}% 0`, opacity: ramp(f, 46, 54, easeOutExpo) * (1 - ramp(f, 84, 96, easeIn)), pointerEvents: "none" }} />
          </div>

          {f >= 122 && f < 152 && (
            <div style={{ position: "absolute", left: 820 + wipeP * 1060, top: 140, width: 3, height: 700, background: "linear-gradient(180deg, rgba(255,255,255,0), rgba(255,255,255,0.95), rgba(255,255,255,0))", boxShadow: "0 0 50px 14px rgba(120,170,255,0.7)", opacity: Math.sin(Math.PI * wipeP) }} />
          )}
        </AbsoluteFill>
      )}

      {/* closing */}
      {f >= 138 && (
        <AbsoluteFill style={{ opacity: b3In * (1 - fadeOut * 0.35), transform: `scale(${1 + 0.05 * fadeOut})`, filter: fadeOut > 0.01 ? `blur(${fadeOut * 6}px)` : undefined }}>
          <div style={{ position: "absolute", left: 0, right: 0, top: 304, textAlign: "center", fontFamily: FONT_CN, fontSize: 168, fontWeight: 900, letterSpacing: "-0.04em", color: "#0b1220", lineHeight: 1.1, whiteSpace: "nowrap", opacity: b3In, transform: `scale(${1.24 - 0.24 * b3In})`, filter: b3In < 0.995 ? `blur(${(1 - b3In) * 14}px)` : undefined }}>
            关闭
            <Grad g={sweepGrad(0.06, 0.95, hp2, 0.2, 0.88, [29, 78, 216], [96, 150, 255], [178, 212, 255])}>即清空</Grad>。
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 544, textAlign: "center", fontFamily: FONT_CN, fontSize: 43, fontWeight: 500, color: "#3f4f68", letterSpacing: "0.03em", ...enter(f, 150, 14, { y: 30, blur: 8 }) }}>
            安装、登录状态、截图与临时文件，全部清除。
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 632, textAlign: "center", fontFamily: FONT_CN, fontSize: 52, fontWeight: 800, color: "#0b1220", letterSpacing: "0.01em", ...enter(f, 158, 14, { y: 32, blur: 10 }) }}>
            只有你
            <Grad g="linear-gradient(100deg, #1d4ed8, #2563eb 50%, #5b94ff)">主动导出</Grad>
            的产物保留。
          </div>
        </AbsoluteFill>
      )}

      <AbsoluteFill style={{ background: "#eef4ff", opacity: fadeOut * 0.9 }} />
    </AbsoluteFill>
  );
};
void clamp01;

import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import {
  FONT_CN,
  FONT_EN,
  FONT_MONO,
  Grad,
  SOFT_BG,
  clamp01,
  easeIn,
  easeOutExpo,
  enter,
  kf,
  ramp,
  sweepGrad,
} from "../lib";
import { ChatWorkScreen, CodeDiffScreen } from "../ui-screens";

const ROWS = [
  { cn: "写代码", mono: "edit · refactor · new project" },
  { cn: "改文件", mono: "fs_read · fs_edit · fs_search" },
  { cn: "跑测试", mono: "shell_run · exit 0" },
];
const WALL = ["写代码", "改文件", "跑测试", "做网页", "写文档", "做表格", "读 PDF", "跑命令", "装软件", "查网络", "修 DNS", "建插件", "写脚本", "做 PPT", "搜资料", "改 Bug"];
const ORBIT_ICONS = [
  { t: "文", s: 24 },
  { t: "表", s: 24 },
  { t: "演", s: 24 },
  { t: "PDF", s: 16 },
  { t: "</>", s: 17 },
  { t: "⌘", s: 24 },
  { t: "网", s: 24 },
  { t: "诊", s: 24 },
  { t: "截", s: 24 },
  { t: "音", s: 24 },
];

/** 38.4 – 50.8s: DROP 2 — coding & work, code-recreated UI screens, 30+ tools. */
export const CodingScene: React.FC = () => {
  const f = useCurrentFrame();

  const b1Out = ramp(f, 44, 56, easeIn);
  const b1Scale = kf(f, [[0, 1.24], [10, 1]]);
  const b1Blur = kf(f, [[0, 16], [8, 0]]);
  const hp1 = kf(f, [[10, -0.3], [56, 1.3]]);
  const bar1 = ramp(f, 24, 44, easeOutExpo);
  const codLS = kf(f, [[0, 0.16], [5, 0.09], [10, 0.02], [16, -0.05]]);

  const b2In = ramp(f, 50, 64, easeOutExpo);
  const b2Out = ramp(f, 226, 240, easeIn);
  const winAIn = ramp(f, 50, 76, easeOutExpo);
  const winAOut = clamp01(ramp(f, 134, 148, easeIn));
  const winBIn = ramp(f, 142, 168, easeOutExpo);
  const winBOut = clamp01(ramp(f, 220, 236, easeIn));

  const b3In = ramp(f, 236, 248, easeOutExpo);
  const b3Out = ramp(f, 270, 282, easeIn);
  const hp3 = kf(f, [[242, -0.28], [288, 1.3]]);

  const b4In = ramp(f, 282, 294, easeOutExpo);
  const b4Out = ramp(f, 368, 384, easeIn);
  const hp30 = kf(f, [[286, -0.3], [370, 1.3]]);

  return (
    <AbsoluteFill style={{ background: SOFT_BG, overflow: "hidden" }}>
      {/* tiled word wall */}
      <AbsoluteFill style={{ overflow: "hidden", opacity: ramp(f, 0, 10, easeOutExpo) * kf(f, [[132, 0.34], [150, 0.34], [162, 0]]) }}>
        <div style={{ position: "absolute", left: -120, top: -70, transform: `translateX(${kf(f, [[0, 0], [372, -560]])}px) scale(1.04)`, whiteSpace: "nowrap" }}>
          {[0, 1, 2, 3, 4, 5].map((r) => (
            <div key={r} style={{ display: "flex", fontFamily: FONT_CN, fontSize: 118, fontWeight: 900, letterSpacing: "-0.04em", lineHeight: 1.42, transform: `translateX(${r % 2 ? -280 : 0}px)` }}>
              {WALL.map((w, i) => (
                <span key={i} style={{ width: 520, flex: "0 0 auto", color: (r * 3 + i) % 5 === 0 ? "rgba(37,99,235,0.10)" : "rgba(15,23,42,0.052)" }}>{w}</span>
              ))}
            </div>
          ))}
        </div>
      </AbsoluteFill>

      {/* B1 CODING */}
      {f < 60 && (
        <AbsoluteFill style={{ opacity: 1 - b1Out, transform: `translateX(${-90 * b1Out}px)`, filter: b1Out > 0.01 ? `blur(${b1Out * 12}px)` : undefined }}>
          <div style={{ position: "absolute", left: 106, top: 236, fontFamily: FONT_EN, fontSize: 278, fontWeight: 900, letterSpacing: `${codLS}em`, lineHeight: 1, color: "#0b1220", transform: `scale(${b1Scale})`, transformOrigin: "0 50%", filter: b1Blur > 0.05 ? `blur(${b1Blur}px)` : undefined }}>
            CODING
            <span style={{ display: "inline-block", width: 40, height: 40, borderRadius: 8, background: "#2563eb", marginLeft: 26, verticalAlign: "baseline", boxShadow: "0 0 0 12px rgba(37,99,235,0.10)", opacity: f >= 12 && f < 48 ? (Math.floor(f / 5) % 2 === 0 ? 1 : 0.25) : 0 }} />
          </div>
          <div style={{ position: "absolute", left: 118, top: 576, display: "flex", alignItems: "baseline", fontFamily: FONT_CN, fontSize: 104, fontWeight: 900, letterSpacing: "-0.035em", color: "#0b1220", whiteSpace: "nowrap", lineHeight: 1.15 }}>
            <span style={enter(f, 12, 12, { y: 44, blur: 10 })}>不止写代码。</span>
            <span style={{ position: "relative", display: "inline-block", ...enter(f, 16, 14, { y: 44, blur: 10 }) }}>
              <Grad g={sweepGrad(0.06, 0.95, hp1, 0.18, 0.9, [32, 80, 200], [110, 162, 255], [172, 208, 255])}>是把活干完。</Grad>
              <span style={{ position: "absolute", left: 2, right: 0, bottom: 4, height: 8, borderRadius: 5, background: "linear-gradient(90deg,#2452c7,#79a7ff)", transform: `scaleX(${bar1})`, transformOrigin: "0 50%" }} />
            </span>
          </div>
        </AbsoluteFill>
      )}

      {/* B2 rows + screens */}
      {f >= 48 && f < 242 && (
        <AbsoluteFill style={{ opacity: b2In * (1 - b2Out), transform: `translateX(${70 * b2Out}px)`, filter: b2Out > 0.01 ? `blur(${b2Out * 10}px)` : undefined }}>
          {ROWS.map((row, i) => {
            const st = 60 + i * 24;
            const p = ramp(f, st, st + 14, easeOutExpo);
            return (
              <div key={row.cn} style={{ position: "absolute", left: 108, top: 232 + i * 166, display: "flex", alignItems: "center", gap: 22, opacity: p, transform: `translateX(${(1 - p) * -74}px)`, filter: p < 0.995 ? `blur(${(1 - p) * 12}px)` : undefined }}>
                <span style={{ width: 14, height: 92, borderRadius: 5, background: "linear-gradient(180deg,#4176e6,#2452c7)", display: "block", transform: `scaleY(${p})`, transformOrigin: "0 50%" }} />
                <span style={{ fontFamily: FONT_CN, fontSize: 112, fontWeight: 900, letterSpacing: "-0.04em", color: "#0b1220", lineHeight: 1, whiteSpace: "nowrap" }}>{row.cn}</span>
                <span style={{ fontFamily: FONT_MONO, fontSize: 19, color: "rgba(15,23,42,0.44)", marginLeft: 4, whiteSpace: "nowrap" }}>{row.mono}</span>
              </div>
            );
          })}

          <div style={{ position: "absolute", left: 980, top: 190, width: 860, height: 600, borderRadius: "50%", background: "radial-gradient(ellipse at center, rgba(37,99,235,0.18) 0%, rgba(37,99,235,0) 68%)", filter: "blur(10px)" }} />

          {f >= 48 && f < 150 && (
            <div style={{ position: "absolute", left: 962, top: 232, perspective: 2400, opacity: winAIn * (1 - winAOut), transform: `translateX(${(1 - winAIn) * 150}px) translateY(${Math.sin(f / 26) * 8 - winAOut * 30}px) rotateY(${kf(f, [[50, -15], [78, -6]]) + winAOut * 74}deg) rotateZ(${kf(f, [[50, 2.6], [78, 1.0]])}deg) scale(${(0.93 + 0.07 * winAIn) * 1.04})`, transformOrigin: "50% 50%", filter: winAIn < 0.995 || winAOut > 0.01 ? `blur(${(1 - winAIn) * 9 + winAOut * 8}px)` : undefined }}>
              <ChatWorkScreen t={f - 52} />
            </div>
          )}

          {f >= 140 && f < 238 && (
            <div style={{ position: "absolute", left: 962, top: 232, perspective: 2400, opacity: winBIn * (1 - winBOut), transform: `translateX(${(1 - winBIn) * 120}px) translateY(${Math.sin(f / 26) * 8 + (1 - winBIn) * 40 + winBOut * 70}px) rotateY(${kf(f, [[140, 46], [170, -5]])}deg) rotateZ(${kf(f, [[142, 2.0], [170, 0.8]])}deg) scale(${(0.94 + 0.06 * winBIn) * 1.04})`, transformOrigin: "50% 50%", filter: winBIn < 0.995 || winBOut > 0.01 ? `blur(${(1 - winBIn) * 9 + winBOut * 8}px)` : undefined }}>
              <CodeDiffScreen t={f - 146} />
            </div>
          )}
        </AbsoluteFill>
      )}

      {/* B3 statement */}
      {f >= 234 && f < 284 && (
        <AbsoluteFill style={{ opacity: b3In * (1 - b3Out), transform: `scale(${1 + 0.08 * b3Out})`, transformOrigin: "960px 540px", filter: b3Out > 0.01 ? `blur(${b3Out * 10}px)` : undefined }}>
          <div style={{ position: "absolute", left: 0, right: 0, top: 328, textAlign: "center", fontFamily: FONT_CN, fontSize: 132, fontWeight: 900, letterSpacing: "-0.04em", color: "#0b1220", lineHeight: 1.12, whiteSpace: "nowrap", transform: `scale(${1.22 - 0.22 * b3In})`, filter: b3In < 0.995 ? `blur(${(1 - b3In) * 12}px)` : undefined }}>
            从 <span style={{ fontFamily: FONT_EN, fontWeight: 900, letterSpacing: "-0.04em" }}><Grad g="linear-gradient(100deg, #1f49b8, #4f86f5 55%, #9cc2ff)">coding</Grad></span>，
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 498, textAlign: "center", fontFamily: FONT_CN, fontSize: 132, fontWeight: 900, letterSpacing: "-0.04em", color: "#0b1220", lineHeight: 1.12, whiteSpace: "nowrap", opacity: ramp(f, 242, 258, easeOutExpo), transform: `translateY(${(1 - ramp(f, 242, 258, easeOutExpo)) * 54}px)` }}>
            到<Grad g={sweepGrad(0.06, 0.95, hp3, 0.18, 0.9, [32, 80, 200], [110, 162, 255], [172, 208, 255])}>把工作做完</Grad>。
          </div>
        </AbsoluteFill>
      )}

      {/* B4 30+ tools + orbit */}
      {f >= 281 && (
        <AbsoluteFill style={{ opacity: b4In * (1 - b4Out), transform: `scale(${1 + 0.1 * b4Out})`, transformOrigin: "960px 540px", filter: b4Out > 0.01 ? `blur(${b4Out * 10}px)` : undefined }}>
          <div style={{ position: "absolute", left: 104, top: 292, fontFamily: FONT_EN, fontSize: 356, fontWeight: 900, letterSpacing: "-0.055em", lineHeight: 1, transform: `scale(${1.22 - 0.22 * b4In})`, transformOrigin: "0 50%", filter: b4In < 0.995 ? `blur(${(1 - b4In) * 14}px)` : undefined }}>
            <Grad g={sweepGrad(0.05, 0.95, hp30, 0.16, 0.8, [28, 74, 196], [110, 162, 255], [168, 204, 255])}>30+</Grad>
          </div>
          <div style={{ position: "absolute", left: 760, top: 336, fontFamily: FONT_CN, fontSize: 86, fontWeight: 900, letterSpacing: "-0.03em", color: "#0b1220", lineHeight: 1.1, ...enter(f, 296, 16, { y: 40, blur: 10 }) }}>
            个内置工具
          </div>
          <div style={{ position: "absolute", left: 764, top: 486, fontFamily: FONT_CN, fontSize: 34, fontWeight: 500, color: "#3d4553", letterSpacing: "0.02em", lineHeight: 1.8, whiteSpace: "nowrap", opacity: ramp(f, 304, 324, easeOutExpo), transform: `translateY(${(1 - ramp(f, 304, 324, easeOutExpo)) * 18}px)` }}>
            文件 · 命令 · 文档 · 网页
            <br />
            语音 · 联网 · 诊断 · 截图
            <br />
            <span style={{ fontSize: 28, color: "#5e6777" }}>插件放入即用，几秒热加载。</span>
          </div>
          <div style={{ position: "absolute", left: 1160, top: 258, width: 680, height: 580, opacity: ramp(f, 310, 332, easeOutExpo), transform: `scale(${kf(f, [[310, 0.84], [346, 1]])})` }}>
            {ORBIT_ICONS.map((ic, i) => {
              const phase = f * 0.05 + (i / ORBIT_ICONS.length) * Math.PI * 2;
              const depth = (Math.sin(phase) + 1) / 2;
              const x = 340 + Math.cos(phase) * 300;
              const y = 290 + Math.sin(phase) * 155;
              return (
                <div key={ic.t} style={{ position: "absolute", left: x - 46, top: y - 46, width: 92, height: 92, transform: `scale(${0.62 + 0.5 * depth})`, opacity: 0.45 + 0.55 * depth, filter: depth < 0.92 ? `blur(${(1 - depth) * 1.8}px)` : undefined }}>
                  <div style={{ width: 92, height: 92, borderRadius: 24, background: "linear-gradient(180deg, #ffffff, #f4f8ff)", border: "1px solid rgba(37,99,235,0.22)", boxShadow: "0 16px 38px rgba(37,99,235,0.18), inset 0 1px 0 #ffffff", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: ic.t === "PDF" || ic.t === "</>" || ic.t === "⌘" ? FONT_MONO : FONT_CN, fontSize: ic.s, fontWeight: 700, color: ic.t === "</>" || ic.t === "⌘" ? "#1d4ed8" : "#2563eb" }}>
                    {ic.t}
                  </div>
                </div>
              );
            })}
          </div>
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};

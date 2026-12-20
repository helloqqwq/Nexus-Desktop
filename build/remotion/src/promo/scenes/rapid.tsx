import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import {
  FONT_CN,
  FONT_EN,
  FONT_MONO,
  SOFT_BG,
  easeIn,
  easeOutExpo,
  kf,
  ramp,
} from "../lib";

const ITEMS = [
  { en: "memory", cn: "长期记忆 · 单文件可改", mono: "MEMORY.MD · EDITABLE" },
  { en: "skills", cn: "技能按需加载", mono: "SKILLS · LOAD ON DEMAND" },
  { en: "prompts", cn: "提示词库 · 双栏编辑", mono: "PROMPT LIBRARY" },
  { en: "voice", cn: "本地语音输入", mono: "LOCAL VOICE · WAVEFORM" },
  { en: "screenshot", cn: "区域截图 · 快捷浮窗", mono: "REGION CAPTURE" },
  { en: "workspace", cn: "工作区文件树", mono: "WORKSPACE · FILE TREE" },
  { en: "terminal", cn: "内置终端", mono: "MULTI TAB TERMINAL" },
  { en: "browser", cn: "内置浏览器 · 网页预览", mono: "BROWSER · WEB PREVIEW" },
  { en: "models", cn: "八家厂商 · 一键切换", mono: "8 PROVIDERS + CUSTOM" },
  { en: "diagnose", cn: "网络诊断 · 系统优化", mono: "DIAGNOSE · OPTIMIZE" },
  { en: "plugins", cn: "插件热加载", mono: "PLUGINS · HOT RELOAD" },
  { en: "exports", cn: "PDF · Word · Excel · PPT", mono: "DOCUMENTS · EXPORTS" },
];

const BEAT = 12;

/** 22.8 – 27.6s: rapid-fire toolbox — one feature per beat, 12 beats into the breakdown. */
export const RapidFireScene: React.FC = () => {
  const f = useCurrentFrame();
  const idx = Math.min(ITEMS.length - 1, Math.floor(f / BEAT));

  return (
    <AbsoluteFill style={{ background: SOFT_BG, overflow: "hidden" }}>
      {/* faint giant chapter word */}
      <div style={{ position: "absolute", left: 0, right: 0, top: 250, textAlign: "center", fontFamily: FONT_EN, fontSize: 430, fontWeight: 900, letterSpacing: "-0.06em", color: "rgba(37,99,235,0.045)", lineHeight: 1, whiteSpace: "nowrap" }}>
        toolbox
      </div>

      <div style={{ position: "absolute", left: 0, right: 0, top: 84, textAlign: "center", fontFamily: FONT_MONO, fontSize: 20, letterSpacing: "0.4em", color: "rgba(15,23,42,0.42)" }}>
        EVERYTHING BUILT IN · 12 BEATS
      </div>

      {ITEMS.map((it, i) => {
        const k = i * BEAT;
        if (f < k || f >= k + BEAT) return null;
        const pin = ramp(f, k, k + 5, easeOutExpo);
        const pout = ramp(f, k + 9, k + BEAT, easeIn);
        return (
          <AbsoluteFill
            key={it.en}
            style={{
              opacity: pin * (1 - pout),
              transform: `translateX(${(1 - pin) * 140 - pout * 120}px) scale(${1.12 - 0.12 * pin})`,
              filter: pin < 0.995 || pout > 0.01 ? `blur(${(1 - pin) * 10 + pout * 8}px)` : undefined,
            }}
          >
            {/* ghost index */}
            <div style={{ position: "absolute", right: 96, top: 220, fontFamily: FONT_EN, fontSize: 480, fontWeight: 900, letterSpacing: "-0.06em", lineHeight: 1, color: "rgba(37,99,235,0.055)" }}>
              {String(i + 1).padStart(2, "0")}
            </div>

            <div style={{ position: "absolute", left: 150, right: 150, top: 296 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 16, fontFamily: FONT_MONO, fontSize: 24, letterSpacing: "0.2em", color: "#2563eb" }}>
                <span>{String(i + 1).padStart(2, "0")} / 12</span>
                <span style={{ width: 46, height: 2, background: "rgba(37,99,235,0.5)", display: "block" }} />
                <span style={{ fontFamily: FONT_CN, letterSpacing: "0.16em" }}>BUILT IN</span>
              </div>
              <div style={{ display: "flex", alignItems: "baseline", marginTop: 6 }}>
                <span style={{ fontFamily: FONT_EN, fontSize: 252, fontWeight: 800, letterSpacing: "-0.05em", lineHeight: 1.02, color: "#0b1220", whiteSpace: "nowrap", textShadow: "0 30px 90px rgba(37,99,235,0.14)" }}>
                  {it.en}
                </span>
                <span style={{ display: "inline-block", width: 46, height: 46, borderRadius: "50%", background: "#2563eb", marginLeft: 26, boxShadow: "0 0 0 14px rgba(37,99,235,0.12)" }} />
              </div>
              <div style={{ height: 8, width: 520, borderRadius: 5, background: "linear-gradient(90deg,#2452c7,#79a7ff)", marginTop: 8, transform: `scaleX(${ramp(f, k + 1, k + 6, easeOutExpo)})`, transformOrigin: "0 50%" }} />
              <div style={{ fontFamily: FONT_CN, fontSize: 62, fontWeight: 800, letterSpacing: "-0.02em", color: "#1b2a44", marginTop: 26, whiteSpace: "nowrap" }}>
                {it.cn}
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 21, letterSpacing: "0.24em", color: "#8494ac", marginTop: 16 }}>
                {it.mono}
              </div>
            </div>
          </AbsoluteFill>
        );
      })}

      {/* beat progress (12 ticks) */}
      <div style={{ position: "absolute", left: 0, right: 0, top: 916, display: "flex", justifyContent: "center", gap: 12, opacity: ramp(f, 2, 10, easeOutExpo) }}>
        {ITEMS.map((it, i) => {
          const done = f >= (i + 1) * BEAT;
          const active = idx === i;
          return (
            <div
              key={it.en}
              style={{
                width: 58,
                height: 5,
                borderRadius: 3,
                background: active
                  ? "linear-gradient(90deg,#2563eb,#7aa8ff)"
                  : done
                    ? "rgba(37,99,235,0.55)"
                    : "rgba(15,23,42,0.10)",
                boxShadow: active ? "0 0 14px rgba(37,99,235,0.45)" : undefined,
              }}
            />
          );
        })}
      </div>

      {/* start flash decay */}
      <AbsoluteFill style={{ background: "#ffffff", opacity: kf(f, [[0, 0.4], [6, 0]]), pointerEvents: "none" }} />
    </AbsoluteFill>
  );
};

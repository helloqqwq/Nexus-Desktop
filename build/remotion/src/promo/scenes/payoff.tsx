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

const STEPS = [
  { cn: "导出。", en: "EXPORT", title: "加密打包", lines: ["sqlite snapshot + user files", "Argon2id → AES-256-GCM", "密码由你设置，只有你知道"] },
  { cn: "带走。", en: "CARRY", title: "一个文件", lines: ["不依赖云端账号", "不依赖旧电脑在线", "U 盘 / 网盘 / 新机器 都能带"] },
  { cn: "导入。", en: "IMPORT", title: "先校验，再落地", lines: ["校验路径 · 数量 · 大小", "配置解密 · SQLite 完整性", "暂存目录预演，失败可回滚"] },
  { cn: "恢复。", en: "RESTORE", title: "原样接管", lines: ["自动重启，主密钥重新绑定", "对话 · 密钥 · 记忆 · 插件 · 文件", "一个不落"] },
];
const STEP_STARTS = [0, 24, 48, 72];
const STEP_TOTAL = 96;

const BLOCKS = [
  { idx: "01", en: "AGENT V4", cn: "五阶段交付", sub: "think · plan · build · review · deliver" },
  { idx: "02", en: "MULTI-AGENT", cn: "五个子代理并行", sub: "独立上下文 · 只回结论" },
  { idx: "03", en: "MODEL COMPUTER", cn: "一次性 Windows 沙箱", sub: "独立工作区 · 关闭即清空" },
  { idx: "04", en: "CODING & WORK", cn: "30+ 内置工具", sub: "文件 · 命令 · 文档 · 网页" },
  { idx: "05", en: "ENCRYPTED", cn: "AES-256-GCM", sub: "本地加密 · 密钥不出本机" },
  { idx: "06", en: "MIGRATION", cn: "一个密码，整机迁移", sub: "加密打包 · 导入恢复" },
];
const WALL_PHRASES = ["AGENT V4", "五阶段交付", "MULTI-AGENT", "五个子代理", "MODEL COMPUTER", "一次性沙箱", "CODING & WORK", "30+ 工具", "ENCRYPTED", "AES-256-GCM", "MIGRATION", "一个密码"];

/** 58 – 67.2s: DROP 3 — four beats export/carry/import/restore, payoff, six-item recap into a light point. */
export const PayoffScene: React.FC = () => {
  const f = useCurrentFrame();

  const flashOut = 1 - ramp(f, 0, 10, easeOutExpo);
  const stepsOut = ramp(f, 94, 104, easeIn);
  const payIn = ramp(f, 94, 102, easeOutExpo);
  const payOut = ramp(f, 132, 144, easeIn);
  const recapIn = ramp(f, 146, 158, easeOutExpo);
  const hpPay = kf(f, [[98, -0.3], [142, 1.3]]);
  const pointR = kf(f, [[228, 0], [250, 22], [264, 30]]);
  const pointGlow = ramp(f, 226, 246, easeOutExpo);

  return (
    <AbsoluteFill style={{ background: SOFT_BG, overflow: "hidden" }}>
      {/* B1 four steps */}
      {f < 106 && (
        <AbsoluteFill style={{ opacity: 1 - stepsOut }}>
          <div style={{ position: "absolute", left: 420, top: 158, width: 1080, height: 56, opacity: ramp(f, 2, 12, easeOutExpo) }}>
            <div style={{ position: "absolute", left: 0, right: 0, top: 11, height: 2, background: "rgba(15,23,42,0.10)" }} />
            <div style={{ position: "absolute", left: 0, top: 11, height: 2, width: 1080 * clamp01(f / STEP_TOTAL), background: "linear-gradient(90deg, #2563eb, #6ea0ff)" }} />
            {STEPS.map((s, i) => {
              const x = (i / 3) * 1080;
              const started = f >= STEP_STARTS[i];
              const active = started && f < (STEP_STARTS[i + 1] ?? STEP_TOTAL);
              return (
                <React.Fragment key={s.en}>
                  <div style={{ position: "absolute", left: x - 9, top: 3, width: 18, height: 18, borderRadius: "50%", boxSizing: "border-box", background: started ? (active ? "#2563eb" : "#4176e6") : "#ffffff", border: `2px solid ${started ? "#2563eb" : "rgba(15,23,42,0.16)"}`, boxShadow: active ? "0 0 0 7px rgba(37,99,235,0.13)" : undefined }} />
                  <div style={{ position: "absolute", left: x - 90, width: 180, top: 34, textAlign: "center", fontFamily: FONT_MONO, fontSize: 15, letterSpacing: "0.24em", color: active ? "#1d4ed8" : started ? "#3f4f68" : "rgba(15,23,42,0.34)" }}>{s.en}</div>
                </React.Fragment>
              );
            })}
          </div>

          {STEPS.map((s, i) => {
            const s0 = STEP_STARTS[i];
            const s1 = STEP_STARTS[i + 1] ?? STEP_TOTAL;
            if (f < s0 || f >= s1) return null;
            const pin = ramp(f, s0, s0 + 8, easeOutExpo);
            const pout = ramp(f, s1 - 6, s1, easeIn);
            const ls = 0.14 - 0.195 * pin;
            return (
              <React.Fragment key={s.en}>
                <div style={{ position: "absolute", left: 108, top: 292, fontFamily: FONT_CN, fontSize: 252, fontWeight: 900, letterSpacing: `${ls}em`, lineHeight: 1.06, color: "#0b1220", whiteSpace: "nowrap", opacity: pin * (1 - pout), transform: `translateX(${-pout * 180}px) scale(${1.36 - 0.36 * pin})`, transformOrigin: "0 50%", filter: pin < 0.995 || pout > 0.01 ? `blur(${(1 - pin) * 16 + pout * 12}px)` : undefined }}>
                  {s.cn.slice(0, -1)}
                  <span style={{ color: "#2563eb" }}>。</span>
                  <span style={{ display: "inline-block", width: 26, height: 30, marginLeft: 22, borderRadius: 5, background: "#2563eb", verticalAlign: "baseline", opacity: pin > 0.8 ? (Math.floor(f / 4) % 2 === 0 ? 0.9 : 0.2) : 0, boxShadow: "0 0 0 7px rgba(37,99,235,0.10)" }} />
                </div>
                <div style={{ position: "absolute", left: 122, top: 644, fontFamily: FONT_MONO, fontSize: 24, letterSpacing: "0.34em", color: "rgba(15,23,42,0.46)", opacity: pin * (1 - pout) }}>
                  STEP 0{i + 1} / 04 — {s.en}
                </div>
              </React.Fragment>
            );
          })}

          {f < 106 && (
            <div style={{ position: "absolute", left: 1052, top: 262, width: 746, paddingLeft: 40, borderLeft: "3px solid rgba(37,99,235,0.45)", boxSizing: "border-box", opacity: 1 - stepsOut, transform: `translateY(${(1 - ramp(f, 2, 16, easeOutExpo)) * 54}px)` }}>
              {STEPS.map((s, i) => {
                const s0 = STEP_STARTS[i];
                const s1 = STEP_STARTS[i + 1] ?? STEP_TOTAL;
                if (f < s0 || f >= s1) return null;
                const pin = ramp(f, s0, s0 + 8, easeOutExpo);
                const pout = ramp(f, s1 - 6, s1, easeIn);
                return (
                  <div key={s.en} style={{ opacity: pin * (1 - pout), transform: `translateY(${(1 - pin) * 26 - pout * 18}px)`, filter: pin < 0.995 ? `blur(${(1 - pin) * 8}px)` : undefined }}>
                    <div style={{ fontFamily: FONT_MONO, fontSize: 19, letterSpacing: "0.24em", color: "#2563eb" }}>{s.en}</div>
                    <div style={{ fontFamily: FONT_CN, fontSize: 68, fontWeight: 800, letterSpacing: "-0.02em", color: "#0b1220", marginTop: 20, lineHeight: 1.15 }}>{s.title}</div>
                    <div style={{ height: 1, background: "rgba(15,23,42,0.10)", margin: "26px 0 20px" }} />
                    {s.lines.map((l, li) => {
                      const lp = ramp(f, s0 + 2 + li * 2, s0 + 10 + li * 2, easeOutExpo);
                      return (
                        <div key={l} style={{ display: "flex", alignItems: "center", gap: 14, fontFamily: FONT_CN, fontSize: 29, fontWeight: 500, color: "#3f4a5c", lineHeight: 1.85, opacity: lp, transform: `translateX(${(1 - lp) * 18}px)`, whiteSpace: "nowrap" }}>
                          <span style={{ width: 8, height: 8, borderRadius: "50%", background: "#2563eb", display: "block", flex: "0 0 auto" }} />
                          {l}
                        </div>
                      );
                    })}
                  </div>
                );
              })}
            </div>
          )}
        </AbsoluteFill>
      )}

      {/* payoff */}
      {f >= 92 && f < 146 && (
        <AbsoluteFill style={{ opacity: payIn * (1 - payOut), transform: `scale(${1 + 0.07 * payOut})`, transformOrigin: "960px 520px", filter: payOut > 0.01 ? `blur(${payOut * 10}px)` : undefined }}>
          <div style={{ position: "absolute", left: 490, top: 0, width: 940, height: 940, display: "flex", alignItems: "center", justifyContent: "center", opacity: ramp(f, 94, 102, easeOutExpo) * (1 - ramp(f, 130, 146, easeIn)) * 0.6 }}>
            <StarSpark size={940} scale={kf(f, [[96, 0.48], [146, 0.9]])} rotate={f * 1.4} />
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 292, textAlign: "center", fontFamily: FONT_CN, fontSize: 218, fontWeight: 900, letterSpacing: "-0.05em", lineHeight: 1.08, whiteSpace: "nowrap", opacity: payIn, transform: `scale(${1.28 - 0.28 * payIn})`, filter: payIn < 0.995 ? `blur(${(1 - payIn) * 16}px)` : undefined }}>
            <Grad g={sweepGrad(0.06, 0.95, hpPay, 0.18, 0.9, [30, 78, 198], [108, 160, 255], [170, 206, 255])}>全部迁完</Grad>
            <span style={{ color: "#2563eb" }}>。</span>
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 588, textAlign: "center", fontFamily: FONT_CN, fontSize: 44, fontWeight: 500, color: "#3f4f68", letterSpacing: "0.03em", ...enter(f, 110, 14, { y: 26, blur: 8 }) }}>
            对话 · 密钥 · 记忆 · 插件 · 文件 —— 一个不落。
          </div>
          <div style={{ position: "absolute", left: 0, right: 0, top: 690, textAlign: "center", fontFamily: FONT_CN, fontSize: 32, fontWeight: 500, color: "#5a6b85", letterSpacing: "0.05em", opacity: ramp(f, 116, 128, easeOutExpo), transform: `translateY(${(1 - ramp(f, 116, 128, easeOutExpo)) * 18}px)` }}>
            导入前完整校验 · 失败逐文件回滚 · 成功后自动重启
          </div>
        </AbsoluteFill>
      )}

      {/* recap */}
      {f >= 144 && (
        <AbsoluteFill style={{ opacity: recapIn }}>
          <AbsoluteFill style={{ background: `radial-gradient(ellipse 58% 58% at 50% 52%, rgba(37,99,235,${0.10 + 0.05 * pointGlow}) 0%, rgba(246,248,253,0) 72%)` }} />
          <AbsoluteFill style={{ overflow: "hidden", opacity: 0.62 }}>
            <div style={{ position: "absolute", left: -180, top: -40, transform: `translateX(${kf(f, [[144, 0], [288, -400]])}px) scale(1.06)`, whiteSpace: "nowrap", opacity: ramp(f, 150, 170, easeOutExpo) * (1 - ramp(f, 230, 248, easeIn)) }}>
              {[0, 1, 2, 3, 4].map((r) => (
                <div key={r} style={{ display: "flex", gap: 64, fontFamily: FONT_CN, fontWeight: 900, fontSize: 104, letterSpacing: "-0.03em", lineHeight: 1.75, color: r % 2 ? "rgba(37,99,235,0.055)" : "rgba(15,23,42,0.04)", transform: `translateX(${r % 2 ? -200 : 0}px)` }}>
                  {[0, 1, 2, 3, 4, 5, 6, 7].map((k) => (
                    <span key={k}>{WALL_PHRASES[(k + r * 2) % WALL_PHRASES.length]}</span>
                  ))}
                </div>
              ))}
            </div>
          </AbsoluteFill>

          {BLOCKS.map((c, i) => {
            const col = Math.floor(i / 3);
            const row = i % 3;
            const x = 196 + col * 810;
            const y = 238 + row * 174;
            const entP = ramp(f, 148 + i * 8, 162 + i * 8, easeOutExpo);
            const p = ramp(f, 232 + i * 2, 252 + i * 2, easeIn);
            const cx = x + 360;
            const cy = y + 64;
            return (
              <div key={c.idx} style={{ position: "absolute", left: x, top: y, width: 720, boxSizing: "border-box", paddingTop: 18, borderTop: `1px solid rgba(15,23,42,${0.10})`, opacity: entP * (1 - 0.96 * p), transform: `translate(${(960 - cx) * p}px, ${(540 - cy) * p + (1 - entP) * 32}px) scale(${(0.95 + 0.05 * entP) * (1 - 0.86 * p)})`, filter: entP < 0.995 || p > 0.01 ? `blur(${(1 - entP) * 9 + p * 8}px)` : undefined, whiteSpace: "nowrap" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 12, fontFamily: FONT_MONO, fontSize: 19, letterSpacing: "0.2em", color: i === 0 || i === 5 ? "#1d4ed8" : "#5a6d8c" }}>
                  <span style={{ color: "#2563eb" }}>{c.idx}</span>
                  <span style={{ opacity: 0.5 }}>/</span>
                  <span>{c.en}</span>
                </div>
                <div style={{ fontFamily: FONT_CN, fontSize: 46, fontWeight: 800, letterSpacing: "-0.02em", color: "#0b1220", marginTop: 14, lineHeight: 1.15 }}>{c.cn}</div>
                <div style={{ fontFamily: FONT_CN, fontSize: 24, color: "#5a6b85", marginTop: 8, letterSpacing: "0.02em" }}>{c.sub}</div>
              </div>
            );
          })}

          {pointGlow > 0.01 && (
            <>
              <div style={{ position: "absolute", left: 780, top: 360, width: 360, height: 360, borderRadius: "50%", background: `radial-gradient(circle, rgba(37,99,235,${0.42 * pointGlow}) 0%, rgba(37,99,235,0) 68%)` }} />
              <div style={{ position: "absolute", left: 960 - pointR, top: 540 - pointR, width: pointR * 2, height: pointR * 2, borderRadius: "50%", background: "radial-gradient(circle at 42% 38%, #ffffff 0%, #cfe2ff 46%, #2563eb 100%)", boxShadow: "0 0 60px 18px rgba(37,99,235,0.5)" }} />
            </>
          )}
        </AbsoluteFill>
      )}

      <AbsoluteFill style={{ background: "#ffffff", opacity: flashOut, pointerEvents: "none" }} />
    </AbsoluteFill>
  );
};

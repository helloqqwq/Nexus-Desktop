import React from "react";
import {
  AbsoluteFill,
  Easing,
  Sequence,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { DOC_RUN } from "./docs-data";

const FONT =
  "'Segoe UI Variable Display','Segoe UI','Microsoft YaHei UI','Microsoft YaHei',system-ui,sans-serif";
const MONO = "'Cascadia Mono','Consolas','SFMono-Regular',monospace";
const C = {
  bg: "#05070d",
  panel: "rgba(13,21,36,0.86)",
  panel2: "rgba(8,14,26,0.94)",
  border: "rgba(108,164,255,0.2)",
  text: "#eef5ff",
  muted: "#8194b2",
  accent: "#4ca3ff",
  cyan: "#6ce6ff",
  green: "#3ce191",
  amber: "#ffb454",
  red: "#ff3b2f",
};

const clamp = (v: number, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
const easeOut = (t: number) => 1 - Math.pow(1 - clamp(t), 3);
const easeInOut = (t: number) => {
  const x = clamp(t);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
};
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

const INTRO = 72;
const MAIN_FRAMES = Math.ceil(DOC_RUN.elapsedS * 60); // 1× 真实时长 14.24s
const OUTRO = 280;
export const DOC_LOOKUP_DURATION = INTRO + MAIN_FRAMES + OUTRO;

const B = { x: 70, y: 112, w: 1780, h: 856 };
const CHROME = 50;
const TABS_H = 44;
const MAIN_TOP = B.y + CHROME + TABS_H;
const SIDEBAR_W = 330;
const TABS = ["快速开始", "API 指南", "API 文档", "新闻", "更新日志"];
const SIDEBAR = [
  "Chat Completions API",
  "Responses API",
  "Messages API",
  "FIM 补全 API（Beta）",
  "获取模型列表",
  "查询余额",
  "文件（Files）",
  "网页搜索",
  "网页抓取",
  "OCR",
  "语音合成",
  "语音识别",
];

// 事件时间直接取实测工具调用时刻（1:1 实时，不压缩等待）
const EVENT_T = DOC_RUN.tools.map((x) => x.t);
const formatTime = (sec: number) => {
  const s = Math.max(0, sec);
  const mm = Math.floor(s / 60);
  const ss = Math.floor(s % 60);
  const cs = Math.floor((s * 100) % 100);
  return `${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}.${String(cs).padStart(2, "0")}`;
};

const tabCenter = (label: string) => {
  const idx = TABS.indexOf(label);
  // 顶部 tab 从内容区左侧开始，估算每项宽度
  const widths = [104, 104, 110, 88, 104];
  let x = B.x + 28;
  for (let i = 0; i < idx; i++) x += widths[i];
  return {
    x: x + widths[idx] / 2,
    y: B.y + CHROME + TABS_H / 2,
  };
};
const sidebarCenter = (label: string) => {
  const idx = Math.max(0, SIDEBAR.indexOf(label));
  return {
    x: B.x + SIDEBAR_W / 2,
    y: MAIN_TOP + 26 + idx * 37 + 17,
  };
};

const Background: React.FC = () => (
  <AbsoluteFill
    style={{
      backgroundColor: C.bg,
      backgroundImage:
        "radial-gradient(1100px 760px at 25% 35%, rgba(28,72,140,0.36) 0%, rgba(8,14,26,0) 64%), " +
        "radial-gradient(900px 680px at 88% 65%, rgba(20,74,118,0.25) 0%, rgba(5,7,13,0) 68%), " +
        "linear-gradient(rgba(90,140,220,0.045) 1px, transparent 1px), " +
        "linear-gradient(90deg, rgba(90,140,220,0.045) 1px, transparent 1px)",
      backgroundSize: "auto, auto, 64px 64px, 64px 64px",
    }}
  />
);

const Header: React.FC = () => (
  <div
    style={{
      position: "absolute", left: 64, top: 28, right: 64, height: 56,
      display: "flex", alignItems: "center", justifyContent: "space-between",
      fontFamily: FONT,
    }}
  >
    <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
      <div
        style={{
          width: 34, height: 34, borderRadius: 10,
          background: `linear-gradient(135deg, ${C.accent}, #1b5fd8)`,
          boxShadow: "0 0 28px rgba(76,163,255,0.45)",
          display: "flex", alignItems: "center", justifyContent: "center",
          color: "#fff", fontWeight: 800, fontSize: 19,
        }}
      >
        N
      </div>
      <div style={{ display: "flex", alignItems: "baseline", gap: 12 }}>
        <span style={{ color: C.text, fontWeight: 800, fontSize: 24, letterSpacing: 3 }}>
          NEXUS
        </span>
        <span style={{ color: C.muted, fontWeight: 600, fontSize: 17, letterSpacing: 2.2 }}>
          COMPUTER USE · DOC LOOKUP
        </span>
      </div>
    </div>
    <div style={{ display: "flex", gap: 12 }}>
      {["禁止搜索框", "纯点击 + 翻页", "1× 实时 · 无时间压缩"].map((t, i) => (
        <div
          key={t}
          style={{
            padding: "8px 14px",
            borderRadius: 999,
            border: `1px solid ${i === 2 ? "rgba(60,225,145,0.35)" : i === 0 ? "rgba(108,230,255,0.32)" : C.border}`,
            background: i === 2 ? "rgba(60,225,145,0.1)" : i === 0 ? "rgba(76,163,255,0.13)" : "rgba(12,20,34,0.72)",
            color: i === 2 ? C.green : i === 0 ? C.cyan : "#a9bad4",
            fontSize: 14.5,
            fontWeight: i <= 1 ? 700 : 650,
          }}
        >
          {t}
        </div>
      ))}
    </div>
  </div>
);

const ToolPill: React.FC<{ text: string; opacity: number }> = ({ text, opacity }) => (
  <div
    style={{
      position: "absolute",
      left: SIDEBAR_W + 24,
      bottom: 16,
      padding: "7px 12px",
      borderRadius: 9,
      background: "rgba(6,12,22,0.86)",
      border: `1px solid ${C.border}`,
      color: C.cyan,
      fontFamily: MONO,
      fontSize: 13.5,
      opacity,
      zIndex: 20,
    }}
  >
    {text}
  </div>
);

const MainPhase: React.FC = () => {
  const frame = useCurrentFrame();
  const t = frame / 60;
  const fadeIn = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  const fadeOut = interpolate(frame, [MAIN_FRAMES - 14, MAIN_FRAMES], [1, 0], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });

  const page =
    t < EVENT_T[1] ? "home" : t < EVENT_T[3] ? "chat" : "search";
  const scrollP = interpolate(t, [EVENT_T[5] + 0.08, EVENT_T[5] + 0.72], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const scrollY = page === "search" ? 235 * scrollP : 0;
  const highlighted = t >= EVENT_T[6];
  const pop = t >= EVENT_T[6] ? easeOut((t - EVENT_T[6]) / 0.5) : 0;

  // 光标：在实际点击前 0.45s 移向目标，点击时刻与实测一致
  let cursor = { x: 1500, y: 930 };
  const tabPos = tabCenter("API 文档");
  const webPos = sidebarCenter("网页搜索");
  const click1 = EVENT_T[1];
  const click2 = EVENT_T[3];
  if (t >= click1 - 0.5 && t < click1) {
    const p = easeInOut((t - (click1 - 0.5)) / 0.45);
    cursor = { x: lerp(1500, tabPos.x, p), y: lerp(930, tabPos.y, p) };
  } else if (t >= click1 && t < click2 - 0.5) {
    cursor = tabPos;
  } else if (t >= click2 - 0.5 && t < click2) {
    const p = easeInOut((t - (click2 - 0.5)) / 0.45);
    cursor = { x: lerp(tabPos.x, webPos.x, p), y: lerp(tabPos.y, webPos.y, p) };
  } else if (t >= click2) {
    cursor = webPos;
  }

  const rings: { x: number; y: number; p: number }[] = [];
  if (t >= EVENT_T[1] && t < EVENT_T[1] + 0.28) {
    rings.push({ x: tabPos.x, y: tabPos.y, p: (t - EVENT_T[1]) / 0.28 });
  }
  if (t >= EVENT_T[3] && t < EVENT_T[3] + 0.28) {
    rings.push({ x: webPos.x, y: webPos.y, p: (t - EVENT_T[3]) / 0.28 });
  }

  // 当前工具提示
  let pill = "空闲 · 等待模型决策";
  if (t >= EVENT_T[0] && t < EVENT_T[1]) pill = "snapshot · 首页可点击 44 个";
  else if (t >= EVENT_T[1] && t < EVENT_T[2]) pill = "click · API 文档";
  else if (t >= EVENT_T[2] && t < EVENT_T[3]) pill = "snapshot · labels + read_text";
  else if (t >= EVENT_T[3] && t < EVENT_T[4]) pill = "click · 网页搜索";
  else if (t >= EVENT_T[4] && t < EVENT_T[5]) pill = "snapshot · read_text 读取正文";
  else if (t >= EVENT_T[5] && t < EVENT_T[6]) pill = "key · PageDown";
  else if (t >= EVENT_T[6]) pill = "snapshot · 命中 need_content";
  const pillOpacity = 1;
  const nextEvT = EVENT_T.find((x) => x > t + 1.0e-6);
  const lastEvT = EVENT_T[EVENT_T.length - 1];
  const thinking =
    nextEvT === undefined
      ? t > lastEvT + 0.6 && t < DOC_RUN.elapsedS - 0.2
      : nextEvT - t > 0.8;
  if (t > lastEvT + 0.6) pill = "模型生成最终回答";

  const url =
    page === "home"
      ? "api-docs.deepseek.com/zh-cn/"
      : page === "chat"
      ? "api-docs.deepseek.com/zh-cn/api/create-chat-completion/"
      : "api-docs.deepseek.com/zh-cn/api/search/";
  const activeTab = page === "home" ? 0 : 2;
  const activeSide = page === "chat" ? 0 : page === "search" ? 7 : -1;

  const pageFade = 1;
  const contentShift = page === "search" ? scrollY : 0;

  return (
    <AbsoluteFill style={{ opacity: fadeIn * fadeOut }}>
      <Background />
      <Header />

      {/* 浏览器窗口 */}
      <div
        style={{
          position: "absolute", left: B.x, top: B.y, width: B.w, height: B.h,
          borderRadius: 22, background: "#0b111c", border: `1px solid ${C.border}`,
          boxShadow: "0 34px 90px rgba(0,0,0,0.55)", overflow: "hidden", fontFamily: FONT,
        }}
      >
        {/* Chrome 栏 */}
        <div
          style={{
            height: CHROME, display: "flex", alignItems: "center", gap: 16,
            padding: "0 22px", boxSizing: "border-box",
            background: "rgba(9,15,25,0.95)", borderBottom: "1px solid rgba(110,150,210,0.12)",
          }}
        >
          <div style={{ display: "flex", gap: 8 }}>
            {["#ff5f57", "#febc2e", "#28c840"].map((c) => (
              <div key={c} style={{ width: 12, height: 12, borderRadius: 99, background: c }} />
            ))}
          </div>
          <div
            style={{
              flex: 1, height: 32, borderRadius: 9, background: "#111c2d",
              border: "1px solid rgba(110,150,210,0.14)",
              display: "flex", alignItems: "center", padding: "0 16px",
              color: "#b9cbe6", fontFamily: MONO, fontSize: 15,
            }}
          >
            {url}
          </div>
          <div style={{ color: C.muted, fontSize: 13.5, fontFamily: MONO }}>
            {formatTime(t)} / {formatTime(DOC_RUN.elapsedS)}
          </div>
          {thinking ? (
            <div style={{ display: "flex", alignItems: "center", gap: 7, color: C.cyan, fontSize: 13.5, fontWeight: 650, opacity: 0.55 + 0.45 * Math.abs(Math.sin(t * 2.2)) }}>
              <span style={{ width: 8, height: 8, borderRadius: 99, background: C.cyan, boxShadow: `0 0 10px ${C.cyan}` }} />
              模型思考中
            </div>
          ) : null}
          <div style={{ color: C.muted, fontSize: 13.5, fontFamily: MONO }}>
            TOOLS {Math.min(7, EVENT_T.filter((x) => t >= x).length)} / 7
          </div>
        </div>

        {/* 文档页 */}
        <div style={{ position: "absolute", left: 0, top: CHROME, right: 0, bottom: 0, background: "#060a12" }}>
          {/* 顶部标签 */}
          <div
            style={{
              height: TABS_H, display: "flex", alignItems: "center", gap: 4,
              padding: "0 24px", boxSizing: "border-box",
              borderBottom: "1px solid rgba(110,150,210,0.12)",
              background: "rgba(8,13,22,0.9)",
            }}
          >
            {TABS.map((lab, i) => (
              <div
                key={lab}
                style={{
                  padding: "7px 15px",
                  borderRadius: 8,
                  fontSize: 16,
                  fontWeight: i === activeTab ? 700 : 550,
                  color: i === activeTab ? "#ffffff" : "#8ea3c0",
                  background: i === activeTab ? "rgba(76,163,255,0.18)" : "transparent",
                  border: i === activeTab ? "1px solid rgba(108,230,255,0.3)" : "1px solid transparent",
                }}
              >
                {lab}
              </div>
            ))}
            <div style={{ flex: 1 }} />
            <div
              style={{
                padding: "6px 12px", borderRadius: 8,
                border: "1px solid rgba(110,150,210,0.16)", color: "#7f93b0",
                fontSize: 14, width: 200, background: "#0a111d",
              }}
            >
              搜索
            </div>
          </div>

          {/* 页面主体 */}
          <div style={{ position: "absolute", left: 0, top: TABS_H, right: 0, bottom: 0, display: "flex" }}>
            {/* 侧边栏 */}
            <div
              style={{
                width: SIDEBAR_W, flex: "0 0 auto",
                borderRight: "1px solid rgba(110,150,210,0.12)",
                background: "rgba(7,12,21,0.85)",
                paddingTop: 18, boxSizing: "border-box",
              }}
            >
              {SIDEBAR.map((item, i) => {
                const active = i === activeSide;
                const isTarget = item === "网页搜索";
                return (
                  <div
                    key={item}
                    style={{
                      margin: "2px 14px",
                      padding: "8px 12px",
                      borderRadius: 8,
                      fontSize: 15.5,
                      fontWeight: active ? 700 : 550,
                      color: active ? "#ffffff" : isTarget && t >= EVENT_T[2] ? "#b7d7ff" : "#8ea3c0",
                      background: active ? "rgba(76,163,255,0.2)" : "transparent",
                      border: active ? "1px solid rgba(108,230,255,0.32)" : "1px solid transparent",
                    }}
                  >
                    {item}
                  </div>
                );
              })}
            </div>

            {/* 内容区 */}
            <div style={{ flex: 1, position: "relative", overflow: "hidden", background: "#070c15" }}>
              {page === "home" ? (
                <div style={{ padding: 46, opacity: pageFade }}>
                  <div style={{ color: "#8ea3c0", fontSize: 18, marginBottom: 10 }}>快速开始</div>
                  <div style={{ color: C.text, fontSize: 54, fontWeight: 800, letterSpacing: -1 }}>
                    首次调用 API
                  </div>
                  <div style={{ color: "#a9bad4", fontSize: 22, marginTop: 14, lineHeight: 1.7 }}>
                    DeepSeek API 使用与 OpenAI 兼容的 API 格式。请先获取 API Key，然后通过简单请求调用模型。
                  </div>
                  <div
                    style={{
                      marginTop: 28, padding: "22px 24px", borderRadius: 14,
                      background: "#0d1726", border: "1px solid rgba(110,150,210,0.16)",
                      fontFamily: MONO, fontSize: 17, color: "#cfe0f5", lineHeight: 1.9,
                    }}
                  >
                    <span style={{ color: C.cyan }}>curl</span> https://api.deepseek.com/chat/completions \<br />
                    &nbsp;&nbsp;-H "Content-Type: application/json" \<br />
                    &nbsp;&nbsp;-d '&#123;"model": "deepseek-flash", ...&#125;'
                  </div>
                  <div style={{ display: "flex", gap: 16, marginTop: 26 }}>
                    {["API 指南", "API 文档", "更新日志"].map((x) => (
                      <div
                        key={x}
                        style={{
                          padding: "16px 22px", borderRadius: 12,
                          background: "rgba(76,163,255,0.08)", border: "1px solid rgba(108,164,255,0.2)",
                          color: "#cfe0f5", fontSize: 20, fontWeight: 650,
                        }}
                      >
                        {x} →
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div
                  style={{
                    padding: "36px 46px",
                    translate: `0px ${-contentShift}px`,
                    opacity: pageFade,
                  }}
                >
                  {page === "chat" ? (
                    <>
                      <div style={{ color: "#8ea3c0", fontSize: 17 }}>API 文档 · Chat Completions</div>
                      <div style={{ color: C.text, fontSize: 48, fontWeight: 800, marginTop: 6 }}>
                        Chat Completions API
                      </div>
                      <div
                        style={{
                          marginTop: 22, padding: "14px 18px", borderRadius: 12,
                          border: "1px solid rgba(110,150,210,0.18)", background: "#0c1524",
                          fontFamily: MONO, color: C.cyan, fontSize: 20,
                        }}
                      >
                        POST /v1/chat/completions
                      </div>
                      {["请求体 application/json", "model", "messages", "thinking", "max_tokens", "reasoning_effort", "temperature", "tools"].map(
                        (x, i) => (
                          <div
                            key={x}
                            style={{
                              marginTop: i === 0 ? 26 : 8,
                              padding: "13px 18px", borderRadius: 10,
                              background: i % 2 ? "#0a1322" : "#0c1626",
                              border: "1px solid rgba(110,150,210,0.1)",
                              color: i === 0 ? "#9db3d2" : "#b7c8e2", fontSize: 18,
                              fontFamily: i === 0 ? FONT : MONO,
                            }}
                          >
                            {x}
                          </div>
                        )
                      )}

                    </>
                  ) : (
                    <>
                      <div style={{ color: "#8ea3c0", fontSize: 17 }}>API 文档 · 工具</div>
                      <div style={{ color: C.text, fontSize: 46, fontWeight: 800, marginTop: 6 }}>
                        网页搜索
                      </div>
                      <div style={{ color: "#a9bad4", fontSize: 19, marginTop: 10 }}>
                        按 query 搜索网页，返回结构化的结果列表。
                      </div>
                      <div
                        style={{
                          marginTop: 18, padding: "12px 16px", borderRadius: 11,
                          border: "1px solid rgba(110,150,210,0.18)", background: "#0c1524",
                          fontFamily: MONO, color: C.cyan, fontSize: 19,
                        }}
                      >
                        POST /v1/tools/search
                      </div>
                      <div style={{ marginTop: 18, color: "#9db3d2", fontSize: 18, fontWeight: 650 }}>
                        请求体 · application/json · Body
                      </div>
                      <div
                        style={{
                          marginTop: 10, borderRadius: 14, overflow: "hidden",
                          border: "1px solid rgba(110,150,210,0.16)",
                        }}
                      >
                        {[
                          ["query", "string", "required", "搜索词，必须为 1～10000 个 Unicode 字符。"],
                          ["count", "integer", "default 1", "返回结果数量。"],
                          ["localization", "string", 'default ""', "用于优先返回本地化搜索结果的 IP 地址。"],
                        ].map(([name, type, tag, desc], i) => (
                          <div
                            key={name}
                            style={{
                              display: "flex", alignItems: "baseline", gap: 14,
                              padding: "12px 18px",
                              background: i % 2 ? "#09111f" : "#0b1423",
                              borderBottom: "1px solid rgba(110,150,210,0.1)",
                            }}
                          >
                            <span style={{ color: "#dce9fb", fontFamily: MONO, fontSize: 18, width: 150 }}>{name}</span>
                            <span style={{ color: C.cyan, fontFamily: MONO, fontSize: 15.5, width: 92 }}>{type}</span>
                            <span style={{ color: C.amber, fontFamily: MONO, fontSize: 15.5, width: 110 }}>{tag}</span>
                            <span style={{ color: "#a9bad4", fontSize: 17 }}>{desc}</span>
                          </div>
                        ))}
                        <div
                          style={{
                            display: "flex", alignItems: "flex-start", gap: 14,
                            padding: "16px 18px",
                            background: highlighted ? "rgba(76,163,255,0.16)" : "#0b1423",
                            border: highlighted
                              ? `2px solid ${C.cyan}`
                              : "2px solid transparent",
                            boxShadow: highlighted ? `0 0 ${28 * pop}px rgba(108,230,255,0.35)` : "none",
                          }}
                        >
                          <span style={{ color: "#ffffff", fontFamily: MONO, fontSize: 19, fontWeight: 800, width: 150 }}>
                            need_content
                          </span>
                          <span style={{ color: C.cyan, fontFamily: MONO, fontSize: 16, width: 92 }}>boolean</span>
                          <span style={{ color: C.green, fontFamily: MONO, fontSize: 16, width: 110 }}>default false</span>
                          <span style={{ color: "#d7e6fa", fontSize: 18, lineHeight: 1.55, flex: 1 }}>
                            是否在 <span style={{ fontFamily: MONO, color: C.cyan }}>content</span> 中返回网页正文。默认为 false；
                            为 false 时，content 恒为空字符串。
                          </span>
                        </div>
                      </div>
                      <div style={{ marginTop: 16, color: "#667a96", fontSize: 16 }}>
                        Responses · 200 · application/json
                      </div>
                    </>
                  )}
                </div>
              )}

              {/* PageDown 键提示 */}
              {t >= EVENT_T[5] - 0.05 && t < EVENT_T[5] + 0.8 ? (
                <div
                  style={{
                    position: "absolute", right: 44, bottom: 40,
                    padding: "12px 20px", borderRadius: 12,
                    background: "rgba(6,12,22,0.92)", border: `1px solid ${C.cyan}`,
                    color: C.cyan, fontFamily: MONO, fontSize: 20, fontWeight: 700,
                    boxShadow: "0 0 24px rgba(108,230,255,0.25)",
                  }}
                >
                  PageDown ↓
                </div>
              ) : null}

              {/* 命中标签 */}
              {highlighted ? (
                <div
                  style={{
                    position: "absolute", right: 46, bottom: 44,
                    padding: "12px 18px", borderRadius: 12,
                    background: "rgba(8,18,32,0.94)", border: `1px solid ${C.cyan}`,
                    color: C.cyan, fontFamily: FONT, fontSize: 19, fontWeight: 700,
                    opacity: pop,
                    boxShadow: "0 0 28px rgba(108,230,255,0.35)",
                  }}
                >
                  命中字段 need_content · 网页搜索 /zh-cn/api/search/
                </div>
              ) : null}
            </div>
          </div>

          <ToolPill text={`computer_browser · ${pill}`} opacity={pillOpacity} />
        </div>

        {/* 光标与波纹 */}
        {rings.map((r, i) => (
          <div
            key={i}
            style={{
              position: "absolute",
              left: r.x - B.x - 18, top: r.y - B.y - 10,
              width: 36, height: 22, borderRadius: 12,
              border: `2px solid ${C.cyan}`,
              opacity: (1 - clamp(r.p)) * 0.9,
              scale: 1 + clamp(r.p) * 0.7,
              zIndex: 30,
            }}
          />
        ))}
        <div
          style={{
            position: "absolute",
            left: cursor.x - B.x - 4, top: cursor.y - B.y - 3,
            width: 44, height: 44, pointerEvents: "none", zIndex: 31,
            filter: "drop-shadow(0 5px 8px rgba(0,0,0,0.65))",
          }}
        >
          <svg viewBox="0 0 32 32" width="44" height="44">
            <path d="M5 3.5 26.5 15.4l-9.3 2.6-4.6 9.5L5 3.5Z" fill="#fff" stroke="#1769e0" strokeWidth="2.2" strokeLinejoin="round" />
          </svg>
        </div>
      </div>

      <div style={{ position: "absolute", left: 70, bottom: 16, color: "#5d6e88", fontFamily: FONT, fontSize: 14 }}>
        1× 实时回放 · 无时间压缩 · 点击/翻页时刻与思考等待均来自实测 · 界面为步骤可视化还原
      </div>
      <div style={{ position: "absolute", right: 70, bottom: 16, color: "#5d6e88", fontFamily: MONO, fontSize: 14 }}>
        REALTIME 1.00× · snapshot / click / key
      </div>
    </AbsoluteFill>
  );
};

const Intro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const inP = spring({ frame, fps, config: { damping: 200, mass: 0.8, stiffness: 120 } });
  const subP = interpolate(frame, [16, 38], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const out = interpolate(frame, [INTRO - 10, INTRO], [1, 0], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <Background />
      <Header />
      <div style={{ position: "absolute", left: 112, top: 300, fontFamily: FONT }}>
        <div
          style={{
            display: "inline-flex", padding: "9px 16px", borderRadius: 999,
            border: "1px solid rgba(108,230,255,0.35)", background: "rgba(76,163,255,0.13)",
            color: C.cyan, fontSize: 19, fontWeight: 700, letterSpacing: 2, opacity: subP,
          }}
        >
          真实任务 · 文档翻找 · 隔离沙箱实测
        </div>
        <div
          style={{
            marginTop: 24, color: C.text, fontSize: 126, fontWeight: 850, letterSpacing: -4,
            lineHeight: 1.04, opacity: inP, translate: `0px ${(1 - inP) * 32}px`,
          }}
        >
          文档翻找
        </div>
        <div style={{ marginTop: 18, color: "#b7c8e2", fontSize: 34, fontWeight: 550, opacity: subP }}>
          不用搜索框 · 纯点击导航与翻页 · 找字段 need_content
        </div>
      </div>
    </AbsoluteFill>
  );
};

const Outro: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const count = interpolate(frame, [0, 38], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
    easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const fadeIn = interpolate(frame, [0, 12], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  const out = interpolate(frame, [OUTRO - 12, OUTRO], [1, 0], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  const s1 = spring({ frame: frame - 8, fps, config: { damping: 200, mass: 0.8 } });
  const s2 = spring({ frame: frame - 16, fps, config: { damping: 200, mass: 0.8 } });
  return (
    <AbsoluteFill style={{ opacity: fadeIn * out }}>
      <Background />
      <Header />
      <div style={{ position: "absolute", left: 112, top: 168, width: 1696, fontFamily: FONT }}>
        <div style={{ color: C.cyan, fontSize: 22, fontWeight: 700, letterSpacing: 4 }}>
          真实模型运行 · 找到字段 need_content
        </div>
        <div style={{ display: "flex", alignItems: "baseline", gap: 24, marginTop: 6 }}>
          <span
            style={{
              color: C.text, fontFamily: MONO, fontSize: 280, lineHeight: 0.92,
              fontWeight: 850, letterSpacing: -12, fontVariantNumeric: "tabular-nums",
            }}
          >
            {(DOC_RUN.elapsedS * count).toFixed(1)}
            <span style={{ color: C.cyan, fontSize: 120, letterSpacing: -2 }}> s</span>
          </span>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <span style={{ color: "#b7c8e2", fontSize: 46, fontWeight: 700 }}>查找 + 阅读完成</span>
            <span style={{ color: C.muted, fontSize: 22 }}>
              7 次工具调用 · 2 次点击 · 1 次 PageDown · 0 次搜索框输入
            </span>
          </div>
        </div>

        <div style={{ display: "flex", gap: 20, marginTop: 22 }}>
          {[
            { k: "工具调用", v: "7 次", s: s1, color: C.text },
            { k: "总 Tokens", v: DOC_RUN.tokens.total.toLocaleString(), s: s2, color: C.cyan },
            { k: "最终页面", v: "/zh-cn/api/search/", s: s1, color: C.green },
            { k: "答案校验", v: "正确 ✓", s: s2, color: C.green },
          ].map((c) => (
            <div
              key={c.k}
              style={{
                flex: 1, padding: "20px 24px", borderRadius: 18,
                background: C.panel2, border: `1px solid ${C.border}`,
                opacity: c.s, translate: `0px ${(1 - c.s) * 20}px`,
              }}
            >
              <div style={{ color: C.muted, fontSize: 17, fontWeight: 650, letterSpacing: 1.4 }}>{c.k}</div>
              <div
                style={{
                  color: c.color, fontFamily: MONO, fontWeight: 800, marginTop: 4,
                  fontSize: String(c.v).length > 12 ? 30 : 38, whiteSpace: "nowrap",
                }}
              >
                {c.v}
              </div>
            </div>
          ))}
        </div>

        <div
          style={{
            marginTop: 26, padding: "24px 28px", borderRadius: 20,
            background: C.panel, border: `1px solid ${C.border}`,
          }}
        >
          <div style={{ color: C.muted, fontSize: 18, letterSpacing: 1.4, fontWeight: 650 }}>
            最终回答 · 字段说明
          </div>
          <div style={{ display: "flex", gap: 26, marginTop: 14, alignItems: "flex-start" }}>
            <div
              style={{
                padding: "12px 18px", borderRadius: 12, background: "rgba(76,163,255,0.14)",
                border: "1px solid rgba(108,230,255,0.32)", color: C.cyan, fontFamily: MONO,
                fontSize: 30, fontWeight: 800, whiteSpace: "nowrap",
              }}
            >
              need_content
            </div>
            <div style={{ color: "#d7e6fa", fontSize: 23, lineHeight: 1.65 }}>
              位于「网页搜索」接口页面请求体（SearchRequest）· 类型 <b style={{ color: C.cyan }}>boolean</b> · 默认值{" "}
              <b style={{ color: C.green }}>false</b>
              <br />
              是否在 content 中返回网页正文；为 false 时 content 恒为空字符串。
            </div>
          </div>
        </div>

        <div style={{ marginTop: 20, color: "#667a96", fontSize: 17.5 }}>
          真实 deepseek-flash · 仅使用 computer_browser snapshot / click / key · 隔离隐藏桌面 Windows Sandbox · 宿主桌面沙箱窗口 0
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const DocLookup: React.FC = () => (
  <AbsoluteFill style={{ backgroundColor: C.bg }}>
    <Sequence from={0} durationInFrames={INTRO} name="Intro">
      <Intro />
    </Sequence>
    <Sequence from={INTRO} durationInFrames={MAIN_FRAMES} name="Doc-Replay">
      <MainPhase />
    </Sequence>
    <Sequence from={INTRO + MAIN_FRAMES} durationInFrames={OUTRO} name="Outro">
      <Outro />
    </Sequence>
  </AbsoluteFill>
);

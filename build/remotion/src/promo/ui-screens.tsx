import React from "react";
import {
  BLUE,
  FONT_CN,
  FONT_EN,
  FONT_MONO,
  LogoMark,
  clamp01,
  easeOutExpo,
  kf,
  ramp,
} from "./lib";

/* Helper: animated reveal style driven by screen-local frame t. */
const rise = (t: number, a: number, b: number, dist = 10) => {
  const p = ramp(t, a, b, easeOutExpo);
  return {
    opacity: p,
    transform: `translateY(${(1 - p) * dist}px)`,
  } as React.CSSProperties;
};

const fade = (t: number, a: number, b: number) => ({ opacity: ramp(t, a, b, easeOutExpo) });

const Dots: React.FC<{ muted?: boolean }> = ({ muted }) => (
  <span style={{ display: "flex", gap: 6, flex: "0 0 auto" }}>
    {["#ff6b6b", "#f5c451", "#5ecb7c"].map((c) => (
      <i
        key={c}
        style={{
          width: 8,
          height: 8,
          borderRadius: "50%",
          display: "block",
          background: muted ? "rgba(120,140,175,0.4)" : c,
          opacity: muted ? 0.8 : 0.9,
        }}
      />
    ))}
  </span>
);

const NavIcon: React.FC<{ kind: "chat" | "folder" | "clock" | "grid"; active?: boolean }> = ({ kind, active }) => {
  const c = active ? BLUE : "#7d8da6";
  const common = { fill: "none", stroke: c, strokeWidth: 1.6, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  return (
    <div
      style={{
        width: 32,
        height: 32,
        borderRadius: 9,
        background: active ? "rgba(37,99,235,0.12)" : "transparent",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <svg width={17} height={17} viewBox="0 0 18 18">
        {kind === "chat" && <path d="M3 4.5h12v8H8l-3.2 2.4V12.5H3z" {...common} />}
        {kind === "folder" && <path d="M2.6 5.2h4.6l1.4 1.7h6.8v6.9H2.6z" {...common} />}
        {kind === "clock" && (
          <>
            <circle cx="9" cy="9" r="6.2" {...common} />
            <path d="M9 5.6V9l2.2 1.4" {...common} />
          </>
        )}
        {kind === "grid" && (
          <>
            <rect x="3" y="3" width="4.8" height="4.8" rx="1.2" {...common} />
            <rect x="10.2" y="3" width="4.8" height="4.8" rx="1.2" {...common} />
            <rect x="3" y="10.2" width="4.8" height="4.8" rx="1.2" {...common} />
            <rect x="10.2" y="10.2" width="4.8" height="4.8" rx="1.2" {...common} />
          </>
        )}
      </svg>
    </div>
  );
};

/* ================================================================== */
/* 1. Chat / work screen (发票整理 → 表格 + 说明)                      */
/* ================================================================== */
export const ChatWorkScreen: React.FC<{ t: number }> = ({ t }) => {
  const card = (a: number): React.CSSProperties => {
    const p = ramp(t, a, a + 14, easeOutExpo);
    return { opacity: p, transform: `translateY(${(1 - p) * 14}px) scale(${0.94 + 0.06 * p})` };
  };
  return (
    <div
      style={{
        width: 880,
        height: 548,
        borderRadius: 24,
        overflow: "hidden",
        background: "#ffffff",
        border: "1px solid rgba(15,23,42,0.10)",
        boxShadow: "0 40px 100px rgba(37,99,235,0.16), 0 12px 30px rgba(15,23,42,0.06)",
        display: "flex",
        flexDirection: "column",
        fontFamily: FONT_CN,
        boxSizing: "border-box",
      }}
    >
      {/* top bar */}
      <div
        style={{
          height: 46,
          flex: "0 0 auto",
          background: "#f7f9fe",
          borderBottom: "1px solid #e8eef9",
          display: "flex",
          alignItems: "center",
          gap: 12,
          padding: "0 18px",
        }}
      >
        <Dots />
        <span style={{ fontFamily: FONT_MONO, fontSize: 11, letterSpacing: "0.2em", color: "#5a6b85" }}>
          NEXUS
        </span>
        <span style={{ width: 1, height: 14, background: "#dbe4f3" }} />
        <span style={{ fontSize: 14, color: "#46587a" }}>发票整理与说明</span>
        <span style={{ flex: 1 }} />
        <span
          style={{
            fontFamily: FONT_MONO,
            fontSize: 10.5,
            color: "#1d4ed8",
            background: "rgba(37,99,235,0.08)",
            border: "1px solid rgba(37,99,235,0.2)",
            borderRadius: 999,
            padding: "4px 10px",
          }}
        >
          deepseek-flash
        </span>
        <span style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11.5, color: "#2563eb" }}>
          <i style={{ width: 6, height: 6, borderRadius: "50%", background: BLUE, display: "block" }} />
          已完成
        </span>
      </div>

      <div style={{ flex: 1, display: "flex", minHeight: 0 }}>
        {/* sidebar */}
        <div
          style={{
            width: 62,
            flex: "0 0 auto",
            background: "#f3f6fd",
            borderRight: "1px solid #e8eef9",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            padding: "14px 0",
            gap: 10,
            boxSizing: "border-box",
          }}
        >
          <LogoMark size={26} color="#0b1220" accent={BLUE} strokeWidth={9} />
          <div style={{ height: 6 }} />
          <NavIcon kind="chat" active />
          <NavIcon kind="folder" />
          <NavIcon kind="clock" />
          <NavIcon kind="grid" />
          <span style={{ flex: 1 }} />
          <div
            style={{
              width: 28,
              height: 28,
              borderRadius: "50%",
              background: "linear-gradient(135deg,#2563eb,#7aa8ff)",
              color: "#fff",
              fontFamily: FONT_EN,
              fontWeight: 700,
              fontSize: 13,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            L
          </div>
        </div>

        {/* chat column */}
        <div style={{ flex: 1, position: "relative", minWidth: 0, background: "#fff" }}>
          <div style={{ padding: "22px 26px 0", display: "flex", flexDirection: "column", gap: 15 }}>
            {/* user bubble */}
            <div
              style={{
                alignSelf: "flex-end",
                maxWidth: "76%",
                background: "#eaf1ff",
                border: "1px solid rgba(37,99,235,0.16)",
                borderRadius: "16px 16px 4px 16px",
                padding: "11px 16px",
                fontSize: 17,
                color: "#14213a",
                lineHeight: 1.5,
                ...rise(t, 5, 15),
              }}
            >
              把桌面上的发票整理成表格，再写份说明。
            </div>

            {/* assistant answer */}
            <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
              <div style={{ marginTop: 2, flex: "0 0 auto" }}>
                <LogoMark size={24} color="#0b1220" accent={BLUE} strokeWidth={9} />
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 16.5, lineHeight: 1.68, color: "#1b2a44", ...rise(t, 14, 26) }}>
                  已整理 12 张发票，合计 ¥8,426.50。表格和说明都已生成，可以在右侧面板直接查看。
                </div>

                {/* tool summary */}
                <div
                  style={{
                    marginTop: 10,
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 7,
                    fontFamily: FONT_MONO,
                    fontSize: 12.5,
                    color: "#4d6080",
                    background: "#f4f7fd",
                    border: "1px solid #e6ecf8",
                    borderRadius: 7,
                    padding: "4px 9px",
                    ...fade(t, 22, 32),
                  }}
                >
                  <span style={{ color: "#2563eb" }}>✓</span>
                  12 个工具调用 · xlsx_write · docx_write
                </div>

                {/* output files */}
                <div style={{ display: "flex", gap: 12, marginTop: 12 }}>
                  {[
                    { name: "发票汇总.xlsx", meta: "12 行 · 12.4 KB", bg: "#e4f5ec", fg: "#128a5a", tag: "X", at: 30 },
                    { name: "整理说明.docx", meta: "1 页 · 6.2 KB", bg: "#e7efff", fg: "#2563eb", tag: "W", at: 36 },
                  ].map((f) => (
                    <div
                      key={f.name}
                      style={{
                        width: 224,
                        height: 58,
                        borderRadius: 12,
                        border: "1px solid rgba(37,99,235,0.16)",
                        background: "#fbfdff",
                        display: "flex",
                        alignItems: "center",
                        gap: 10,
                        padding: "0 12px",
                        boxSizing: "border-box",
                        ...card(f.at),
                      }}
                    >
                      <span
                        style={{
                          width: 32,
                          height: 32,
                          borderRadius: 9,
                          background: f.bg,
                          color: f.fg,
                          fontFamily: FONT_EN,
                          fontWeight: 800,
                          fontSize: 14,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          flex: "0 0 auto",
                        }}
                      >
                        {f.tag}
                      </span>
                      <span style={{ minWidth: 0 }}>
                        <span style={{ display: "block", fontSize: 15, fontWeight: 600, color: "#16233b" }}>
                          {f.name}
                        </span>
                        <span style={{ display: "block", fontSize: 12, color: "#7c8ba1", marginTop: 2 }}>{f.meta}</span>
                      </span>
                    </div>
                  ))}
                </div>

                <div
                  style={{
                    marginTop: 12,
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 8,
                    fontSize: 13.5,
                    color: "#1d4ed8",
                    background: "rgba(37,99,235,0.07)",
                    borderRadius: 8,
                    padding: "5px 10px",
                    ...rise(t, 44, 56, 8),
                  }}
                >
                  本轮改动 2 个文件
                  <span style={{ fontFamily: FONT_MONO, fontSize: 11.5 }}>+248</span>
                </div>
              </div>
            </div>
          </div>

          {/* input bar */}
          <div
            style={{
              position: "absolute",
              left: 24,
              right: 24,
              bottom: 16,
              height: 50,
              borderRadius: 16,
              border: "1px solid rgba(15,23,42,0.10)",
              background: "#fbfcff",
              display: "flex",
              alignItems: "center",
              padding: "0 8px 0 16px",
              boxSizing: "border-box",
              ...rise(t, 48, 60, 10),
            }}
          >
            <span style={{ flex: 1, fontSize: 15.5, color: "#8b9ab3" }}>继续追问，或拖入文件…</span>
            <span
              style={{
                width: 34,
                height: 34,
                borderRadius: "50%",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "#6b7b95",
              }}
            >
              <svg width={16} height={16} viewBox="0 0 18 18">
                <rect x="6.6" y="2.6" width="4.8" height="8" rx="2.4" fill="none" stroke="currentColor" strokeWidth="1.5" />
                <path d="M4.4 8.6a4.6 4.6 0 009.2 0M9 13.4v2.2" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
            </span>
            <span
              style={{
                width: 34,
                height: 34,
                borderRadius: "50%",
                background: "linear-gradient(135deg,#2563eb,#5b8cff)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                boxShadow: "0 6px 14px rgba(37,99,235,0.35)",
              }}
            >
              <svg width={15} height={15} viewBox="0 0 16 16">
                <path d="M8 12.6V3.8M4.2 7.2L8 3.4l3.8 3.8" fill="none" stroke="#fff" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};

/* ================================================================== */
/* 2. Code / diff / test screen                                        */
/* ================================================================== */
const CODE_LINES: Array<{ no: number; kind: "ctx" | "del" | "add"; code: React.ReactNode }> = [
  { no: 12, kind: "ctx", code: <><span style={{ color: "#8fb8ff" }}>export async function</span> <span style={{ color: "#e6f0ff" }}>refreshSession</span>(user: User) {"{"}</> },
  { no: 13, kind: "del", code: <>{"  "}<span style={{ color: "#8fb8ff" }}>const</span> token = <span style={{ color: "#8fb8ff" }}>await</span> auth.getToken();</> },
  { no: 14, kind: "add", code: <>{"  "}<span style={{ color: "#8fb8ff" }}>const</span> token = <span style={{ color: "#8fb8ff" }}>await</span> auth.getToken({"{ "}force: <span style={{ color: "#f0c987" }}>true</span>{" }"});</> },
  { no: 15, kind: "add", code: <>{"  "}<span style={{ color: "#8fb8ff" }}>if</span> (!token) <span style={{ color: "#8fb8ff" }}>throw new</span> AuthError(<span style={{ color: "#a7e3c4" }}>"SESSION_EXPIRED"</span>);</> },
  { no: 16, kind: "ctx", code: <>{"  "}<span style={{ color: "#8fb8ff" }}>if</span> (isExpired(token)) {"{"}</> },
  { no: 17, kind: "del", code: <>{"    "}<span style={{ color: "#8fb8ff" }}>return</span> <span style={{ color: "#f0c987" }}>null</span>;</> },
  { no: 18, kind: "add", code: <>{"    "}<span style={{ color: "#8fb8ff" }}>return</span> refreshSession(user);</> },
  { no: 19, kind: "ctx", code: <>{"  }"}</> },
  { no: 20, kind: "ctx", code: <>{"  "}<span style={{ color: "#8fb8ff" }}>return</span> token;</> },
  { no: 21, kind: "ctx", code: <>{"}"}</> },
];

export const CodeDiffScreen: React.FC<{ t: number }> = ({ t }) => {
  const termLines = [
    { text: "$ npm test", color: "#a9c1ee", at: 14 },
    { text: "✓ session › refreshes expired token  (12 ms)", color: "#8fd0ff", at: 20 },
    { text: "Tests: 12 passed, 12 total", color: "#e6f0ff", at: 26 },
    { text: "exit 0", color: "#8fb8ff", at: 30 },
  ];
  return (
    <div
      style={{
        width: 880,
        height: 548,
        borderRadius: 24,
        overflow: "hidden",
        background: "linear-gradient(180deg, #0b1b3f 0%, #081430 100%)",
        border: "1px solid rgba(120,165,255,0.32)",
        boxShadow: "0 40px 100px rgba(15,40,110,0.30), inset 0 1px 0 rgba(255,255,255,0.10)",
        display: "flex",
        flexDirection: "column",
        boxSizing: "border-box",
        fontFamily: FONT_MONO,
      }}
    >
      {/* title bar */}
      <div
        style={{
          height: 46,
          flex: "0 0 auto",
          background: "#0e1c3d",
          borderBottom: "1px solid rgba(120,165,255,0.16)",
          display: "flex",
          alignItems: "center",
          gap: 14,
          padding: "0 18px",
        }}
      >
        <Dots />
        <span
          style={{
            fontSize: 11.5,
            color: "#dbe8ff",
            background: "rgba(255,255,255,0.07)",
            borderRadius: 7,
            padding: "4px 10px",
          }}
        >
          auth.ts
        </span>
        <span style={{ fontSize: 11.5, color: "rgba(170,195,240,0.5)" }}>session.test.ts</span>
        <span style={{ flex: 1 }} />
        <span style={{ fontSize: 10.5, color: "#9db8ff", letterSpacing: "0.06em" }}>
          变更 +18 −4
        </span>
      </div>

      {/* code area */}
      <div style={{ flex: 1, padding: "14px 0 6px", display: "flex", flexDirection: "column" }}>
        {CODE_LINES.map((l, i) => (
          <div
            key={l.no}
            style={{
              display: "flex",
              alignItems: "center",
              height: 27,
              fontSize: 15,
              whiteSpace: "nowrap",
              background:
                l.kind === "add"
                  ? "rgba(94,203,124,0.10)"
                  : l.kind === "del"
                    ? "rgba(255,107,107,0.10)"
                    : "transparent",
              opacity: ramp(t, 2 + i * 0.7, 10 + i * 0.7, easeOutExpo),
              transform: `translateX(${(1 - ramp(t, 2 + i * 0.7, 10 + i * 0.7, easeOutExpo)) * 10}px)`,
            }}
          >
            <span style={{ width: 52, textAlign: "right", paddingRight: 16, color: "rgba(160,185,230,0.34)", fontSize: 12, boxSizing: "border-box" }}>
              {l.no}
            </span>
            <span style={{ width: 22, color: l.kind === "add" ? "#8fd0ff" : l.kind === "del" ? "#ff9d9d" : "transparent" }}>
              {l.kind === "add" ? "+" : l.kind === "del" ? "−" : " "}
            </span>
            <span style={{ color: "#c9d8f2" }}>{l.code}</span>
          </div>
        ))}
      </div>

      {/* terminal */}
      <div
        style={{
          height: 138,
          flex: "0 0 auto",
          background: "#060f24",
          borderTop: "1px solid rgba(120,165,255,0.18)",
          padding: "12px 26px",
          boxSizing: "border-box",
        }}
      >
        <div style={{ fontSize: 10.5, letterSpacing: "0.2em", color: "rgba(160,185,230,0.45)", marginBottom: 6 }}>
          TERMINAL
        </div>
        {termLines.map((l) => (
          <div
            key={l.text}
            style={{
              fontSize: 15,
              lineHeight: 1.62,
              color: l.color,
              ...rise(t, l.at, l.at + 8, 6),
            }}
          >
            {l.text}
          </div>
        ))}
      </div>
    </div>
  );
};

/* ================================================================== */
/* 3. Model computer screen (app + disposable Windows sandbox)         */
/* ================================================================== */
export const ModelComputerScreen: React.FC<{ t: number }> = ({ t }) => {
  const termLines = [
    { text: "$ node --version", color: "#a9c1ee", at: 6 },
    { text: "v22.11.0", color: "#9db8ff", at: 10 },
    { text: "$ npm run build", color: "#a9c1ee", at: 16 },
    { text: "✓ built in 1.2s", color: "#8fd0ff", at: 21 },
    { text: "$ npm run dev", color: "#a9c1ee", at: 27 },
    { text: "Local: http://localhost:5173", color: "#cfe1ff", at: 31 },
  ];
  const tools = [
    { name: "computer_launch", at: 5 },
    { name: "computer_file_write  index.html", at: 12 },
    { name: "computer_exec  npm run dev", at: 20 },
  ];
  const browserIn = clamp01(ramp(t, 28, 40, easeOutExpo));
  const curX = kf(t, [
    [0, 250],
    [16, 420],
    [26, 610],
    [36, 668],
    [50, 660],
    [70, 640],
  ]);
  const curY = kf(t, [
    [0, 330],
    [16, 250],
    [26, 186],
    [36, 214],
    [50, 300],
    [70, 320],
  ]);
  const click = kf(t, [
    [34, 0],
    [37, 1],
    [44, 0],
  ]);
  return (
    <div
      style={{
        width: 940,
        height: 578,
        borderRadius: 24,
        overflow: "hidden",
        background: "#ffffff",
        border: "1px solid rgba(255,255,255,0.35)",
        boxShadow: "0 40px 100px rgba(10,25,80,0.35), 0 12px 30px rgba(15,23,42,0.18)",
        display: "flex",
        flexDirection: "column",
        fontFamily: FONT_CN,
        boxSizing: "border-box",
      }}
    >
      {/* top bar */}
      <div
        style={{
          height: 46,
          flex: "0 0 auto",
          background: "#f7f9fe",
          borderBottom: "1px solid #e8eef9",
          display: "flex",
          alignItems: "center",
          gap: 12,
          padding: "0 18px",
        }}
      >
        <Dots />
        <span style={{ fontFamily: FONT_MONO, fontSize: 11, letterSpacing: "0.16em", color: "#5a6b85" }}>
          NEXUS · 模型电脑
        </span>
        <span style={{ flex: 1 }} />
        <span
          style={{
            display: "flex",
            alignItems: "center",
            gap: 7,
            padding: "4px 11px",
            borderRadius: 999,
            border: "1px solid rgba(37,99,235,0.3)",
            background: "rgba(37,99,235,0.07)",
            fontFamily: FONT_MONO,
            fontSize: 10.5,
            letterSpacing: "0.14em",
            color: "#1d4ed8",
          }}
        >
          <i
            style={{
              width: 6,
              height: 6,
              borderRadius: "50%",
              background: BLUE,
              display: "block",
              opacity: 0.6 + 0.4 * Math.sin(t / 3),
            }}
          />
          LIVE
        </span>
      </div>

      <div style={{ flex: 1, display: "flex", minHeight: 0 }}>
        {/* sidebar */}
        <div
          style={{
            width: 54,
            flex: "0 0 auto",
            background: "#f3f6fd",
            borderRight: "1px solid #e8eef9",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            padding: "12px 0",
            gap: 9,
            boxSizing: "border-box",
          }}
        >
          <LogoMark size={24} color="#0b1220" accent={BLUE} strokeWidth={9} />
          <div style={{ height: 4 }} />
          <NavIcon kind="chat" active />
          <NavIcon kind="folder" />
          <NavIcon kind="grid" />
        </div>

        {/* chat column */}
        <div
          style={{
            width: 240,
            flex: "0 0 auto",
            background: "#fbfcff",
            borderRight: "1px solid #e8eef9",
            padding: "14px 14px",
            boxSizing: "border-box",
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ fontSize: 13.5, fontWeight: 700, color: "#1b2a44" }}>新对话</span>
            <span
              style={{
                fontSize: 10,
                fontWeight: 600,
                color: "#1d4ed8",
                background: "rgba(37,99,235,0.08)",
                borderRadius: 6,
                padding: "3px 7px",
              }}
            >
              模型电脑
            </span>
          </div>
          <div
            style={{
              alignSelf: "flex-end",
              maxWidth: "92%",
              background: "#eaf1ff",
              border: "1px solid rgba(37,99,235,0.14)",
              borderRadius: "12px 12px 3px 12px",
              padding: "8px 10px",
              fontSize: 13.5,
              lineHeight: 1.55,
              color: "#16233b",
              ...rise(t, 2, 10, 8),
            }}
          >
            做个落地页，跑起来看看效果。
          </div>
          {tools.map((tool) => {
            const p = ramp(t, tool.at, tool.at + 8, easeOutExpo);
            const active = t >= tool.at && t < tool.at + 16;
            return (
              <div
                key={tool.name}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 7,
                  height: 32,
                  padding: "0 9px",
                  borderRadius: 9,
                  border: `1px solid ${active ? "rgba(37,99,235,0.45)" : "#e6ecf8"}`,
                  background: "#ffffff",
                  opacity: p,
                  transform: `translateY(${(1 - p) * 8}px)`,
                  boxSizing: "border-box",
                }}
              >
                <i
                  style={{
                    width: 6,
                    height: 6,
                    borderRadius: "50%",
                    background: active ? BLUE : "#9db8f5",
                    display: "block",
                    flex: "0 0 auto",
                    boxShadow: active ? "0 0 8px rgba(37,99,235,0.7)" : undefined,
                  }}
                />
                <span
                  style={{
                    fontFamily: FONT_MONO,
                    fontSize: 10.5,
                    color: active ? "#1d4ed8" : "#4d6080",
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  {tool.name}
                </span>
              </div>
            );
          })}
          <span style={{ flex: 1 }} />
          <div
            style={{
              fontFamily: FONT_MONO,
              fontSize: 9.5,
              letterSpacing: "0.08em",
              color: "#8795ad",
              lineHeight: 1.7,
            }}
          >
            独立工作区
            <br />
            关闭即清空
          </div>
        </div>

        {/* sandbox desktop */}
        <div
          style={{
            flex: 1,
            position: "relative",
            overflow: "hidden",
            background: "linear-gradient(160deg, #0d1730 0%, #0a1122 58%, #0c1636 100%)",
          }}
        >
          {/* faint desktop grid */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              backgroundImage:
                "linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)",
              backgroundSize: "40px 40px",
            }}
          />
          {/* desktop icons */}
          {[0, 1].map((i) => (
            <div
              key={i}
              style={{
                position: "absolute",
                left: 14,
                top: 16 + i * 56,
                width: 40,
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                gap: 4,
              }}
            >
              <span
                style={{
                  width: 26,
                  height: 26,
                  borderRadius: 7,
                  background: i === 0 ? "rgba(130,170,255,0.35)" : "rgba(255,255,255,0.18)",
                  border: "1px solid rgba(255,255,255,0.2)",
                  display: "block",
                }}
              />
              <span style={{ width: 24, height: 4, borderRadius: 2, background: "rgba(255,255,255,0.22)", display: "block" }} />
            </div>
          ))}

          {/* terminal window */}
          <div
            style={{
              position: "absolute",
              left: 70,
              top: 34,
              width: 336,
              height: 218,
              borderRadius: 12,
              overflow: "hidden",
              background: "#070d1d",
              border: "1px solid rgba(120,165,255,0.26)",
              boxShadow: "0 22px 50px rgba(0,0,0,0.5)",
            }}
          >
            <div
              style={{
                height: 26,
                background: "#0e1730",
                borderBottom: "1px solid rgba(120,165,255,0.16)",
                display: "flex",
                alignItems: "center",
                gap: 6,
                padding: "0 10px",
                fontFamily: FONT_MONO,
                fontSize: 9.5,
                color: "rgba(170,195,240,0.62)",
                letterSpacing: "0.08em",
              }}
            >
              <Dots muted />
              <span style={{ marginLeft: 4 }}>终端 — sandbox</span>
            </div>
            <div style={{ padding: "10px 13px", fontFamily: FONT_MONO, fontSize: 12.5, lineHeight: 1.78 }}>
              {termLines.map((l) => (
                <div key={l.text} style={{ color: l.color, ...rise(t, l.at, l.at + 5, 4) }}>
                  {l.text}
                </div>
              ))}
              <span
                style={{
                  display: "inline-block",
                  width: 7,
                  height: 13,
                  background: "#9dc0ff",
                  verticalAlign: "-2px",
                  opacity: Math.floor(t / 6) % 2 === 0 ? 0.9 : 0.15,
                }}
              />
            </div>
          </div>

          {/* browser preview window */}
          <div
            style={{
              position: "absolute",
              left: 440,
              top: 128,
              width: 258,
              height: 184,
              borderRadius: 12,
              overflow: "hidden",
              background: "#ffffff",
              border: "1px solid #dfe7f4",
              boxShadow: "0 24px 54px rgba(0,0,0,0.45)",
              opacity: browserIn,
              transform: `translateY(${(1 - browserIn) * 16}px) scale(${0.92 + 0.08 * browserIn})`,
              transformOrigin: "50% 50%",
            }}
          >
            <div
              style={{
                height: 24,
                background: "#f2f5fb",
                borderBottom: "1px solid #e6ecf8",
                display: "flex",
                alignItems: "center",
                gap: 6,
                padding: "0 9px",
              }}
            >
              <Dots muted />
              <span
                style={{
                  flex: 1,
                  marginLeft: 5,
                  fontFamily: FONT_MONO,
                  fontSize: 8.5,
                  color: "#7a89a2",
                  background: "#ffffff",
                  borderRadius: 5,
                  padding: "2px 7px",
                  border: "1px solid #e6ecf8",
                }}
              >
                localhost:5173
              </span>
            </div>
            <div style={{ padding: "16px 16px 0", position: "relative", height: 160 }}>
              <div
                style={{
                  position: "absolute",
                  right: -30,
                  top: -30,
                  width: 130,
                  height: 130,
                  borderRadius: "50%",
                  background: "radial-gradient(circle, rgba(37,99,235,0.16), rgba(37,99,235,0) 70%)",
                }}
              />
              <div style={{ fontFamily: FONT_EN, fontWeight: 800, fontSize: 21, color: "#0b1220", letterSpacing: "-0.02em" }}>
                Hello, Nexus.
              </div>
              <div style={{ marginTop: 6, fontSize: 10.5, color: "#6b7b95", lineHeight: 1.5 }}>
                一句话，把落地页做出来。
              </div>
              <div
                style={{
                  marginTop: 12,
                  width: 76,
                  height: 22,
                  borderRadius: 7,
                  background: "linear-gradient(135deg,#2563eb,#5b8cff)",
                  color: "#fff",
                  fontSize: 9,
                  fontWeight: 600,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                开始使用
              </div>
              <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
                {[0, 1, 2].map((i) => (
                  <div
                    key={i}
                    style={{
                      flex: 1,
                      height: 34,
                      borderRadius: 7,
                      background: i === 1 ? "#eef4ff" : "#f6f8fd",
                      border: "1px solid #e8eef9",
                    }}
                  />
                ))}
              </div>
            </div>
          </div>

          {/* model cursor */}
          <div
            style={{
              position: "absolute",
              left: curX,
              top: curY,
              width: 0,
              height: 0,
            }}
          >
            <div
              style={{
                position: "absolute",
                left: -5,
                top: -5,
                width: 10,
                height: 10,
                borderRadius: "50%",
                background: "#2563eb",
                border: "2px solid #ffffff",
                boxShadow: "0 0 0 5px rgba(37,99,235,0.25), 0 0 18px rgba(37,99,235,0.8)",
                boxSizing: "content-box",
              }}
            />
            {click > 0.01 && (
              <div
                style={{
                  position: "absolute",
                  left: -11 - 18 * click,
                  top: -11 - 18 * click,
                  width: 22 + 36 * click,
                  height: 22 + 36 * click,
                  borderRadius: "50%",
                  border: `2px solid rgba(120,170,255,${0.75 * (1 - click)})`,
                }}
              />
            )}
          </div>

          {/* sandbox status strip */}
          <div
            style={{
              position: "absolute",
              left: 0,
              right: 0,
              bottom: 0,
              height: 30,
              background: "rgba(8,14,30,0.86)",
              borderTop: "1px solid rgba(120,165,255,0.2)",
              display: "flex",
              alignItems: "center",
              gap: 12,
              padding: "0 14px",
              fontFamily: FONT_MONO,
              fontSize: 10.5,
              letterSpacing: "0.08em",
              color: "#9db4d8",
              whiteSpace: "nowrap",
            }}
          >
            <span style={{ display: "flex", alignItems: "center", gap: 6, color: "#cfe1ff" }}>
              <i style={{ width: 5, height: 5, borderRadius: "50%", background: "#fff", display: "block" }} />
              模型电脑 · 一次性工作区
            </span>
            <span style={{ flex: 1 }} />
            <span>断网</span>
            <span>剪贴板关</span>
            <span>关闭即清空</span>
          </div>
        </div>
      </div>
    </div>
  );
};

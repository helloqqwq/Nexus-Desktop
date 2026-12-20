import React from "react";
import { Img, staticFile } from "remotion";
import { FONT, GR } from "./theme";
import { Grad } from "./fx";
import {
  CameraAppIcon,
  ChromeIcon,
  DocsIcon,
  DriveIcon,
  GeminiAppIcon,
  GmailIcon,
  GoogleG,
  MapsIcon,
  MeetIcon,
  MessagesAppIcon,
  PhoneAppIcon,
  PhotosIcon,
  SheetsIcon,
  SlidesIcon,
  Star4,
  YoutubeIcon,
  uiText,
} from "./bits";

/* ------------------------------------------------------------------ */
/* Small shared bits                                                    */
/* ------------------------------------------------------------------ */
export const Hamburger: React.FC<{ color?: string; size?: number }> = ({
  color = "#5f6368",
  size = 13,
}) => (
  <div style={{ display: "flex", flexDirection: "column", gap: 3, width: size }}>
    {[0, 1, 2].map((i) => (
      <div key={i} style={{ height: 1.6, width: size, background: color, borderRadius: 1 }} />
    ))}
  </div>
);

export const PlusBadge: React.FC<{ size?: number; bg?: string; fg?: string }> = ({
  size = 30,
  bg = "#f1f1f8",
  fg = "#45474d",
}) => (
  <div
    style={{
      width: size,
      height: size,
      borderRadius: size / 2,
      background: bg,
      color: fg,
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      fontSize: size * 0.62,
      fontWeight: 300,
      lineHeight: 1,
    }}
  >
    +
  </div>
);

const MicIcon: React.FC<{ size?: number; color?: string }> = ({ size = 8, color = "#5f6368" }) => (
  <svg width={size} height={size} viewBox="0 0 16 16" style={{ display: "block" }}>
    <rect x="5.6" y="1.6" width="4.8" height="7.4" rx="2.4" fill={color} />
    <path d="M3.6 7.6 A4.4 4.4 0 0 0 12.4 7.6" fill="none" stroke={color} strokeWidth="1.4" strokeLinecap="round" />
    <path d="M8 12 V14.2" stroke={color} strokeWidth="1.4" strokeLinecap="round" />
  </svg>
);

/* ------------------------------------------------------------------ */
/* Light app window — "Hello, Lisa." home (used in S4)                  */
/* ------------------------------------------------------------------ */
const HOME_CARDS: { text: string; color: string }[] = [
  { text: "Help me find the best hiking trail near LA", color: "#e8503a" },
  { text: "Brainstorm names for an eco-friendly candle shop", color: "#2e9e63" },
  { text: "Write a short story about a cat exploring the cosmos", color: "#7c5cff" },
  { text: "Help me write HTML, CSS, and JS", color: "#3b82f6" },
];

export const GeminiHomeWindow: React.FC<{ style?: React.CSSProperties }> = ({ style }) => (
  <div
    style={{
      width: 760,
      height: 496,
      background: "#fff",
      borderRadius: 18,
      boxShadow: "0 34px 90px rgba(80,60,140,0.22), 0 6px 18px rgba(40,30,80,0.08)",
      position: "relative",
      overflow: "hidden",
      fontFamily: FONT,
      ...style,
    }}
  >
    <div
      style={{
        position: "absolute",
        left: 0,
        top: 0,
        bottom: 0,
        width: 48,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        paddingTop: 18,
        gap: 20,
      }}
    >
      <Hamburger />
      <PlusBadge />
    </div>
    {/* 侧栏底部三点 */}
    <div style={{ position: "absolute", left: 17, top: 432, display: "flex", flexDirection: "column", gap: 8 }}>
      {[0, 1, 2].map((k) => (
        <span key={k} style={{ width: 12, height: 12, borderRadius: 6, border: "1.6px solid #a7abb4" }} />
      ))}
    </div>
    <div style={{ position: "absolute", left: 62, top: 16, display: "flex", alignItems: "center", gap: 4, ...uiText(12, "#5f6368", 500) }}>
      Gemini <span style={{ fontSize: 8 }}>▾</span>
    </div>
    <div style={{ position: "absolute", left: 62, top: 88, lineHeight: 1.1 }}>
      <Grad gradient="linear-gradient(90deg,#4285f4 0%,#9b72cb 55%,#d96570 100%)" size="100% 100%" pos={0} style={{ fontSize: 42, fontWeight: 500, letterSpacing: "-0.02em" }}>
        Hello, Lisa.
      </Grad>
    </div>
    <div style={{ position: "absolute", left: 62, top: 146, fontSize: 30, color: "#a9adb4", fontWeight: 400, letterSpacing: "-0.01em" }}>
      How can I help you today?
    </div>
    <div style={{ position: "absolute", left: 62, top: 250, display: "flex", gap: 10 }}>
      {HOME_CARDS.map((c, i) => (
        <div
          key={i}
          style={{
            width: 122,
            height: 88,
            borderRadius: 12,
            background: "#f3f2fb",
            padding: "10px 10px 8px",
            boxSizing: "border-box",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
          }}
        >
          <span style={{ fontSize: 8.4, lineHeight: 1.3, color: "#3c4043", fontWeight: 500 }}>{c.text}</span>
          <span
            style={{
              width: 14,
              height: 14,
              borderRadius: 4,
              background: c.color,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <span style={{ width: 5, height: 5, borderRadius: 3, background: "rgba(255,255,255,0.85)" }} />
          </span>
        </div>
      ))}
    </div>
    <div
      style={{
        position: "absolute",
        left: 62,
        right: 24,
        top: 428,
        height: 38,
        borderRadius: 19,
        background: "#f1f2f8",
        display: "flex",
        alignItems: "center",
        paddingLeft: 16,
      }}
    >
      <span style={uiText(9.5, "#9aa0a6")}>Ask Gemini</span>
    </div>
    <div style={{ position: "absolute", left: 62, top: 472, ...uiText(6.6, "#9aa0a6", 400) }}>
      Gemini can make mistakes, so double-check it. Sequences shortened and simulated.
    </div>
  </div>
);

/* ------------------------------------------------------------------ */
/* Light window with the model dropdown open (used in S6)               */
/* ------------------------------------------------------------------ */
export const GeminiDropdownWindow: React.FC<{ style?: React.CSSProperties }> = ({ style }) => (
  <div
    style={{
      width: 680,
      height: 430,
      borderRadius: 22,
      padding: 1.25,
      boxSizing: "border-box",
      background: "linear-gradient(115deg,#ff6f9e 0%,#d868c0 22%,#9a70e8 48%,#6f8cff 74%,#8fc6ff 100%)",
      boxShadow: "0 30px 80px rgba(80,60,140,0.22), 0 0 46px rgba(150,110,240,0.28)",
      position: "relative",
      fontFamily: FONT,
      ...style,
    }}
  >
    <div style={{ position: "relative", width: "100%", height: "100%", borderRadius: 20.8, background: "#f8f9fd", overflow: "hidden" }}>
      {/* 侧栏 */}
      <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: 70, background: "#eef0f8" }}>
        {/* 汉堡 */}
        <div style={{ position: "absolute", left: 24.5, top: 29, display: "flex", flexDirection: "column", gap: 4.2 }}>
          {[0, 1, 2].map((i) => (
            <div key={i} style={{ width: 20, height: 1.8, borderRadius: 1, background: "#7b7f89" }} />
          ))}
        </div>
        {/* 加号圆钮 */}
        <div
          style={{
            position: "absolute",
            left: 12,
            top: 106.5,
            width: 42,
            height: 42,
            borderRadius: 21,
            background: "#e2e7f4",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 25,
            fontWeight: 300,
            color: "#4d5159",
            lineHeight: 1,
          }}
        >
          +
        </div>
      </div>
      {/* 标题 Gemini ▾ */}
      <div style={{ position: "absolute", left: 99, top: 25, display: "flex", alignItems: "center", fontSize: 20.5, fontWeight: 400, letterSpacing: "-0.01em", color: "#6f737b", lineHeight: 1, whiteSpace: "nowrap" }}>
        Gemini
        <svg width="11" height="7" viewBox="0 0 11 7" style={{ marginLeft: 7, display: "block" }}>
          <path d="M1 1 L5.5 6 L10 1 Z" fill="#7b7f89" />
        </svg>
      </div>
      {/* 下拉面板 */}
      <div
        style={{
          position: "absolute",
          left: 93,
          top: 55,
          width: 282,
          height: 110,
          borderRadius: 11,
          background: "#e9ebf7",
          boxShadow: "0 8px 22px rgba(110,120,190,0.26), 0 0 30px rgba(130,130,230,0.20)",
        }}
      >
        <svg width="0" height="0" style={{ position: "absolute" }}>
          <defs>
            <linearGradient id="ddStarBlue" x1="0%" y1="0%" x2="20%" y2="100%">
              <stop offset="0%" stopColor="#4a8df5" />
              <stop offset="100%" stopColor="#9b5bf0" />
            </linearGradient>
            <linearGradient id="ddStarPurp" x1="0%" y1="0%" x2="20%" y2="100%">
              <stop offset="0%" stopColor="#6f5cf0" />
              <stop offset="100%" stopColor="#b25be0" />
            </linearGradient>
          </defs>
        </svg>
        {/* 行 1：Gemini(选中) */}
        <svg width="18" height="18" viewBox="0 0 18 18" style={{ position: "absolute", left: 20, top: 18.5, display: "block" }}>
          <path d="M9 0.8 C9.6 5.1 12.9 8.4 17.2 9 C12.9 9.6 9.6 12.9 9 17.2 C8.4 12.9 5.1 9.6 0.8 9 C5.1 8.4 8.4 5.1 9 0.8 Z" fill="url(#ddStarBlue)" />
        </svg>
        <div style={{ position: "absolute", left: 54, top: 19.5, fontSize: 15.5, fontWeight: 500, letterSpacing: "-0.005em", color: "#23262c", lineHeight: 1 }}>Gemini</div>
        <svg width="19" height="19" viewBox="0 0 19 19" style={{ position: "absolute", left: 240.5, top: 18, display: "block" }}>
          <circle cx="9.5" cy="9.5" r="8.1" fill="none" stroke="#3a3e45" strokeWidth="1.6" />
          <path d="M5.6 9.7 L8.3 12.4 L13.5 6.8" fill="none" stroke="#3a3e45" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        {/* 行 2：Gemini Advanced */}
        <svg width="18" height="18" viewBox="0 0 18 18" style={{ position: "absolute", left: 20, top: 69.5, display: "block" }}>
          <path d="M9 0.8 C9.6 5.1 12.9 8.4 17.2 9 C12.9 9.6 9.6 12.9 9 17.2 C8.4 12.9 5.1 9.6 0.8 9 C5.1 8.4 8.4 5.1 9 0.8 Z" fill="url(#ddStarPurp)" />
        </svg>
        <div style={{ position: "absolute", left: 54, top: 70.5, fontSize: 15.5, fontWeight: 400, letterSpacing: "-0.005em", color: "#8a8f98", lineHeight: 1, whiteSpace: "nowrap" }}>Gemini Advanced</div>
        <div
          style={{
            position: "absolute",
            left: 183,
            top: 64.5,
            width: 95,
            height: 28,
            borderRadius: 7,
            background: "#f1f2f9",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 15,
            fontWeight: 400,
            color: "#6d727b",
            lineHeight: 1,
          }}
        >
          Upgrade
        </div>
      </div>
    </div>
  </div>
);

/* ------------------------------------------------------------------ */
/* Dark laptop UI — "Hello, Lisa." dark home (S6 end → S7 start)        */
/* ------------------------------------------------------------------ */
const DARK_CARDS = [
  "Walk me through solving a problem",
  "Help me write HTML, CSS, and JS",
  "Generate a set of fantastical images",
  "Role play as a character from a novel",
];

export const DarkLaptopUI: React.FC<{
  glowPos?: number;
  style?: React.CSSProperties;
}> = ({ glowPos = 0, style }) => (
  <div
    style={{
      width: 740,
      height: 460,
      borderRadius: 15,
      padding: 1.3,
      boxSizing: "border-box",
      background: `linear-gradient(125deg, #4a4c88 0%, #734ea2 30%, #9c467c 58%, #4a4c88 100%)`,
      backgroundSize: "260% 100%",
      backgroundPosition: `${glowPos}% 50%`,
      boxShadow: "0 0 70px rgba(150,90,255,0.24), 0 30px 80px rgba(0,0,0,0.55)",
      ...style,
    }}
  >
    <div
      style={{
        width: "100%",
        height: "100%",
        borderRadius: 13.9,
        background: "#191822",
        position: "relative",
        overflow: "hidden",
        fontFamily: FONT,
      }}
    >
      {/* sidebar */}
      <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: 42, display: "flex", flexDirection: "column", alignItems: "center", paddingTop: 14, gap: 16 }}>
        <Hamburger color="#8a8d93" size={11} />
        <PlusBadge size={22} bg="rgba(255,255,255,0.07)" fg="#c9ccd2" />
        <div style={{ flex: 1 }} />
        <div style={{ fontSize: 11, color: "#7a7d84", marginBottom: 10 }}>?</div>
        <div style={{ width: 12, height: 12, borderRadius: 6, border: "1.4px solid #7a7d84", marginBottom: 8 }} />
        <div style={{ width: 12, height: 12, borderRadius: 3, border: "1.4px solid #7a7d84", marginBottom: 14 }} />
      </div>
      {/* header */}
      <div style={{ position: "absolute", left: 46, top: 12, display: "flex", alignItems: "center", gap: 3, fontSize: 11.5, fontWeight: 500 }}>
        <span style={{ color: "#f1f1f3" }}>Gemini</span>
        <Grad gradient="linear-gradient(90deg,#5b8cff,#b06bff,#ff7aa8)" size="130% 100%" pos={glowPos} style={{ fontSize: 11.5, fontWeight: 500 }}>
          Advanced
        </Grad>
        <span style={{ color: "#9a9da4", fontSize: 7, marginLeft: 2 }}>▾</span>
      </div>
      {/* avatar */}
      <div
        style={{
          position: "absolute",
          right: 18,
          top: 12,
          width: 20,
          height: 20,
          borderRadius: 10,
          background: "linear-gradient(135deg,#f4a3c0,#c778e8)",
        }}
      />
      <div style={{ position: "absolute", left: 176, top: 92, lineHeight: 1.08 }}>
        <Grad gradient="linear-gradient(95deg,#4f8bff 0%,#9b6cf5 50%,#d965a8 100%)" size="100% 100%" style={{ fontSize: 27, fontWeight: 500, letterSpacing: "-0.02em" }}>
          Hello, Lisa.
        </Grad>
      </div>
      <div style={{ position: "absolute", left: 176, top: 126, fontSize: 25, color: "#66686d", fontWeight: 400, letterSpacing: "-0.01em" }}>
        How can I help you today?
      </div>
      {/* prompt cards */}
      <div style={{ position: "absolute", left: 176, top: 200, display: "flex", gap: 5 }}>
        {DARK_CARDS.map((t, i) => (
          <div
            key={i}
            style={{
              width: 70,
              height: 138,
              borderRadius: 9,
              background: "#211f2c",
              border: "1px solid rgba(255,255,255,0.06)",
              padding: "7px 6px 6px",
              boxSizing: "border-box",
              display: "flex",
              flexDirection: "column",
              gap: 4,
            }}
          >
            <span style={{ fontSize: 6.6, lineHeight: 1.24, color: "#e4e6ea", fontWeight: 500 }}>{t}</span>
            {i === 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 3.4 }}>
                {["Help me learn the scientific method", "Can you explain how AI works?", "Improve my photography skills", "How to make a personal budget?"].map((s) => (
                  <div key={s} style={{ fontSize: 4.6, color: "#9aa0a6", lineHeight: 1.24 }}>{s}</div>
                ))}
              </div>
            ) : null}
            {i === 1 ? (
              <div style={{ fontFamily: "monospace", fontSize: 4.2, lineHeight: 1.4, color: "#8b93a8", whiteSpace: "pre" }}>
                {`<!DOCTYPE html>\n<html>\n<body>\n<h1>Hello!</h1>\n<script>\n</script>`}
              </div>
            ) : null}
            {i === 2 ? (
              <div style={{ display: "flex", gap: 3, marginTop: 2 }}>
                <div style={{ width: 27, height: 27, borderRadius: 6, overflow: "hidden" }}>
                  <Img src={staticFile("gemini/fantasy.jpg")} style={{ width: "200%", height: "100%", objectFit: "cover", objectPosition: "left center" }} />
                </div>
                <div style={{ width: 27, height: 27, borderRadius: 6, overflow: "hidden" }}>
                  <Img src={staticFile("gemini/fantasy.jpg")} style={{ width: "200%", height: "100%", objectFit: "cover", objectPosition: "right center", marginLeft: "100%" }} />
                </div>
              </div>
            ) : null}
            {i === 3 ? (
              <div style={{ fontSize: 4.4, lineHeight: 1.45, color: "#a8acb3" }}>
                Goodness, what a delightful day! The sun finally beams upon us - I should say it's an exceptional day for a walk in the countryside, wouldn't you agree? Though I'm not certain what...
              </div>
            ) : null}
          </div>
        ))}
      </div>
      {/* input */}
      <div
        style={{
          position: "absolute",
          left: 176,
          top: 392,
          width: 436,
          height: 28,
          borderRadius: 14,
          background: "#211f2c",
          display: "flex",
          alignItems: "center",
          paddingLeft: 14,
          paddingRight: 12,
          justifyContent: "space-between",
          boxSizing: "border-box",
        }}
      >
        <span style={{ fontSize: 7.6, color: "#7b7e84" }}>Enter a prompt here</span>
        <MicIcon size={9} color="#8a8d93" />
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 10, textAlign: "center", fontSize: 4.6, color: "#7f8288" }}>
        Gemini may display inaccurate info, including about people, so double-check its responses.
      </div>
    </div>
  </div>
);

/* ------------------------------------------------------------------ */
/* Phone shell (design size 250x520)                                    */
/* ------------------------------------------------------------------ */
export const PhoneFrame: React.FC<{
  children: React.ReactNode;
  style?: React.CSSProperties;
  punchHole?: boolean;
  screenBg?: string;
}> = ({ children, style, punchHole = true, screenBg = "#fff" }) => (
  <div
    style={{
      width: 250,
      height: 520,
      borderRadius: 38,
      background: "#0d0d0f",
      border: "2px solid #303136",
      boxSizing: "border-box",
      padding: 6,
      boxShadow: "0 40px 90px rgba(40,30,90,0.30)",
      ...style,
    }}
  >
    <div
      style={{
        width: "100%",
        height: "100%",
        borderRadius: 31,
        overflow: "hidden",
        background: screenBg,
        position: "relative",
        fontFamily: FONT,
      }}
    >
      {children}
      {punchHole ? (
        <div
          style={{
            position: "absolute",
            top: 8,
            left: "50%",
            marginLeft: -4,
            width: 8,
            height: 8,
            borderRadius: 4,
            background: "#0b0b0d",
            zIndex: 30,
          }}
        />
      ) : null}
    </div>
  </div>
);

const PhoneStatusBar: React.FC<{ light?: boolean }> = ({ light }) => (
  <div
    style={{
      position: "absolute",
      left: 0,
      right: 0,
      top: 12,
      height: 12,
      display: "flex",
      alignItems: "center",
      justifyContent: "space-between",
      padding: "0 14px 0 20px",
      color: light ? "#1f1f1f" : "#ffffff",
      fontSize: 7,
      fontWeight: 600,
      zIndex: 10,
      boxSizing: "border-box",
    }}
  >
    <span>9:30</span>
    <span style={{ display: "flex", alignItems: "center", gap: 3, fontSize: 6.4 }}>
      5G
      <span style={{ display: "inline-flex", gap: 1.4, alignItems: "flex-end", height: 7 }}>
        <i style={{ width: 1.6, height: 3, background: "currentColor", borderRadius: 1 }} />
        <i style={{ width: 1.6, height: 4.5, background: "currentColor", borderRadius: 1 }} />
        <i style={{ width: 1.6, height: 6, background: "currentColor", borderRadius: 1 }} />
        <i style={{ width: 1.6, height: 7, background: "currentColor", borderRadius: 1 }} />
      </span>
      <span style={{ width: 10, height: 5, borderRadius: 1.5, border: "1px solid currentColor", display: "inline-block", position: "relative", marginLeft: 1 }}>
        <i style={{ position: "absolute", left: 0.8, top: 0.8, bottom: 0.8, width: 5.5, background: "currentColor", borderRadius: 0.6 }} />
      </span>
    </span>
  </div>
);

const Avatar: React.FC<{ size?: number }> = ({ size = 18 }) => (
  <div
    style={{
      width: size,
      height: size,
      borderRadius: size / 2,
      background: "linear-gradient(135deg,#f6c3b5 0%,#e58fb3 55%,#b977e8 100%)",
      overflow: "hidden",
      position: "relative",
      flexShrink: 0,
    }}
  >
    <div style={{ position: "absolute", left: "50%", top: "26%", width: "34%", height: "34%", marginLeft: "-17%", borderRadius: "50%", background: "rgba(255,255,255,0.85)" }} />
    <div style={{ position: "absolute", left: "50%", top: "62%", width: "62%", height: "46%", marginLeft: "-31%", borderRadius: "50% 50% 0 0", background: "rgba(255,255,255,0.7)" }} />
  </div>
);

const Keyboard: React.FC<{ style?: React.CSSProperties }> = ({ style }) => {
  const rows = [
    ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
    ["a", "s", "d", "f", "g", "h", "j", "k", "l"],
    ["⇧", "z", "x", "c", "v", "b", "n", "m", "⌫"],
  ];
  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        bottom: 0,
        height: 158,
        background: "#d9dbe2",
        padding: "4px 4px 0",
        boxSizing: "border-box",
        zIndex: 20,
        ...style,
      }}
    >
      <div style={{ height: 24, display: "flex", alignItems: "center", justifyContent: "space-around", fontSize: 8, color: "#5f6368", padding: "0 26px" }}>
        <span>G</span>
        <span>☺</span>
        <span>🎤</span>
      </div>
      {rows.map((row, r) => (
        <div key={r} style={{ display: "flex", justifyContent: "center", gap: 3, marginBottom: 5 }}>
          {row.map((k) => (
            <div
              key={k}
              style={{
                width: r === 1 && k === "l" ? 21 : 20,
                height: 28,
                borderRadius: 4.5,
                background: k === "⇧" || k === "⌫" ? "#c3c6cf" : "#fbfbfd",
                boxShadow: "0 1px 1px rgba(0,0,0,0.18)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 9.5,
                color: "#2b2c30",
              }}
            >
              {k}
            </div>
          ))}
        </div>
      ))}
      <div style={{ display: "flex", justifyContent: "center", gap: 3 }}>
        <div style={{ width: 34, height: 27, borderRadius: 4.5, background: "#c3c6cf", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 7 }}>?123</div>
        <div style={{ width: 24, height: 27, borderRadius: 4.5, background: "#fbfbfd", boxShadow: "0 1px 1px rgba(0,0,0,0.18)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 8 }}>☺</div>
        <div style={{ width: 108, height: 27, borderRadius: 4.5, background: "#fbfbfd", boxShadow: "0 1px 1px rgba(0,0,0,0.18)" }} />
        <div style={{ width: 36, height: 27, borderRadius: 4.5, background: "#4285f4", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 8, color: "#fff" }}>➤</div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Phone screens                                                        */
/* ------------------------------------------------------------------ */
export const PhoneHomeScreen: React.FC = () => (
  <div style={{ position: "absolute", inset: 0, background: "linear-gradient(180deg,#9aa0ab 0%,#c3c0b9 32%,#d9d2c5 58%,#b5ab9d 100%)" }}>
    {/* sun glow */}
    <div style={{ position: "absolute", left: -30, top: 30, width: 150, height: 150, borderRadius: "50%", background: "radial-gradient(circle, rgba(255,248,225,0.85) 0%, rgba(255,248,225,0) 70%)" }} />
    {/* tree silhouette */}
    <svg width="236" height="506" viewBox="0 0 236 506" style={{ position: "absolute", inset: 0 }}>
      <path d="M118 506 C114 420 106 330 112 240 C116 170 108 110 98 60" fill="none" stroke="#4a423b" strokeWidth="13" strokeLinecap="round" />
      <path d="M112 300 C90 282 70 260 52 230" fill="none" stroke="#4a423b" strokeWidth="7" strokeLinecap="round" />
      <path d="M114 240 C140 220 160 190 176 156" fill="none" stroke="#4a423b" strokeWidth="7" strokeLinecap="round" />
      <path d="M104 150 C82 132 66 110 54 84" fill="none" stroke="#4a423b" strokeWidth="5.5" strokeLinecap="round" />
      <path d="M120 400 C148 384 170 360 190 330" fill="none" stroke="#4a423b" strokeWidth="6" strokeLinecap="round" />
      <ellipse cx="96" cy="70" rx="90" ry="62" fill="#5b5a52" opacity="0.55" />
      <ellipse cx="170" cy="150" rx="66" ry="46" fill="#5b5a52" opacity="0.4" />
      <ellipse cx="56" cy="180" rx="56" ry="38" fill="#5b5a52" opacity="0.32" />
    </svg>
    <PhoneStatusBar />
    {/* weather widget */}
    <div style={{ position: "absolute", left: 22, top: 84 }}>
      <div style={{ fontSize: 46, fontWeight: 500, lineHeight: 1, letterSpacing: "-0.03em" }}>
        <Grad gradient="linear-gradient(120deg,#ffd36e 0%,#ff9d6c 45%,#f06a8e 100%)" size="100% 100%">
          68°
        </Grad>
      </div>
      <div style={{ marginTop: 4, fontSize: 7.5, color: "rgba(255,255,255,0.92)", fontWeight: 500 }}>Sunny · H:72° L:54°</div>
    </div>
    {/* dock */}
    <div style={{ position: "absolute", left: 14, right: 14, top: 366, display: "flex", justifyContent: "space-between" }}>
      <PhoneAppIcon size={36} />
      <MessagesAppIcon size={36} />
      <GeminiAppIcon size={36} />
      <CameraAppIcon size={36} />
      <PhotosIcon size={36} />
    </div>
    {/* search pill */}
    <div
      style={{
        position: "absolute",
        left: 38,
        top: 426,
        width: 160,
        height: 28,
        borderRadius: 14,
        background: "rgba(255,255,255,0.88)",
        display: "flex",
        alignItems: "center",
        paddingLeft: 10,
        gap: 6,
        boxSizing: "border-box",
      }}
    >
      <GoogleG size={11} />
      <span style={{ fontSize: 7.4, color: "#5f6368", flex: 1 }}>Search</span>
      <MicIcon size={9} color="#5f6368" />
    </div>
    <div style={{ position: "absolute", left: "50%", marginLeft: -32, bottom: 7, width: 64, height: 3, borderRadius: 2, background: "rgba(255,255,255,0.7)" }} />
  </div>
);

export const PhoneHiScreen: React.FC = () => (
  <div style={{ position: "absolute", inset: 0, background: "#ffffff" }}>
    <PhoneStatusBar light />
    <div style={{ position: "absolute", right: 14, top: 32 }}>
      <Avatar size={18} />
    </div>
    <div style={{ position: "absolute", left: 0, right: 0, top: 54, textAlign: "center", fontSize: 7.4, fontWeight: 500, color: "#1c1d20", letterSpacing: "-0.005em" }}>
      Designed to <Grad gradient={GR.gemini} pos={20} style={{ fontWeight: 500 }}>supercharge</Grad> your ideas
    </div>
    <div style={{ position: "absolute", left: 13, right: 11, top: 78, fontSize: 19.5, fontWeight: 500, lineHeight: 1.2, letterSpacing: "-0.012em", color: "#1b1c1f" }}>
      Hi I'm <Grad gradient={GR.geminiSoft} size="100% 100%">Gemini</Grad>,<br />
      an experimental<br />
      AI assistant on<br />
      your phone.
    </div>
    <div style={{ position: "absolute", left: 13, right: 11, top: 200, fontSize: 11.6, fontWeight: 500, lineHeight: 1.34, letterSpacing: "-0.008em", color: "#1b1c1f" }}>
      I can help you write, plan,<br />
      learn, and more.
    </div>
  </div>
);

export const PhoneGoodMorningScreen: React.FC<{ keyboard?: boolean }> = ({ keyboard }) => (
  <div style={{ position: "absolute", inset: 0, background: "#f8f7fc" }}>
    <PhoneStatusBar light />
    <div style={{ position: "absolute", left: 18, top: 118, fontSize: 25, fontWeight: 500, letterSpacing: "-0.02em", lineHeight: 1 }}>
      <Grad gradient="linear-gradient(90deg,#4285f4 0%,#9b72cb 55%,#d96570 100%)" size="100% 100%">
        Good morning
      </Grad>
    </div>
    <div style={{ position: "absolute", left: 16, right: 16, top: 162, display: "flex", gap: 6 }}>
      {[
        { t: "Find videos of how to quickly get grape juice out of a wine rug", Icon: YoutubeIcon },
        { t: "How long will it take to walk from Times Square to Central Park?", Icon: MapsIcon },
      ].map((c, i) => (
        <div key={i} style={{ flex: 1, height: 80, background: "#fff", borderRadius: 12, boxShadow: "0 1px 4px rgba(40,30,80,0.08)", padding: "8px 8px 6px", boxSizing: "border-box", display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
          <span style={{ fontSize: 6.8, lineHeight: 1.32, color: "#3c4043", fontWeight: 500 }}>{c.t}</span>
          <c.Icon size={15} />
        </div>
      ))}
    </div>
    <div style={{ position: "absolute", left: 18, right: 18, top: 262, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
      <span style={{ fontSize: 8, color: "#5f6368", fontWeight: 500 }}>Chats</span>
      <span style={{ fontSize: 9, color: "#80868b" }}>›</span>
    </div>
    {["Incorporating plant-based options in diet", "Summer spring break trip itinerary", "Tips for a rainy day at home"].map((t, i) => (
      <div key={t} style={{ position: "absolute", left: 20, right: 18, top: 282 + i * 24, display: "flex", alignItems: "center", gap: 7 }}>
        <span style={{ width: 9, height: 9, borderRadius: 5, border: "1.2px solid #b8bcc4", flexShrink: 0 }} />
        <span style={{ fontSize: 7.2, color: "#7c818a", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{t}</span>
      </div>
    ))}
    {/* input */}
    <div style={{ position: "absolute", left: 14, right: 14, bottom: keyboard ? 164 : 24, height: 36, borderRadius: 18, background: "#eceef5", display: "flex", alignItems: "center", paddingLeft: 12, paddingRight: 4, boxSizing: "border-box" }}>
      <span style={{ flex: 1, fontSize: 7.4, color: "#8a8f98" }}>Type, talk, or share a photo</span>
      <div style={{ width: 58, height: 28, borderRadius: 14, background: "#d3e0fb", display: "flex", alignItems: "center", justifyContent: "space-around", padding: "0 6px", boxSizing: "border-box" }}>
        <MicIcon size={10} color="#3b4a66" />
        <svg width="12" height="12" viewBox="0 0 16 16" style={{ display: "block" }}>
          <rect x="1.5" y="4" width="13" height="9" rx="2.4" fill="none" stroke="#3b4a66" strokeWidth="1.4" />
          <circle cx="8" cy="8.5" r="2.6" fill="none" stroke="#3b4a66" strokeWidth="1.4" />
          <path d="M5.5 4 L6.5 2.4 H9.5 L10.5 4" fill="none" stroke="#3b4a66" strokeWidth="1.4" strokeLinejoin="round" />
        </svg>
      </div>
    </div>
    {keyboard ? <Keyboard /> : null}
  </div>
);

export const PhoneCameraScreen: React.FC<{ press?: number }> = ({ press = 0 }) => (
  <div style={{ position: "absolute", inset: 0, background: "#0b0b0c" }}>
    <div style={{ position: "absolute", left: 0, right: 0, top: 24, bottom: 132, overflow: "hidden" }}>
      <Img src={staticFile("gemini/dog.jpg")} style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: "50% 42%" }} />
    </div>
    {/* top controls */}
    <div style={{ position: "absolute", left: 14, top: 32, color: "#fff", fontSize: 16, lineHeight: 1 }}>‹</div>
    <svg width="14" height="14" viewBox="0 0 16 16" style={{ position: "absolute", right: 14, top: 36 }}>
      <path d="M9 2 L4.6 9.2 H8 L7 14 L11.4 6.8 H8 Z" fill="#fff" />
      <path d="M3 13.6 L13 2.4" stroke="#0b0b0c" strokeWidth="2.2" />
      <path d="M3 13.6 L13 2.4" stroke="#fff" strokeWidth="1.2" />
    </svg>
    {/* zoom pills */}
    <div style={{ position: "absolute", left: 0, right: 0, top: 330, display: "flex", justifyContent: "center", gap: 6 }}>
      {["0.5", "1x", "3"].map((z) => (
        <div
          key={z}
          style={{
            minWidth: 32,
            height: 19,
            borderRadius: 10,
            background: z === "1x" ? "#ffffff" : "rgba(30,30,32,0.62)",
            color: z === "1x" ? "#17181b" : "#ffffff",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 7,
            fontWeight: 600,
            padding: "0 6px",
          }}
        >
          {z}
        </div>
      ))}
    </div>
    <div style={{ position: "absolute", left: 0, right: 0, top: 362, textAlign: "center", fontSize: 7.4, color: "#ffffff", fontWeight: 500 }}>
      Add an image to your prompt
    </div>
    {/* shutter row */}
    <div style={{ position: "absolute", left: 0, right: 0, top: 394, display: "flex", alignItems: "center", justifyContent: "center", gap: 26 }}>
      <div style={{ width: 34, height: 34, borderRadius: 17, background: "#2a2b2f", display: "flex", alignItems: "center", justifyContent: "center" }}>
        <div style={{ width: 16, height: 16, borderRadius: 4, overflow: "hidden" }}>
          <Img src={staticFile("gemini/dog.jpg")} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        </div>
      </div>
      <div
        style={{
          width: 54,
          height: 54,
          borderRadius: 27,
          border: "3.5px solid #ffffff",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          boxSizing: "border-box",
          transform: `scale(${1 - press * 0.1})`,
        }}
      >
        <div style={{ width: 38, height: 38, borderRadius: 19, background: `rgba(255,255,255,${0.92 - press * 0.25})` }} />
      </div>
      <div style={{ width: 34, height: 34, borderRadius: 17, background: "#2a2b2f", display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontSize: 13 }}>
        ⟳
      </div>
    </div>
    <div style={{ position: "absolute", left: "50%", marginLeft: -32, bottom: 7, width: 64, height: 3, borderRadius: 2, background: "rgba(255,255,255,0.75)" }} />
  </div>
);

export const PhonePreviewScreen: React.FC = () => (
  <div style={{ position: "absolute", inset: 0, background: "#0c0c0d" }}>
    <div style={{ position: "absolute", left: 18, top: 34, color: "#fff", fontSize: 16, lineHeight: 1 }}>‹</div>
    <div style={{ position: "absolute", left: 10, right: 10, top: 66, height: 306, borderRadius: 16, overflow: "hidden" }}>
      <Img src={staticFile("gemini/dog.jpg")} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
    </div>
    <div
      style={{
        position: "absolute",
        right: 18,
        bottom: 46,
        height: 32,
        padding: "0 16px",
        borderRadius: 16,
        background: "#a8c7fa",
        color: "#14213a",
        display: "flex",
        alignItems: "center",
        gap: 5,
        fontSize: 9.5,
        fontWeight: 600,
      }}
    >
      ✓ Attach
    </div>
  </div>
);

export const PhoneComposerScreen: React.FC<{ typed: number; withKeyboard?: boolean }> = ({
  typed,
  withKeyboard = true,
}) => {
  const full = "Create a cute social caption for Baxter";
  const shown = full.slice(0, typed);
  return (
    <div style={{ position: "absolute", inset: 0, background: "#eceef5" }}>
      <PhoneStatusBar light />
      {/* previous cards peeking at the top */}
      <div style={{ position: "absolute", left: 10, right: 10, top: 0, height: 74, display: "flex", gap: 6, opacity: 0.75 }}>
        <div style={{ flex: 1, background: "#fff", borderRadius: 12, padding: 8, fontSize: 6.4, color: "#7c818a", boxSizing: "border-box" }}>
          juice out of a wine rug
          <div style={{ marginTop: 8 }}><YoutubeIcon size={14} /></div>
        </div>
        <div style={{ flex: 1, background: "#fff", borderRadius: 12, padding: 8, fontSize: 6.4, color: "#7c818a", boxSizing: "border-box" }}>
          Park
          <div style={{ marginTop: 8 }}><MapsIcon size={14} /></div>
        </div>
      </div>
      {/* composer sheet */}
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: 66,
          bottom: 0,
          background: "#ffffff",
          borderRadius: "22px 22px 0 0",
          boxShadow: "0 -6px 24px rgba(40,30,90,0.12)",
        }}
      >
        <div style={{ position: "absolute", right: 18, top: 18, width: 12, height: 12, borderTop: "1.6px solid #5f6368", borderLeft: "1.6px solid #5f6368", transform: "rotate(45deg)", opacity: 0.8 }} />
        {/* dog thumb */}
        <div style={{ position: "absolute", left: 16, top: 20, width: 54, height: 54, borderRadius: 14, overflow: "hidden" }}>
          <Img src={staticFile("gemini/dog.jpg")} style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: "50% 40%" }} />
          <div style={{ position: "absolute", right: 2, top: 2, width: 13, height: 13, borderRadius: 7, background: "rgba(60,64,67,0.82)", color: "#fff", fontSize: 8, display: "flex", alignItems: "center", justifyContent: "center" }}>×</div>
        </div>
        {/* text */}
        <div style={{ position: "absolute", left: 16, right: 14, top: 88, fontSize: 19, fontWeight: 400, color: "#3c4043", lineHeight: 1.28, letterSpacing: "-0.01em", minHeight: 50 }}>
          {shown}
          <span style={{ display: "inline-block", width: 1.5, height: "1em", marginLeft: 1.5, verticalAlign: "-0.14em", background: "#3c4043", opacity: Math.floor(typed / 2) % 2 === 0 ? 1 : 0.2 }} />
        </div>
        {/* controls */}
        <div style={{ position: "absolute", left: 62, top: 172, width: 82, height: 36, borderRadius: 18, background: "#d3e0fb", display: "flex", alignItems: "center", justifyContent: "space-around", padding: "0 10px", boxSizing: "border-box" }}>
          <MicIcon size={12} color="#37465f" />
          <svg width="15" height="15" viewBox="0 0 16 16" style={{ display: "block" }}>
            <rect x="1.5" y="4" width="13" height="9" rx="2.4" fill="none" stroke="#37465f" strokeWidth="1.5" />
            <circle cx="8" cy="8.5" r="2.6" fill="none" stroke="#37465f" strokeWidth="1.5" />
            <path d="M5.5 4 L6.5 2.4 H9.5 L10.5 4" fill="none" stroke="#37465f" strokeWidth="1.5" strokeLinejoin="round" />
          </svg>
        </div>
        <svg width="24" height="24" viewBox="0 0 24 24" style={{ position: "absolute", right: 22, top: 180, display: "block" }}>
          <path d="M3 12 L21 4.5 L15.5 20 L12.2 13.6 Z" fill="none" stroke="#8d7bf0" strokeWidth="1.8" strokeLinejoin="round" />
          <path d="M12.2 13.6 L21 4.5" fill="none" stroke="#8d7bf0" strokeWidth="1.8" />
        </svg>
        {withKeyboard ? <Keyboard /> : null}
      </div>
    </div>
  );
};

export const PhoneAnswerScreen: React.FC<{ typed: number }> = ({ typed }) => {
  const full =
    "Baxter is the hilltop king! 👑 Look who's on top of the world! #doglover #majestic #hikingdog";
  const iconStroke = "#6f747c";
  return (
    <div style={{ position: "absolute", inset: 0, background: "#fbfbfd", fontFamily: FONT }}>
      {/* 状态栏 */}
      <div style={{ position: "absolute", left: 7, top: 1.5, fontSize: 9.4, fontWeight: 600, color: "#1f2024", letterSpacing: "-0.02em" }}>9:30</div>
      <div style={{ position: "absolute", right: 24, top: 2.5, display: "flex", alignItems: "center", gap: 2 }}>
        <span style={{ fontSize: 7.2, fontWeight: 700, color: "#1f2024", letterSpacing: "-0.02em" }}>5G</span>
        <svg width="10" height="7" viewBox="0 0 10 7"><path d="M1 5 L3 5 L3 4 L1 4 Z" fill="#1f2024" /></svg>
        <div style={{ width: 15, height: 8, borderRadius: 2.4, border: "1px solid #1f2024", padding: 0.8, boxSizing: "border-box" }}>
          <div style={{ width: "78%", height: "100%", borderRadius: 1, background: "#1f2024" }} />
        </div>
      </div>
      {/* 顶栏 */}
      <svg width="10" height="12" viewBox="0 0 10 12" style={{ position: "absolute", left: 1.6, top: 13.5, display: "block" }}>
        <path d="M7.6 1.4 L2.6 6 L7.6 10.6" fill="none" stroke="#3c4043" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <div style={{ position: "absolute", left: 52.5, top: 11.2, fontSize: 9.4, fontWeight: 500, color: "#22242a", letterSpacing: "-0.01em", whiteSpace: "nowrap" }}>
        Baxter’s Great Adventure
      </div>
      <div style={{ position: "absolute", left: 202, top: 5, width: 14.7, height: 14.7, borderRadius: 7.4, background: "linear-gradient(135deg,#f2c8c0,#c98a9c)" }} />
      {/* 用户输入卡片 */}
      <div
        style={{
          position: "absolute",
          left: 12.2,
          top: 72.3,
          width: 217,
          height: 186,
          borderRadius: 12,
          background: "#e9ecf7",
        }}
      >
        <div style={{ position: "absolute", left: 9.5, top: 11, width: 135, fontSize: 9.2, lineHeight: 1.36, color: "#2b2e33", fontWeight: 500, letterSpacing: "-0.01em" }}>
          Create a cute social caption for Baxter
        </div>
        <div style={{ position: "absolute", left: 5.3, top: 52.6, width: 201, height: 132.5, borderRadius: 9, overflow: "hidden" }}>
          <Img
            src={staticFile("gemini/dog.jpg")}
            style={{ width: "100%", height: "100%", objectFit: "cover", objectPosition: "50% 32%" }}
          />
        </div>
      </div>
      {/* 贴纸 */}
      <div style={{ position: "absolute", left: 24, top: 166, fontSize: 19, lineHeight: 1 }}>😻</div>
      <div style={{ position: "absolute", left: 21, top: 226, fontSize: 19, lineHeight: 1 }}>😻</div>
      {/* 回答头部：星标 + 朗读 */}
      <div style={{ position: "absolute", left: 1.5, top: 300 }}>
        <Star4 size={12} fill="gem" />
      </div>
      <svg width="13" height="12" viewBox="0 0 13 12" style={{ position: "absolute", left: 200, top: 300, display: "block" }}>
        <path d="M1.2 4.2 H3.6 L7 1.4 V10.6 L3.6 7.8 H1.2 Z" fill="none" stroke="#4e525a" strokeWidth="1.2" strokeLinejoin="round" />
        <path d="M9 3.6 C9.9 4.3 9.9 7.7 9 8.4" fill="none" stroke="#4e525a" strokeWidth="1.2" strokeLinecap="round" />
      </svg>
      <div
        style={{
          position: "absolute",
          left: 9,
          top: 328,
          width: 216,
          fontSize: 9.6,
          fontWeight: 400,
          color: "#2e3136",
          lineHeight: 1.42,
          letterSpacing: "-0.006em",
        }}
      >
        {full.slice(0, typed)}
      </div>
      {/* 操作行 */}
      <div style={{ position: "absolute", left: 9.5, top: 373.5, width: 212, height: 14 }}>
        {[0, 1, 3, 4].map((k) => (
          <svg key={k} width="14" height="14" viewBox="0 0 14 14" style={{ position: "absolute", left: [0, 29, 60.5, 89.5, 119.3][k], top: 0, display: "block" }}>
            {k === 0 ? (
              <>
                <path d="M1.6 6.4 H3.8 V12 H1.6 Z" fill="none" stroke={iconStroke} strokeWidth="1.1" strokeLinejoin="round" />
                <path d="M3.8 6.4 L6.2 1.6 C7.2 1.6 7.6 2.3 7.4 3.4 L7 5.4 H11 C11.8 5.4 12.2 6 12 6.8 L10.9 11 C10.7 11.6 10.2 12 9.5 12 H3.8 Z" fill="none" stroke={iconStroke} strokeWidth="1.1" strokeLinejoin="round" />
              </>
            ) : k === 1 ? (
              <>
                <path d="M12.4 6.4 H10.2 V12 H12.4 Z" fill="none" stroke={iconStroke} strokeWidth="1.1" strokeLinejoin="round" />
                <path d="M10.2 6.4 L7.8 1.6 C6.8 1.6 6.4 2.3 6.6 3.4 L7 5.4 H3 C2.2 5.4 1.8 6 2 6.8 L3.1 11 C3.3 11.6 3.8 12 4.5 12 H10.2 Z" fill="none" stroke={iconStroke} strokeWidth="1.1" strokeLinejoin="round" />
              </>
            ) : k === 3 ? (
              <>
                <circle cx="4" cy="7" r="1.5" fill="none" stroke={iconStroke} strokeWidth="1.1" />
                <circle cx="9.6" cy="3.4" r="1.5" fill="none" stroke={iconStroke} strokeWidth="1.1" />
                <circle cx="9.6" cy="10.6" r="1.5" fill="none" stroke={iconStroke} strokeWidth="1.1" />
                <path d="M5.3 6.2 L8.3 4.2 M5.3 7.8 L8.3 9.8" stroke={iconStroke} strokeWidth="1.1" />
              </>
            ) : (
              <>
                <rect x="4.4" y="1.4" width="7.2" height="8.6" rx="1.4" fill="none" stroke={iconStroke} strokeWidth="1.1" />
                <rect x="2" y="4" width="7.2" height="8.6" rx="1.4" fill="#fbfbfd" stroke={iconStroke} strokeWidth="1.1" />
              </>
            )}
          </svg>
        ))}
        <div style={{ position: "absolute", left: 63, top: 0 }}>
          <GoogleG size={13} />
        </div>
        {[0, 1, 2].map((d) => (
          <span key={d} style={{ position: "absolute", left: 201, top: 1 + d * 4.4, width: 2.6, height: 2.6, borderRadius: 1.3, background: "#5b5f67" }} />
        ))}
      </div>
      {/* 表情反应 */}
      <div style={{ position: "absolute", left: 50, top: 412, fontSize: 29, lineHeight: 1 }}>👏</div>
      <div style={{ position: "absolute", left: 5, top: 436, fontSize: 26, lineHeight: 1 }}>🥰</div>
      {/* 输入条 */}
      <div
        style={{
          position: "absolute",
          left: -1,
          top: 446.7,
          width: 237,
          height: 35,
          borderRadius: 17.5,
          background: "#f4f4fa",
          border: "1px solid #e2e4ee",
          boxSizing: "border-box",
        }}
      >
        <span style={{ position: "absolute", left: 13, top: 11.5, fontSize: 10.2, color: "#8b9098", whiteSpace: "nowrap" }}>Type, talk, or share a photo</span>
        <div
          style={{
            position: "absolute",
            left: 155,
            top: 4.4,
            width: 76,
            height: 26,
            borderRadius: 13,
            background: "#c9d8f6",
          }}
        >
          <div style={{ position: "absolute", left: 15, top: 6 }}>
            <MicIcon size={13} color="#3a4a63" />
          </div>
          <svg width="15" height="13" viewBox="0 0 15 13" style={{ position: "absolute", left: 46, top: 6, display: "block" }}>
            <rect x="1" y="3" width="13" height="9" rx="2" fill="none" stroke="#3a4a63" strokeWidth="1.3" />
            <path d="M5 3 L6 1.4 H9 L10 3" fill="none" stroke="#3a4a63" strokeWidth="1.3" strokeLinejoin="round" />
            <circle cx="7.5" cy="7.5" r="2.3" fill="none" stroke="#3a4a63" strokeWidth="1.3" />
          </svg>
        </div>
      </div>
    </div>
  );
};

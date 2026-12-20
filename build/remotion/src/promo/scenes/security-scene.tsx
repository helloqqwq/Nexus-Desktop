import React from "react";
import { AbsoluteFill, spring } from "remotion";
import { BASE_FPS, FONT_EN, FONT_MONO, easeInOut, easeOutExpo, ramp } from "../lib";

/**
 * 撕页展开之后、收尾主标之前插入的「安全防护」介绍（本地 360–528，即 39.6–45.2s，168 帧）：
 *   0–14    头部文案 + 输入框 + 按钮依次入场
 *   20–42   12 位密码逐位敲入（每 2 帧一位），输入框 12 个圆点依次点亮，计数 0/12 → 12/12
 *   42–56   输入框描边转蓝，按钮由禁用态激活
 *   56      点击「Encrypt & lock」按钮（按压 + 涟漪）
 *   62–84   整屏内容高斯模糊（0 → 34px）
 *   68–100  文件夹弹入 → 挂锁落下锁上 → 钥匙孔弹出 → 声纳环 + 「Locked.」文案
 *   112–148 带箭头的线头自文件夹引出，向右上方划出引导路径
 *   120–158 文件夹沿引导线紧随箭头飞出画面；154–168 淡出，衔接收尾主标页
 */
export const SEC_DUR = 168;

const TYPE_START = 20;
const TYPE_STEP = 2;
const CLICK_AT = 56;

/* 引导线（全屏坐标）：自文件夹右侧引出 → 控制点 → 右上方出画 */
const LINE_S = { x: 1046, y: 540 };
const LINE_C = { x: 1460, y: 600 };
const LINE_E = { x: 2080, y: 430 };
const LINE_PATH = `M ${LINE_S.x} ${LINE_S.y} Q ${LINE_C.x} ${LINE_C.y} ${LINE_E.x} ${LINE_E.y}`;
const quadAt = (p: number): { x: number; y: number; dx: number; dy: number } => {
  const u = 1 - p;
  const x = u * u * LINE_S.x + 2 * u * p * LINE_C.x + p * p * LINE_E.x;
  const y = u * u * LINE_S.y + 2 * u * p * LINE_C.y + p * p * LINE_E.y;
  const dx = 2 * u * (LINE_C.x - LINE_S.x) + 2 * p * (LINE_E.x - LINE_C.x);
  const dy = 2 * u * (LINE_C.y - LINE_S.y) + 2 * p * (LINE_E.y - LINE_C.y);
  return { x, y, dx, dy };
};

export const SecurityScene: React.FC<{ t: number }> = ({ t }) => {
  const fps = BASE_FPS;

  /* 入场 */
  const eyeIn = ramp(t, 2, 14, easeOutExpo);
  const titleIn = ramp(t, 5, 19, easeOutExpo);
  const subIn = ramp(t, 9, 23, easeOutExpo);
  const inputIn = ramp(t, 12, 28, easeOutExpo);
  const btnIn = ramp(t, 16, 32, easeOutExpo);

  /* 输入状态 */
  const focus = ramp(t, 14, 24, easeOutExpo);
  const typed = t < TYPE_START ? 0 : Math.min(12, Math.floor((t - TYPE_START) / TYPE_STEP) + 1);
  const full = typed >= 12;
  const fullFlash = full ? Math.exp(-(t - 42) / 6) : 0;
  const armed = ramp(t, 42, 50, easeOutExpo);

  /* 点击按钮 */
  const clickPress = t >= CLICK_AT && t < CLICK_AT + 8 ? Math.sin((Math.PI * (t - CLICK_AT)) / 8) : 0;
  const ripple = ramp(t, CLICK_AT, CLICK_AT + 16, easeOutExpo);

  /* 整屏高斯模糊 */
  const blurP = ramp(t, 62, 84, easeInOut);
  const blur = 34 * blurP;

  /* 文件夹 + 挂锁 */
  const lockFrame = Math.max(0, t - 68);
  const lockSp = spring({
    frame: lockFrame,
    fps,
    config: { damping: 10, mass: 0.6, stiffness: 160 },
    durationInFrames: 30,
  });
  const lockOp = ramp(t, 68, 76, easeOutExpo);
  const lockScale = 0.72 + 0.28 * lockSp;
  const closeP = ramp(t, 82, 94, easeInOut);
  const wobble = t >= 90 ? Math.exp(-(t - 90) / 4) * Math.sin((t - 90) * 1.6) : 0;
  const keyFrame = Math.max(0, t - 92);
  const keySp = spring({
    frame: keyFrame,
    fps,
    config: { damping: 11, mass: 0.5, stiffness: 220 },
    durationInFrames: 18,
  });
  const ringP = ramp(t, 94, 120, easeOutExpo);
  const textIn = ramp(t, 92, 106, easeOutExpo);
  const textOut = ramp(t, 120, 132, easeInOut);

  /* 线头引导离开：文件夹沿引导线（同一二次曲线）紧随箭头飞出画面 */
  const lineP = ramp(t, 112, 148, easeInOut);
  const tip = quadAt(lineP);
  const tipDeg = (Math.atan2(tip.dy, tip.dx) * 180) / Math.PI;
  const followP = ramp(t, 120, 158, easeInOut);
  const follow = quadAt(followP);
  const followDeg = (Math.atan2(follow.dy, follow.dx) * 180) / Math.PI;
  const followMoveX = follow.x - LINE_S.x;
  const followMoveY = follow.y - LINE_S.y;
  const leaveOut = ramp(t, 150, 160, easeInOut);

  const fadeOut = ramp(t, 154, SEC_DUR, easeInOut);

  const caretOn = typed < 12 && Math.floor(t / 8) % 2 === 0;

  return (
    <AbsoluteFill style={{ opacity: 1 - fadeOut }}>
      {/* ============ 内容层（点击后整层高斯模糊） ============ */}
      <AbsoluteFill
        style={{
          alignItems: "center",
          justifyContent: "center",
          filter: blur > 0.01 ? `blur(${blur}px)` : undefined,
          transform: `scale(${1 + 0.035 * blurP})`,
        }}
      >
        {/* 头部标签 */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 12,
            opacity: eyeIn,
            transform: `translateY(${(1 - eyeIn) * 14}px)`,
            fontFamily: FONT_MONO,
            fontSize: 18,
            letterSpacing: "0.34em",
            color: "#61666b",
            marginBottom: 22,
          }}
        >
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#2563eb" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 3l7.5 3v5.4c0 4.6-3.1 8.5-7.5 9.6-4.4-1.1-7.5-5-7.5-9.6V6L12 3z" />
            <path d="M8.8 12.1l2.2 2.2 4.3-4.4" />
          </svg>
          <span style={{ paddingLeft: "0.34em" }}>SECURITY</span>
        </div>

        {/* 标题 */}
        <div
          style={{
            opacity: titleIn,
            transform: `translateY(${(1 - titleIn) * 22}px)`,
            fontFamily: FONT_EN,
            fontWeight: 800,
            fontSize: 70,
            letterSpacing: "-0.025em",
            lineHeight: 1.05,
            color: "#0b1220",
          }}
        >
          Security by default.
        </div>
        <div
          style={{
            marginTop: 18,
            opacity: subIn,
            transform: `translateY(${(1 - subIn) * 14}px)`,
            fontFamily: FONT_EN,
            fontSize: 24,
            color: "#61666b",
            letterSpacing: "-0.005em",
          }}
        >
          Set a 12-digit passcode. Everything stays encrypted on your device.
        </div>

        {/* 输入框 */}
        <div
          style={{
            marginTop: 46,
            width: 720,
            height: 94,
            borderRadius: 27,
            background: "#ffffff",
            boxSizing: "border-box",
            border: `1.5px solid ${
              full ? `rgba(37,99,235,${0.45 + 0.45 * fullFlash})` : `rgba(37,99,235,${0.08 + 0.42 * focus})`
            }`,
            boxShadow: `0 18px 46px rgba(15,23,42,0.08), 0 0 0 ${4 * focus + 8 * fullFlash}px rgba(37,99,235,${
              0.09 + 0.12 * fullFlash
            })`,
            display: "flex",
            alignItems: "center",
            padding: "0 26px 0 24px",
            gap: 18,
            opacity: inputIn,
            transform: `translateY(${(1 - inputIn) * 22}px)`,
          }}
        >
          {/* 左侧锁图标 */}
          <div
            style={{
              width: 46,
              height: 46,
              borderRadius: 14,
              background: "rgba(37,99,235,0.08)",
              display: "grid",
              placeItems: "center",
              flex: "0 0 auto",
            }}
          >
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#2563eb" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <rect x="5" y="10.5" width="14" height="10" rx="2.6" />
              <path d="M8.4 10.5V8a3.6 3.6 0 0 1 7.2 0v2.5" />
              <circle cx="12" cy="15.4" r="1.3" fill="#2563eb" stroke="none" />
            </svg>
          </div>

          {/* 12 位密码圆点 */}
          <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "space-between", height: 94 }}>
            {Array.from({ length: 12 }).map((_, i) => {
              const on = i < typed;
              const st = TYPE_START + i * TYPE_STEP;
              const u = (t - st) / 7;
              const pop = on && u >= 0 && u < 1 ? Math.sin(Math.PI * u) : 0;
              return (
                <div key={i} style={{ width: 26, height: 40, display: "grid", placeItems: "center", position: "relative" }}>
                  {on ? (
                    <span
                      style={{
                        width: 11 + 3 * pop,
                        height: 11 + 3 * pop,
                        borderRadius: "50%",
                        background: "#0b1220",
                        display: "block",
                      }}
                    />
                  ) : (
                    <span style={{ width: 8, height: 8, borderRadius: "50%", background: "rgba(15,23,42,0.15)", display: "block" }} />
                  )}
                  {i === typed && caretOn && (
                    <span
                      style={{
                        position: "absolute",
                        left: 23,
                        top: 11,
                        width: 2,
                        height: 22,
                        borderRadius: 1,
                        background: "#2563eb",
                      }}
                    />
                  )}
                </div>
              );
            })}
          </div>

          {/* 计数 */}
          <div
            style={{
              fontFamily: FONT_MONO,
              fontSize: 18,
              color: full ? "#2563eb" : "#9aa0a6",
              width: 58,
              textAlign: "right",
              flex: "0 0 auto",
            }}
          >
            {typed}/12
          </div>
        </div>

        {/* 按钮 */}
        <div style={{ marginTop: 36, position: "relative", opacity: btnIn, transform: `translateY(${(1 - btnIn) * 20}px)` }}>
          {/* 点击涟漪 */}
          {ripple > 0 && ripple < 1 && (
            <div
              style={{
                position: "absolute",
                left: "50%",
                top: "50%",
                width: 60 + ripple * 420,
                height: 60 + ripple * 420,
                marginLeft: -(30 + ripple * 210),
                marginTop: -(30 + ripple * 210),
                borderRadius: "50%",
                border: "2px solid rgba(37,99,235,1)",
                opacity: (1 - ripple) * 0.45,
                pointerEvents: "none",
              }}
            />
          )}
          <div
            style={{
              height: 70,
              padding: "0 42px 0 38px",
              borderRadius: 999,
              display: "flex",
              alignItems: "center",
              gap: 12,
              background: `linear-gradient(180deg, #3b7bf0 0%, #2563eb 100%)`,
              boxShadow: `0 14px 34px rgba(37,99,235,${0.18 + 0.2 * armed}), 0 3px 8px rgba(37,99,235,0.18)`,
              color: "#ffffff",
              fontFamily: FONT_EN,
              fontWeight: 700,
              fontSize: 22,
              letterSpacing: "0.005em",
              opacity: 0.35 + 0.65 * armed,
              transform: `scale(${(1 - 0.055 * clickPress) * (1 + 0.03 * armed * fullFlash * 3)})`,
            }}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <rect x="5" y="10.5" width="14" height="10" rx="2.6" />
              <path d="M8.4 10.5V8a3.6 3.6 0 0 1 7.2 0v2.5" />
            </svg>
            Encrypt &amp; lock
          </div>
        </div>
      </AbsoluteFill>

      {/* ============ 高斯模糊后的磨砂遮罩（压淡模糊内容，让文件夹更突出） ============ */}
      {blurP > 0 && (
        <AbsoluteFill
          style={{
            background: "radial-gradient(ellipse at 50% 46%, #f7f9fe 0%, #f1f5fc 70%, #eaf0fa 100%)",
            opacity: 0.64 * blurP,
            pointerEvents: "none",
          }}
        />
      )}

      {/* ============ 加锁文件夹层（清晰锐利，叠在模糊画面之上） ============ */}
      {t >= 68 && (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", pointerEvents: "none" }}>
          {/* 文件夹后方柔光 */}
          <div
            style={{
              position: "absolute",
              left: 960 - 300,
              top: 500 - 300,
              width: 600,
              height: 600,
              borderRadius: "50%",
              background: "radial-gradient(ellipse at center, rgba(255,255,255,0.94) 0%, rgba(246,249,255,0.74) 46%, rgba(246,249,255,0) 72%)",
              opacity: lockOp * 0.95 * (1 - leaveOut),
            }}
          />

          {/* 锁定瞬间的蓝色声纳环 */}
          {ringP > 0 && ringP < 1 && (
            <div
              style={{
                position: "absolute",
                left: 960 - (150 + ringP * 200),
                top: 490 - (150 + ringP * 200),
                width: (150 + ringP * 200) * 2,
                height: (150 + ringP * 200) * 2,
                borderRadius: "50%",
                border: "2.5px solid rgba(37,99,235,1)",
                opacity: (1 - ringP) * 0.38,
              }}
            />
          )}

          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              opacity: lockOp * (1 - leaveOut),
              transform: `translate(${followMoveX}px, ${followMoveY}px) rotate(${
                followDeg * Math.min(1, followP * 5) + 1.6 * wobble
              }deg) scale(${lockScale * (1 - 0.32 * followP)})`,
              transformOrigin: "50% 48%",
            }}
          >
            {/* 文件夹 + 挂锁 */}
            <div style={{ filter: "drop-shadow(0 22px 44px rgba(15,23,42,0.16))", lineHeight: 0 }}>
              <svg width="244" height="218" viewBox="0 0 280 250" fill="none">
                {/* 文件夹 */}
                <path
                  d="M 16 82 a 14 14 0 0 1 14 -14 h 58 l 20 20 h 104 a 14 14 0 0 1 14 14 v 96 a 14 14 0 0 1 -14 14 H 30 a 14 14 0 0 1 -14 -14 Z"
                  fill="#ffffff"
                  stroke="#0b1220"
                  strokeWidth={14}
                  strokeLinejoin="round"
                />
                {/* 挂锁底部白色隔离边 */}
                <rect x="176" y="152" width="106" height="86" rx="26" fill="#ffffff" />
                {/* 锁梁：从上方落下扣入锁体 */}
                <g
                  transform={`translate(${8 * (1 - closeP)} ${-24 * (1 - closeP)}) rotate(${-12 * (1 - closeP)} 228 168)`}
                >
                  <path
                    d="M 202 168 V 146 a 26 26 0 0 1 52 0 V 168"
                    stroke="#0b1220"
                    strokeWidth={12}
                    strokeLinecap="round"
                    fill="none"
                  />
                </g>
                {/* 锁体 */}
                <rect x="190" y="164" width="78" height="62" rx="17" fill="#ffffff" stroke="#0b1220" strokeWidth={12} />
                {/* 钥匙孔 */}
                <g transform={`translate(229 194) scale(${keySp}) translate(-229 -194)`}>
                  <circle cx="229" cy="190" r="7" fill="#2563eb" />
                  <rect x="225" y="192" width="8" height="16" rx="4" fill="#2563eb" />
                </g>
              </svg>
            </div>

            <div
              style={{
                marginTop: 24,
                opacity: textIn * (1 - textOut),
                transform: `translateY(${(1 - textIn) * 14}px)`,
                fontFamily: FONT_EN,
                fontWeight: 800,
                fontSize: 46,
                letterSpacing: "-0.02em",
                color: "#0b1220",
                lineHeight: 1,
              }}
            >
              Locked.
            </div>
            <div
              style={{
                marginTop: 16,
                opacity: textIn * (1 - textOut),
                fontFamily: FONT_MONO,
                fontSize: 17,
                letterSpacing: "0.3em",
                paddingLeft: "0.3em",
                color: "#61666b",
              }}
            >
              AES-256 · END-TO-END ENCRYPTED
            </div>
          </div>
        </AbsoluteFill>
      )}

      {/* ============ 线头 + 箭头：引导文件夹离开 ============ */}
      {t >= 110 && (
        <svg
          width={1920}
          height={1080}
          viewBox="0 0 1920 1080"
          style={{ position: "absolute", inset: 0, pointerEvents: "none", opacity: 1 - ramp(t, 154, 164, easeInOut) }}
        >
          <path
            d={LINE_PATH}
            fill="none"
            stroke="#0b1220"
            strokeWidth={6}
            strokeLinecap="round"
            pathLength={1}
            strokeDasharray={1}
            strokeDashoffset={1 - lineP}
          />
          {lineP > 0.01 && (
            <g transform={`translate(${tip.x} ${tip.y}) rotate(${tipDeg})`}>
              {/* 箭头 */}
              <path
                d="M -34 -17 L -6 0 L -34 17"
                fill="none"
                stroke="#0b1220"
                strokeWidth={6}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              {/* 蓝色线头 */}
              <circle cx="0" cy="0" r="9.5" fill="#2563eb" stroke="#ffffff" strokeWidth={3} />
            </g>
          )}
        </svg>
      )}
    </AbsoluteFill>
  );
};

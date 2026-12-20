import React from "react";
import { easeOutExpo, ramp } from "../lib";
import { ModelComputerPanel } from "./model-computer-ui";

/**
 * Nexus 主界面 1:1 代码复刻（英文界面，按 app/web 的 DOM 结构、配色令牌与图标路径重建，
 * 尺寸整体放大约 1.45 倍以铺满平板屏幕 1152×784 的内部显示区）。
 * 内容对应真实界面：左侧折叠导航轨 + 顶部标题栏 + 对话流（含工具调用行）+ 输入框 + 底部状态栏。
 */
const CSS = `
.nx-root { position: absolute; inset: 0; background: #ffffff; display: flex; color: #0f1115;
  font-family: "Nexus En", "Segoe UI", "Microsoft YaHei UI", sans-serif; -webkit-font-smoothing: antialiased; }
.nx-root svg { display: block; }
.nx-rail { width: 84px; flex: 0 0 84px; background: #f9fafb; border-right: 1px solid rgba(0,0,0,.04);
  display: flex; flex-direction: column; align-items: center; padding: 15px 0 14px; box-sizing: border-box; }
.nx-brand { position: relative; width: 35px; height: 35px; flex: 0 0 35px; margin-bottom: 18px; }
.nx-brand-ring { position: absolute; inset: 0; border: 2.4px solid #0f1115; border-radius: 50%; }
.nx-brand-dot { position: absolute; right: -4px; bottom: -2px; width: 9px; height: 9px; border-radius: 50%;
  background: #4176e6; box-shadow: 0 0 0 2.6px #f9fafb; }
.nx-rail-btn { width: 56px; height: 56px; border-radius: 14px; display: flex; align-items: center; justify-content: center;
  color: #61666b; box-sizing: border-box; }
.nx-rail-btn svg { width: 25px; height: 25px; }
.nx-rail-plus { width: 55px; height: 55px; border: 1.5px solid rgba(0,0,0,.10); background: #ffffff; border-radius: 15px;
  margin-bottom: 14px; }
.nx-rail-nav { display: flex; flex-direction: column; align-items: center; gap: 5px; width: 100%; }
.nx-rail-nav .active { background: #f1f3f5; color: #0f1115; }
.nx-rail-nav .hover { background: #f1f3f5; }
.nx-rail-nav .mc-on { background: rgba(65,118,230,.12); color: #4176e6; }
.nx-rail-spacer { flex: 1; }
.nx-rail-avatar { width: 44px; height: 44px; border-radius: 50%; background: rgba(65,118,230,.10); display: flex;
  align-items: center; justify-content: center; margin-top: 8px; position: relative; }
.nx-avatar-mark { width: 21px; height: 21px; border: 2.1px solid #4176e6; border-radius: 50%; position: relative;
  transform: translate(-1px, -1px); }
.nx-avatar-mark::after { content: ""; position: absolute; right: -4px; bottom: -3.5px; width: 7px; height: 7px;
  border-radius: 50%; background: #4176e6; box-shadow: 0 0 0 2.6px #edf2fd; }
.nx-main { flex: 1; min-width: 0; display: flex; flex-direction: column; background: #ffffff; }
.nx-topbar { height: 74px; flex: 0 0 74px; display: flex; align-items: center; justify-content: space-between;
  padding: 0 12px 0 18px; border-bottom: 1px solid rgba(0,0,0,.04); box-sizing: border-box; }
.nx-topbar-left { display: flex; align-items: center; gap: 6px; min-width: 0; }
.nx-topbar-right { display: flex; align-items: center; gap: 2px; }
.nx-icon-btn { width: 44px; height: 44px; border-radius: 11px; display: grid; place-items: center; color: #61666b;
  flex: 0 0 auto; }
.nx-icon-btn svg { width: 24px; height: 24px; }
.nx-title { font-size: 19.5px; font-weight: 600; letter-spacing: .2px; margin-left: 4px; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
.nx-badge { display: inline-flex; align-items: center; gap: 7px; background: #f1f3f5; color: #61666b; font-size: 14px;
  font-weight: 500; padding: 4px 12px 4px 10px; border-radius: 999px; white-space: nowrap; margin-left: 2px; }
.nx-badge-dot { width: 7px; height: 7px; border-radius: 50%; background: rgba(0,0,0,.16); }
.nx-ws { width: 38px; height: 38px; border-radius: 10px; border: 1px solid rgba(0,0,0,.10); display: grid;
  place-items: center; color: #61666b; margin-left: 4px; flex: 0 0 auto; }
.nx-ws svg { width: 19px; height: 19px; }
.nx-view { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.nx-messages { flex: 1; min-height: 0; padding: 16px 26px 6px; box-sizing: border-box; overflow: hidden; }
.nx-thread { max-width: 900px; margin: 0 auto; display: flex; flex-direction: column; gap: 19px; box-sizing: border-box; }
.nx-msg { display: flex; gap: 14px; }
.nx-msg.user { justify-content: flex-end; }
.nx-msg-user-bubble { max-width: 660px; background: #f1f3f5; color: #0f1115; padding: 13px 19px;
  border-radius: 20px 20px 7px 20px; font-size: 20px; line-height: 1.55; box-sizing: border-box; }
.nx-msg-avatar { flex: 0 0 36px; width: 36px; height: 36px; margin-top: 3px; border-radius: 50%;
  border: 2px solid #0f1115; position: relative; box-sizing: border-box; }
.nx-msg-avatar::after { content: ""; position: absolute; right: -3.5px; bottom: -2.5px; width: 9px; height: 9px;
  border-radius: 50%; background: #4176e6; box-shadow: 0 0 0 3px #ffffff; }
.nx-msg-body { flex: 1; min-width: 0; font-size: 20px; line-height: 1.55; }
.nx-tool { flex: 1; display: flex; align-items: center; gap: 10px; border: 1.5px solid rgba(0,0,0,.08);
  background: #ffffff; border-radius: 14px; padding: 12px 16px; font-size: 17.5px; color: #61666b;
  box-shadow: 0 1px 2px rgba(16,24,40,.03); box-sizing: border-box; }
.nx-tool svg { width: 19px; height: 19px; flex: 0 0 auto; }
.nx-tool b { color: #0f1115; font-weight: 500; font-family: "Nexus Mono", "JetBrains Mono", monospace; font-size: 16.5px; }
.nx-bullets { margin-top: 4px; }
.nx-bullets div { padding-left: 3px; }
.nx-after { margin-top: 8px; }
.nx-composer-wrap { flex: 0 0 auto; padding: 8px 26px 10px; box-sizing: border-box; }
.nx-composer { max-width: 900px; margin: 0 auto; border: 1.5px solid rgba(0,0,0,.12); border-radius: 23px;
  background: #ffffff; padding: 15px 15px 12px 20px; box-shadow: 0 1px 2px rgba(16,24,40,.04); box-sizing: border-box; }
.nx-input-ph { font-size: 20.5px; line-height: 1.5; color: #adb2b8; height: 31px; white-space: nowrap; }
.nx-actions { display: flex; align-items: center; gap: 6px; margin-top: 11px; height: 45px; }
.nx-plus { width: 42px; height: 42px; border-radius: 50%; border: 1.5px solid rgba(0,0,0,.10); display: grid;
  place-items: center; color: #61666b; flex: 0 0 auto; }
.nx-plus svg { width: 21px; height: 21px; }
.nx-pill { display: inline-flex; align-items: center; gap: 9px; height: 39px; padding: 0 13px 0 11px;
  border: 1.5px solid rgba(0,0,0,.10); border-radius: 999px; background: #ffffff; color: #0f1115;
  font-size: 17px; font-weight: 500; white-space: nowrap; flex: 0 0 auto; }
.nx-model-ico { width: 23px; height: 23px; border-radius: 50%; background: #4176e6; display: grid;
  place-items: center; flex: 0 0 auto; }
.nx-model-ico svg { width: 15px; height: 15px; }
.nx-pill .nx-chev { width: 15px; height: 15px; color: #61666b; margin-left: 2px; }
.nx-soft-btn { width: 40px; height: 40px; display: grid; place-items: center; color: #61666b; flex: 0 0 auto; }
.nx-soft-btn svg { width: 22px; height: 22px; }
.nx-spacer { flex: 1; }
.nx-send { width: 45px; height: 45px; border-radius: 50%; background: #4176e6; color: #ffffff; display: grid;
  place-items: center; box-shadow: 0 1px 2px rgba(65,118,230,.24); flex: 0 0 auto; }
.nx-send svg { width: 24px; height: 24px; }
.nx-status { max-width: 900px; margin: 8px auto 0; display: flex; justify-content: center; align-items: center;
  gap: 18px; font-family: "Nexus Mono", "JetBrains Mono", monospace; font-size: 15px; color: #adb2b8;
  height: 20px; white-space: nowrap; }
.nx-status .st-strong { color: #61666b; }
.nx-ctx { display: inline-flex; align-items: center; gap: 6px; color: #61666b; }
.nx-ctx svg { width: 16px; height: 16px; }
`;

const S = {
  stroke: "currentColor",
  fill: "none",
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

/* 原本的 24×24 图标路径（取自 app/web/index.html） */
const IconMenu = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.7} {...S}>
    <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" />
    <path d="M9.5 4.5v15" />
  </svg>
);
const IconPlus = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.8} {...S}>
    <path d="M12 5v14M5 12h14" />
  </svg>
);
const IconChat = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <path d="M4 7.5A3.5 3.5 0 0 1 7.5 4h9A3.5 3.5 0 0 1 20 7.5v6a3.5 3.5 0 0 1-3.5 3.5H9l-4 3v-3.2A3.5 3.5 0 0 1 4 13.5z" />
  </svg>
);
const IconClock = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <circle cx="12" cy="12" r="8" />
    <path d="M12 7.5V12l3 2" />
  </svg>
);
const IconStar = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <path d="M12 3.5l2.1 4.6 5 .6-3.7 3.4.9 4.9L12 14.7 7.7 17l.9-4.9L4.9 8.7l5-.6z" />
  </svg>
);
const IconMonitor = () => (
  <svg viewBox="0 0 16 16" strokeWidth={1.35} {...S}>
    <rect x="2" y="2.8" width="12" height="9.2" rx="1.6" />
    <path d="M5.4 14h5.2M8 12v2" />
    <path d="m6.2 6 2.1 1.6L6.2 9.2" />
  </svg>
);
const IconSliders = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <path d="M4 7h10M18 7h2M4 12h4M12 12h8M4 17h10M18 17h2" />
    <circle cx="16" cy="7" r="2" />
    <circle cx="10" cy="12" r="2" />
    <circle cx="16" cy="17" r="2" />
  </svg>
);
const IconSun = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M18.4 5.6L17 7M7 17l-1.4 1.4" />
  </svg>
);
const IconPanelRight = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" />
    <path d="M15 4.5v15" />
  </svg>
);
const IconKeyboard = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <rect x="3" y="6" width="18" height="12" rx="2.5" />
    <path d="M7 10h.01M11 10h.01M15 10h.01M7 14h10" />
  </svg>
);
const IconMin = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.7} {...S}>
    <path d="M6 12h12" />
  </svg>
);
const IconMax = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.7} {...S}>
    <rect x="6.5" y="6.5" width="11" height="11" rx="1.6" />
  </svg>
);
const IconClose = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.7} {...S}>
    <path d="M7 7l10 10M17 7L7 17" />
  </svg>
);
const IconWs = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <path d="M4 8a2 2 0 0 1 2-2h3.6l1.8 1.8H18a2 2 0 0 1 2 2V16a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z" />
  </svg>
);
const IconChev = () => (
  <svg viewBox="0 0 24 24" strokeWidth={2} {...S} className="nx-chev">
    <path d="M7 10l5 5 5-5" />
  </svg>
);
const IconMic = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <rect x="9" y="3.5" width="6" height="11" rx="3" />
    <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M8.5 21h7" />
  </svg>
);
const IconCamera = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <path d="M4 8.5A2.5 2.5 0 0 1 6.5 6h1.2l1-1.6h6.6l1 1.6h1.2A2.5 2.5 0 0 1 20 8.5v8A2.5 2.5 0 0 1 17.5 19h-11A2.5 2.5 0 0 1 4 16.5z" />
    <circle cx="12" cy="12.5" r="3.2" />
  </svg>
);
const IconRegion = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <rect x="4" y="4" width="16" height="16" rx="2" strokeDasharray="3 2.4" />
    <path d="M8 2v4M16 2v4M8 18v4M16 18v4M2 8h4M18 8h4M2 16h4M18 16h4" />
  </svg>
);
const IconSend = () => (
  <svg viewBox="0 0 24 24" strokeWidth={2} {...S}>
    <path d="M12 19V6M6.5 11.5L12 6l5.5 5.5" />
  </svg>
);
const IconTool = () => (
  <svg viewBox="0 0 24 24" strokeWidth={1.6} {...S}>
    <path d="M14.5 6.5a4 4 0 0 0-5.4 5.1L4 16.7V20h3.3l5.1-5.1a4 4 0 0 0 5.1-5.4l-2.6 2.6-2.3-.4-.4-2.3z" />
  </svg>
);

export const NexusAppUI: React.FC<{ f?: number }> = ({ f = 0 }) => {
  /* 侧边栏点击「模型电脑」后：右侧面板滑入（本地 144–156 帧） */
  const mcOn = f >= 144;
  const panelP = ramp(f, 144, 156, easeOutExpo);

  return (
    <div className="nx-root">
      <style>{CSS}</style>

      {/* 左侧折叠导航轨 */}
      <aside className="nx-rail">
        <div className="nx-brand">
          <span className="nx-brand-ring" />
          <span className="nx-brand-dot" />
        </div>
        <div className="nx-rail-btn nx-rail-plus">
          <IconPlus />
        </div>
        <nav className="nx-rail-nav">
          <div className={`nx-rail-btn${!mcOn ? " active" : ""}`}>
            <IconChat />
          </div>
          <div className="nx-rail-btn">
            <IconClock />
          </div>
          <div className="nx-rail-btn">
            <IconStar />
          </div>
          <div className={`nx-rail-btn${mcOn ? " mc-on" : f >= 140 ? " hover" : ""}`}>
            <IconMonitor />
          </div>
          <div className="nx-rail-btn">
            <IconSliders />
          </div>
        </nav>
        <div className="nx-rail-spacer" />
        <div className="nx-rail-btn">
          <IconSun />
        </div>
        <div className="nx-rail-avatar">
          <span className="nx-avatar-mark" />
        </div>
      </aside>

      {/* 主区域 */}
      <div className="nx-main">
        {/* 顶栏 */}
        <header className="nx-topbar">
          <div className="nx-topbar-left">
            <div className="nx-icon-btn">
              <IconMenu />
            </div>
            <div className="nx-title">Timer: 5-minute reminder test</div>
            <div className="nx-badge">
              <span className="nx-badge-dot" />
              Idle
            </div>
            <div className="nx-ws">
              <IconWs />
            </div>
          </div>
          <div className="nx-topbar-right">
            <div className="nx-icon-btn">
              <IconPanelRight />
            </div>
            <div className="nx-icon-btn">
              <IconKeyboard />
            </div>
            <div className="nx-icon-btn">
              <IconMin />
            </div>
            <div className="nx-icon-btn">
              <IconMax />
            </div>
            <div className="nx-icon-btn">
              <IconClose />
            </div>
          </div>
        </header>

        {/* 对话流 */}
        <section className="nx-view">
          <div className="nx-messages">
            <div className="nx-thread">
              <div className="nx-msg user">
                <div className="nx-msg-user-bubble">
                  Send me a desktop notification titled “Timer test”, with the text “5 minutes are up — the
                  timer fired normally”. Do only this, nothing else.
                </div>
              </div>

              <div className="nx-msg">
                <div className="nx-msg-avatar" />
                <div className="nx-tool">
                  <IconTool />
                  <span>
                    Calling tool: <b>notify_user</b>
                  </span>
                </div>
              </div>

              <div className="nx-msg">
                <div className="nx-msg-avatar" />
                <div className="nx-msg-body">
                  <div>Desktop notification sent.</div>
                  <div className="nx-bullets">
                    <div>• Title: Timer test</div>
                    <div>• Body: 5 minutes are up — the timer fired normally</div>
                    <div>• Result: Sent successfully</div>
                  </div>
                  <div className="nx-after">No other actions were taken.</div>
                </div>
              </div>

              <div className="nx-msg user">
                <div className="nx-msg-user-bubble">Just reply: OK</div>
              </div>

              <div className="nx-msg">
                <div className="nx-msg-avatar" />
                <div className="nx-msg-body">OK</div>
              </div>
            </div>
          </div>

          {/* 输入框 */}
          <div className="nx-composer-wrap">
            <div className="nx-composer">
              <div className="nx-input-ph">Tell me what you want to do… (/ commands, @ files)</div>
              <div className="nx-actions">
                <div className="nx-plus">
                  <IconPlus />
                </div>
                <div className="nx-pill">
                  <span className="nx-model-ico">
                    <svg viewBox="0 0 24 24">
                      <path
                        d="M4 13.5c2.2-4.4 6.3-5.8 9.4-3.9 1.9 1.2 3.8 1.2 6.1 2.7-2.2 2.3-5 3.1-8 2.3-2.5.9-5.2.4-7.5-1.1z"
                        fill="#ffffff"
                      />
                    </svg>
                  </span>
                  DeepSeek V4.1 Flash · High
                  <IconChev />
                </div>
                <div className="nx-soft-btn">
                  <IconMic />
                </div>
                <div className="nx-soft-btn">
                  <IconCamera />
                </div>
                <div className="nx-soft-btn">
                  <IconRegion />
                </div>
                <div className="nx-spacer" />
                <div className="nx-send">
                  <IconSend />
                </div>
              </div>
            </div>
            <div className="nx-status">
              <span className="st-strong">Ready</span>
              <span>1 turn · 0 steps · 0.9s</span>
              <span className="st-strong">Context ~13.7k tok</span>
              <span className="nx-ctx">
                <svg viewBox="0 0 16 16" fill="none">
                  <circle cx="8" cy="8" r="6" stroke="rgba(0,0,0,.14)" strokeWidth={1.6} />
                  <circle
                    cx="8"
                    cy="8"
                    r="6"
                    stroke="currentColor"
                    strokeWidth={1.6}
                    strokeLinecap="round"
                    strokeDasharray="37.7"
                    strokeDashoffset={34}
                    transform="rotate(-90 8 8)"
                  />
                </svg>
                10%
              </span>
            </div>
          </div>
        </section>
      </div>

      {/* 模型电脑右侧面板：从右侧滑入 */}
      {mcOn && (
        <div
          style={{
            position: "absolute",
            top: 0,
            right: 0,
            height: "100%",
            width: 456,
            zIndex: 20,
            transform: `translateX(${(1 - panelP) * 456}px)`,
            background: "#ffffff",
            borderLeft: "1px solid rgba(0,0,0,0.06)",
            boxShadow: "-18px 0 48px rgba(15,23,42,0.16)",
            overflow: "hidden",
          }}
        >
          <ModelComputerPanel f={f} />
        </div>
      )}

    </div>
  );
};

/**
 * Text animation primitives distilled from the reference launch film.
 * Every primitive is deterministic (seeded by Remotion's random()) and driven
 * purely by useCurrentFrame() so it renders identically on every machine.
 */
import React from "react";
import {
  interpolate,
  random,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { BLACK, FONT, GR, clamp, easeInOut, easeOut } from "./theme";

/* ------------------------------------------------------------------ */
/* Gradient text: background-clip:text + sliding background position   */
/* ------------------------------------------------------------------ */
export const Grad: React.FC<{
  children: React.ReactNode;
  gradient?: string;
  /** 0..100 — slides the gradient across the glyphs */
  pos?: number;
  size?: string;
  style?: React.CSSProperties;
}> = ({ children, gradient = GR.gemini, pos = 0, size = "220% 100%", style }) => (
  <span
    style={{
      display: "inline-block",
      backgroundImage: gradient,
      backgroundSize: size,
      backgroundPosition: `${pos}% 50%`,
      WebkitBackgroundClip: "text",
      backgroundClip: "text",
      WebkitTextFillColor: "transparent",
      color: "transparent",
      ...style,
    }}
  >
    {children}
  </span>
);

/* ------------------------------------------------------------------ */
/* Word-by-word reveal: fade + rise + un-blur                           */
/* ------------------------------------------------------------------ */
export const WordsReveal: React.FC<{
  text: string;
  /** frame (local) when each word starts, one per whitespace token */
  starts: number[];
  fontSize: number;
  color?: string;
  weight?: number;
  letterSpacing?: string;
  /** extra style for individual words (e.g. gradient spans) */
  renderWord?: (word: string, i: number) => React.ReactNode;
  style?: React.CSSProperties;
}> = ({
  text,
  starts,
  fontSize,
  color = BLACK,
  weight = 500,
  letterSpacing = "-0.01em",
  renderWord,
  style,
}) => {
  const frame = useCurrentFrame();
  const words = text.split(" ");
  return (
    <div
      style={{
        fontFamily: FONT,
        fontSize,
        fontWeight: weight,
        letterSpacing,
        color,
        lineHeight: 1.25,
        whiteSpace: "nowrap",
        ...style,
      }}
    >
      {words.map((w, i) => {
        const st = starts[Math.min(i, starts.length - 1)];
        const p = interpolate(frame, [st, st + 14], [0, 1], {
          ...clamp,
          easing: easeOut,
        });
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              marginRight: i === words.length - 1 ? 0 : "0.26em",
              opacity: p,
              filter: `blur(${(1 - p) * 8}px)`,
              transform: `translateY(${(1 - p) * 10}px) scale(${0.96 + 0.04 * p})`,
            }}
          >
            {renderWord ? renderWord(w, i) : w}
          </span>
        );
      })}
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Scramble settle: every letter flies in from a random offset, then   */
/* snaps onto the baseline with a springy settle.                       */
/* ------------------------------------------------------------------ */
export const ScrambleSettle: React.FC<{
  text: string;
  start: number;
  /** frames each letter takes to settle */
  dur?: number;
  /** per-letter stagger in frames */
  stagger?: number;
  spreadX?: number;
  spreadY?: number;
  spreadRot?: number;
  fontSize: number;
  color?: string;
  weight?: number;
  letterSpacing?: string;
  seed?: string;
  style?: React.CSSProperties;
}> = ({
  text,
  start,
  dur = 16,
  stagger = 1.1,
  spreadX = 26,
  spreadY = 20,
  spreadRot = 34,
  fontSize,
  color = BLACK,
  weight = 500,
  letterSpacing = "-0.01em",
  seed = "scr",
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const letters = Array.from(text);
  return (
    <span
      style={{
        fontFamily: FONT,
        fontSize,
        fontWeight: weight,
        letterSpacing,
        color,
        lineHeight: 1.2,
        whiteSpace: "nowrap",
        display: "inline-block",
        ...style,
      }}
    >
      {letters.map((ch, i) => {
        if (ch === " ") {
          return (
            <span key={i} style={{ display: "inline-block", width: "0.28em" }}>
              &nbsp;
            </span>
          );
        }
        const st = start + i * stagger;
        const p = spring({
          frame: frame - st,
          fps,
          config: { damping: 200, mass: 0.5, stiffness: 140 },
          durationInFrames: dur,
        });
        const dx = (random(`${seed}-x-${i}`) - 0.5) * 2 * spreadX * (1 - p);
        const dy = (random(`${seed}-y-${i}`) - 0.5) * 2 * spreadY * (1 - p);
        const rot = (random(`${seed}-r-${i}`) - 0.5) * 2 * spreadRot * (1 - p);
        const op = interpolate(frame, [st, st + 7], [0, 1], clamp);
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              transform: `translate(${dx}px, ${dy}px) rotate(${rot}deg)`,
              opacity: op,
              filter: `blur(${(1 - p) * 3}px)`,
            }}
          >
            {ch}
          </span>
        );
      })}
    </span>
  );
};

/* ------------------------------------------------------------------ */
/* Typewriter with blinking caret and per-character appear times       */
/* ------------------------------------------------------------------ */
export const Typewriter: React.FC<{
  text: string;
  /** frame when the first character appears */
  start: number;
  /** frames per character */
  fpc?: number;
  /** whether to show the caret after the last typed char */
  caret?: boolean;
  caretHeight?: string;
  caretWidth?: number;
  caretColor?: string;
  caretBlink?: boolean;
  fontSize: number;
  color?: string;
  weight?: number;
  letterSpacing?: string;
  style?: React.CSSProperties;
}> = ({
  text,
  start,
  fpc = 2.2,
  caret = true,
  caretHeight = "1.02em",
  caretWidth = 2,
  caretColor,
  caretBlink = true,
  fontSize,
  color = BLACK,
  weight = 500,
  letterSpacing = "-0.01em",
  style,
}) => {
  const frame = useCurrentFrame();
  const chars = Array.from(text);
  const typed = Math.max(
    0,
    Math.min(chars.length, Math.floor((frame - start) / fpc) + 1),
  );
  const blinkOn = !caretBlink || Math.floor(frame / 13) % 2 === 0;
  return (
    <span
      style={{
        fontFamily: FONT,
        fontSize,
        fontWeight: weight,
        letterSpacing,
        color,
        lineHeight: 1.2,
        whiteSpace: "pre",
        display: "inline-block",
        ...style,
      }}
    >
      {frame >= start ? chars.slice(0, typed).join("") : ""}
      {caret && frame >= start - 2 ? (
        <span
          style={{
            display: "inline-block",
            width: caretWidth,
            height: caretHeight,
            marginLeft: 2,
            verticalAlign: "-0.12em",
            backgroundColor: caretColor ?? color,
            opacity: blinkOn ? 1 : 0,
          }}
        />
      ) : null}
    </span>
  );
};

/* ------------------------------------------------------------------ */
/* Scatter morph: letters of `from` explode outward while letters of   */
/* `to` fly in from scattered spots and settle into place.              */
/* ------------------------------------------------------------------ */
export const ScatterMorph: React.FC<{
  from: string;
  to: string;
  /** frame when the explosion starts */
  start: number;
  /** total length of the transition in frames */
  dur?: number;
  fontSize: number;
  color?: string;
  weight?: number;
  letterSpacing?: string;
  seed?: string;
  style?: React.CSSProperties;
}> = ({
  from,
  to,
  start,
  dur = 38,
  fontSize,
  color = BLACK,
  weight = 500,
  letterSpacing = "-0.01em",
  seed = "sm",
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const base: React.CSSProperties = {
    fontFamily: FONT,
    fontSize,
    fontWeight: weight,
    letterSpacing,
    color,
    lineHeight: 1.2,
    whiteSpace: "nowrap",
    position: "absolute",
    left: 0,
    right: 0,
    top: 0,
    textAlign: "center",
  };
  const fromLetters = Array.from(from);
  const toLetters = Array.from(to);
  return (
    <div style={{ position: "relative", ...style }}>
      {/* placeholder to keep layout height */}
      <span style={{ visibility: "hidden", ...base, position: "relative" }}>
        {to}
      </span>
      {/* outgoing letters */}
      {frame <= start + dur ? (
        <div style={base}>
          {fromLetters.map((ch, i) => {
            if (ch === " ") {
              return (
                <span key={i} style={{ display: "inline-block", width: "0.28em" }}>
                  &nbsp;
                </span>
              );
            }
            const st = start + i * 0.55;
            const p = interpolate(frame, [st, st + 13], [0, 1], {
              ...clamp,
              easing: easeOut,
            });
            const dx = (random(`${seed}-fx-${i}`) - 0.5) * 260 * p;
            const dy = (random(`${seed}-fy-${i}`) - 0.5) * 150 * p;
            const rot = (random(`${seed}-fr-${i}`) - 0.5) * 70 * p;
            const sc = 1 - 0.25 * p;
            return (
              <span
                key={i}
                style={{
                  display: "inline-block",
                  transform: `translate(${dx}px, ${dy}px) rotate(${rot}deg) scale(${sc})`,
                  opacity: 1 - p,
                  filter: `blur(${p * 2}px)`,
                }}
              >
                {ch}
              </span>
            );
          })}
        </div>
      ) : null}
      {/* incoming letters */}
      <div style={base}>
        {toLetters.map((ch, i) => {
          if (ch === " ") {
            return (
              <span key={i} style={{ display: "inline-block", width: "0.28em" }}>
                &nbsp;
              </span>
            );
          }
          const st = start + 4 + i * 1.15;
          const p = spring({
            frame: frame - st,
            fps,
            config: { damping: 16, mass: 0.6, stiffness: 110 },
            durationInFrames: dur,
          });
          const dx = (random(`${seed}-tx-${i}`) - 0.5) * 330 * (1 - p);
          const dy = (random(`${seed}-ty-${i}`) - 0.5) * 170 * (1 - p);
          const rot = (random(`${seed}-tr-${i}`) - 0.5) * 80 * (1 - p);
          const op = interpolate(frame, [st, st + 6], [0, 1], clamp);
          return (
            <span
              key={i}
              style={{
                display: "inline-block",
                transform: `translate(${dx}px, ${dy}px) rotate(${rot}deg)`,
                opacity: op,
              }}
            >
              {ch}
            </span>
          );
        })}
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Letter explode: outgoing version used by WordReveal / "Starting…"    */
/* ------------------------------------------------------------------ */
export const ExplodeOut: React.FC<{
  text: string;
  start: number;
  dur?: number;
  fontSize: number;
  color?: string;
  weight?: number;
  letterSpacing?: string;
  seed?: string;
  style?: React.CSSProperties;
}> = ({
  text,
  start,
  dur = 12,
  fontSize,
  color = BLACK,
  weight = 500,
  letterSpacing = "-0.01em",
  seed = "ex",
  style,
}) => {
  const frame = useCurrentFrame();
  const letters = Array.from(text);
  return (
    <span
      style={{
        fontFamily: FONT,
        fontSize,
        fontWeight: weight,
        letterSpacing,
        color,
        lineHeight: 1.2,
        whiteSpace: "nowrap",
        display: "inline-block",
        ...style,
      }}
    >
      {letters.map((ch, i) => {
        if (ch === " ") {
          return (
            <span key={i} style={{ display: "inline-block", width: "0.28em" }}>
              &nbsp;
            </span>
          );
        }
        const st = start + i * 0.5;
        const p = interpolate(frame, [st, st + dur], [0, 1], {
          ...clamp,
          easing: easeInOut,
        });
        const dx = (random(`${seed}-x-${i}`) - 0.5) * 150 * p;
        const dy = (random(`${seed}-y-${i}`) - 0.5) * 90 * p;
        const rot = (random(`${seed}-r-${i}`) - 0.5) * 60 * p;
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              transform: `translate(${dx}px, ${dy}px) rotate(${rot}deg)`,
              opacity: 1 - p,
              filter: `blur(${p * 4}px)`,
            }}
          >
            {ch}
          </span>
        );
      })}
    </span>
  );
};

/* ------------------------------------------------------------------ */
/* Soft blur reveal for a single line of mixed styled tokens           */
/* ------------------------------------------------------------------ */
export const BlurLine: React.FC<{
  start: number;
  dur?: number;
  children: React.ReactNode;
  fontSize: number;
  style?: React.CSSProperties;
}> = ({ start, dur = 16, children, fontSize, style }) => {
  const frame = useCurrentFrame();
  const p = interpolate(frame, [start, start + dur], [0, 1], {
    ...clamp,
    easing: easeOut,
  });
  return (
    <div
      style={{
        fontFamily: FONT,
        fontSize,
        fontWeight: 500,
        letterSpacing: "-0.01em",
        color: BLACK,
        whiteSpace: "nowrap",
        opacity: p,
        filter: `blur(${(1 - p) * 10}px)`,
        transform: `translateY(${(1 - p) * 8}px) scale(${0.97 + 0.03 * p})`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/* ------------------------------------------------------------------ */
/* Thin stroked progress ring used in "Ultra 1.0"                       */
/* ------------------------------------------------------------------ */
export const RingArc: React.FC<{
  cx: number;
  cy: number;
  r: number;
  progress: number;
  stroke?: number;
  gradientId: string;
  colors?: [string, string, string];
  opacity?: number;
  glow?: number;
}> = ({
  cx,
  cy,
  r,
  progress,
  stroke = 3,
  gradientId,
  colors = ["#ff7aa8", "#b06bff", "#5b8cff"],
  opacity = 1,
  glow = 14,
}) => (
  <svg
    width={1024}
    height={576}
    viewBox="0 0 1024 576"
    style={{
      position: "absolute",
      left: 0,
      top: 0,
      opacity,
      filter: `drop-shadow(0 0 ${glow}px rgba(170,120,255,0.55))`,
    }}
  >
    <defs>
      <linearGradient id={gradientId} x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor={colors[0]} />
        <stop offset="50%" stopColor={colors[1]} />
        <stop offset="100%" stopColor={colors[2]} />
      </linearGradient>
    </defs>
    <circle
      cx={cx}
      cy={cy}
      r={r}
      fill="none"
      stroke={`url(#${gradientId})`}
      strokeWidth={stroke}
      pathLength={1}
      strokeDasharray={1}
      strokeDashoffset={1 - progress}
      transform={`rotate(-90 ${cx} ${cy})`}
    />
  </svg>
);

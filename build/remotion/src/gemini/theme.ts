import { Easing, interpolate } from "remotion";

export const W = 1024;
export const H = 576;
export const FPS = 30;
export const TOTAL_SECONDS = 74;
export const TOTAL_FRAMES = TOTAL_SECONDS * FPS;

export const FONT = "Figtree, 'Segoe UI', Arial, sans-serif";

export const clamp = {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
} as const;

export const easeOut = Easing.bezier(0.16, 1, 0.3, 1);
export const easeOutExpo = Easing.bezier(0.19, 1, 0.22, 1);
export const easeInOut = Easing.bezier(0.65, 0, 0.35, 1);
export const easeIn = Easing.bezier(0.55, 0, 0.75, 0.2);

/** Convert seconds -> frames (rounded). */
export const s = (sec: number) => Math.round(sec * FPS);

/** Normalized 0..1 ramp over [from, to] frames. */
export const ramp = (
  frame: number,
  from: number,
  to: number,
  easing: (t: number) => number = easeOut,
) => interpolate(frame, [from, to], [0, 1], { ...clamp, easing });

/** Fade in between a..b and fade out between c..d. */
export const inOut = (
  frame: number,
  a: number,
  b: number,
  c: number,
  d: number,
) =>
  Math.min(
    interpolate(frame, [a, b], [0, 1], { ...clamp, easing: easeOut }),
    interpolate(frame, [c, d], [1, 0], { ...clamp, easing: easeInOut }),
  );

export const BLACK = "#17181b";
export const DARK = "#0a0a0c";

/** Gradient presets sampled from the reference film. */
export const GR = {
  // pink -> violet -> blue, loops back to pink so it can slide seamlessly
  gemini:
    "linear-gradient(95deg, #ff7da9 0%, #c77dff 33%, #6f88ff 62%, #ff7da9 100%)",
  geminiSoft:
    "linear-gradient(95deg, #e0567f 0%, #a45cf2 46%, #4f7df9 88%)",
  purplePink:
    "linear-gradient(95deg, #8b5cf6 0%, #c06bf0 55%, #e879f9 100%)",
  pinkPurple:
    "linear-gradient(95deg, #f472b6 0%, #d069e8 55%, #a855f7 100%)",
  bluePurple:
    "linear-gradient(95deg, #4b7dfb 0%, #8a6bf2 55%, #c06bf0 100%)",
  purpleBlue:
    "linear-gradient(95deg, #7c5cff 0%, #a26bff 50%, #5b8cff 100%)",
  highlights:
    "linear-gradient(95deg, #4b7dfb 0%, #6f6cf6 45%, #8b5cf6 100%)",
  warm: "linear-gradient(95deg, #ffb35c 0%, #ff6f8e 55%, #c05bb5 100%)",
  ultra: "linear-gradient(180deg, #6f88ff 0%, #b06bff 35%, #ff7aa8 55%, #8f6bf5 78%, #5b8cff 100%)",
} as const;

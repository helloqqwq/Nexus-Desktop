import React, { useEffect, useState } from "react";
import {
  AbsoluteFill,
  continueRender,
  delayRender,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { FONT } from "./theme";
import { MeshBg } from "./meshbg";

/* ------------------------------------------------------------------ */
/* Font loading (Figtree variable font — Google Sans stand-in)          */
/* ------------------------------------------------------------------ */
let figtreeLoaded = false;

export const useFigtreeFont = () => {
  const [handle] = useState(() =>
    figtreeLoaded ? null : delayRender("Loading Figtree"),
  );
  useEffect(() => {
    if (figtreeLoaded || handle === null) {
      if (handle !== null) continueRender(handle);
      return;
    }
    const face = new FontFace(
      "Figtree",
      `url(${staticFile("gemini/fonts/Figtree.ttf")})`,
      { weight: "300 900", style: "normal" },
    );
    face
      .load()
      .then((loaded) => {
        (document.fonts as unknown as { add: (f: FontFace) => void }).add(loaded);
        figtreeLoaded = true;
      })
      .catch(() => undefined)
      .finally(() => continueRender(handle));
  }, [handle]);
};

/* ------------------------------------------------------------------ */
/* Light pastel backdrop: procedural drifting mesh gradient              */
/* ------------------------------------------------------------------ */
export const LightBackdrop: React.FC<{ frameOffset?: number }> = ({
  frameOffset = 0,
}) => {
  const frame = useCurrentFrame() + frameOffset;
  return (
    <AbsoluteFill style={{ backgroundColor: "#f3f4fa", overflow: "hidden" }}>
      <MeshBg time={frame / 30} />
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ */
/* 4-point sparkle (Gemini star)                                        */
/* ------------------------------------------------------------------ */
export const Star4: React.FC<{
  size?: number;
  fill?: string;
  style?: React.CSSProperties;
}> = ({ size = 24, fill = "pink", style }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" style={{ display: "block", ...style }}>
    <defs>
      <linearGradient id="star4pink" x1="0%" y1="100%" x2="100%" y2="0%">
        <stop offset="0%" stopColor="#ff8ab5" />
        <stop offset="55%" stopColor="#e0568f" />
        <stop offset="100%" stopColor="#c65bd6" />
      </linearGradient>
      <linearGradient id="star4gem" x1="0%" y1="100%" x2="100%" y2="0%">
        <stop offset="0%" stopColor="#5b8cff" />
        <stop offset="55%" stopColor="#a46bf2" />
        <stop offset="100%" stopColor="#e470b8" />
      </linearGradient>
      <linearGradient id="star4white" x1="0%" y1="100%" x2="100%" y2="0%">
        <stop offset="0%" stopColor="#ffffff" />
        <stop offset="100%" stopColor="#e7dcff" />
      </linearGradient>
    </defs>
    <path
      d="M12 0.4 C12.7 6.4 17.6 11.3 23.6 12 C17.6 12.7 12.7 17.6 12 23.6 C11.3 17.6 6.4 12.7 0.4 12 C6.4 11.3 11.3 6.4 12 0.4 Z"
      fill={
        fill === "pink"
          ? "url(#star4pink)"
          : fill === "gem"
            ? "url(#star4gem)"
            : "url(#star4white)"
      }
    />
  </svg>
);

/* ------------------------------------------------------------------ */
/* Google "G" logo (4 arcs + blue bar)                                   */
/* ------------------------------------------------------------------ */
export const GoogleG: React.FC<{ size?: number; style?: React.CSSProperties }> = ({
  size = 72,
  style,
}) => (
  <svg width={size} height={size} viewBox="0 0 64 64" style={{ display: "block", ...style }}>
    <g fill="none" strokeWidth={9}>
      <path d="M 32 8 A 24 24 0 0 0 8 32" stroke="#ea4335" />
      <path d="M 8 32 A 24 24 0 0 0 24.4 54.6" stroke="#fbbc05" />
      <path d="M 24.4 54.6 A 24 24 0 0 0 55.2 39" stroke="#34a853" />
      <path d="M 55.2 39 A 24 24 0 0 0 55.4 29.5" stroke="#4285f4" />
    </g>
    <rect x="32" y="27.5" width="24" height="9" fill="#4285f4" rx="1" />
  </svg>
);

/* ------------------------------------------------------------------ */
/* Simplified Google app icons (recognisable at 28–52 px)               */
/* ------------------------------------------------------------------ */
export const ChromeIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <circle cx="24" cy="24" r="23" fill="#fff" />
    <path d="M24 1 A23 23 0 0 1 44 13 H24 Z" fill="#ea4335" />
    <path d="M44 13 A23 23 0 0 1 24 47 L34 30 Z" fill="#fbbc05" />
    <path d="M24 47 A23 23 0 0 1 5 12 L24 24 Z" fill="#34a853" />
    <circle cx="24" cy="24" r="11" fill="#fff" />
    <circle cx="24" cy="24" r="9" fill="#4285f4" />
  </svg>
);

export const DriveIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <path d="M17 6 H31 L46 32 H32 Z" fill="#fbbc05" />
    <path d="M17 6 L2 32 L9 44 L24 18 Z" fill="#0fbd5a" />
    <path d="M9 44 H33 L41 32 H16 Z" fill="#4285f4" />
    <path d="M33 44 L41 32 H46 L39 44 Z" fill="#ea4335" />
  </svg>
);

export const GmailIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <g transform="translate(0.36, 3.63) scale(0.909, 1.09375)">
      <path d="M4 32c0 2.2 1.8 4 4 4h4V18.5L4 12.5V32z" fill="#4285f4" />
      <path d="M40 36h4c2.2 0 4-1.8 4-4V12.5L40 18.5V36z" fill="#34a853" />
      <path d="M40 8.5v10L48 12.5V10c0-4.9-5.6-7.7-9.6-4.9L40 8.5z" fill="#fbbc04" />
      <path d="M12 8.5v10L26 28.5 40 18.5v-10L26 19 12 8.5z" fill="#ea4335" />
    </g>
  </svg>
);

export const DocsIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <path d="M11 2 H29 L41 14 V42 A4 4 0 0 1 37 46 H11 A4 4 0 0 1 7 42 V6 A4 4 0 0 1 11 2 Z" fill="#4285f4" />
    <path d="M29 2 L41 14 H31.5 A2.5 2.5 0 0 1 29 11.5 Z" fill="#2a63d4" />
    <rect x="15" y="20" width="22" height="3.6" rx="1.8" fill="#fff" />
    <rect x="15" y="27" width="22" height="3.6" rx="1.8" fill="#fff" />
    <rect x="15" y="34" width="14" height="3.6" rx="1.8" fill="#fff" />
  </svg>
);

export const SheetsIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <path d="M12 2 H30 L42 14 V42 A4 4 0 0 1 38 46 H12 A4 4 0 0 1 8 42 V6 A4 4 0 0 1 12 2 Z" fill="#0f9d58" />
    <path d="M30 2 L42 14 H32.5 A2.5 2.5 0 0 1 30 11.5 Z" fill="#0b8043" />
    <rect x="15" y="21" width="20" height="17" fill="#fff" />
    <path d="M15 29.5 H35 M25 21 V38" stroke="#0f9d58" strokeWidth="2.4" />
  </svg>
);

const DocBase: React.FC<{
  size?: number;
  color: string;
  children?: React.ReactNode;
}> = ({ size = 44, color, children }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <rect x="8" y="4" width="32" height="40" rx="4" fill={color} />
    <path d="M28 4 H36 L40 12 V4 Z" fill="rgba(255,255,255,0.35)" />
    {children}
  </svg>
);

export const SlidesIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <DocBase size={size} color="#f4b400">
    <rect x="13" y="16" width="22" height="16" rx="2" fill="none" stroke="#fff" strokeWidth="2.4" />
  </DocBase>
);

export const YoutubeIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <rect x="3" y="10" width="42" height="28" rx="7" fill="#ff0000" />
    <path d="M20 17 L31 24 L20 31 Z" fill="#fff" />
  </svg>
);

export const MapsIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <defs>
      <clipPath id="mapsPinClip">
        <path d="M24 2 C14.6 2 8 9.2 8 19 C8 30 20.5 41 24 46 C27.5 41 40 30 40 19 C40 9.2 33.4 2 24 2 Z" />
      </clipPath>
    </defs>
    <g clipPath="url(#mapsPinClip)">
      <rect x="0" y="0" width="24" height="24" fill="#ea4335" />
      <rect x="24" y="0" width="24" height="24" fill="#4a80e0" />
      <rect x="0" y="24" width="24" height="24" fill="#fbbc04" />
      <rect x="24" y="24" width="24" height="24" fill="#34a853" />
    </g>
    <circle cx="24" cy="19.5" r="6.2" fill="#fff" />
  </svg>
);

export const PhotosIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <rect x="4" y="4" width="40" height="40" rx="8" fill="#fff" />
    <path d="M24 24 L24 10 A14 14 0 0 1 38 24 Z" fill="#ea4335" />
    <path d="M24 24 L38 24 A14 14 0 0 1 24 38 Z" fill="#fbbc05" />
    <path d="M24 24 L24 38 A14 14 0 0 1 10 24 Z" fill="#34a853" />
    <path d="M24 24 L10 24 A14 14 0 0 1 24 10 Z" fill="#4285f4" />
  </svg>
);

export const CalendarIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <rect x="6" y="7" width="36" height="34" rx="5" fill="#fff" stroke="#4285f4" strokeWidth="3" />
    <rect x="6" y="7" width="36" height="9" rx="4" fill="#4285f4" />
    <text x="24" y="34" textAnchor="middle" fontFamily="Arial, sans-serif" fontWeight={700} fontSize="15" fill="#4285f4">
      31
    </text>
  </svg>
);

export const MeetIcon: React.FC<{ size?: number }> = ({ size = 44 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <rect x="4" y="4" width="40" height="40" rx="10" fill="#00832d" />
    <rect x="12" y="16" width="17" height="16" rx="3" fill="#fff" />
    <path d="M29 22 L37 17 V31 L29 26 Z" fill="#fff" />
  </svg>
);

/* ------------------------------------------------------------------ */
/* Android home-screen icons                                            */
/* ------------------------------------------------------------------ */
export const PhoneAppIcon: React.FC<{ size?: number }> = ({ size = 40 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <circle cx="24" cy="24" r="22" fill="#1a73e8" />
    <path d="M16 15 C15 15 14.4 16 14.3 17 C14 21 17 29 24 33 C28 35 31 34 31.5 32.5 L29 28.6 C28.6 28 27.8 27.9 27 28.3 L24.8 29.6 C22.6 28.5 19.7 25.6 18.6 23.4 L19.9 21.2 C20.3 20.4 20.2 19.6 19.6 19.2 Z" fill="#fff" />
  </svg>
);

export const MessagesAppIcon: React.FC<{ size?: number }> = ({ size = 40 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <circle cx="24" cy="24" r="22" fill="#1a73e8" />
    <path d="M14 16 H34 V30 H22 L16 35 V30 H14 Z" fill="#fff" />
  </svg>
);

export const GeminiAppIcon: React.FC<{ size?: number }> = ({ size = 40 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <rect x="2" y="2" width="44" height="44" rx="12" fill="#fff" />
    <path
      d="M24 6 C25 17 31 23 42 24 C31 25 25 31 24 42 C23 31 17 25 6 24 C17 23 23 17 24 6 Z"
      fill="url(#gemAppGrad)"
    />
    <defs>
      <linearGradient id="gemAppGrad" x1="0%" y1="100%" x2="100%" y2="0%">
        <stop offset="0%" stopColor="#4f7df9" />
        <stop offset="50%" stopColor="#a46bf2" />
        <stop offset="100%" stopColor="#e4669c" />
      </linearGradient>
    </defs>
  </svg>
);

export const CameraAppIcon: React.FC<{ size?: number }> = ({ size = 40 }) => (
  <svg width={size} height={size} viewBox="0 0 48 48" style={{ display: "block" }}>
    <circle cx="24" cy="24" r="22" fill="#2b2c30" />
    <rect x="12" y="16" width="24" height="17" rx="4" fill="#e8eaed" />
    <circle cx="24" cy="24.5" r="5.6" fill="#2b2c30" />
    <circle cx="24" cy="24.5" r="3" fill="#e8eaed" />
  </svg>
);

export const GoogleGIcon: React.FC<{ size?: number }> = ({ size = 14 }) => (
  <GoogleG size={size} />
);

/* ------------------------------------------------------------------ */
/* Text styles                                                          */
/* ------------------------------------------------------------------ */
export const uiText = (size = 12, color = "#3c4043", weight = 400): React.CSSProperties => ({
  fontFamily: FONT,
  fontSize: size,
  color,
  fontWeight: weight,
  lineHeight: 1.35,
});

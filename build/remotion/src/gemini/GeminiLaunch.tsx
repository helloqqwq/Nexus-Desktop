import React from "react";
import { AbsoluteFill, Sequence, staticFile } from "remotion";
import { Audio } from "@remotion/media";
import { useFigtreeFont } from "./bits";
import { FONT } from "./theme";
import { S1Intro } from "./scenes/s1";
import { S2Today } from "./scenes/s2";
import { S3Gemini } from "./scenes/s3";
import { S4AppUI } from "./scenes/s4";
import { S5Phones } from "./scenes/s5";
import { S6Advanced } from "./scenes/s6";
import { S7Dark } from "./scenes/s7";
import { S8Ultra } from "./scenes/s8";
import { S9Google } from "./scenes/s9";

/**
 * 1:1 Remotion recreation of the 74s AI product launch reference film
 * (1024x576 @ 30fps). Timeline is split into 9 scenes that share the
 * text-animation primitives in ./fx.tsx.
 */
export const GeminiLaunch: React.FC = () => {
  useFigtreeFont();
  return (
    <AbsoluteFill style={{ backgroundColor: "#070709", fontFamily: FONT, overflow: "hidden" }}>
      <Audio src={staticFile("gemini/audio.m4a")} />

      {/* 0.00 – 11.77  kinetic typography on light pastel */}
      <Sequence from={0} durationInFrames={353}>
        <S1Intro />
      </Sequence>
      {/* 11.77 – 13.80  page swing → "Today" → "Today, Bard is becoming" */}
      <Sequence from={353} durationInFrames={61}>
        <S2Today />
      </Sequence>
      {/* 13.80 – 17.30  letters lift into smoke → Gemini wordmark */}
      <Sequence from={414} durationInFrames={105}>
        <S3Gemini />
      </Sequence>
      {/* 17.30 – 27.00  app window → wall → icon cloud → input → answer */}
      <Sequence from={519} durationInFrames={291}>
        <S4AppUI />
      </Sequence>
      {/* 27.00 – 48.00  And more → phones → caption → hearts → But that's not all */}
      <Sequence from={810} durationInFrames={630}>
        <S5Phones />
      </Sequence>
      {/* 48.00 – 53.30  Introducing → dropdown → Gemini Advanced → dark laptop */}
      <Sequence from={1440} durationInFrames={159}>
        <S6Advanced />
      </Sequence>
      {/* 53.30 – 64.30  Our most capable AI → reasoning / coding / and more → With access to */}
      <Sequence from={1599} durationInFrames={330}>
        <S7Dark />
      </Sequence>
      {/* 64.30 – 70.00  Ultra 1.0 ring → Experience Gemini */}
      <Sequence from={1929} durationInFrames={171}>
        <S8Ultra />
      </Sequence>
      {/* 70.00 – 74.00  sparkle → Google G */}
      <Sequence from={2100} durationInFrames={120}>
        <S9Google />
      </Sequence>
    </AbsoluteFill>
  );
};

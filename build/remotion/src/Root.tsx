import React from "react";
import { Composition } from "remotion";
import { NexusDemo, NexusDemoEN, durationOf } from "./NexusDemo";
import { DEMO } from "./demo-meta";
import { DEMO_EN } from "./demo-meta-en";
import { GeminiLaunch } from "./gemini/GeminiLaunch";
import { NexusPromo } from "./promo/Promo";
import { ClickSpeed, CLICK_SPEED_DURATION } from "./speed/ClickSpeed";
import { FileMerge, FILE_MERGE_DURATION } from "./speed/FileMerge";
import { DocLookup, DOC_LOOKUP_DURATION } from "./speed/DocLookup";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="NexusDemo"
        component={NexusDemo}
        durationInFrames={durationOf(DEMO)}
        fps={30}
        width={1600}
        height={960}
      />
      <Composition
        id="NexusDemoEN"
        component={NexusDemoEN}
        durationInFrames={durationOf(DEMO_EN)}
        fps={30}
        width={1600}
        height={960}
      />
      <Composition
        id="GeminiLaunch"
        component={GeminiLaunch}
        durationInFrames={2220}
        fps={30}
        width={1024}
        height={576}
      />
      <Composition
        id="NexusPromo"
        component={NexusPromo}
        durationInFrames={3036}
        fps={60}
        width={2560}
        height={1440}
      />
      <Composition
        id="ClickSpeed"
        component={ClickSpeed}
        durationInFrames={CLICK_SPEED_DURATION}
        fps={60}
        width={1920}
        height={1080}
      />
      <Composition
        id="FileMerge"
        component={FileMerge}
        durationInFrames={FILE_MERGE_DURATION}
        fps={60}
        width={1920}
        height={1080}
      />
      <Composition
        id="DocLookup"
        component={DocLookup}
        durationInFrames={DOC_LOOKUP_DURATION}
        fps={60}
        width={1920}
        height={1080}
      />
    </>
  );
};

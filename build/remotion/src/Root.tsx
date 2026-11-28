import React from "react";
import { Composition } from "remotion";
import { NexusDemo, NexusDemoEN, durationOf } from "./NexusDemo";
import { DEMO } from "./demo-meta";
import { DEMO_EN } from "./demo-meta-en";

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
    </>
  );
};

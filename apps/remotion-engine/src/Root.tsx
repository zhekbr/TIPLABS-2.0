import React from "react";
import { Composition } from "remotion";
import { ElementarDocumentary } from "./compositions/ElementarDocumentary";
import { TEST_HOOK_PROPS, TestHookComposition } from "./compositions/TestHookComposition";
import type { ElementarDocumentaryProps } from "./types";

const FPS = 30;

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="ElementarDocumentary"
        component={ElementarDocumentary as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={Math.max(
          30,
          Math.ceil((TEST_HOOK_PROPS.manifest.total_duration_ms / 1000) * FPS),
        )}
        fps={FPS}
        width={1920}
        height={1080}
        defaultProps={TEST_HOOK_PROPS as unknown as Record<string, unknown>}
        calculateMetadata={({ props }) => {
          const typed = props as unknown as ElementarDocumentaryProps;
          const totalMs = typed.manifest?.total_duration_ms || 10000;
          return {
            durationInFrames: Math.max(30, Math.ceil((totalMs / 1000) * FPS)),
            fps: FPS,
            width: 1920,
            height: 1080,
          };
        }}
      />

      <Composition
        id="TestHookComposition"
        component={TestHookComposition}
        durationInFrames={Math.ceil((TEST_HOOK_PROPS.manifest.total_duration_ms / 1000) * FPS)}
        fps={FPS}
        width={1920}
        height={1080}
      />
    </>
  );
};

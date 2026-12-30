import React from "react";
import { AbsoluteFill, OffthreadVideo, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface FootageRealProps {
  beat: Beat;
}

export const FootageReal: React.FC<FootageRealProps> = ({ beat }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

  const rawSrc = beat.media.origem_url || "";
  const hasVideo = Boolean(rawSrc && /\.(mp4|mov|webm|mkv)(\?|$)/i.test(rawSrc));
  if (!hasVideo) {
    throw new Error(
      `[FootageReal] Beat '${beat.beat_id}' sem clipe de vídeo real em media.origem_url ('${rawSrc}'). Placeholder não renderiza.`,
    );
  }

  const src = rawSrc.startsWith("static:") ? staticFile(rawSrc.slice("static:".length)) : rawSrc;
  const subtleZoom = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.05], {
    extrapolateRight: "clamp",
  });

  // Crédito de fonte só aparece se houver vídeo real E campo de licença preenchido
  const showCredit = Boolean(beat.media.credito && beat.media.licenca);

  return (
    <AbsoluteFill style={{ backgroundColor: "#0A0B0E", overflow: "hidden" }}>
      <OffthreadVideo
        src={src}
        muted={!beat.media.mute_narration}
        volume={beat.media.mute_narration ? 1 : 0}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          transform: `scale(${subtleZoom})`,
        }}
      />

      {showCredit ? (
        <div
          style={{
            position: "absolute",
            top: 34,
            left: 42,
            padding: "8px 16px",
            backgroundColor: "rgba(12, 12, 14, 0.72)",
            borderRadius: 6,
            color: "rgba(255, 255, 255, 0.85)",
            fontFamily: "'Inter', sans-serif",
            fontSize: 18,
            fontWeight: 600,
            letterSpacing: "0.03em",
          }}
        >
          ▶ {beat.media.credito}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

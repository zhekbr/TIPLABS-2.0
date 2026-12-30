import React from "react";
import { AbsoluteFill, OffthreadVideo, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface FootageRealProps {
  beat: Beat;
}

function findTagFrame(beat: Beat, tag: string, fallbackFrame: number, fps: number): number {
  const cleanTag = tag.toLowerCase().replace(/[^a-z0-9]/g, "");
  const words = beat.audio.word_timestamps ?? [];
  for (const w of words) {
    const cleanW = w.word.toLowerCase().replace(/[^a-z0-9]/g, "");
    if (cleanW === cleanTag || (cleanTag.length >= 4 && cleanW.includes(cleanTag.slice(0, 5)))) {
      return Math.max(0, Math.round((w.start_ms / 1000) * fps));
    }
  }
  return fallbackFrame;
}

const STICKER_POSITIONS: Array<{ top: number; left?: number; right?: number; rot: number; accent?: boolean }> = [
  { top: 150, left: 110, rot: -4, accent: true },
  { top: 270, right: 130, rot: 3 },
  { top: 430, left: 150, rot: -2 },
  { top: 550, right: 160, rot: 4, accent: true },
  { top: 690, left: 180, rot: -3 },
  { top: 710, right: 200, rot: 2 },
  { top: 170, right: 440, rot: -2 },
];

export const FootageReal: React.FC<FootageRealProps> = ({ beat }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const rawSrc = beat.media.origem_url || "";
  const hasVideo = Boolean(rawSrc && /\.(mp4|mov|webm|mkv)(\?|$)/i.test(rawSrc));
  if (!hasVideo) {
    throw new Error(
      `[FootageReal] Beat '${beat.beat_id}' sem clipe de vídeo real em media.origem_url ('${rawSrc}'). Placeholder não renderiza.`,
    );
  }

  const src = rawSrc.startsWith("static:") ? staticFile(rawSrc.slice("static:".length)) : rawSrc;
  const subtleZoom = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.06], {
    extrapolateRight: "clamp",
  });

  const showCredit = Boolean(beat.media.credito && beat.media.licenca);
  const brandTags = beat.media.visual_props?.brand_tags ?? [];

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
          filter: brandTags.length > 0 ? "brightness(0.82) contrast(1.06)" : undefined,
        }}
      />

      {/* Etiquetas de marcas coladas entrando uma a uma na palavra falada sobre o footage */}
      {brandTags.map((tag, idx) => {
        const pos = STICKER_POSITIONS[idx % STICKER_POSITIONS.length]!;
        const triggerFrame = findTagFrame(beat, tag, Math.round(fps * (1.2 + idx * 1.1)), fps);
        const pop = spring({
          frame: Math.max(0, frame - triggerFrame),
          fps,
          config: { damping: 12, stiffness: 190, mass: 0.7 },
        });
        if (frame < triggerFrame) return null;

        return (
          <div
            key={tag}
            style={{
              position: "absolute",
              top: pos.top,
              left: pos.left,
              right: pos.right,
              padding: "16px 32px",
              borderRadius: 10,
              backgroundColor: pos.accent ? "rgba(229, 57, 53, 0.94)" : "rgba(18, 22, 32, 0.92)",
              border: pos.accent ? "2px solid #FF8A80" : "2px solid rgba(255,255,255,0.28)",
              color: "#FFFFFF",
              fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
              fontSize: 38,
              fontWeight: 900,
              letterSpacing: "0.02em",
              boxShadow: "0 18px 36px rgba(0,0,0,0.62)",
              transform: `scale(${pop}) rotate(${pos.rot}deg)`,
              opacity: pop,
            }}
          >
            {tag}
          </div>
        );
      })}

      {showCredit ? (
        <div
          style={{
            position: "absolute",
            top: 32,
            left: 48,
            padding: "8px 16px",
            backgroundColor: "rgba(12, 12, 14, 0.76)",
            borderRadius: 6,
            color: "rgba(255, 255, 255, 0.88)",
            fontFamily: "'Inter', sans-serif",
            fontSize: 17,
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

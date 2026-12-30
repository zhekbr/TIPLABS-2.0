import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface QuoteCardProps {
  beat: Beat;
}

export const QuoteCard: React.FC<QuoteCardProps> = ({ beat }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  if (!beat.fonte || !beat.fonte.nome || !beat.fonte.url_ou_doi) {
    throw new Error(
      `[QuoteCard] Beat '${beat.beat_id}' exige documento-fonte completo em beat.fonte. Placeholder não renderiza.`,
    );
  }

  // Slow push-in contínuo (1.0 -> 1.05 ao longo do beat)
  const pushIn = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.05], {
    extrapolateRight: "clamp",
  });

  // Entradas escalonadas a cada ~2.5s
  const quoteEnter = spring({ frame, fps, config: { damping: 16, stiffness: 120 } });
  const authorFrame = Math.round(fps * 2.6);
  const authorEnter = spring({
    frame: Math.max(0, frame - authorFrame),
    fps,
    config: { damping: 16, stiffness: 130 },
  });
  const sourceFrame = Math.round(fps * 5.2);
  const sourceEnter = spring({
    frame: Math.max(0, frame - sourceFrame),
    fps,
    config: { damping: 18, stiffness: 130 },
  });

  const authorName = beat.autoridade?.nome || beat.media.credito || "Especialista";
  const authorRole = beat.autoridade?.cargo_ou_instituicao || "";
  const source = `${beat.fonte.nome} (${beat.fonte.data})`;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0E1015",
        justifyContent: "center",
        alignItems: "center",
        padding: "0 160px",
        overflow: "hidden",
        fontFamily: "'Georgia', serif",
      }}
    >
      <div
        style={{
          maxWidth: 1360,
          borderLeft: "6px solid #E53935",
          paddingLeft: 48,
          transform: `scale(${pushIn}) translateY(${interpolate(quoteEnter, [0, 1], [28, 0])}px)`,
          opacity: quoteEnter,
        }}
      >
        <div
          style={{
            color: "#FFFFFF",
            fontSize: 46,
            lineHeight: 1.38,
            fontStyle: "italic",
          }}
        >
          “{beat.narration_text}”
        </div>

        <div
          style={{
            marginTop: 36,
            fontFamily: "'Inter', sans-serif",
            color: "#FF5252",
            fontSize: 28,
            fontWeight: 800,
            opacity: authorEnter,
            transform: `translateX(${interpolate(authorEnter, [0, 1], [-18, 0])}px)`,
          }}
        >
          {authorName}
        </div>
        {authorRole ? (
          <div
            style={{
              marginTop: 6,
              fontFamily: "'Inter', sans-serif",
              color: "rgba(255,255,255,0.74)",
              fontSize: 22,
              opacity: authorEnter,
            }}
          >
            {authorRole}
          </div>
        ) : null}

        <div
          style={{
            marginTop: 18,
            fontFamily: "'Inter', sans-serif",
            color: "rgba(255,255,255,0.48)",
            fontSize: 16,
            textTransform: "uppercase",
            letterSpacing: "0.08em",
            opacity: sourceEnter,
          }}
        >
          FONTE: {source}
        </div>
      </div>
    </AbsoluteFill>
  );
};

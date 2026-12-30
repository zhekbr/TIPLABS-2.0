import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface SocialCardProps {
  beat: Beat;
  community?: string;
  author?: string;
}

function extractCommunityFromUrl(url: string): string {
  const match = url.match(/reddit\.com\/(r\/[^/]+)/i);
  if (match && match[1]) return match[1];
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "Fórum Público";
  }
}

export const SocialCard: React.FC<SocialCardProps> = ({ beat, community, author }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const sourceUrl = beat.relato?.url || "";
  const hasVerifiedUrl = /^https?:\/\/\S+/i.test(sourceUrl);
  const quote = beat.relato?.citacao_literal || "";
  if (!hasVerifiedUrl || !quote) {
    throw new Error(
      `[SocialCard] Beat '${beat.beat_id}' exige relato com URL http(s) válida e citação literal. Placeholder não renderiza.`,
    );
  }

  // Slow push-in contínuo (1.0 -> 1.05)
  const pushIn = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.05], {
    extrapolateRight: "clamp",
  });

  const enter = spring({ frame, fps, config: { damping: 15, stiffness: 130, mass: 0.8 } });
  const quoteFrame = Math.round(fps * 2.2);
  const quoteEnter = spring({
    frame: Math.max(0, frame - quoteFrame),
    fps,
    config: { damping: 16, stiffness: 140 },
  });
  const urlFrame = Math.round(fps * 4.8);
  const urlEnter = spring({
    frame: Math.max(0, frame - urlFrame),
    fps,
    config: { damping: 18, stiffness: 140 },
  });

  const communityName = community || extractCommunityFromUrl(sourceUrl);
  const dateLabel = beat.relato?.capturado_em ? beat.relato.capturado_em.slice(0, 10) : "";

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#101216",
        backgroundImage: "radial-gradient(rgba(255,255,255,0.06) 1px, transparent 1px)",
        backgroundSize: "24px 24px",
        justifyContent: "center",
        alignItems: "center",
        overflow: "hidden",
        fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
      }}
    >
      <div
        style={{
          width: 1140,
          padding: "44px 52px",
          backgroundColor: "#181B22",
          border: "1px solid rgba(255,255,255,0.12)",
          borderRadius: 16,
          boxShadow: "0 28px 64px rgba(0,0,0,0.6)",
          transform: `scale(${pushIn}) translateY(${interpolate(enter, [0, 1], [36, 0])}px)`,
          opacity: enter,
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 26,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <div
              style={{
                width: 44,
                height: 44,
                borderRadius: "50%",
                backgroundColor: "#FF4500",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "#FFF",
                fontWeight: 800,
                fontSize: 20,
              }}
            >
              r/
            </div>
            <div>
              <div style={{ color: "#FFFFFF", fontSize: 22, fontWeight: 700 }}>{communityName}</div>
              <div style={{ color: "rgba(255,255,255,0.6)", fontSize: 16 }}>
                {author || (hasVerifiedUrl ? "Relato verificado" : "Relato público")}
              </div>
            </div>
          </div>

          {dateLabel ? (
            <div style={{ color: "rgba(255,255,255,0.48)", fontSize: 17, fontWeight: 500 }}>
              {dateLabel}
            </div>
          ) : null}
        </div>

        <div
          style={{
            color: "#F3F4F6",
            fontSize: 36,
            lineHeight: 1.4,
            fontWeight: 500,
            opacity: interpolate(quoteEnter, [0, 1], [0.45, 1]),
          }}
        >
          “{quote}”
        </div>

        <div
          style={{
            marginTop: 24,
            fontSize: 15,
            color: "rgba(255,255,255,0.42)",
            opacity: urlEnter,
          }}
        >
          FONTE: {sourceUrl}
        </div>
      </div>
    </AbsoluteFill>
  );
};

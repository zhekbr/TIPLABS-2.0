import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface QuoteCardProps {
  beat: Beat;
}

function resolveSrc(raw: string): string {
  return raw.startsWith("static:") ? staticFile(raw.slice("static:".length)) : raw;
}

export const QuoteCard: React.FC<QuoteCardProps> = ({ beat }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  if (!beat.fonte || !beat.fonte.nome || !beat.fonte.url_ou_doi) {
    throw new Error(
      `[QuoteCard] Beat '${beat.beat_id}' exige documento-fonte completo em beat.fonte. Placeholder não renderiza.`,
    );
  }

  const bgRaw = beat.media.visual_props?.background_image_url || "";
  const bgSrc = bgRaw ? resolveSrc(bgRaw) : "";
  const portraitRaw = beat.media.visual_props?.portrait_image_url || beat.media.origem_url || "";
  const hasPortrait = Boolean(portraitRaw && /\.(jpg|jpeg|png|webp)(\?|$)/i.test(portraitRaw));
  const portraitSrc = hasPortrait ? resolveSrc(portraitRaw) : "";

  const bgScale = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.04, 1.12], {
    extrapolateRight: "clamp",
  });
  const pushIn = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.05], {
    extrapolateRight: "clamp",
  });

  const portraitEnter = spring({ frame, fps, config: { damping: 16, stiffness: 120 } });
  const quoteEnter = spring({
    frame: Math.max(0, frame - Math.round(fps * 0.4)),
    fps,
    config: { damping: 16, stiffness: 125 },
  });
  const authorEnter = spring({
    frame: Math.max(0, frame - Math.round(fps * 1.4)),
    fps,
    config: { damping: 16, stiffness: 130 },
  });

  const authorName = beat.autoridade?.nome || beat.media.credito || "Authority";
  const authorRole = beat.autoridade?.cargo_ou_instituicao || "";
  const source =
    beat.media.visual_props?.source_override || `${beat.fonte.nome} (${beat.fonte.data})`;
  const photoCredit = beat.media.credito || "";

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0E1015",
        justifyContent: "center",
        alignItems: "center",
        padding: "0 90px",
        overflow: "hidden",
        fontFamily: "'Georgia', serif",
      }}
    >
      {/* Camada 1: Fundo fotográfico real desfocado */}
      {bgSrc ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <Img
            src={bgSrc}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              filter: "blur(8px) brightness(0.36) saturate(0.8)",
              transform: `scale(${bgScale})`,
            }}
          />
          <AbsoluteFill
            style={{
              background:
                "linear-gradient(110deg, rgba(10,12,18,0.88) 0%, rgba(10,12,18,0.70) 60%, rgba(10,12,18,0.85) 100%)",
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Camada 2: Retrato real da autoridade + Citação documental em colagem */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 64,
          maxWidth: 1680,
          width: "100%",
          transform: `scale(${pushIn})`,
          transformOrigin: "center center",
          marginTop: -20,
        }}
      >
        {portraitSrc ? (
          <div
            style={{
              flexShrink: 0,
              width: 520,
              borderRadius: 16,
              overflow: "hidden",
              border: "3px solid rgba(255,255,255,0.22)",
              boxShadow: "0 30px 70px rgba(0,0,0,0.75)",
              backgroundColor: "#141821",
              opacity: portraitEnter,
              transform: `translateY(${interpolate(portraitEnter, [0, 1], [40, 0])}px) rotate(-1.5deg)`,
            }}
          >
            <Img
              src={portraitSrc}
              style={{
                width: "100%",
                height: 580,
                objectFit: "cover",
                objectPosition: "center top",
                display: "block",
              }}
            />
            {photoCredit ? (
              <div
                style={{
                  padding: "10px 16px",
                  backgroundColor: "rgba(10,12,18,0.9)",
                  fontFamily: "'Inter', sans-serif",
                  fontSize: 14,
                  color: "rgba(255,255,255,0.72)",
                }}
              >
                Photo: {photoCredit}
              </div>
            ) : null}
          </div>
        ) : null}

        <div
          style={{
            flex: 1,
            borderLeft: "6px solid #E53935",
            paddingLeft: 44,
            opacity: quoteEnter,
            transform: `translateY(${interpolate(quoteEnter, [0, 1], [28, 0])}px)`,
          }}
        >
          <div
            style={{
              fontFamily: "'Inter', sans-serif",
              fontSize: 20,
              fontWeight: 800,
              letterSpacing: "0.14em",
              textTransform: "uppercase",
              color: "#FF5252",
              marginBottom: 18,
            }}
          >
            OFFICIAL RECORD
          </div>
          <div
            style={{
              color: "#FFFFFF",
              fontSize: 36,
              lineHeight: 1.4,
              fontStyle: beat.media.visual_props?.literal_quote ? "italic" : "normal",
            }}
          >
            {beat.media.visual_props?.literal_quote
              ? `“${beat.media.visual_props.literal_quote}”`
              : beat.narration_text}
          </div>

          <div
            style={{
              marginTop: 32,
              fontFamily: "'Inter', sans-serif",
              color: "#FF5252",
              fontSize: 32,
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
                color: "rgba(255,255,255,0.82)",
                fontSize: 22,
                fontWeight: 600,
                opacity: authorEnter,
              }}
            >
              {authorRole}
            </div>
          ) : null}
        </div>
      </div>

      {/* Rodapé de fonte em zona segura superior-esquerda */}
      <div
        style={{
          position: "absolute",
          top: 32,
          left: 48,
          maxWidth: 1200,
          padding: "8px 16px",
          borderRadius: 6,
          backgroundColor: "rgba(10, 12, 18, 0.78)",
          fontFamily: "'Inter', sans-serif",
          color: "rgba(255,255,255,0.84)",
          fontSize: 16,
          fontWeight: 600,
          textTransform: "uppercase",
          letterSpacing: "0.06em",
        }}
      >
        SOURCE: {source}
      </div>
    </AbsoluteFill>
  );
};

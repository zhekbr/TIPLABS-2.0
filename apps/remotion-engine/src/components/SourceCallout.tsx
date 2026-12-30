import React from "react";
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface SourceCalloutProps {
  beat: Beat;
  highlightNumber?: string;
}

const NUMBER_RE = /(\$?\d[\d.,]*%?|\b\d+\s*(?:milh[õo]es|bilh[õo]es|million|billion|tons?|toneladas?)\b)/i;

function findNumberTriggerFrame(beat: Beat, fps: number): number {
  const words = beat.audio.word_timestamps ?? [];
  for (const w of words) {
    if (/\d/.test(w.word)) {
      return Math.max(0, Math.round((w.start_ms / 1000) * fps));
    }
  }
  return 0;
}

function splitClaimWithNumber(text: string, explicitNumber?: string): [string, string, string] {
  if (explicitNumber && text.includes(explicitNumber)) {
    const idx = text.indexOf(explicitNumber);
    return [text.slice(0, idx), explicitNumber, text.slice(idx + explicitNumber.length)];
  }
  const match = text.match(NUMBER_RE);
  if (!match || match.index === undefined) {
    return [text, "", ""];
  }
  return [
    text.slice(0, match.index),
    match[0],
    text.slice(match.index + match[0].length),
  ];
}

export const SourceCallout: React.FC<SourceCalloutProps> = ({ beat, highlightNumber }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const triggerFrame = findNumberTriggerFrame(beat, fps);
  const localFrame = Math.max(0, frame - triggerFrame);

  const progress = spring({
    frame: localFrame,
    fps,
    config: { damping: 16, stiffness: 160, mass: 0.7 },
  });

  const opacity = frame < triggerFrame ? 0 : interpolate(progress, [0, 1], [0, 1]);
  const translateY = interpolate(progress, [0, 1], [28, 0]);
  const [before, keyNumber, after] = splitClaimWithNumber(beat.narration_text, highlightNumber);

  const sourceLabel = beat.fonte
    ? `${beat.fonte.nome}${beat.fonte.data ? ` (${beat.fonte.data})` : ""}`
    : beat.media.credito || "";

  // Fase 4: Pergunta central em tela cheia / card grande centralizado (proibido card minúsculo no canto)
  if (beat.is_central_question) {
    const centralSpring = spring({
      frame,
      fps,
      config: { damping: 16, stiffness: 120, mass: 0.8 },
    });
    const lineSpring = spring({
      frame: Math.max(0, frame - 10),
      fps,
      config: { damping: 18, stiffness: 130 },
    });
    const bgRaw = beat.media.visual_props?.background_image_url || "";
    const bgSrc = bgRaw
      ? bgRaw.startsWith("static:")
        ? staticFile(bgRaw.slice("static:".length))
        : bgRaw
      : "";
    return (
      <div
        style={{
          position: "absolute",
          inset: 0,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          alignItems: "center",
          padding: "0 140px",
          background: "radial-gradient(circle at 50% 45%, rgba(28,32,44,0.88) 0%, rgba(10,12,18,0.96) 100%)",
          fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
          overflow: "hidden",
        }}
      >
        {bgSrc ? (
          <Img
            src={bgSrc}
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              objectFit: "cover",
              opacity: 0.22,
              filter: "blur(8px) saturate(0.7)",
              transform: `scale(${interpolate(centralSpring, [0, 1], [1.02, 1.08])})`,
            }}
          />
        ) : null}

        <div
          style={{
            position: "relative",
            maxWidth: 1440,
            textAlign: "center",
            color: "#FFFFFF",
            fontSize: 60,
            lineHeight: 1.24,
            fontWeight: 800,
            letterSpacing: "-0.02em",
            opacity: centralSpring,
            transform: `scale(${interpolate(centralSpring, [0, 1], [0.95, 1.02])})`,
          }}
        >
          <span>{before}</span>
          {keyNumber ? (
            <span style={{ color: "#FF4D4D", fontStyle: "italic", padding: "0 6px" }}>
              {keyNumber}
            </span>
          ) : null}
          <span>{after}</span>
        </div>

        <div
          style={{
            position: "relative",
            height: 7,
            width: `${Math.round(lineSpring * 460)}px`,
            backgroundColor: "#E53935",
            borderRadius: 4,
            marginTop: 34,
          }}
        />

        {sourceLabel ? (
          <div
            style={{
              position: "absolute",
              top: 32,
              left: 48,
              maxWidth: 1200,
              padding: "8px 16px",
              borderRadius: 6,
              backgroundColor: "rgba(10, 12, 18, 0.72)",
              fontSize: 16,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
              color: "rgba(255, 255, 255, 0.72)",
              fontWeight: 600,
            }}
          >
            SOURCE: {sourceLabel}
          </div>
        ) : null}
      </div>
    );
  }

  return (
    <div
      style={{
        position: "absolute",
        left: 64,
        bottom: 120,
        maxWidth: 820,
        padding: "22px 28px",
        backgroundColor: "rgba(15, 15, 15, 0.88)",
        borderLeft: "5px solid #E53935",
        borderRadius: 8,
        boxShadow: "0 18px 42px rgba(0, 0, 0, 0.55)",
        opacity,
        transform: `translateY(${translateY}px)`,
        fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
      }}
    >
      <div
        style={{
          color: "#FFFFFF",
          fontSize: 32,
          lineHeight: 1.32,
          fontWeight: 600,
          letterSpacing: "-0.01em",
        }}
      >
        <span>{before}</span>
        {keyNumber ? (
          <span
            style={{
              color: "#FF4D4D",
              fontStyle: "italic",
              fontWeight: 800,
              padding: "0 4px",
            }}
          >
            {keyNumber}
          </span>
        ) : null}
        <span>{after}</span>
      </div>

      <div
        style={{
          marginTop: 12,
          fontSize: 16,
          letterSpacing: "0.06em",
          textTransform: "uppercase",
          color: "rgba(255, 255, 255, 0.56)",
          fontWeight: 500,
        }}
      >
        FONTE: {sourceLabel}
      </div>
    </div>
  );
};

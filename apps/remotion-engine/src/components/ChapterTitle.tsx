import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export interface ChapterTitleProps {
  title: string;
  chapterNumber?: number;
}

export const ChapterTitle: React.FC<ChapterTitleProps> = ({ title, chapterNumber }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const textSpring = spring({
    frame,
    fps,
    config: { damping: 18, stiffness: 150 },
  });
  const lineSpring = spring({
    frame: Math.max(0, frame - 8),
    fps,
    config: { damping: 16, stiffness: 130 },
  });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#000000",
        justifyContent: "center",
        alignItems: "center",
        padding: "0 140px",
        fontFamily: "'Oswald', 'Arial Narrow', 'Inter', sans-serif",
      }}
    >
      <div
        style={{
          textAlign: "center",
          opacity: textSpring,
          transform: `translateY(${interpolate(textSpring, [0, 1], [24, 0])}px)`,
        }}
      >
        {chapterNumber !== undefined ? (
          <div
            style={{
              fontSize: 24,
              letterSpacing: "0.24em",
              color: "rgba(255,255,255,0.52)",
              marginBottom: 16,
              fontWeight: 600,
            }}
          >
            CAPÍTULO 0{chapterNumber}
          </div>
        ) : null}

        <div
          style={{
            color: "#FFFFFF",
            fontSize: 84,
            fontWeight: 800,
            textTransform: "uppercase",
            letterSpacing: "0.02em",
            lineHeight: 1.08,
          }}
        >
          {title}
        </div>

        {/* Sublinhado vermelho (PRD Seção 4) */}
        <div
          style={{
            height: 8,
            width: `${Math.round(lineSpring * 420)}px`,
            backgroundColor: "#E53935",
            margin: "24px auto 0 auto",
            borderRadius: 2,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};

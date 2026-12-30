import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import type { WordTimestamp } from "../types";

export interface WordSubtitlesProps {
  words: WordTimestamp[];
}

export const WordSubtitles: React.FC<WordSubtitlesProps> = ({ words }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  if (!words || words.length === 0) return null;

  const currentMs = (frame / fps) * 1000;
  let activeIdx = words.findIndex((w) => currentMs >= w.start_ms && currentMs <= w.end_ms);
  if (activeIdx === -1) {
    // Mantém a última palavra já falada em destaque até a próxima
    for (let i = words.length - 1; i >= 0; i--) {
      if (currentMs >= words[i]!.start_ms) {
        activeIdx = i;
        break;
      }
    }
  }
  if (activeIdx === -1) return null;

  // Exibe janela de 6 palavras centrada no bloco atual
  const windowSize = 6;
  const pageStart = Math.floor(activeIdx / windowSize) * windowSize;
  const slice = words.slice(pageStart, pageStart + windowSize);

  return (
    <div
      style={{
        position: "absolute",
        bottom: 42,
        left: 0,
        right: 0,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          padding: "10px 24px",
          backgroundColor: "rgba(10, 10, 12, 0.78)",
          borderRadius: 8,
          display: "flex",
          gap: 10,
          alignItems: "center",
          fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
          fontSize: 30,
          fontWeight: 700,
        }}
      >
        {slice.map((item, idx) => {
          const isCurrent = pageStart + idx === activeIdx;
          return (
            <span
              key={`${item.start_ms}_${idx}`}
              style={{
                color: isCurrent ? "#FFE066" : "#FFFFFF",
                transform: isCurrent ? "scale(1.06)" : "scale(1)",
                transition: "transform 80ms linear",
              }}
            >
              {item.word}
            </span>
          );
        })}
      </div>
    </div>
  );
};

import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat, HighlightBox } from "../types";

export interface PdfAcademicoProps {
  beat: Beat;
}

function resolveSrc(raw: string): string {
  return raw.startsWith("static:") ? staticFile(raw.slice("static:".length)) : raw;
}

function normalizeBox(box: HighlightBox): { x: number; y: number; w: number; h: number } {
  if (
    box.x !== undefined &&
    box.x !== null &&
    box.y !== undefined &&
    box.y !== null &&
    box.w !== undefined &&
    box.w !== null &&
    box.h !== undefined &&
    box.h !== null
  ) {
    return { x: box.x, y: box.y, w: box.w, h: box.h };
  }
  const w = Math.max(0.02, box.x1 - box.x0);
  const h = Math.max(0.015, box.y1 - box.y0);
  return {
    x: box.x0 > 1 ? box.x0 / 1000 : box.x0,
    y: box.y0 > 1 ? box.y0 / 1000 : box.y0,
    w: w > 1 ? w / 1000 : w,
    h: h > 1 ? h / 1000 : h,
  };
}

function findAnchorFrame(beat: Beat, anchorWord: string | null | undefined, fallbackFrame: number, fps: number): number {
  if (!anchorWord) return fallbackFrame;
  const target = anchorWord.toLowerCase().replace(/[^a-z0-9]/g, "");
  const words = beat.audio.word_timestamps ?? [];
  for (const w of words) {
    const clean = w.word.toLowerCase().replace(/[^a-z0-9]/g, "");
    if (clean === target || (target.length >= 4 && clean.includes(target))) {
      return Math.max(0, Math.round((w.start_ms / 1000) * fps));
    }
  }
  return fallbackFrame;
}

export const PdfAcademico: React.FC<PdfAcademicoProps> = ({ beat }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const rawImg = beat.media.origem_url || "";
  const resolvedImgSrc = rawImg ? resolveSrc(rawImg) : "";
  const bgRaw = beat.media.visual_props?.background_image_url || "";
  const bgSrc = bgRaw ? resolveSrc(bgRaw) : "";

  const isLandscapeScreenshot = /1920px|screenshot/i.test(rawImg);
  const docW = isLandscapeScreenshot ? 1560 : 1120;
  const docH = isLandscapeScreenshot ? 878 : 1580;

  // Prédio real abre o beat (0 -> 0.9s), documento entra em colagem e faz zoom progressivo no parágrafo falado
  const bgScale = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.02, 1.12], {
    extrapolateRight: "clamp",
  });
  const docEnterFrame = bgSrc ? Math.round(fps * 0.75) : 0;
  const docEnter = spring({
    frame: Math.max(0, frame - docEnterFrame),
    fps,
    config: { damping: 16, stiffness: 120, mass: 0.8 },
  });

  // Zoom progressivo até o parágrafo falado (1.0 -> 1.36) com pan suave
  const zoomStart = docEnterFrame + Math.round(fps * 1.2);
  const camScale = interpolate(
    frame,
    [zoomStart, Math.max(zoomStart + 1, durationInFrames)],
    [0.98, 1.36],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  const camPanY = interpolate(
    frame,
    [zoomStart, Math.max(zoomStart + 1, durationInFrames)],
    [12, -135],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  const camPanX = interpolate(
    frame,
    [zoomStart, Math.max(zoomStart + 1, durationInFrames)],
    [0, -70],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  const boxes = beat.media.highlight_boxes ?? [];
  const sourceLabel =
    beat.media.visual_props?.source_override ||
    (beat.fonte ? `${beat.fonte.nome} (${beat.fonte.data})` : beat.media.credito || "");

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0D0E12",
        justifyContent: "center",
        alignItems: "center",
        overflow: "hidden",
        fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
      }}
    >
      {/* Camada 1: Prédio real da Comissão Europeia (Berlaymont) abrindo o beat */}
      {bgSrc ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <Img
            src={bgSrc}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${bgScale})`,
              filter: `blur(${interpolate(docEnter, [0, 1], [0, 5])}px) brightness(${interpolate(
                docEnter,
                [0, 1],
                [0.92, 0.45],
              )})`,
            }}
          />
          <AbsoluteFill
            style={{
              background:
                "linear-gradient(180deg, rgba(8,10,16,0.45) 0%, rgba(8,10,16,0.18) 50%, rgba(8,10,16,0.75) 100%)",
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Camada 2: Documento oficial em colagem 3D com zoom progressivo */}
      <div
        style={{
          position: "relative",
          width: docW,
          height: docH,
          opacity: docEnter,
          transform: `perspective(1500px) rotateX(${interpolate(
            docEnter,
            [0, 1],
            [14, 5],
          )}deg) translateY(${interpolate(docEnter, [0, 1], [120, 0]) + camPanY}px) translateX(${camPanX}px) scale(${camScale})`,
          transformOrigin: "center center",
          boxShadow: "0 40px 100px rgba(0,0,0,0.82)",
          backgroundColor: "#FFFFFF",
          borderRadius: 6,
          overflow: "hidden",
        }}
      >
        <Img
          src={resolvedImgSrc}
          style={{
            width: "100%",
            height: "100%",
            objectFit: isLandscapeScreenshot ? "fill" : "cover",
            display: "block",
          }}
        />

        {/* Marca-texto amarelo/laranja animado linha por linha sincronizado com a palavra falada */}
        {boxes.map((rawBox, idx) => {
          const box = normalizeBox(rawBox);
          const fallbackFrame = docEnterFrame + Math.round(fps * (1.0 + idx * 1.4));
          const startFrame = findAnchorFrame(beat, rawBox.anchor_word, fallbackFrame, fps);
          const fillProgress = spring({
            frame: Math.max(0, frame - startFrame),
            fps,
            config: { damping: 20, stiffness: 130 },
          });

          return (
            <div
              key={`hl_${idx}`}
              style={{
                position: "absolute",
                left: `${box.x * 100}%`,
                top: `${box.y * 100}%`,
                width: `${box.w * 100 * fillProgress}%`,
                height: `${box.h * 100}%`,
                background: "linear-gradient(90deg, rgba(255,213,79,0.90), rgba(255,152,0,0.85))",
                mixBlendMode: "multiply",
                borderRadius: 3,
              }}
            />
          );
        })}
      </div>

      {/* Selo de fonte em margem segura superior-esquerda */}
      {sourceLabel ? (
        <div
          style={{
            position: "absolute",
            top: 32,
            left: 48,
            maxWidth: 1200,
            padding: "8px 16px",
            borderRadius: 6,
            backgroundColor: "rgba(10, 12, 18, 0.78)",
            color: "rgba(255,255,255,0.86)",
            fontSize: 16,
            fontWeight: 600,
            letterSpacing: "0.05em",
            textTransform: "uppercase",
          }}
        >
          SOURCE: {sourceLabel}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

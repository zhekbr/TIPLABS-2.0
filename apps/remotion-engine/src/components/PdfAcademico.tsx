import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat, HighlightBox } from "../types";

export interface PdfAcademicoProps {
  beat: Beat;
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

export const PdfAcademico: React.FC<PdfAcademicoProps> = ({ beat }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const hasImage = Boolean(beat.media.origem_url && beat.media.visual_type !== "documento_destaque");

  // Movimento lento de câmera e perspectiva 3D leve
  const panY = interpolate(frame, [0, Math.max(1, durationInFrames)], [0, -28], {
    extrapolateRight: "clamp",
  });
  const scale = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.02, 1.09], {
    extrapolateRight: "clamp",
  });

  if (!hasImage) {
    // Fallback limpo: documento_destaque (capa + citação + DOI)
    const cardIn = spring({ frame, fps, config: { damping: 18, stiffness: 120 } });
    return (
      <AbsoluteFill
        style={{
          backgroundColor: "#111318",
          justifyContent: "center",
          alignItems: "center",
          fontFamily: "'Georgia', serif",
        }}
      >
        <div
          style={{
            width: 1180,
            padding: "56px 64px",
            backgroundColor: "#F7F4EC",
            borderRadius: 10,
            boxShadow: "0 30px 70px rgba(0,0,0,0.65)",
            transform: `scale(${interpolate(cardIn, [0, 1], [0.94, 1])})`,
          }}
        >
          <div
            style={{
              fontFamily: "'Inter', sans-serif",
              fontSize: 16,
              letterSpacing: "0.14em",
              color: "#B71C1C",
              fontWeight: 700,
              marginBottom: 18,
            }}
          >
            DOCUMENTO DE REFERÊNCIA
          </div>
          <div style={{ fontSize: 38, fontWeight: 700, color: "#151515", marginBottom: 28 }}>
            {beat.fonte?.nome || beat.media.credito || "Relatório Documental"}
          </div>
          <div
            style={{
              fontSize: 30,
              lineHeight: 1.45,
              color: "#222",
              backgroundColor: "rgba(255, 224, 102, 0.72)",
              padding: "14px 18px",
              borderRadius: 4,
            }}
          >
            “{beat.narration_text}”
          </div>
          <div
            style={{
              marginTop: 32,
              fontFamily: "'Inter', sans-serif",
              fontSize: 18,
              color: "#555",
            }}
          >
            DOI / FONTE: {beat.fonte?.url_ou_doi || beat.media.origem_url || "—"}
          </div>
        </div>
      </AbsoluteFill>
    );
  }

  const boxes = beat.media.highlight_boxes ?? [];

  const rawImg = beat.media.origem_url || "";
  const resolvedImgSrc = rawImg.startsWith("static:")
    ? staticFile(rawImg.slice("static:".length))
    : rawImg;
  const isLandscapeScreenshot = /1920px|screenshot/i.test(rawImg);
  const docW = isLandscapeScreenshot ? 1620 : 1120;
  const docH = isLandscapeScreenshot ? 912 : 1580;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0D0E12",
        justifyContent: "center",
        alignItems: "center",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          position: "relative",
          width: docW,
          height: docH,
          transform: `perspective(1400px) rotateX(${isLandscapeScreenshot ? 6 : 9}deg) translateY(${panY}px) scale(${scale})`,
          transformOrigin: "center center",
          boxShadow: "0 36px 90px rgba(0,0,0,0.75)",
          backgroundColor: "#FFFFFF",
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

        {/* Marca-texto amarelo/laranja animado linha por linha */}
        {boxes.map((rawBox, idx) => {
          const box = normalizeBox(rawBox);
          const startFrame = 10 + idx * 14;
          const fillProgress = spring({
            frame: Math.max(0, frame - startFrame),
            fps,
            config: { damping: 20, stiffness: 140 },
          });

          return (
            <div
              key={`hl_${idx}`}
              style={{
                position: "absolute",
                left: `${box.x * 100}%`,
                top: `${box.y * 100}%`,
                width: `${box.w * 100 * fillProgress}%`,
                height: `${Math.max(box.h * 100, 1.8)}%`,
                background: "linear-gradient(90deg, #FFE066 0%, #FFB74D 100%)",
                mixBlendMode: "multiply",
                borderRadius: 3,
              }}
            />
          );
        })}
      </div>

      {/* Vinheta suave nas bordas simulando tilt-shift */}
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background:
            "radial-gradient(ellipse at center, rgba(0,0,0,0) 56%, rgba(10,12,16,0.72) 100%)",
        }}
      />
    </AbsoluteFill>
  );
};

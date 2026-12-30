import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface MapFlyTo3DProps {
  beat: Beat;
}

function resolveSrc(raw: string): string {
  return raw.startsWith("static:") ? staticFile(raw.slice("static:".length)) : raw;
}

export const MapFlyTo3D: React.FC<MapFlyTo3DProps> = ({ beat }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const bgRaw = beat.media.visual_props?.background_image_url || beat.media.origem_url || "";
  const bgSrc = bgRaw && /\.(jpg|jpeg|png|webp)(\?|$)/i.test(bgRaw) ? resolveSrc(bgRaw) : "";
  const labels = beat.media.visual_props?.map_route_labels ?? ["Brussels (EU)", "Washington, D.C. (FTC)"];
  const fromLabel = labels[0] || "Brussels (EU)";
  const toLabel = labels[1] || "Washington, D.C. (FTC)";

  const bgScale = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.02, 1.12], {
    extrapolateRight: "clamp",
  });
  const cardEnter = spring({
    frame: Math.max(0, frame - Math.round(fps * 0.5)),
    fps,
    config: { damping: 16, stiffness: 120 },
  });
  const arcProgress = interpolate(
    frame,
    [Math.round(fps * 0.9), Math.round(fps * 3.4)],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  const destPop = spring({
    frame: Math.max(0, frame - Math.round(fps * 3.1)),
    fps,
    config: { damping: 13, stiffness: 170 },
  });

  const source =
    beat.media.visual_props?.source_override ||
    (beat.fonte ? `${beat.fonte.nome} (${beat.fonte.data})` : beat.media.credito || "");

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0B1018",
        overflow: "hidden",
        fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
      }}
    >
      {/* Camada 1: Prédio real da FTC em Washington, D.C. (Wikimedia CC/PD) */}
      {bgSrc ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <Img
            src={bgSrc}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${bgScale})`,
              filter: "brightness(0.58) contrast(1.06)",
            }}
          />
          <AbsoluteFill
            style={{
              background:
                "linear-gradient(180deg, rgba(8,12,20,0.55) 0%, rgba(8,12,20,0.35) 50%, rgba(8,12,20,0.86) 100%)",
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Camada 2: Mapa esquemático Europa -> EUA em colagem translúcida */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
          marginTop: -24,
        }}
      >
        <div
          style={{
            width: 1480,
            padding: "42px 54px",
            borderRadius: 20,
            backgroundColor: "rgba(11, 16, 26, 0.78)",
            border: "2px solid rgba(255,255,255,0.20)",
            boxShadow: "0 34px 80px rgba(0,0,0,0.72)",
            opacity: cardEnter,
            transform: `translateY(${interpolate(cardEnter, [0, 1], [40, 0])}px)`,
          }}
        >
          <div
            style={{
              fontSize: 20,
              fontWeight: 800,
              letterSpacing: "0.14em",
              color: "#FF5252",
              textTransform: "uppercase",
              marginBottom: 14,
            }}
          >
            CROSS-BORDER ANTITRUST COOPERATION
          </div>

          <svg width="1370" height="360" viewBox="0 0 1370 360">
            {/* Grade cartográfica sutil */}
            {[60, 140, 220, 300].map((y) => (
              <line key={y} x1={20} y1={y} x2={1350} y2={y} stroke="rgba(255,255,255,0.08)" strokeWidth={1.5} />
            ))}
            {[200, 450, 700, 950, 1200].map((x) => (
              <line key={x} x1={x} y1={20} x2={x} y2={340} stroke="rgba(255,255,255,0.08)" strokeWidth={1.5} />
            ))}

            {/* Silhuetas simplificadas EUA (esquerda) e Europa (direita) */}
            <path
              d="M 110 140 L 290 120 L 380 170 L 360 250 L 240 275 L 130 235 Z"
              fill="rgba(59,130,246,0.22)"
              stroke="rgba(147,197,253,0.55)"
              strokeWidth={2}
            />
            <path
              d="M 960 115 L 1160 100 L 1250 170 L 1190 255 L 1010 245 L 950 185 Z"
              fill="rgba(59,130,246,0.22)"
              stroke="rgba(147,197,253,0.55)"
              strokeWidth={2}
            />

            {/* Arco animado Bruxelas -> Washington D.C. */}
            <path
              d="M 1050 175 Q 680 18 310 195"
              fill="none"
              stroke="#E53935"
              strokeWidth={6}
              strokeDasharray="860"
              strokeDashoffset={Math.round(860 * (1 - arcProgress))}
              strokeLinecap="round"
            />

            {/* Ponto Bruxelas (Origem) */}
            <circle cx={1050} cy={175} r={14} fill="#FFD54F" stroke="#FFFFFF" strokeWidth={4} />
            <text x={1050} y={295} textAnchor="middle" fill="#FFFFFF" fontSize={30} fontWeight={800}>
              {fromLabel}
            </text>

            {/* Ponto Washington D.C. (Destino FTC) */}
            <g opacity={destPop}>
              <circle cx={310} cy={195} r={16} fill="#E53935" stroke="#FFFFFF" strokeWidth={4} />
              <circle cx={310} cy={195} r={30} fill="none" stroke="rgba(229,57,53,0.65)" strokeWidth={3} />
              <text x={310} y={295} textAnchor="middle" fill="#FFFFFF" fontSize={30} fontWeight={800}>
                {toLabel}
              </text>
            </g>
          </svg>
        </div>
      </div>

      {/* Créditos + Fonte em margem segura superior */}
      {source ? (
        <div
          style={{
            position: "absolute",
            top: 32,
            left: 48,
            maxWidth: 1180,
            padding: "8px 16px",
            borderRadius: 6,
            backgroundColor: "rgba(10, 12, 18, 0.80)",
            color: "rgba(255,255,255,0.86)",
            fontSize: 16,
            fontWeight: 600,
            textTransform: "uppercase",
            letterSpacing: "0.05em",
          }}
        >
          SOURCE: {source}
        </div>
      ) : null}

      {beat.media.credito ? (
        <div
          style={{
            position: "absolute",
            top: 32,
            right: 48,
            padding: "8px 16px",
            borderRadius: 6,
            backgroundColor: "rgba(10, 12, 18, 0.78)",
            color: "rgba(255,255,255,0.76)",
            fontSize: 15,
            fontWeight: 600,
          }}
        >
          Photo: {beat.media.credito}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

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

  const ftcRaw = beat.media.visual_props?.background_image_url || beat.media.origem_url || "";
  const ftcSrc = ftcRaw && /\.(jpg|jpeg|png|webp)(\?|$)/i.test(ftcRaw) ? resolveSrc(ftcRaw) : "";
  const euRaw = beat.media.visual_props?.portrait_image_url || "";
  const euSrc = euRaw && /\.(jpg|jpeg|png|webp)(\?|$)/i.test(euRaw) ? resolveSrc(euRaw) : "";

  const labels = beat.media.visual_props?.map_route_labels ?? [
    "Brussels — European Commission",
    "Washington, D.C. — U.S. FTC",
  ];
  const fromLabel = labels[0] || "Brussels — European Commission";
  const toLabel = labels[1] || "Washington, D.C. — U.S. FTC";

  const bgScale = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.03, 1.11], {
    extrapolateRight: "clamp",
  });
  const fgScale = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.04], {
    extrapolateRight: "clamp",
  });

  const leftEnter = spring({ frame, fps, config: { damping: 15, stiffness: 125 } });
  const arrowEnter = spring({
    frame: Math.max(0, frame - Math.round(fps * 1.1)),
    fps,
    config: { damping: 14, stiffness: 150 },
  });
  const rightEnter = spring({
    frame: Math.max(0, frame - Math.round(fps * 1.8)),
    fps,
    config: { damping: 15, stiffness: 125 },
  });

  const source =
    beat.media.visual_props?.source_override ||
    (beat.fonte ? `${beat.fonte.nome} (${beat.fonte.data})` : beat.media.credito || "");

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0B1018",
        overflow: "hidden",
        justifyContent: "center",
        alignItems: "center",
        fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
      }}
    >
      {/* Fundo fotográfico real (prédio da FTC desfocado com parallax) */}
      {ftcSrc ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <Img
            src={ftcSrc}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${bgScale})`,
              filter: "blur(6px) brightness(0.45) contrast(1.06)",
            }}
          />
          <AbsoluteFill
            style={{
              background:
                "linear-gradient(180deg, rgba(8,12,20,0.62) 0%, rgba(8,12,20,0.42) 50%, rgba(8,12,20,0.82) 100%)",
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Dois cartões reais de cidade sobre os prédios oficiais (sem mapa poligonal fake) */}
      <div
        style={{
          position: "relative",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: 44,
          width: "92%",
          maxWidth: 1720,
          transform: `scale(${fgScale})`,
          marginTop: -18,
        }}
      >
        {/* Cartão 1: Bruxelas — Prédio Berlaymont (Comissão Europeia) */}
        <div
          style={{
            flex: 1,
            borderRadius: 18,
            overflow: "hidden",
            backgroundColor: "rgba(14, 18, 28, 0.92)",
            border: "2px solid rgba(255,255,255,0.22)",
            boxShadow: "0 30px 70px rgba(0,0,0,0.72)",
            opacity: leftEnter,
            transform: `translateY(${interpolate(leftEnter, [0, 1], [44, 0])}px) rotate(-1deg)`,
          }}
        >
          <div style={{ position: "relative", height: 420, overflow: "hidden" }}>
            {euSrc ? (
              <Img
                src={euSrc}
                style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
              />
            ) : null}
            <div
              style={{
                position: "absolute",
                top: 18,
                left: 18,
                padding: "8px 18px",
                borderRadius: 8,
                backgroundColor: "rgba(29, 78, 216, 0.92)",
                color: "#FFFFFF",
                fontSize: 18,
                fontWeight: 800,
                letterSpacing: "0.08em",
              }}
            >
              BRUSSELS · EU
            </div>
          </div>
          <div style={{ padding: "24px 28px" }}>
            <div style={{ color: "#FFFFFF", fontSize: 32, fontWeight: 900 }}>{fromLabel}</div>
            <div style={{ color: "rgba(255,255,255,0.68)", fontSize: 19, marginTop: 6 }}>
              Berlaymont HQ · Case M.8394 (2018)
            </div>
          </div>
        </div>

        {/* Conector editorial de cooperação */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 12,
            flexShrink: 0,
            opacity: arrowEnter,
            transform: `scale(${interpolate(arrowEnter, [0, 1], [0.7, 1])})`,
          }}
        >
          <div
            style={{
              padding: "10px 20px",
              borderRadius: 999,
              backgroundColor: "rgba(229, 57, 53, 0.92)",
              color: "#FFFFFF",
              fontSize: 16,
              fontWeight: 800,
              letterSpacing: "0.1em",
              textTransform: "uppercase",
            }}
          >
            COOPERATION
          </div>
          <svg width="110" height="44" viewBox="0 0 110 44">
            <line x1="8" y1="22" x2="94" y2="22" stroke="#FF5252" strokeWidth="6" strokeLinecap="round" />
            <polyline
              points="78,10 96,22 78,34"
              fill="none"
              stroke="#FF5252"
              strokeWidth="6"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </div>

        {/* Cartão 2: Washington, D.C. — Prédio da FTC */}
        <div
          style={{
            flex: 1,
            borderRadius: 18,
            overflow: "hidden",
            backgroundColor: "rgba(14, 18, 28, 0.92)",
            border: "2px solid rgba(229,57,53,0.65)",
            boxShadow: "0 30px 70px rgba(0,0,0,0.72)",
            opacity: rightEnter,
            transform: `translateY(${interpolate(rightEnter, [0, 1], [44, 0])}px) rotate(1deg)`,
          }}
        >
          <div style={{ position: "relative", height: 420, overflow: "hidden" }}>
            {ftcSrc ? (
              <Img
                src={ftcSrc}
                style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
              />
            ) : null}
            <div
              style={{
                position: "absolute",
                top: 18,
                left: 18,
                padding: "8px 18px",
                borderRadius: 8,
                backgroundColor: "rgba(229, 57, 53, 0.94)",
                color: "#FFFFFF",
                fontSize: 18,
                fontWeight: 800,
                letterSpacing: "0.08em",
              }}
            >
              WASHINGTON, D.C. · USA
            </div>
          </div>
          <div style={{ padding: "24px 28px" }}>
            <div style={{ color: "#FFFFFF", fontSize: 32, fontWeight: 900 }}>{toLabel}</div>
            <div style={{ color: "rgba(255,255,255,0.68)", fontSize: 19, marginTop: 6 }}>
              Federal Trade Commission HQ
            </div>
          </div>
        </div>
      </div>

      {/* Créditos + Fonte em margem segura superior */}
      {source ? (
        <div
          style={{
            position: "absolute",
            top: 32,
            left: 48,
            maxWidth: 1120,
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

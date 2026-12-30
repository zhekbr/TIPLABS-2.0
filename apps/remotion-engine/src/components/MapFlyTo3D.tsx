import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface MapCoordinate {
  label: string;
  lon: number;
  lat: number;
}

export interface MapFlyTo3DProps {
  beat: Beat;
  fromCoord?: MapCoordinate;
  toCoord?: MapCoordinate;
}

function projectToSvg(lon: number, lat: number): [number, number] {
  const x = ((lon + 180) / 360) * 1920;
  const y = ((90 - lat) / 180) * 1080;
  return [x, y];
}

export const MapFlyTo3D: React.FC<MapFlyTo3DProps> = ({
  beat,
  fromCoord = { label: "Origem", lon: -46.63, lat: -23.55 },
  toCoord = { label: "Destino", lon: -74.0, lat: 40.71 },
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const flyProgress = interpolate(frame, [0, Math.max(1, durationInFrames * 0.75)], [0, 1], {
    extrapolateRight: "clamp",
  });
  const pulse = spring({ frame: frame % 45, fps, config: { damping: 12, stiffness: 80 } });

  const [x1, y1] = projectToSvg(fromCoord.lon, fromCoord.lat);
  const [x2, y2] = projectToSvg(toCoord.lon, toCoord.lat);

  const curX = interpolate(flyProgress, [0, 1], [x1, x2]);
  const curY = interpolate(flyProgress, [0, 1], [y1, y2]);
  const zoom = interpolate(flyProgress, [0, 0.5, 1], [1.15, 1.45, 2.2]);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0B1320",
        overflow: "hidden",
        fontFamily: "'Inter', sans-serif",
      }}
    >
      <div
        style={{
          width: "100%",
          height: "100%",
          transform: `perspective(1200px) rotateX(18deg) scale(${zoom}) translate(${960 - curX}px, ${540 - curY}px)`,
          transformOrigin: "center center",
        }}
      >
        <svg width="1920" height="1080" viewBox="0 0 1920 1080">
          {/* Grade lat/lon estilizada */}
          {Array.from({ length: 13 }).map((_, idx) => (
            <line
              key={`v_${idx}`}
              x1={idx * 160}
              y1={0}
              x2={idx * 160}
              y2={1080}
              stroke="rgba(100,160,255,0.12)"
              strokeWidth={1.5}
            />
          ))}
          {Array.from({ length: 7 }).map((_, idx) => (
            <line
              key={`h_${idx}`}
              x1={0}
              y1={idx * 180}
              x2={1920}
              y2={idx * 180}
              stroke="rgba(100,160,255,0.12)"
              strokeWidth={1.5}
            />
          ))}

          {/* Rota animada entre coordenadas */}
          <path
            d={`M ${x1} ${y1} Q ${(x1 + x2) / 2} ${Math.min(y1, y2) - 120} ${x2} ${y2}`}
            fill="none"
            stroke="#FF4D4D"
            strokeWidth={4}
            strokeDasharray="10 8"
          />

          {/* Ponto de origem */}
          <circle cx={x1} cy={y1} r={10} fill="#38BDF8" />
          <text x={x1 + 16} y={y1 + 6} fill="#E2E8F0" fontSize={22} fontWeight={700}>
            {fromCoord.label}
          </text>

          {/* Ponto de destino com destaque pulsante */}
          <circle
            cx={x2}
            cy={y2}
            r={16 + pulse * 18}
            fill="rgba(229, 57, 53, 0.25)"
            stroke="#FF4D4D"
            strokeWidth={2}
          />
          <circle cx={x2} cy={y2} r={10} fill="#FF4D4D" />
          <text x={x2 + 18} y={y2 + 6} fill="#FFFFFF" fontSize={24} fontWeight={800}>
            {toCoord.label}
          </text>
        </svg>
      </div>

      {/* Legenda de localização */}
      <div
        style={{
          position: "absolute",
          top: 40,
          left: 48,
          padding: "10px 18px",
          backgroundColor: "rgba(11,19,32,0.84)",
          borderLeft: "4px solid #FF4D4D",
          color: "#FFFFFF",
          fontSize: 20,
          fontWeight: 600,
        }}
      >
        {fromCoord.label} → {toCoord.label} ({beat.beat_id})
      </div>
    </AbsoluteFill>
  );
};

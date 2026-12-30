import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface CorkboardWaypoint {
  id: string;
  label: string;
  x: number;
  y: number;
  rotation: number;
}

export interface InvestigationCorkboardProps {
  beat: Beat;
  waypoints?: CorkboardWaypoint[];
}

const DEFAULT_WAYPOINTS: CorkboardWaypoint[] = [
  { id: "wp1", label: "Fornecedor", x: 380, y: 310, rotation: -5 },
  { id: "wp2", label: "Intermediário", x: 960, y: 520, rotation: 3 },
  { id: "wp3", label: "Rótulo Final", x: 1520, y: 330, rotation: -2 },
];

export const InvestigationCorkboard: React.FC<InvestigationCorkboardProps> = ({
  beat,
  waypoints = DEFAULT_WAYPOINTS,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const progress = interpolate(frame, [0, Math.max(1, durationInFrames)], [0, waypoints.length - 1], {
    extrapolateRight: "clamp",
  });
  const segIdx = Math.min(waypoints.length - 2, Math.floor(progress));
  const segT = progress - segIdx;
  const wpA = waypoints[segIdx] ?? DEFAULT_WAYPOINTS[0]!;
  const wpB = waypoints[segIdx + 1] ?? wpA;

  const camX = interpolate(segT, [0, 1], [wpA.x, wpB.x]);
  const camY = interpolate(segT, [0, 1], [wpA.y, wpB.y]);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#3D2B1F",
        backgroundImage: "radial-gradient(rgba(0,0,0,0.22) 1.5px, transparent 1.5px)",
        backgroundSize: "18px 18px",
        overflow: "hidden",
        fontFamily: "'Inter', sans-serif",
      }}
    >
      <div
        style={{
          width: 1920,
          height: 1080,
          transform: `perspective(1400px) rotateX(6deg) scale(1.25) translate(${(960 - camX) * 0.45}px, ${(540 - camY) * 0.45}px)`,
          transformOrigin: "center center",
          position: "relative",
        }}
      >
        {/* Fio vermelho conectando os waypoints */}
        <svg
          width="1920"
          height="1080"
          style={{ position: "absolute", top: 0, left: 0, pointerEvents: "none" }}
        >
          {waypoints.slice(0, -1).map((wp, idx) => {
            const next = waypoints[idx + 1]!;
            return (
              <line
                key={`${wp.id}_${next.id}`}
                x1={wp.x}
                y1={wp.y}
                x2={next.x}
                y2={next.y}
                stroke="#D32F2F"
                strokeWidth={5}
              />
            );
          })}
        </svg>

        {/* Polaroids */}
        {waypoints.map((wp, idx) => {
          const pop = spring({
            frame: Math.max(0, frame - idx * 12),
            fps,
            config: { damping: 14, stiffness: 140 },
          });
          return (
            <div
              key={wp.id}
              style={{
                position: "absolute",
                left: wp.x - 165,
                top: wp.y - 190,
                width: 330,
                padding: "18px 18px 46px 18px",
                backgroundColor: "#FAF8F2",
                boxShadow: "0 20px 45px rgba(0,0,0,0.55)",
                transform: `rotate(${wp.rotation}deg) scale(${pop})`,
              }}
            >
              {/* Pino vermelho */}
              <div
                style={{
                  position: "absolute",
                  top: -10,
                  left: "50%",
                  marginLeft: -10,
                  width: 20,
                  height: 20,
                  borderRadius: "50%",
                  backgroundColor: "#E53935",
                  boxShadow: "0 4px 10px rgba(0,0,0,0.5)",
                }}
              />
              <div
                style={{
                  height: 210,
                  backgroundColor: "#262A34",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  color: "rgba(255,255,255,0.7)",
                  fontSize: 22,
                  fontWeight: 700,
                }}
              >
                {wp.label}
              </div>
              <div
                style={{
                  marginTop: 18,
                  textAlign: "center",
                  color: "#222",
                  fontSize: 22,
                  fontWeight: 700,
                }}
              >
                {idx === 0 ? beat.beat_id : wp.label}
              </div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

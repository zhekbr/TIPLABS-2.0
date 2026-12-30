import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface AnimatedChartProps {
  beat: Beat;
  currencySymbol: string;
}

export const AnimatedChart: React.FC<AnimatedChartProps> = ({ beat, currencySymbol }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const chart = beat.media.visual_props?.chart;
  if (!chart || !chart.data || chart.data.length < 2) {
    throw new Error(
      `[AnimatedChart] Beat '${beat.beat_id}' sem visual_props.chart obrigatório (title + >=2 barras). Placeholder não renderiza.`,
    );
  }

  const data = chart.data;
  const prefix = chart.unit_prefix || currencySymbol;
  const suffix = chart.unit_suffix || "";
  const maxVal = Math.max(...data.map((d) => d.value), 1);

  // Slow push-in contínuo (1.0 -> 1.04)
  const pushIn = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.04], {
    extrapolateRight: "clamp",
  });

  // Destaque de multiplicador entra na reta final do beat
  const firstVal = data[0]!.value;
  const lastVal = data[data.length - 1]!.value;
  const ratio = firstVal > 0 ? Math.round((lastVal / firstVal) * 10) / 10 : null;
  const ratioFrame = Math.round(durationInFrames * 0.62);
  const ratioSpring = spring({
    frame: Math.max(0, frame - ratioFrame),
    fps,
    config: { damping: 14, stiffness: 150 },
  });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0F1117",
        padding: "84px 110px",
        fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
        justifyContent: "space-between",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          height: "100%",
          transform: `scale(${pushIn})`,
          transformOrigin: "center center",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
          <div>
            <div
              style={{
                fontSize: 20,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                color: "#FF5252",
                fontWeight: 700,
              }}
            >
              DADOS VERIFICADOS
            </div>
            <div style={{ fontSize: 44, fontWeight: 800, color: "#FFFFFF", marginTop: 10 }}>
              {chart.title}
            </div>
          </div>

          {ratio && ratio > 1 ? (
            <div
              style={{
                padding: "14px 24px",
                borderRadius: 10,
                backgroundColor: "rgba(229, 57, 53, 0.2)",
                border: "2px solid #E53935",
                color: "#FF6B6B",
                fontSize: 34,
                fontWeight: 900,
                opacity: ratioSpring,
                transform: `scale(${interpolate(ratioSpring, [0, 1], [0.85, 1])})`,
              }}
            >
              {ratio}x
            </div>
          ) : null}
        </div>

        <svg width="1700" height="600" viewBox="0 0 1700 600">
          {[0, 0.25, 0.5, 0.75, 1].map((t) => {
            const y = 500 - t * 420;
            return (
              <line
                key={t}
                x1={80}
                y1={y}
                x2={1620}
                y2={y}
                stroke="rgba(255,255,255,0.09)"
                strokeWidth={2}
              />
            );
          })}

          {data.map((item, idx) => {
            // Distribui a entrada de cada barra ao longo da primeira metade do beat (a cada ~2–3s)
            const triggerFrame = Math.round(idx * Math.min(fps * 2.4, (durationInFrames * 0.45) / data.length));
            const grow = spring({
              frame: Math.max(0, frame - triggerFrame),
              fps,
              config: { damping: 16, stiffness: 120 },
            });

            const barSlot = 1480 / data.length;
            const barW = Math.min(220, barSlot * 0.52);
            const x = 110 + idx * barSlot + (barSlot - barW) / 2;
            const targetH = (item.value / maxVal) * 400;
            const currentH = targetH * grow;
            const y = 500 - currentH;
            const formattedVal = `${prefix ? `${prefix} ` : ""}${item.value}${suffix}`;

            return (
              <g key={item.label}>
                <rect
                  x={x}
                  y={y}
                  width={barW}
                  height={Math.max(0, currentH)}
                  rx={10}
                  fill={item.accent ? "#E53935" : "#3B82F6"}
                />
                <text
                  x={x + barW / 2}
                  y={y - 18}
                  textAnchor="middle"
                  fill="#FFFFFF"
                  fontSize={34}
                  fontWeight={800}
                  opacity={interpolate(grow, [0.4, 1], [0, 1], { extrapolateLeft: "clamp" })}
                >
                  {formattedVal}
                </text>
                <text
                  x={x + barW / 2}
                  y={555}
                  textAnchor="middle"
                  fill="rgba(255,255,255,0.82)"
                  fontSize={26}
                  fontWeight={600}
                >
                  {item.label}
                </text>
              </g>
            );
          })}
        </svg>

        <div style={{ fontSize: 18, color: "rgba(255,255,255,0.48)" }}>
          FONTE: {beat.fonte?.nome || beat.media.credito || "Dossiê documental"}
        </div>
      </div>
    </AbsoluteFill>
  );
};

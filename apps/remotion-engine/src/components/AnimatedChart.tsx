import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface AnimatedChartProps {
  beat: Beat;
  currencySymbol: string;
}

function resolveSrc(raw: string): string {
  return raw.startsWith("static:") ? staticFile(raw.slice("static:".length)) : raw;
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

  const bgRaw = beat.media.visual_props?.background_image_url || "";
  const bgSrc = bgRaw ? resolveSrc(bgRaw) : "";

  const bgScale = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.03, 1.11], {
    extrapolateRight: "clamp",
  });
  const pushIn = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.04], {
    extrapolateRight: "clamp",
  });

  const firstVal = data[0]!.value;
  const lastVal = data[data.length - 1]!.value;
  const ratio = firstVal > 0 ? Math.round((lastVal / firstVal) * 10) / 10 : null;
  const ratioFrame = Math.round(durationInFrames * 0.55);
  const ratioSpring = spring({
    frame: Math.max(0, frame - ratioFrame),
    fps,
    config: { damping: 14, stiffness: 150 },
  });

  const isEnglish = prefix === "$";
  const headerTag = isEnglish ? "VERIFIED DATA" : "DADOS VERIFICADOS";
  const sourcePrefix = isEnglish ? "SOURCE:" : "FONTE:";
  const sourceText =
    beat.media.visual_props?.source_override ||
    beat.fonte?.nome ||
    beat.media.credito ||
    "Documentary dossier";

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0F1117",
        padding: "74px 96px 128px 96px",
        fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
        justifyContent: "space-between",
        overflow: "hidden",
      }}
    >
      {/* Camada 1: Foto real desfocada de loja/caixa ótico claramente visível com parallax */}
      {bgSrc ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <Img
            src={bgSrc}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              filter: "blur(5px) brightness(0.62) saturate(0.95)",
              transform: `scale(${bgScale})`,
            }}
          />
          <AbsoluteFill
            style={{
              background:
                "linear-gradient(180deg, rgba(10,14,22,0.58) 0%, rgba(10,14,22,0.44) 52%, rgba(10,14,22,0.72) 100%)",
            }}
          />
        </AbsoluteFill>
      ) : null}

      <div
        style={{
          position: "relative",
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
                fontWeight: 800,
              }}
            >
              {headerTag}
            </div>
            <div style={{ fontSize: 46, fontWeight: 900, color: "#FFFFFF", marginTop: 6 }}>
              {chart.title}
            </div>
          </div>

          {ratio && ratio > 1 ? (
            <div
              style={{
                padding: "16px 34px",
                borderRadius: 14,
                backgroundColor: "rgba(229, 57, 53, 0.90)",
                border: "3px solid #FF8A80",
                color: "#FFFFFF",
                fontSize: 52,
                fontWeight: 900,
                boxShadow: "0 18px 40px rgba(229,57,53,0.45)",
                opacity: ratioSpring,
                transform: `scale(${interpolate(ratioSpring, [0, 1], [0.8, 1])})`,
              }}
            >
              {ratio}x
            </div>
          ) : null}
        </div>

        {/* Gráfico ocupando >70% da altura útil (720px de viewBox, barras altas até 560px) */}
        <svg width="1728" height="720" viewBox="0 0 1728 720" style={{ marginTop: 6 }}>
          {[0, 0.25, 0.5, 0.75, 1].map((t) => {
            const y = 610 - t * 530;
            return (
              <line
                key={t}
                x1={60}
                y1={y}
                x2={1668}
                y2={y}
                stroke="rgba(255,255,255,0.12)"
                strokeWidth={2}
              />
            );
          })}

          {data.map((item, idx) => {
            const triggerFrame = Math.round(idx * Math.min(fps * 1.8, (durationInFrames * 0.36) / data.length));
            const grow = spring({
              frame: Math.max(0, frame - triggerFrame),
              fps,
              config: { damping: 16, stiffness: 120 },
            });

            const barSlot = 1520 / data.length;
            const barW = Math.min(340, barSlot * 0.52);
            const x = 104 + idx * barSlot + (barSlot - barW) / 2;
            const targetH = Math.max(46, (item.value / maxVal) * 510);
            const currentH = targetH * grow;
            const y = 610 - currentH;
            const formattedVal = `${prefix}${Number.isInteger(item.value) ? item.value : item.value.toFixed(2)}${suffix}`;

            return (
              <g key={item.label}>
                <rect
                  x={x}
                  y={y}
                  width={barW}
                  height={Math.max(0, currentH)}
                  rx={14}
                  fill={item.accent ? "#E53935" : "#3B82F6"}
                />
                <text
                  x={x + barW / 2}
                  y={y - 22}
                  textAnchor="middle"
                  fill="#FFFFFF"
                  fontSize={52}
                  fontWeight={900}
                  opacity={interpolate(grow, [0.4, 1], [0, 1], { extrapolateLeft: "clamp" })}
                >
                  {formattedVal}
                </text>
                <text
                  x={x + barW / 2}
                  y={678}
                  textAnchor="middle"
                  fill="#FFFFFF"
                  fontSize={40}
                  fontWeight={800}
                >
                  {item.label}
                </text>
              </g>
            );
          })}
        </svg>

        {/* Rodapé pequeno dentro do próprio cartão de dado (sem banner no topo da tela) */}
        {sourceText ? (
          <div
            style={{
              marginTop: 8,
              fontSize: 15,
              letterSpacing: "0.05em",
              textTransform: "uppercase",
              color: "rgba(255,255,255,0.52)",
              fontWeight: 500,
            }}
          >
            {sourcePrefix} {sourceText}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat } from "../types";

export interface Colagem25DProps {
  beat: Beat;
  currencySymbol: string;
}

function resolveAssetSrc(raw: string): string {
  return raw.startsWith("static:") ? staticFile(raw.slice("static:".length)) : raw;
}

function formatPrice(currencySymbol: string, value: number, unitSuffix?: string): string {
  const formatted = Number.isInteger(value) ? String(value) : value.toFixed(2);
  return `${currencySymbol} ${formatted}${unitSuffix ? unitSuffix : ""}`;
}

export const Colagem25D: React.FC<Colagem25DProps> = ({ beat, currencySymbol }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const collage = beat.media.visual_props?.collage;
  if (!collage || !collage.left_label || !collage.left_price) {
    throw new Error(
      `[Colagem25D] Beat '${beat.beat_id}' sem visual_props.collage obrigatório (left_label e left_price). Placeholder não renderiza.`,
    );
  }
  if (!beat.media.origem_url) {
    throw new Error(
      `[Colagem25D] Beat '${beat.beat_id}' sem PNG recortado real em media.origem_url. Placeholder não renderiza.`,
    );
  }

  const paperTheme = collage.paper_theme ?? "dark_grid";
  const isRightEmpty = Boolean(collage.empty_right_slot);
  const cutoutSrc = resolveAssetSrc(beat.media.origem_url);

  // Movimento contínuo (slow push-in 1.0 -> 1.05 ao longo do beat)
  const pushIn = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.05], {
    extrapolateRight: "clamp",
  });

  // Entradas escalonadas: preços disparam no timestamp exato das palavras faladas
  const leftSpring = spring({ frame, fps, config: { damping: 14, stiffness: 120, mass: 0.7 } });
  const priceWords = (beat.audio.word_timestamps ?? []).filter(
    (w) => /\d/.test(w.word) || w.word.includes(currencySymbol),
  );
  const priceWord = priceWords[0];
  const secondPriceWord = priceWords[1];
  const tagFrame = priceWord
    ? Math.max(0, Math.round((priceWord.start_ms / 1000) * fps))
    : Math.round(fps * 1.8);
  const tagSpring = spring({
    frame: Math.max(0, frame - tagFrame),
    fps,
    config: { damping: 12, stiffness: 180 },
  });
  const rightFrame = secondPriceWord
    ? Math.max(tagFrame + 10, Math.round((secondPriceWord.start_ms / 1000) * fps))
    : Math.round(fps * 3.8);
  const rightSpring = spring({
    frame: Math.max(0, frame - rightFrame),
    fps,
    config: { damping: 14, stiffness: 120, mass: 0.7 },
  });
  const badgeFrame = Math.min(Math.max(rightFrame + 15, Math.round(fps * 5.2)), Math.max(1, durationInFrames - 20));
  const badgeSpring = spring({
    frame: Math.max(0, frame - badgeFrame),
    fps,
    config: { damping: 16, stiffness: 140 },
  });
  const multiplier =
    collage.right_price && collage.left_price > 0
      ? Math.round((Math.max(collage.left_price, collage.right_price) / Math.min(collage.left_price, collage.right_price)) * 10) / 10
      : null;

  const bgStyle: React.CSSProperties =
    paperTheme === "dotted_paper"
      ? {
          backgroundColor: "#EFECE4",
          backgroundImage: "radial-gradient(rgba(30,30,35,0.22) 1.5px, transparent 1.5px)",
          backgroundSize: "28px 28px",
        }
      : {
          backgroundColor: "#12141A",
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.05) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.05) 1px, transparent 1px)",
          backgroundSize: "48px 48px",
        };

  return (
    <AbsoluteFill
      style={{
        ...bgStyle,
        justifyContent: "center",
        alignItems: "center",
        overflow: "hidden",
        fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
      }}
    >
      <div
        style={{
          display: "flex",
          gap: 72,
          alignItems: "center",
          transform: `scale(${pushIn})`,
          transformOrigin: "center center",
        }}
      >
        {/* Cartão Esquerdo com PNG recortado real + etiqueta do VideoScript */}
        <div
          style={{
            width: 580,
            height: 600,
            borderRadius: 20,
            backgroundColor: paperTheme === "dotted_paper" ? "#FFFFFF" : "#1C2029",
            border: "2px solid rgba(255,255,255,0.14)",
            boxShadow: "0 26px 60px rgba(0,0,0,0.48)",
            padding: 36,
            position: "relative",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            alignItems: "center",
            transform: `translateY(${interpolate(leftSpring, [0, 1], [60, 0])}px) rotate(${interpolate(
              leftSpring,
              [0, 1],
              [-4, -1.2],
            )}deg)`,
            opacity: leftSpring,
          }}
        >
          <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center" }}>
            <Img
              src={cutoutSrc}
              style={{
                maxWidth: 420,
                maxHeight: 380,
                objectFit: "contain",
                filter: "drop-shadow(0 20px 28px rgba(0,0,0,0.55))",
              }}
            />
          </div>

          <div
            style={{
              color: paperTheme === "dotted_paper" ? "#111" : "#FFF",
              fontSize: 32,
              fontWeight: 700,
              textAlign: "center",
            }}
          >
            {collage.left_label}
          </div>

          {/* Etiqueta de preço sincronizada com a moeda única do vídeo */}
          <div
            style={{
              position: "absolute",
              top: -22,
              right: -22,
              padding: "12px 26px",
              backgroundColor: "#E53935",
              color: "#FFFFFF",
              fontSize: 34,
              fontWeight: 800,
              borderRadius: 10,
              boxShadow: "0 12px 24px rgba(229,57,53,0.42)",
              transform: `scale(${tagSpring}) rotate(5deg)`,
              opacity: tagSpring,
            }}
          >
            {formatPrice(currencySymbol, collage.left_price, collage.unit_suffix)}
          </div>
        </div>

        {/* Cartão Direito: comparação real ou slot interrogativo visual (sem texto técnico) */}
        <div
          style={{
            width: 580,
            height: 600,
            borderRadius: 20,
            backgroundColor: isRightEmpty
              ? "rgba(255,255,255,0.03)"
              : paperTheme === "dotted_paper"
                ? "#FFFFFF"
                : "#1C2029",
            border: isRightEmpty
              ? "3px dashed rgba(255,255,255,0.28)"
              : "2px solid rgba(255,255,255,0.14)",
            boxShadow: isRightEmpty ? "none" : "0 26px 60px rgba(0,0,0,0.48)",
            padding: 36,
            position: "relative",
            display: "flex",
            flexDirection: "column",
            justifyContent: "center",
            alignItems: "center",
            transform: `translateY(${interpolate(rightSpring, [0, 1], [50, 0])}px) rotate(${interpolate(
              rightSpring,
              [0, 1],
              [4, 1.2],
            )}deg)`,
            opacity: rightSpring,
          }}
        >
          {isRightEmpty ? (
            <div style={{ textAlign: "center" }}>
              <div style={{ fontSize: 132, fontWeight: 900, color: "rgba(255,255,255,0.26)" }}>
                ?
              </div>
              <div
                style={{
                  marginTop: 18,
                  padding: "10px 22px",
                  borderRadius: 8,
                  backgroundColor: "rgba(229,57,53,0.18)",
                  border: "1px solid rgba(229,57,53,0.45)",
                  color: "#FCA5A5",
                  fontSize: 22,
                  fontWeight: 700,
                  opacity: badgeSpring,
                  transform: `translateY(${interpolate(badgeSpring, [0, 1], [16, 0])}px)`,
                }}
              >
                {collage.right_label || "Espécie real no prato?"}
              </div>
            </div>
          ) : (
            <>
              <div style={{ fontSize: 34, fontWeight: 700, color: "#FFFFFF", textAlign: "center" }}>
                {collage.right_label}
              </div>
              {collage.right_price !== undefined && collage.right_price !== null ? (
                <div
                  style={{
                    position: "absolute",
                    top: -22,
                    right: -22,
                    padding: "12px 26px",
                    backgroundColor: "#FFB300",
                    color: "#111111",
                    fontSize: 38,
                    fontWeight: 900,
                    borderRadius: 10,
                    transform: `scale(${badgeSpring}) rotate(-5deg)`,
                    opacity: badgeSpring,
                  }}
                >
                  {formatPrice(currencySymbol, collage.right_price, collage.unit_suffix)}
                </div>
              ) : null}
              {multiplier && multiplier > 1 ? (
                <div
                  style={{
                    marginTop: 22,
                    padding: "8px 20px",
                    borderRadius: 8,
                    backgroundColor: "rgba(229,57,53,0.22)",
                    border: "2px solid #E53935",
                    color: "#FF6B6B",
                    fontSize: 32,
                    fontWeight: 900,
                    opacity: badgeSpring,
                  }}
                >
                  {multiplier}x
                </div>
              ) : null}
            </>
          )}
        </div>
      </div>

      {/* Fonte pequena no canto inferior esquerdo */}
      {beat.fonte?.nome ? (
        <div
          style={{
            position: "absolute",
            left: 56,
            bottom: 44,
            fontSize: 15,
            letterSpacing: "0.06em",
            textTransform: "uppercase",
            color: "rgba(255,255,255,0.48)",
            fontWeight: 600,
          }}
        >
          SOURCE: {beat.fonte.nome}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

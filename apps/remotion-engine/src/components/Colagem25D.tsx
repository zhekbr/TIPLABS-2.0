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
  return `${currencySymbol}${formatted}${unitSuffix ? unitSuffix : ""}`;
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

  const cutoutSrc = resolveAssetSrc(beat.media.origem_url);
  const rightPropSrc = collage.right_prop_url ? resolveAssetSrc(collage.right_prop_url) : "";
  const bgRaw = collage.background_image_url || beat.media.visual_props?.background_image_url || "";
  const bgSrc = bgRaw ? resolveAssetSrc(bgRaw) : "";

  // Parallax suave entre fundo fotográfico real e props recortados
  const bgScale = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.04, 1.12], {
    extrapolateRight: "clamp",
  });
  const fgPushIn = interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.05], {
    extrapolateRight: "clamp",
  });

  // Preços disparam no timestamp exato das palavras faladas ($280 e $19.95)
  const leftSpring = spring({ frame, fps, config: { damping: 14, stiffness: 120, mass: 0.7 } });
  const priceWords = (beat.audio.word_timestamps ?? []).filter(
    (w) => /\d/.test(w.word) || w.word.includes(currencySymbol),
  );
  const priceWord = priceWords[0];
  const secondPriceWord = priceWords[1];

  const tagFrame = priceWord
    ? Math.max(0, Math.round((priceWord.start_ms / 1000) * fps))
    : Math.round(fps * 1.5);
  const tagSpring = spring({
    frame: Math.max(0, frame - tagFrame),
    fps,
    config: { damping: 12, stiffness: 190 },
  });

  // Lado direito entra logo após o $280 para nunca deixar metade da tela vazia por 5s
  const rightEnterFrame = Math.min(tagFrame + Math.round(fps * 0.9), Math.round(fps * 2.5));
  const rightCardSpring = spring({
    frame: Math.max(0, frame - rightEnterFrame),
    fps,
    config: { damping: 15, stiffness: 125, mass: 0.75 },
  });

  const rightPriceFrame = secondPriceWord
    ? Math.max(rightEnterFrame + 6, Math.round((secondPriceWord.start_ms / 1000) * fps))
    : rightEnterFrame + Math.round(fps * 1.4);
  const rightPriceSpring = spring({
    frame: Math.max(0, frame - rightPriceFrame),
    fps,
    config: { damping: 12, stiffness: 190 },
  });

  const badgeFrame = Math.min(rightPriceFrame + 8, Math.max(1, durationInFrames - 18));
  const badgeSpring = spring({
    frame: Math.max(0, frame - badgeFrame),
    fps,
    config: { damping: 14, stiffness: 160 },
  });

  const multiplier =
    collage.right_price && collage.left_price > 0
      ? Math.round(
          (Math.max(collage.left_price, collage.right_price) /
            Math.min(collage.left_price, collage.right_price)) *
            10,
        ) / 10
      : null;

  const isEnglish = currencySymbol === "$";
  const sourcePrefix = isEnglish ? "SOURCE:" : "FONTE:";
  const sourceText =
    beat.media.visual_props?.source_override ||
    (beat.fonte?.nome ? `${beat.fonte.nome}` : beat.media.credito || "");

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0E1016",
        justifyContent: "center",
        alignItems: "center",
        overflow: "hidden",
        fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
      }}
    >
      {/* Camada 1: Foto real de ótica desfocada + parallax */}
      {bgSrc ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <Img
            src={bgSrc}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              filter: "blur(9px) brightness(0.42) saturate(0.85)",
              transform: `scale(${bgScale})`,
            }}
          />
          <AbsoluteFill
            style={{
              background:
                "radial-gradient(circle at 50% 45%, rgba(15,18,26,0.22) 0%, rgba(8,10,15,0.82) 100%)",
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Grade editorial sutil sobre a foto */}
      <AbsoluteFill
        style={{
          backgroundImage:
            "linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)",
          backgroundSize: "56px 56px",
        }}
      />

      {/* Camada 2: Colagem em primeiro plano ocupando o quadro inteiro */}
      <div
        style={{
          display: "flex",
          width: "92%",
          maxWidth: 1760,
          justifyContent: "space-between",
          alignItems: "center",
          gap: 36,
          transform: `scale(${fgPushIn})`,
          transformOrigin: "center center",
          marginTop: -24,
        }}
      >
        {/* Prop Esquerdo GIGANTE (sem cartão vazio gigante) */}
        <div
          style={{
            flex: 1,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            position: "relative",
            transform: `translateY(${interpolate(leftSpring, [0, 1], [50, 0])}px) rotate(${interpolate(
              leftSpring,
              [0, 1],
              [-4, -1.5],
            )}deg)`,
            opacity: leftSpring,
          }}
        >
          <div style={{ position: "relative", display: "flex", justifyContent: "center", alignItems: "center" }}>
            <Img
              src={cutoutSrc}
              style={{
                width: 680,
                height: 440,
                objectFit: "contain",
                filter: "drop-shadow(0 28px 40px rgba(0,0,0,0.75))",
              }}
            />
            {/* Etiqueta de preço colada no prop */}
            <div
              style={{
                position: "absolute",
                top: 12,
                right: 16,
                padding: "16px 34px",
                backgroundColor: "#E53935",
                color: "#FFFFFF",
                fontSize: 58,
                fontWeight: 900,
                borderRadius: 14,
                boxShadow: "0 18px 36px rgba(229,57,53,0.55)",
                transform: `scale(${tagSpring}) rotate(5deg)`,
                opacity: tagSpring,
              }}
            >
              {formatPrice(currencySymbol, collage.left_price, collage.unit_suffix)}
            </div>
          </div>

          <div
            style={{
              marginTop: 18,
              padding: "14px 30px",
              borderRadius: 12,
              backgroundColor: "rgba(15, 18, 26, 0.82)",
              border: "1.5px solid rgba(255,255,255,0.18)",
              color: "#FFFFFF",
              fontSize: 34,
              fontWeight: 800,
              textAlign: "center",
              boxShadow: "0 12px 28px rgba(0,0,0,0.45)",
            }}
          >
            {collage.left_label}
          </div>
        </div>

        {/* Selo Multiplicador Central 14x */}
        {multiplier && multiplier > 1 ? (
          <div
            style={{
              padding: "20px 30px",
              borderRadius: 16,
              backgroundColor: "rgba(229, 57, 53, 0.92)",
              border: "3px solid #FF8A80",
              color: "#FFFFFF",
              fontSize: 54,
              fontWeight: 900,
              boxShadow: "0 20px 44px rgba(0,0,0,0.65)",
              opacity: badgeSpring,
              transform: `scale(${interpolate(badgeSpring, [0, 1], [0.65, 1])}) rotate(-3deg)`,
              flexShrink: 0,
            }}
          >
            {multiplier}x
          </div>
        ) : null}

        {/* Prop Direito GIGANTE (segundo óculos real recortado + etiqueta Zenni) */}
        <div
          style={{
            flex: 1,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            position: "relative",
            transform: `translateY(${interpolate(rightCardSpring, [0, 1], [50, 0])}px) rotate(${interpolate(
              rightCardSpring,
              [0, 1],
              [4, 1.5],
            )}deg)`,
            opacity: rightCardSpring,
          }}
        >
          <div style={{ position: "relative", display: "flex", justifyContent: "center", alignItems: "center" }}>
            {rightPropSrc ? (
              <Img
                src={rightPropSrc}
                style={{
                  width: 640,
                  height: 440,
                  objectFit: "contain",
                  filter: "drop-shadow(0 28px 40px rgba(0,0,0,0.75))",
                }}
              />
            ) : (
              <div
                style={{
                  width: 480,
                  height: 360,
                  borderRadius: 20,
                  backgroundColor: "rgba(20, 24, 34, 0.78)",
                  border: "2px solid rgba(255,255,255,0.18)",
                  display: "flex",
                  justifyContent: "center",
                  alignItems: "center",
                  color: "#FFD54F",
                  fontSize: 72,
                  fontWeight: 900,
                }}
              >
                {collage.right_price ? formatPrice(currencySymbol, collage.right_price) : "?"}
              </div>
            )}

            {collage.right_price ? (
              <div
                style={{
                  position: "absolute",
                  top: 12,
                  right: 16,
                  padding: "16px 32px",
                  backgroundColor: "#F59E0B",
                  color: "#111111",
                  fontSize: 54,
                  fontWeight: 900,
                  borderRadius: 14,
                  boxShadow: "0 18px 36px rgba(245,158,11,0.48)",
                  transform: `scale(${rightPriceSpring}) rotate(-4deg)`,
                  opacity: rightPriceSpring,
                }}
              >
                {formatPrice(currencySymbol, collage.right_price, collage.unit_suffix)}
              </div>
            ) : null}
          </div>

          {collage.right_label ? (
            <div
              style={{
                marginTop: 18,
                padding: "14px 30px",
                borderRadius: 12,
                backgroundColor: "rgba(15, 18, 26, 0.82)",
                border: "1.5px solid rgba(255,255,255,0.18)",
                color: "#FFFFFF",
                fontSize: 34,
                fontWeight: 800,
                textAlign: "center",
                boxShadow: "0 12px 28px rgba(0,0,0,0.45)",
              }}
            >
              {collage.right_label}
            </div>
          ) : null}
        </div>
      </div>

      {/* Rodapé de fonte em zona segura superior-esquerda (nunca colide com legenda nem corta na borda) */}
      {sourceText ? (
        <div
          style={{
            position: "absolute",
            top: 32,
            left: 48,
            maxWidth: 1100,
            padding: "8px 16px",
            borderRadius: 6,
            backgroundColor: "rgba(10, 12, 18, 0.72)",
            fontSize: 16,
            letterSpacing: "0.06em",
            textTransform: "uppercase",
            color: "rgba(255,255,255,0.72)",
            fontWeight: 600,
          }}
        >
          {sourcePrefix} {sourceText}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

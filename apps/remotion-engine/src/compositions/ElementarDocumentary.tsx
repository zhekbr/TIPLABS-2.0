import React from "react";
import { AbsoluteFill, Audio, Sequence, staticFile, useVideoConfig } from "remotion";
import { AnimatedChart } from "../components/AnimatedChart";
import { ChapterTitle } from "../components/ChapterTitle";
import { Colagem25D } from "../components/Colagem25D";
import { FootageReal } from "../components/FootageReal";
import { InvestigationCorkboard } from "../components/InvestigationCorkboard";
import { MapFlyTo3D } from "../components/MapFlyTo3D";
import { PdfAcademico } from "../components/PdfAcademico";
import { QuoteCard } from "../components/QuoteCard";
import { SocialCard } from "../components/SocialCard";
import { SourceCallout } from "../components/SourceCallout";
import { WordSubtitles } from "../components/WordSubtitles";
import type { Beat, ElementarDocumentaryProps } from "../types";

function renderBeatVisual(beat: Beat, chapterTitle: string, currencySymbol: string): React.ReactNode {
  switch (beat.media.visual_type) {
    case "footage_real":
    case "broll_stock":
      return <FootageReal beat={beat} />;
    case "pdf_academico":
    case "documento_destaque":
      return <PdfAcademico beat={beat} />;
    case "social_card":
      return <SocialCard beat={beat} />;
    case "colagem_2_5d":
      return <Colagem25D beat={beat} currencySymbol={currencySymbol} />;
    case "animated_chart":
      return <AnimatedChart beat={beat} currencySymbol={currencySymbol} />;
    case "map_flyto_3d":
      return <MapFlyTo3D beat={beat} />;
    case "investigation_corkboard":
      return <InvestigationCorkboard beat={beat} />;
    case "quote_card":
      return <QuoteCard beat={beat} />;
    case "chapter_title":
      return <ChapterTitle title={chapterTitle || beat.narration_text} />;
    case "source_callout": {
      const hasRealVideo = Boolean(
        beat.media.origem_url && /\.(mp4|mov|webm|mkv)(\?|$)/i.test(beat.media.origem_url),
      );
      return (
        <AbsoluteFill
          style={{
            background: "radial-gradient(circle at 30% 30%, #1A1E29 0%, #090B10 100%)",
          }}
        >
          {hasRealVideo ? <FootageReal beat={beat} /> : null}
          <SourceCallout beat={beat} />
        </AbsoluteFill>
      );
    }
    default:
      return <FootageReal beat={beat} />;
  }
}

export const ElementarDocumentary: React.FC<ElementarDocumentaryProps> = ({
  script,
  manifest,
  showSubtitles = true,
}) => {
  const { fps } = useVideoConfig();

  const beatMap = new Map<string, { beat: Beat; chapterTitle: string }>();
  for (const ch of script.chapters) {
    for (const beat of ch.beats) {
      beatMap.set(beat.beat_id, { beat, chapterTitle: ch.title });
    }
  }

  const resolvedAudioSrc = manifest.master_audio_path
    ? /^(https?:\/\/|data:)/i.test(manifest.master_audio_path)
      ? manifest.master_audio_path
      : manifest.master_audio_path.startsWith("static:")
        ? staticFile(manifest.master_audio_path.slice("static:".length))
        : ""
    : "";

  const currencySymbol =
    script.moeda === "BRL" || (!script.moeda && script.perfil === "BR") ? "R$" : "$";

  return (
    <AbsoluteFill style={{ backgroundColor: "#000000" }}>
      {/* Trilha master já mixada e normalizada em -14 LUFS */}
      {resolvedAudioSrc ? <Audio src={resolvedAudioSrc} /> : null}

      {manifest.beats.map((entry, idx) => {
        const found = beatMap.get(entry.beat_id);
        if (!found) return null;

        const { beat, chapterTitle } = found;
        const fromFrame = Math.max(0, Math.round((entry.start_ms / 1000) * fps));
        const nextEntry = idx < manifest.beats.length - 1 ? manifest.beats[idx + 1] : null;
        const nextFromFrame = nextEntry
          ? Math.max(fromFrame + 1, Math.round((nextEntry.start_ms / 1000) * fps))
          : null;

        // Sem tela preta entre beats: estende o beat até o início exato do próximo beat,
        // exceto quando há black_beat_after=true (único preto permitido: 800ms antes da pergunta central).
        const rawDurationFrames = Math.max(1, Math.round((entry.duration_ms / 1000) * fps));
        const durationFrames =
          !entry.black_beat_after && nextFromFrame !== null
            ? Math.max(rawDurationFrames, nextFromFrame - fromFrame)
            : rawDurationFrames;
        const blackFrames = entry.black_beat_after
          ? Math.max(1, Math.round((entry.black_beat_silence_ms / 1000) * fps))
          : 0;

        const shouldOverlayCallout =
          beat.camada_narrativa === "dado" &&
          beat.media.visual_type !== "source_callout" &&
          beat.media.visual_type !== "pdf_academico" &&
          beat.media.visual_type !== "documento_destaque" &&
          beat.media.visual_type !== "animated_chart" &&
          beat.media.visual_type !== "map_flyto_3d";

        return (
          <React.Fragment key={entry.beat_id}>
            <Sequence from={fromFrame} durationInFrames={durationFrames} name={entry.beat_id}>
              {renderBeatVisual(beat, chapterTitle, currencySymbol)}
              {shouldOverlayCallout ? <SourceCallout beat={beat} /> : null}
              {showSubtitles ? <WordSubtitles words={beat.audio.word_timestamps} /> : null}
            </Sequence>

            {/* Black Beat: tela preta limpa durante a pausa dramática */}
            {blackFrames > 0 ? (
              <Sequence
                from={fromFrame + durationFrames}
                durationInFrames={blackFrames}
                name={`${entry.beat_id}_black_beat`}
              >
                <AbsoluteFill style={{ backgroundColor: "#000000" }} />
              </Sequence>
            ) : null}
          </React.Fragment>
        );
      })}
    </AbsoluteFill>
  );
};

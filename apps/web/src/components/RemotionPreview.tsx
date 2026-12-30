"use client";

import React, { useMemo } from "react";
import { Player } from "@remotion/player";
import { AbsoluteFill, Sequence, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { Beat, TimelineAudioManifest, VideoScript } from "@/lib/types";

interface PreviewCompositionProps {
  script: VideoScript;
  manifest: TimelineAudioManifest;
}

const BeatPreviewSlide: React.FC<{ beat: Beat; chapterTitle: string }> = ({
  beat,
  chapterTitle,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({ frame, fps, config: { damping: 16, stiffness: 140 } });
  const currentMs = (frame / fps) * 1000;
  const activeWordIdx = beat.audio.word_timestamps.findIndex(
    (w) => currentMs >= w.start_ms && currentMs <= w.end_ms,
  );

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0E1118",
        padding: 64,
        justifyContent: "space-between",
        fontFamily: "Inter, system-ui, sans-serif",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div
          style={{
            padding: "8px 16px",
            borderRadius: 6,
            backgroundColor: "rgba(255,255,255,0.08)",
            color: "#E5E7EB",
            fontSize: 20,
            fontWeight: 700,
          }}
        >
          {beat.media.credito ? `▶ ${beat.media.credito}` : beat.media.visual_type.toUpperCase()}
        </div>
        <div style={{ color: "rgba(255,255,255,0.5)", fontSize: 18 }}>
          {chapterTitle} · {beat.beat_id}
        </div>
      </div>

      <div
        style={{
          backgroundColor: "rgba(15, 15, 15, 0.88)",
          borderLeft: "6px solid #E53935",
          borderRadius: 10,
          padding: "32px 36px",
          opacity: enter,
          transform: `translateY(${interpolate(enter, [0, 1], [24, 0])}px)`,
        }}
      >
        <div style={{ fontSize: 16, color: "#FF6B6B", fontWeight: 700, marginBottom: 10 }}>
          {beat.camada_narrativa.toUpperCase()} · {beat.media.visual_type}
        </div>
        <div style={{ fontSize: 38, lineHeight: 1.35, color: "#FFFFFF", fontWeight: 600 }}>
          {beat.narration_text}
        </div>
        {beat.fonte ? (
          <div style={{ marginTop: 14, fontSize: 17, color: "rgba(255,255,255,0.55)" }}>
            FONTE: {beat.fonte.nome} ({beat.fonte.data})
          </div>
        ) : null}
      </div>

      {/* Legenda queimada sincronizada com word_timestamps */}
      <div style={{ display: "flex", justifyContent: "center", minHeight: 54 }}>
        {beat.audio.word_timestamps.length > 0 ? (
          <div
            style={{
              padding: "10px 22px",
              borderRadius: 8,
              backgroundColor: "rgba(0,0,0,0.75)",
              display: "flex",
              gap: 10,
              fontSize: 28,
              fontWeight: 700,
            }}
          >
            {beat.audio.word_timestamps.slice(0, 7).map((wt, idx) => (
              <span
                key={`${wt.start_ms}_${idx}`}
                style={{ color: idx === activeWordIdx ? "#FFE066" : "#FFFFFF" }}
              >
                {wt.word}
              </span>
            ))}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

const StudioPreviewComposition: React.FC<PreviewCompositionProps> = ({ script, manifest }) => {
  const { fps } = useVideoConfig();

  const beatMap = useMemo(() => {
    const map = new Map<string, { beat: Beat; chapterTitle: string }>();
    for (const ch of script.chapters) {
      for (const b of ch.beats) {
        map.set(b.beat_id, { beat: b, chapterTitle: ch.title });
      }
    }
    return map;
  }, [script]);

  return (
    <AbsoluteFill style={{ backgroundColor: "#000000" }}>
      {manifest.beats.map((entry) => {
        const found = beatMap.get(entry.beat_id);
        if (!found) return null;
        const fromFrame = Math.max(0, Math.round((entry.start_ms / 1000) * fps));
        const durationFrames = Math.max(15, Math.round((entry.duration_ms / 1000) * fps));
        const blackFrames = entry.black_beat_after
          ? Math.max(1, Math.round((entry.black_beat_silence_ms / 1000) * fps))
          : 0;

        return (
          <React.Fragment key={entry.beat_id}>
            <Sequence from={fromFrame} durationInFrames={durationFrames}>
              <BeatPreviewSlide beat={found.beat} chapterTitle={found.chapterTitle} />
            </Sequence>
            {blackFrames > 0 ? (
              <Sequence from={fromFrame + durationFrames} durationInFrames={blackFrames}>
                <AbsoluteFill style={{ backgroundColor: "#000000" }} />
              </Sequence>
            ) : null}
          </React.Fragment>
        );
      })}
    </AbsoluteFill>
  );
};

export interface RemotionPreviewProps {
  script: VideoScript;
  manifest: TimelineAudioManifest;
}

export const RemotionPreview: React.FC<RemotionPreviewProps> = ({ script, manifest }) => {
  const fps = 30;
  const totalFrames = Math.max(30, Math.ceil((manifest.total_duration_ms / 1000) * fps));

  return (
    <div className="overflow-hidden rounded-xl border border-zinc-800 bg-black shadow-2xl">
      <Player
        component={StudioPreviewComposition}
        inputProps={{ script, manifest }}
        durationInFrames={totalFrames}
        compositionWidth={1920}
        compositionHeight={1080}
        fps={fps}
        controls
        style={{ width: "100%", aspectRatio: "16 / 9" }}
      />
    </div>
  );
};

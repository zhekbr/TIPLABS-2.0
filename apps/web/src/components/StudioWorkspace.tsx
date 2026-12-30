"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Film,
  Mic,
  Play,
  RefreshCw,
  Sparkles,
  Volume2,
  XCircle,
} from "lucide-react";
import {
  generateScriptApi,
  getRenderDownloadUrl,
  getRenderStatusApi,
  huntMediaApi,
  regenerateBeatAudioApi,
  selectCandidateApi,
  startRenderApi,
  synthesizeAudioApi,
  validateScriptApi,
} from "@/lib/api";
import {
  DEMO_DOSSIER,
  DEMO_MANIFEST,
  DEMO_SCRIPT,
  DEMO_VALIDATION,
} from "@/lib/demo-data";
import type {
  Beat,
  CamadaNarrativa,
  Dossier,
  RenderJobStatus,
  TimelineAudioManifest,
  ValidationResult,
  VideoScript,
  VoiceDirection,
} from "@/lib/types";
import { RemotionPreview } from "./RemotionPreview";

type TabId = "briefing" | "checkpoint1" | "checkpoint2" | "checkpoint3";

const LAYER_BADGE: Record<CamadaNarrativa, string> = {
  dado: "bg-red-500/20 text-red-300 border-red-500/40",
  relato: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  autoridade: "bg-purple-500/20 text-purple-300 border-purple-500/40",
  comentario: "bg-sky-500/20 text-sky-300 border-sky-500/40",
  mecanismo: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  transicao: "bg-zinc-600/30 text-zinc-300 border-zinc-500/40",
};

const VOICE_DIRECTIONS: VoiceDirection[] = [
  "curious",
  "ironic_emphasis",
  "tense",
  "calm_explanatory",
];

const LOCAL_VOICE_PRESETS: Array<{ label: string; value: string }> = [
  { label: "OmniVoice — The Documentarian (US)", value: "omnivoice:The Documentarian" },
  { label: "OmniVoice — Portuguese Narrator (BR)", value: "omnivoice:Portuguese Narrator" },
  { label: "OmniVoice — Lucas Comunidade (BR)", value: "omnivoice:community_pt_br_lucas" },
  { label: "OmniVoice — Atributos (grave)", value: "omnivoice:male, middle-aged, low pitch" },
  { label: "Kokoro — Alex (pt-BR)", value: "kokoro:pm_alex" },
  { label: "Kokoro — Dora (pt-BR)", value: "kokoro:pf_dora" },
  { label: "Kokoro — Santa (pt-BR)", value: "kokoro:pm_santa" },
  { label: "Qwen3 — Ryan (CustomVoice)", value: "qwen:Ryan" },
  { label: "Qwen3 VoiceDesign — Grave e calma", value: "qwen_design:voz masculina grave e calma" },
];

function buildFallbackManifest(script: VideoScript): TimelineAudioManifest {
  let cursor = 0;
  const beats = [];
  const bbWindows: Array<[number, number]> = [];
  for (const ch of script.chapters) {
    for (const b of ch.beats) {
      const dur = b.audio.duration_ms > 0 ? b.audio.duration_ms : 3000;
      const start = cursor;
      const end = start + dur;
      const bbMs = b.black_beat_after ? 800 : 0;
      if (b.black_beat_after) bbWindows.push([end, end + bbMs]);
      beats.push({
        beat_id: b.beat_id,
        chapter_id: ch.chapter_id,
        music_mood: ch.music_mood,
        start_ms: start,
        end_ms: end,
        duration_ms: dur,
        black_beat_after: b.black_beat_after,
        black_beat_silence_ms: bbMs,
        is_open_loop: b.is_open_loop,
        audio_path: b.audio.audio_url,
      });
      cursor = end + (b.black_beat_after ? bbMs : 180);
    }
  }
  return {
    script_id: script.script_id,
    master_audio_path: "",
    total_duration_ms: Math.max(3000, cursor),
    target_lufs: -14,
    black_beat_windows_ms: bbWindows,
    beats,
  };
}

export const StudioWorkspace: React.FC = () => {
  const [activeTab, setActiveTab] = useState<TabId>("briefing");

  // Aba 1: Briefing
  const [tema, setTema] = useState("Fraude de rotulagem de peixes nos EUA");
  const [idioma, setIdioma] = useState<"pt-BR" | "en-US">("pt-BR");
  const [concretude, setConcretude] = useState<"fisico" | "abstrato">("fisico");

  // Estado compartilhado do projeto
  const [dossier, setDossier] = useState<Dossier>(DEMO_DOSSIER);
  const [script, setScript] = useState<VideoScript>(DEMO_SCRIPT);
  const [validation, setValidation] = useState<ValidationResult>(DEMO_VALIDATION);
  const [manifest, setManifest] = useState<TimelineAudioManifest>(DEMO_MANIFEST);

  // Aba 3: Voz Local (LOCAL_VOICE_ID)
  const [localVoiceId, setLocalVoiceId] = useState("omnivoice:community_pt_br_lucas");

  // Estados de carregamento / feedback
  const [busyMessage, setBusyMessage] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [renderJob, setRenderJob] = useState<RenderJobStatus | null>(null);

  const allBeats = useMemo(
    () =>
      script.chapters.flatMap((ch) =>
        ch.beats.map((beat) => ({ chapterId: ch.chapter_id, chapterTitle: ch.title, beat })),
      ),
    [script],
  );

  // Polling do status de renderização enquanto estiver em execução
  useEffect(() => {
    if (!renderJob || (renderJob.status !== "pending" && renderJob.status !== "running")) {
      return;
    }
    const timer = setInterval(async () => {
      try {
        const updated = await getRenderStatusApi(renderJob.job_id);
        setRenderJob(updated);
      } catch {
        clearInterval(timer);
      }
    }, 1500);
    return () => clearInterval(timer);
  }, [renderJob]);

  async function handleGenerateScript(e: React.FormEvent) {
    e.preventDefault();
    setErrorBanner(null);
    setBusyMessage("Executando 4 agentes (Researcher → Architect → Scriptwriter → Director)...");
    try {
      const res = await generateScriptApi({ tema, idioma, concretude });
      setDossier(res.dossier);
      setScript(res.script);
      setValidation(res.validation);
      setManifest(buildFallbackManifest(res.script));
      setActiveTab("checkpoint1");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Erro ao gerar roteiro.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleInlineBeatEdit(beatId: string, newText: string) {
    const updated: VideoScript = {
      ...script,
      chapters: script.chapters.map((ch) => ({
        ...ch,
        beats: ch.beats.map((b) =>
          b.beat_id === beatId ? { ...b, narration_text: newText } : b,
        ),
      })),
    };
    setScript(updated);
    try {
      const val = await validateScriptApi(updated);
      setValidation(val);
    } catch {
      // Se API estiver offline, mantém última validação sem quebrar edição local
    }
  }

  async function handleSynthesizeAudio() {
    setErrorBanner(null);
    setBusyMessage(
      `Sintetizando TTS (${localVoiceId}), alinhando word_timestamps e mixando -14 LUFS...`,
    );
    try {
      const res = await synthesizeAudioApi(script, localVoiceId);
      setScript(res.script);
      setManifest(res.manifest);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Erro na síntese de áudio.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleRegenerateBeat(beat: Beat, newDirection: VoiceDirection) {
    setErrorBanner(null);
    setBusyMessage(
      `Regerando beat ${beat.beat_id} (${localVoiceId} · '${newDirection}')...`,
    );
    try {
      const res = await regenerateBeatAudioApi({
        script,
        beat_id: beat.beat_id,
        new_voice_direction: newDirection,
        voice_id: localVoiceId,
      });
      setScript((prev) => ({
        ...prev,
        chapters: prev.chapters.map((ch) => ({
          ...ch,
          beats: ch.beats.map((b) => (b.beat_id === beat.beat_id ? res.beat : b)),
        })),
      }));
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Erro ao regerar beat.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleHuntMedia() {
    setErrorBanner(null);
    setBusyMessage("Buscando B-roll, PDFs 300 DPI e recortes via MediaHunter...");
    try {
      const res = await huntMediaApi(script);
      setScript(res.script);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Erro ao buscar mídia.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleSelectCandidate(beatId: string, candidateId: string) {
    setErrorBanner(null);
    try {
      const res = await selectCandidateApi({ script, beat_id: beatId, candidate_id: candidateId });
      setScript(res.script);
    } catch {
      // Fallback local imediato no modo demo offline
      setScript((prev) => ({
        ...prev,
        chapters: prev.chapters.map((ch) => ({
          ...ch,
          beats: ch.beats.map((b) => {
            if (b.beat_id !== beatId) return b;
            const chosen = b.media.candidates?.find((c) => c.candidate_id === candidateId);
            if (!chosen) return b;
            return {
              ...b,
              media: {
                ...b.media,
                selected_candidate_id: chosen.candidate_id,
                origem_url: chosen.local_path || chosen.url,
                credito: chosen.credito,
                licenca: chosen.licenca,
              },
            };
          }),
        })),
      }));
    }
  }

  async function handleStartRender() {
    setErrorBanner(null);
    setBusyMessage("Enfileirando renderização MP4 1080p no worker Remotion...");
    try {
      const job = await startRenderApi({ script, manifest });
      setRenderJob(job);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Erro ao iniciar render.");
    } finally {
      setBusyMessage(null);
    }
  }

  const tabs: Array<{ id: TabId; label: string; icon: React.ReactNode }> = [
    { id: "briefing", label: "1. Briefing", icon: <Sparkles className="h-4 w-4" /> },
    { id: "checkpoint1", label: "2. Checkpoint 1: Roteiro", icon: <CheckCircle2 className="h-4 w-4" /> },
    { id: "checkpoint2", label: "3. Checkpoint 2: Voz", icon: <Mic className="h-4 w-4" /> },
    { id: "checkpoint3", label: "4. Checkpoint 3: Storyboard & Render", icon: <Film className="h-4 w-4" /> },
  ];

  return (
    <div className="mx-auto max-w-7xl px-6 py-8">
      {/* Cabeçalho */}
      <header className="mb-8 flex flex-wrap items-center justify-between gap-4 border-b border-zinc-800 pb-6">
        <div>
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-red-400">
            <span>TipLabs 2.0</span>
            <span>·</span>
            <span>DNA Elementar v2.1</span>
          </div>
          <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-white">
            Studio de Produção Documental
          </h1>
        </div>

        <div className="flex items-center gap-3 text-xs">
          <span className="rounded-full border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-zinc-300">
            Projeto: <strong className="text-white">{script.title}</strong>
          </span>
          <span
            className={`flex items-center gap-1.5 rounded-full border px-3 py-1.5 font-semibold ${
              validation.valid
                ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                : "border-red-500/40 bg-red-500/15 text-red-300"
            }`}
          >
            {validation.valid ? (
              <CheckCircle2 className="h-3.5 w-3.5" />
            ) : (
              <XCircle className="h-3.5 w-3.5" />
            )}
            {validation.valid ? "Validador: Aprovado" : `Erros: ${validation.errors.length}`}
          </span>
        </div>
      </header>

      {/* Navegação de Abas */}
      <nav className="mb-6 flex flex-wrap gap-2">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-2 rounded-lg border px-4 py-2.5 text-sm font-semibold transition ${
              activeTab === tab.id
                ? "border-red-500 bg-red-600/20 text-white"
                : "border-zinc-800 bg-zinc-900/70 text-zinc-400 hover:border-zinc-700 hover:text-zinc-200"
            }`}
          >
            {tab.icon}
            {tab.label}
          </button>
        ))}
      </nav>

      {/* Alertas */}
      {busyMessage ? (
        <div className="mb-6 flex items-center gap-3 rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-3 text-sm text-sky-200">
          <RefreshCw className="h-4 w-4 animate-spin" />
          <span>{busyMessage}</span>
        </div>
      ) : null}
      {errorBanner ? (
        <div className="mb-6 flex items-center gap-3 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-200">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{errorBanner}</span>
        </div>
      ) : null}

      {/* ABA 1 — BRIEFING */}
      {activeTab === "briefing" ? (
        <section className="grid gap-6 md:grid-cols-3">
          <form
            onSubmit={handleGenerateScript}
            className="space-y-5 rounded-xl border border-zinc-800 bg-zinc-900/60 p-6 md:col-span-2"
          >
            <h2 className="text-lg font-bold text-white">Briefing Investigativo</h2>
            <div>
              <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
                Tema do Vídeo
              </label>
              <input
                type="text"
                required
                value={tema}
                onChange={(e) => setTema(e.target.value)}
                className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-4 py-3 text-sm text-white focus:border-red-500 focus:outline-none"
                placeholder="Ex: Como o mercado de peixes rotula tilápia como pargo"
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
                  Idioma / Perfil
                </label>
                <select
                  value={idioma}
                  onChange={(e) => setIdioma(e.target.value as "pt-BR" | "en-US")}
                  className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-4 py-3 text-sm text-white"
                >
                  <option value="pt-BR">pt-BR (Perfil BR · Hook 60–110s)</option>
                  <option value="en-US">en-US (Perfil US · Hook 45–65s)</option>
                </select>
              </div>
              <div>
                <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-zinc-400">
                  Concretude do Tema
                </label>
                <select
                  value={concretude}
                  onChange={(e) => setConcretude(e.target.value as "fisico" | "abstrato")}
                  className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-4 py-3 text-sm text-white"
                >
                  <option value="fisico">Físico (~65% footage / ~20% colagem / ~15% PDF)</option>
                  <option value="abstrato">Abstrato (~60% gráficos / ~20% docs / ~20% footage)</option>
                </select>
              </div>
            </div>

            <div className="flex flex-wrap gap-3 pt-2">
              <button
                type="submit"
                disabled={Boolean(busyMessage)}
                className="flex items-center gap-2 rounded-lg bg-red-600 px-5 py-3 text-sm font-bold text-white hover:bg-red-500 disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                Disparar 4 Agentes
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("checkpoint1")}
                className="rounded-lg border border-zinc-700 bg-zinc-900 px-4 py-3 text-sm font-semibold text-zinc-300 hover:bg-zinc-800"
              >
                Abrir Projeto Demo nos Checkpoints
              </button>
            </div>
          </form>

          <aside className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-6 text-sm text-zinc-400">
            <h3 className="mb-3 font-bold text-white">Pipeline DNA Elementar</h3>
            <ol className="space-y-2.5 list-decimal list-inside">
              <li>Researcher monta <code className="text-zinc-200">dossier.json</code> rastreável.</li>
              <li>Architect desenha escada do Hook + 3 capítulos de paradoxo.</li>
              <li>Scriptwriter aplica Sanduíche Narrativo e trava jurídica.</li>
              <li>Director define B-roll, Black Beats e economia de SFX.</li>
              <li>Validador da Fase 1 bloqueia violações com auto-correção.</li>
            </ol>
          </aside>
        </section>
      ) : null}

      {/* ABA 2 — CHECKPOINT 1 (ROTEIRO & SANDUÍCHE) */}
      {activeTab === "checkpoint1" ? (
        <section className="grid gap-6 lg:grid-cols-12">
          {/* Dossiê lado esquerdo */}
          <div className="space-y-4 rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 lg:col-span-4">
            <h2 className="text-base font-bold text-white">Dossiê Rastreável</h2>
            <div className="space-y-3">
              {dossier.fatos.map((f) => (
                <div key={f.fact_id} className="rounded-lg border border-zinc-800 bg-zinc-950/70 p-3">
                  <div className="text-xs font-bold text-red-400">{f.numero_chave || f.fact_id}</div>
                  <p className="mt-1 text-xs text-zinc-200">{f.resumo}</p>
                  <div className="mt-1.5 text-[11px] text-zinc-500">
                    Fonte: {f.fonte.nome} ({f.fonte.data})
                  </div>
                </div>
              ))}
              {dossier.relatos.map((r) => (
                <div key={r.relato_id} className="rounded-lg border border-zinc-800 bg-zinc-950/70 p-3">
                  <div className="text-xs font-bold text-amber-400">{r.comunidade || "Relato"}</div>
                  <p className="mt-1 text-xs italic text-zinc-300">“{r.relato.citacao_literal}”</p>
                </div>
              ))}
            </div>

            {/* Status do Validador em tempo real */}
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
              <div className="mb-2 text-xs font-bold uppercase tracking-wider text-zinc-400">
                Validador em Tempo Real
              </div>
              {validation.valid ? (
                <div className="flex items-center gap-2 text-sm font-semibold text-emerald-400">
                  <CheckCircle2 className="h-4 w-4" />
                  Sanduíche, fontes e trava jurídica OK!
                </div>
              ) : (
                <ul className="space-y-1.5 text-xs text-red-300">
                  {validation.errors.map((err, i) => (
                    <li key={`${err.code}_${i}`}>
                      <strong>[{err.code}]</strong> {err.message}
                    </li>
                  ))}
                </ul>
              )}
              {validation.warnings.length > 0 ? (
                <ul className="mt-2 space-y-1 text-xs text-amber-300">
                  {validation.warnings.map((w, i) => (
                    <li key={`${w.code}_${i}`}>⚠ {w.message}</li>
                  ))}
                </ul>
              ) : null}
            </div>
          </div>

          {/* Tabela de Beats com edição inline */}
          <div className="space-y-4 rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 lg:col-span-8">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-white">Beats & Sanduíche Narrativo</h2>
              <button
                type="button"
                disabled={!validation.valid}
                onClick={() => setActiveTab("checkpoint2")}
                className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-40"
              >
                Aprovar Roteiro → Checkpoint 2
              </button>
            </div>

            <div className="space-y-3">
              {allBeats.map(({ chapterTitle, beat }) => (
                <div
                  key={beat.beat_id}
                  className="rounded-lg border border-zinc-800 bg-zinc-950/80 p-4"
                >
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-zinc-400">
                        {beat.beat_id}
                      </span>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold uppercase ${
                          LAYER_BADGE[beat.camada_narrativa]
                        }`}
                      >
                        {beat.camada_narrativa}
                      </span>
                      {beat.black_beat_after ? (
                        <span className="rounded bg-zinc-800 px-2 py-0.5 text-[10px] font-semibold text-zinc-300">
                          BLACK BEAT
                        </span>
                      ) : null}
                      {beat.empresa_nomeada ? (
                        <span className="rounded bg-red-900/50 px-2 py-0.5 text-[10px] font-semibold text-red-200">
                          TRAVA JURÍDICA
                        </span>
                      ) : null}
                    </div>
                    <span className="text-xs text-zinc-500">{chapterTitle}</span>
                  </div>

                  <textarea
                    value={beat.narration_text}
                    onChange={(e) => handleInlineBeatEdit(beat.beat_id, e.target.value)}
                    rows={2}
                    className="w-full rounded-md border border-zinc-800 bg-zinc-900 p-2.5 text-sm text-zinc-100 focus:border-red-500 focus:outline-none"
                  />
                </div>
              ))}
            </div>
          </div>
        </section>
      ) : null}

      {/* ABA 3 — CHECKPOINT 2 (VOZ & ENTONAÇÃO) */}
      {activeTab === "checkpoint2" ? (
        <section className="space-y-5 rounded-xl border border-zinc-800 bg-zinc-900/60 p-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-bold text-white">Checkpoint 2: Voz & Entonação</h2>
              <p className="text-xs text-zinc-400">
                Audite cada beat e troque a entonação individualmente sem regerar o vídeo inteiro.
              </p>
            </div>
            <div className="flex gap-3">
              <button
                type="button"
                onClick={handleSynthesizeAudio}
                disabled={Boolean(busyMessage)}
                className="flex items-center gap-2 rounded-lg bg-red-600 px-4 py-2.5 text-xs font-bold text-white hover:bg-red-500 disabled:opacity-50"
              >
                <Volume2 className="h-4 w-4" />
                Sintetizar & Mixar Áudio (-14 LUFS)
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("checkpoint3")}
                className="rounded-lg bg-emerald-600 px-4 py-2.5 text-xs font-bold text-white hover:bg-emerald-500"
              >
                Aprovar Voz → Checkpoint 3
              </button>
            </div>
          </div>

          {/* Seletor de Voz Local Open-Source (LOCAL_VOICE_ID) */}
          <div className="grid gap-3 rounded-lg border border-zinc-800 bg-zinc-950/70 p-4 md:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
                Preset de Voz Local (OmniVoice / Kokoro / Qwen)
              </label>
              <select
                value={
                  LOCAL_VOICE_PRESETS.some((p) => p.value === localVoiceId) ? localVoiceId : ""
                }
                onChange={(e) => {
                  if (e.target.value) setLocalVoiceId(e.target.value);
                }}
                className="w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs text-white"
              >
                <option value="">Personalizado (digite ao lado)</option>
                {LOCAL_VOICE_PRESETS.map((preset) => (
                  <option key={preset.value} value={preset.value}>
                    {preset.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-[11px] font-bold uppercase tracking-wider text-zinc-400">
                LOCAL_VOICE_ID (prefixo: omnivoice:, kokoro:, qwen:, qwen_design:)
              </label>
              <input
                type="text"
                value={localVoiceId}
                onChange={(e) => setLocalVoiceId(e.target.value)}
                className="w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 font-mono text-xs text-white focus:border-red-500 focus:outline-none"
                placeholder="omnivoice:community_pt_br_lucas"
              />
            </div>
          </div>

          <div className="space-y-3">
            {allBeats.map(({ beat }) => (
              <div
                key={beat.beat_id}
                className="flex flex-col gap-3 rounded-lg border border-zinc-800 bg-zinc-950/80 p-4 md:flex-row md:items-center md:justify-between"
              >
                <div className="flex-1">
                  <div className="mb-1 flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-zinc-400">{beat.beat_id}</span>
                    <span className="text-xs text-zinc-500">
                      {(beat.audio.duration_ms / 1000).toFixed(1)}s
                    </span>
                  </div>
                  <p className="text-sm text-zinc-200">{beat.narration_text}</p>
                  {beat.audio.audio_url ? (
                    <audio controls src={beat.audio.audio_url} className="mt-2 h-8 w-full max-w-md" />
                  ) : (
                    <div className="mt-2 flex items-center gap-1.5 text-xs text-zinc-500">
                      <Play className="h-3 w-3" /> Clique em Sintetizar Áudio para gerar o player WAV/MP3.
                    </div>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <select
                    value={beat.voice_direction}
                    onChange={(e) => {
                      const nextDir = e.target.value as VoiceDirection;
                      setScript((prev) => ({
                        ...prev,
                        chapters: prev.chapters.map((ch) => ({
                          ...ch,
                          beats: ch.beats.map((b) =>
                            b.beat_id === beat.beat_id ? { ...b, voice_direction: nextDir } : b,
                          ),
                        })),
                      }));
                    }}
                    className="rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs text-white"
                  >
                    {VOICE_DIRECTIONS.map((dir) => (
                      <option key={dir} value={dir}>
                        {dir}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => handleRegenerateBeat(beat, beat.voice_direction)}
                    disabled={Boolean(busyMessage)}
                    className="flex items-center gap-1.5 rounded-md border border-zinc-700 bg-zinc-800 px-3 py-2 text-xs font-semibold text-white hover:bg-zinc-700"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Regerar Beat
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* ABA 4 — CHECKPOINT 3 (STORYBOARD & RENDER) */}
      {activeTab === "checkpoint3" ? (
        <section className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-12">
            {/* Player Interativo @remotion/player */}
            <div className="space-y-3 lg:col-span-8">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-white">Preview Interativo (@remotion/player)</h2>
                <button
                  type="button"
                  onClick={handleHuntMedia}
                  disabled={Boolean(busyMessage)}
                  className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-zinc-200 hover:bg-zinc-800"
                >
                  Capturar Mídia (MediaHunter)
                </button>
              </div>
              <RemotionPreview script={script} manifest={manifest} />
            </div>

            {/* Painel de Renderização 1080p */}
            <div className="flex flex-col justify-between rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 lg:col-span-4">
              <div className="space-y-4">
                <h3 className="text-base font-bold text-white">Renderização Final 1080p</h3>
                <div className="space-y-1.5 text-xs text-zinc-400">
                  <div>Resolução: 1920x1080 · 30 fps (H.264)</div>
                  <div>Duração estimada: {(manifest.total_duration_ms / 1000).toFixed(1)}s</div>
                  <div>Loudness alvo: {manifest.target_lufs} LUFS</div>
                </div>

                {renderJob ? (
                  <div className="space-y-2 rounded-lg border border-zinc-800 bg-zinc-950 p-4">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-mono text-zinc-400">{renderJob.job_id}</span>
                      <span className="font-bold uppercase text-white">{renderJob.status}</span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-zinc-800">
                      <div
                        className="h-full bg-red-500 transition-all duration-300"
                        style={{ width: `${renderJob.progress}%` }}
                      />
                    </div>
                    <div className="text-right text-xs font-semibold text-zinc-300">
                      {renderJob.progress}%
                    </div>
                    {renderJob.status === "completed" ? (
                      <a
                        href={getRenderDownloadUrl(renderJob.job_id)}
                        className="mt-2 flex items-center justify-center gap-2 rounded-md bg-emerald-600 px-3 py-2 text-xs font-bold text-white hover:bg-emerald-500"
                      >
                        <Download className="h-4 w-4" />
                        Baixar MP4 1080p
                      </a>
                    ) : null}
                  </div>
                ) : null}
              </div>

              <button
                type="button"
                onClick={handleStartRender}
                disabled={Boolean(busyMessage)}
                className="mt-6 flex w-full items-center justify-center gap-2 rounded-lg bg-red-600 px-4 py-3 text-sm font-bold text-white hover:bg-red-500 disabled:opacity-50"
              >
                <Film className="h-4 w-4" />
                Renderizar MP4 1080p
              </button>
            </div>
          </div>

          {/* Seletor Top 3 Candidatos de Mídia em 1 clique */}
          <div className="space-y-4 rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
            <h3 className="text-base font-bold text-white">
              Seletor de Mídia por Beat (Top 3 Candidatos em 1 Clique)
            </h3>
            <div className="grid gap-4 md:grid-cols-2">
              {allBeats.map(({ beat }) => (
                <div
                  key={beat.beat_id}
                  className="rounded-lg border border-zinc-800 bg-zinc-950/80 p-4"
                >
                  <div className="mb-2 flex items-center justify-between">
                    <span className="font-mono text-xs font-bold text-zinc-300">
                      {beat.beat_id} · {beat.media.visual_type}
                    </span>
                    <span className="text-xs text-zinc-500">
                      Crédito: {beat.media.credito || "—"}
                    </span>
                  </div>

                  {beat.media.candidates && beat.media.candidates.length > 0 ? (
                    <div className="grid gap-2 sm:grid-cols-3">
                      {beat.media.candidates.slice(0, 3).map((cand) => {
                        const isSelected = beat.media.selected_candidate_id === cand.candidate_id;
                        return (
                          <button
                            key={cand.candidate_id}
                            type="button"
                            onClick={() => handleSelectCandidate(beat.beat_id, cand.candidate_id)}
                            className={`rounded-lg border p-2.5 text-left text-xs transition ${
                              isSelected
                                ? "border-red-500 bg-red-600/20 text-white"
                                : "border-zinc-800 bg-zinc-900 text-zinc-400 hover:border-zinc-700"
                            }`}
                          >
                            <div className="font-bold">
                              #{cand.rank} · {cand.credito || "Asset"}
                            </div>
                            <div className="mt-1 line-clamp-2 text-[11px] opacity-80">
                              {cand.reason || cand.candidate_id}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="text-xs text-zinc-500">
                      Sem candidatos múltiplos — usa asset direto ({beat.media.visual_type}).
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </section>
      ) : null}
    </div>
  );
};

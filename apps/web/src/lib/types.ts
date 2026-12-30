export type CamadaNarrativa =
  | "dado"
  | "relato"
  | "autoridade"
  | "comentario"
  | "mecanismo"
  | "transicao";

export type VoiceDirection =
  | "curious"
  | "ironic_emphasis"
  | "tense"
  | "calm_explanatory";

export type VisualType =
  | "footage_real"
  | "broll_stock"
  | "pdf_academico"
  | "colagem_2_5d"
  | "source_callout"
  | "social_card"
  | "animated_chart"
  | "map_flyto_3d"
  | "documento_destaque"
  | "investigation_corkboard"
  | "quote_card"
  | "chapter_title";

export interface Fonte {
  nome: string;
  data: string;
  url_ou_doi: string;
}

export interface Relato {
  url: string;
  capturado_em: string;
  citacao_literal: string;
}

export interface MediaCandidate {
  candidate_id: string;
  rank: number;
  url: string;
  local_path: string;
  credito: string;
  licenca: "licenciado" | "dominio_publico" | "cc" | "proprio";
  start_s?: number | null;
  end_s?: number | null;
  score: number;
  reason: string;
  thumbnail_path: string;
}

export interface WordTimestamp {
  word: string;
  start_ms: number;
  end_ms: number;
}

export interface Beat {
  beat_id: string;
  camada_narrativa: CamadaNarrativa;
  narration_text: string;
  voice_direction: VoiceDirection;
  empresa_nomeada: boolean;
  is_open_loop: boolean;
  black_beat_after: boolean;
  fonte?: Fonte | null;
  relato?: Relato | null;
  autoridade?: { nome: string; cargo_ou_instituicao: string } | null;
  media: {
    visual_type: VisualType;
    origem_url: string;
    credito: string;
    licenca: "licenciado" | "dominio_publico" | "cc" | "proprio";
    highlight_boxes: Array<Record<string, unknown>>;
    mute_narration?: boolean;
    search_query_en?: string;
    candidates?: MediaCandidate[];
    selected_candidate_id?: string | null;
  };
  audio: {
    audio_url: string;
    duration_ms: number;
    word_timestamps: WordTimestamp[];
    sfx: Array<{ file: string; trigger_ms: number; volume: number; anchor_word?: string | null }>;
  };
  is_central_question?: boolean;
  is_reversal?: boolean;
  is_cta_bridge?: boolean;
}

export interface Chapter {
  chapter_id: string;
  kind: "hook" | "conteudo" | "fechamento";
  title: string;
  music_mood?: string;
  beats: Beat[];
}

export interface VideoScript {
  script_id: string;
  title: string;
  perfil: "US" | "BR";
  concretude: "fisico" | "abstrato";
  hook_questions: Array<{ question: string; beat_id: string; answer_beat_id?: string | null }>;
  central_questions_timestamp_s?: number | null;
  chapters: Chapter[];
}

export interface Dossier {
  tema: string;
  idioma: "pt-BR" | "en-US";
  perfil: "US" | "BR";
  concretude: "fisico" | "abstrato";
  fatos: Array<{ fact_id: string; resumo: string; numero_chave: string; fonte: Fonte }>;
  relatos: Array<{ relato_id: string; comunidade: string; autor: string; relato: Relato }>;
  autoridades: Array<{
    autoridade_id: string;
    autoridade: { nome: string; cargo_ou_instituicao: string };
    citacao_ou_tese: string;
    fonte: Fonte;
  }>;
  empresas_citadas: string[];
}

export interface ValidationIssue {
  code: string;
  severity: "error" | "warning";
  message: string;
  beat_id?: string | null;
  chapter_id?: string | null;
}

export interface ValidationResult {
  valid: boolean;
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
}

export interface TimelineBeatEntry {
  beat_id: string;
  chapter_id: string;
  music_mood?: string;
  start_ms: number;
  end_ms: number;
  duration_ms: number;
  black_beat_after: boolean;
  black_beat_silence_ms: number;
  is_open_loop: boolean;
  audio_path: string;
}

export interface TimelineAudioManifest {
  script_id: string;
  master_audio_path: string;
  total_duration_ms: number;
  target_lufs: number;
  measured_lufs?: number | null;
  black_beat_windows_ms: Array<[number, number]>;
  beats: TimelineBeatEntry[];
}

export interface PipelineResult {
  dossier: Dossier;
  script: VideoScript;
  validation: ValidationResult;
  attempts_used: number;
}

export interface RenderJobStatus {
  job_id: string;
  script_id: string;
  status: "pending" | "running" | "completed" | "failed";
  progress: number;
  output_path?: string | null;
  error?: string | null;
  backend: "celery" | "local_background";
}

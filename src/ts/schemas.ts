/**
 * Schemas TypeScript para o DNA Elementar (PRD v2.1 — Seção 6).
 * Espelha exatamente os modelos Pydantic v2 de `src/tiplabs/schemas.py`.
 */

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

export type LicencaMidia = "licenciado" | "dominio_publico" | "cc" | "proprio";

export type PerfilCanal = "US" | "BR";
export type ConcretudeTema = "fisico" | "abstrato";
export type ChapterKind = "hook" | "conteudo" | "fechamento";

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

export interface Autoridade {
  nome: string;
  cargo_ou_instituicao: string;
}

export interface HighlightBox {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  x?: number | null;
  y?: number | null;
  w?: number | null;
  h?: number | null;
  page?: number;
  text?: string;
}

export interface MediaCandidate {
  candidate_id: string;
  rank: number;
  url: string;
  local_path: string;
  credito: string;
  licenca: LicencaMidia;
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

export interface SfxEvent {
  file: string;
  trigger_ms: number;
  volume: number;
  anchor_word?: string | null;
}

export interface BeatMedia {
  visual_type: VisualType;
  origem_url: string;
  credito: string;
  licenca: LicencaMidia;
  highlight_boxes: HighlightBox[];
  mute_narration?: boolean;
  asset_id?: string | null;
  search_query_en?: string;
  candidates?: MediaCandidate[];
  selected_candidate_id?: string | null;
}

export interface BeatAudio {
  audio_url: string;
  duration_ms: number;
  word_timestamps: WordTimestamp[];
  sfx: SfxEvent[];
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
  autoridade?: Autoridade | null;
  media: BeatMedia;
  audio: BeatAudio;

  // Metadados narrativos auxiliares para validação estrutural
  is_central_question?: boolean;
  is_reversal?: boolean;
  is_cta_bridge?: boolean;
}

export interface HookQuestion {
  question: string;
  beat_id: string;
  answer_beat_id?: string | null;
}

export interface Chapter {
  chapter_id: string;
  kind: ChapterKind;
  title: string;
  music_mood?: string;
  beats: Beat[];
}

export interface VideoScript {
  script_id: string;
  title: string;
  perfil: PerfilCanal;
  concretude: ConcretudeTema;
  hook_questions: HookQuestion[];
  central_questions_timestamp_s?: number | null;
  chapters: Chapter[];
}

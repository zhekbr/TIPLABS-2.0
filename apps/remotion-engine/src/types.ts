/**
 * Tipos compartilhados entre o backend Python (Fases 1–4) e o Remotion Engine (Fase 5).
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
  anchor_word?: string | null;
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

export interface ChartBarDatum {
  label: string;
  value: number;
  accent?: boolean;
}

export interface CollageProps {
  left_label: string;
  left_price: number;
  right_label?: string | null;
  right_price?: number | null;
  right_prop_url?: string | null;
  background_image_url?: string | null;
  empty_right_slot?: boolean;
  paper_theme?: "dark_grid" | "dotted_paper";
  unit_suffix?: string;
}

export interface ChartProps {
  title: string;
  data: ChartBarDatum[];
  unit_prefix?: string;
  unit_suffix?: string;
}

export interface DocumentIdentity {
  orgao: string;
  titulo: string;
  data: string;
  doi_ou_url: string;
}

export interface BeatVisualProps {
  collage?: CollageProps | null;
  chart?: ChartProps | null;
  document?: DocumentIdentity | null;
  background_image_url?: string | null;
  portrait_image_url?: string | null;
  brand_tags?: string[];
  map_route_labels?: string[];
  source_override?: string | null;
  literal_quote?: string | null;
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
  visual_props?: BeatVisualProps | null;
  visual_events_ms?: number[];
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
  moeda?: "USD" | "BRL" | null;
  concretude: "fisico" | "abstrato";
  hook_questions: Array<{
    question: string;
    beat_id: string;
    answer_beat_id?: string | null;
  }>;
  central_questions_timestamp_s?: number | null;
  chapters: Chapter[];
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

export interface ElementarDocumentaryProps {
  script: VideoScript;
  manifest: TimelineAudioManifest;
  showSubtitles?: boolean;
}

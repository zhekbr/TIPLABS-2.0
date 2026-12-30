/**
 * Validador TypeScript do DNA Elementar (PRD v2.1 — Fase 1).
 * Mantém paridade de regras e códigos com `src/tiplabs/validator.py`.
 */

import type {
  Autoridade,
  Beat,
  Chapter,
  Fonte,
  PerfilCanal,
  Relato,
  VideoScript,
} from "./schemas.ts";

export type Severity = "error" | "warning";

export interface ValidationIssue {
  code: string;
  severity: Severity;
  message: string;
  beat_id?: string;
  chapter_id?: string;
}

export interface ValidationResult {
  valid: boolean;
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
}

export const CENTRAL_QUESTIONS_WINDOW_S: Record<PerfilCanal, readonly [number, number]> = {
  US: [45, 65],
  BR: [60, 110],
};

export const SFX_MIN_INTERVAL_MS = 4000;
export const SFX_RECOMMENDED_INTERVAL_MS = 6000;
export const CTA_POSITION_MIN_PCT = 40;
export const CTA_POSITION_MAX_PCT = 45;

const URL_RE = /^https?:\/\/\S+/i;

const LEGAL_ATTRIBUTION_PATTERNS: readonly RegExp[] = [
  /\bsegundo\b/i,
  /\bde acordo com\b/i,
  /\bconforme\b/i,
  /\brelat[oó]rio\b/i,
  /\bprocesso\b/i,
  /\ba[cç][aã]o\s+(?:judicial|federal|civil|coletiva)\b/i,
  /\bdocumentos?\b/i,
  /\binvestiga[cç][aã]o\b/i,
  /\bden[uú]ncia\b/i,
  /\baponta(?:m|do|da)?\b/i,
  /\bacusa(?:m|do|da|[cç][aã]o)?\s+(?:a|o|de|em|por|pela|pelo)\b/i,
  /\balega(?:m|do|da|[cç][oõ]es)?\b/i,
  /\bestudo\b/i,
  /\bauditoria\b/i,
  /\bftc\b/i,
  /\bfda\b/i,
  /\bsec\b/i,
  /\bdoj\b/i,
  /\bcade\b/i,
  /\bprocon\b/i,
  /\bminist[eé]rio p[uú]blico\b/i,
  /\baccording to\b/i,
  /\ba\s+(?:federal\s+)?(?:lawsuit|complaint|report|study|investigation|filing|audit)\b/i,
  /\bcourt\s+filings?\b/i,
  /\balleges?\b/i,
  /\ballegedly\b/i,
  /\bregulators?\s+(?:say|allege|found|report)\b/i,
  /\bfederal\s+(?:prosecutors|regulators|lawsuit|complaint)\b/i,
  /\bdocuments?\s+(?:show|reveal|obtained)\b/i,
];

const FORBIDDEN_OPENING_PATTERNS: readonly RegExp[] = [
  /^\s*(?:ol[aá]|oi|fala\s+galera|e\s+a[ií]\s+pessoal|sejam?\s+bem[- ]vindos?)\b/i,
  /\bhoje\s+(?:vamos|eu\s+vou)\s+falar\b/i,
  /\bno\s+v[ií]deo\s+de\s+hoje\b/i,
  /^\s*(?:hey\s+guys|hello\s+everyone|hi\s+everyone|welcome\s+back|what'?s\s+up\s+guys)\b/i,
  /\b(?:today\s+we(?:'re|\s+are)\s+going\s+to\s+talk|in\s+this\s+video\s+we(?:'ll|\s+will)\s+talk)\b/i,
];

const FORBIDDEN_AI_CLICHES: readonly string[] = [
  "em suma",
  "no cenário atual",
  "vale ressaltar",
  "in today's world",
  "delve",
];

function isFonteComplete(fonte?: Fonte | null): boolean {
  return Boolean(
    fonte &&
      fonte.nome.trim() &&
      fonte.data.trim() &&
      fonte.url_ou_doi.trim(),
  );
}

function isRelatoComplete(relato?: Relato | null): boolean {
  return Boolean(
    relato &&
      relato.url.trim() &&
      relato.capturado_em.trim() &&
      relato.citacao_literal.trim(),
  );
}

function isAutoridadeComplete(autoridade?: Autoridade | null): boolean {
  return Boolean(
    autoridade &&
      autoridade.nome.trim() &&
      autoridade.cargo_ou_instituicao.trim(),
  );
}

function hasLegalAttribution(text: string): boolean {
  return LEGAL_ATTRIBUTION_PATTERNS.some((re) => re.test(text));
}

function flattenBeats(script: VideoScript): Array<{ chapter: Chapter; beat: Beat }> {
  const flat: Array<{ chapter: Chapter; beat: Beat }> = [];
  for (const chapter of script.chapters) {
    for (const beat of chapter.beats) {
      flat.push({ chapter, beat });
    }
  }
  return flat;
}

export function validateScript(script: VideoScript): ValidationResult {
  const errors: ValidationIssue[] = [];
  const warnings: ValidationIssue[] = [];
  const flatBeats = flattenBeats(script);

  // 1. Abertura (0:00–0:15)
  const firstChapter = script.chapters[0];
  const firstBeat = firstChapter?.beats[0];
  if (firstChapter && firstBeat) {
    if (FORBIDDEN_OPENING_PATTERNS.some((re) => re.test(firstBeat.narration_text))) {
      errors.push({
        code: "FORBIDDEN_OPENING",
        severity: "error",
        chapter_id: firstChapter.chapter_id,
        beat_id: firstBeat.beat_id,
        message:
          `Abertura reprovada no beat '${firstBeat.beat_id}': saudações ou frases como ` +
          "'hoje vamos falar' são proibidas nos primeiros 15s.",
      });
    }
  }

  // 2. Teto de dados / Sanduíche narrativo (máx 2 beats seguidos da mesma camada)
  if (flatBeats.length > 0) {
    let streakLayer = flatBeats[0]!.beat.camada_narrativa;
    let streakIds = [flatBeats[0]!.beat.beat_id];

    for (let i = 1; i < flatBeats.length; i++) {
      const { chapter, beat } = flatBeats[i]!;
      if (beat.camada_narrativa === streakLayer) {
        streakIds.push(beat.beat_id);
        if (streakIds.length === 3) {
          errors.push({
            code: "NARRATIVE_SANDWICH_STREAK",
            severity: "error",
            chapter_id: chapter.chapter_id,
            beat_id: beat.beat_id,
            message:
              `Violação do sanduíche narrativo: 3 beats seguidos na camada '${streakLayer}' ` +
              `(${streakIds.join(", ")}). Máximo permitido são 2 beats consecutivos da mesma camada.`,
          });
        }
      } else {
        streakLayer = beat.camada_narrativa;
        streakIds = [beat.beat_id];
      }
    }
  }

  // 3. Equilíbrio por capítulo de conteúdo
  for (const chapter of script.chapters) {
    if (chapter.kind !== "conteudo") continue;

    const hasSourcedDado = chapter.beats.some(
      (b) => b.camada_narrativa === "dado" && isFonteComplete(b.fonte),
    );
    const hasRelatoOrAutoridade = chapter.beats.some(
      (b) => b.camada_narrativa === "relato" || b.camada_narrativa === "autoridade",
    );
    const hasComentarioOrMecanismo = chapter.beats.some(
      (b) => b.camada_narrativa === "comentario" || b.camada_narrativa === "mecanismo",
    );

    const missing: string[] = [];
    if (!hasSourcedDado) missing.push("ao menos 1 'dado' com fonte completa");
    if (!hasRelatoOrAutoridade) missing.push("ao menos 1 'relato' ou 'autoridade'");
    if (!hasComentarioOrMecanismo) missing.push("ao menos 1 'comentario' ou 'mecanismo'");

    if (missing.length > 0) {
      errors.push({
        code: "CHAPTER_BALANCE_INCOMPLETE",
        severity: "error",
        chapter_id: chapter.chapter_id,
        message: `Capítulo de conteúdo '${chapter.chapter_id}' desequilibrado: faltando ${missing.join("; ")}.`,
      });
    }
  }

  // 4. Rastreabilidade, trava jurídica e clichês de IA
  for (const { chapter, beat } of flatBeats) {
    if (beat.camada_narrativa === "dado" && !isFonteComplete(beat.fonte)) {
      errors.push({
        code: "DADO_MISSING_SOURCE",
        severity: "error",
        chapter_id: chapter.chapter_id,
        beat_id: beat.beat_id,
        message:
          `Beat '${beat.beat_id}' (camada 'dado') reprovado: ` +
          "fonte obrigatória ausente ou incompleta (exige nome, data e url_ou_doi).",
      });
    }

    if (beat.camada_narrativa === "relato") {
      if (!isRelatoComplete(beat.relato)) {
        errors.push({
          code: "RELATO_MISSING_FIELDS",
          severity: "error",
          chapter_id: chapter.chapter_id,
          beat_id: beat.beat_id,
          message:
            `Beat '${beat.beat_id}' (camada 'relato') reprovado: ` +
            "relato obrigatório ausente ou incompleto (exige url, capturado_em e citacao_literal).",
        });
      } else if (!URL_RE.test(beat.relato!.url.trim())) {
        errors.push({
          code: "RELATO_INVALID_URL",
          severity: "error",
          chapter_id: chapter.chapter_id,
          beat_id: beat.beat_id,
          message:
            `Beat '${beat.beat_id}' (camada 'relato') reprovado: ` +
            `URL do relato inválida ('${beat.relato!.url}').`,
        });
      }
    }

    if (beat.camada_narrativa === "autoridade") {
      const missingParts: string[] = [];
      if (!isAutoridadeComplete(beat.autoridade)) {
        missingParts.push("autoridade (nome + cargo_ou_instituicao)");
      }
      if (!isFonteComplete(beat.fonte)) {
        missingParts.push("fonte (nome, data, url_ou_doi)");
      }
      if (missingParts.length > 0) {
        errors.push({
          code: "AUTORIDADE_MISSING_FIELDS",
          severity: "error",
          chapter_id: chapter.chapter_id,
          beat_id: beat.beat_id,
          message: `Beat '${beat.beat_id}' (camada 'autoridade') reprovado: faltando ${missingParts.join(" e ")}.`,
        });
      }
    }

    if (beat.empresa_nomeada) {
      const hasSource = isFonteComplete(beat.fonte);
      const hasAttr = hasLegalAttribution(beat.narration_text);
      if (!hasSource || !hasAttr) {
        const reasons: string[] = [];
        if (!hasAttr) {
          reasons.push("narração sem atribuição explícita à fonte documental");
        }
        if (!hasSource) {
          reasons.push("campo 'fonte' documental ausente ou incompleto");
        }
        errors.push({
          code: "NAMED_COMPANY_NO_ATTRIBUTION",
          severity: "error",
          chapter_id: chapter.chapter_id,
          beat_id: beat.beat_id,
          message:
            `Trava jurídica violada no beat '${beat.beat_id}' (empresa_nomeada=true): ` +
            `${reasons.join("; ")}. Nunca afirme fraude em voz própria sem documento.`,
        });
      }
    }

    const lowered = beat.narration_text.toLowerCase();
    for (const cliche of FORBIDDEN_AI_CLICHES) {
      if (lowered.includes(cliche)) {
        errors.push({
          code: "FORBIDDEN_AI_CLICHE",
          severity: "error",
          chapter_id: chapter.chapter_id,
          beat_id: beat.beat_id,
          message: `Beat '${beat.beat_id}' contém clichê de IA proibido: '${cliche}'.`,
        });
      }
    }
  }

  // 5. Perguntas do hook mapeadas até o fim
  const beatOrder = new Map<string, number>();
  flatBeats.forEach(({ beat }, idx) => beatOrder.set(beat.beat_id, idx));

  for (const hq of script.hook_questions) {
    const qIdx = beatOrder.get(hq.beat_id);
    if (qIdx === undefined) {
      errors.push({
        code: "HOOK_QUESTION_INVALID_BEAT",
        severity: "error",
        beat_id: hq.beat_id,
        message: `Pergunta do hook '${hq.question}' referencia beat_id inexistente '${hq.beat_id}'.`,
      });
      continue;
    }
    const aIdx = hq.answer_beat_id ? beatOrder.get(hq.answer_beat_id) : undefined;
    if (aIdx === undefined) {
      errors.push({
        code: "HOOK_QUESTION_UNANSWERED",
        severity: "error",
        beat_id: hq.beat_id,
        message: `Pergunta do hook '${hq.question}' (beat '${hq.beat_id}') não possui answer_beat_id válido.`,
      });
    } else if (aIdx <= qIdx) {
      errors.push({
        code: "HOOK_QUESTION_ANSWER_ORDER",
        severity: "error",
        beat_id: hq.beat_id,
        message: `Resposta '${hq.answer_beat_id}' aparece antes ou no mesmo beat da pergunta ('${hq.beat_id}').`,
      });
    }
  }

  // 6. Assets idênticos em beats vizinhos
  for (let i = 1; i < flatBeats.length; i++) {
    const prevBeat = flatBeats[i - 1]!.beat;
    const { chapter, beat: currBeat } = flatBeats[i]!;
    const prevKey = prevBeat.media.asset_id || prevBeat.media.origem_url.trim();
    const currKey = currBeat.media.asset_id || currBeat.media.origem_url.trim();
    if (prevKey && currKey && prevKey === currKey) {
      errors.push({
        code: "ADJACENT_DUPLICATE_ASSET",
        severity: "error",
        chapter_id: chapter.chapter_id,
        beat_id: currBeat.beat_id,
        message: `Asset idêntico ('${currKey}') repetido em beats vizinhos '${prevBeat.beat_id}' e '${currBeat.beat_id}'.`,
      });
    }
  }

  // 7. Economia de SFX (máx 1 SFX a cada 4–6s)
  const sfxTimeline: Array<{
    absMs: number;
    beatId: string;
    chapterId: string;
    file: string;
  }> = [];
  let cursorMs = 0;
  for (const { chapter, beat } of flatBeats) {
    for (const sfx of beat.audio.sfx) {
      sfxTimeline.push({
        absMs: cursorMs + sfx.trigger_ms,
        beatId: beat.beat_id,
        chapterId: chapter.chapter_id,
        file: sfx.file,
      });
    }
    cursorMs += beat.audio.duration_ms;
  }
  sfxTimeline.sort((a, b) => a.absMs - b.absMs);

  for (let i = 1; i < sfxTimeline.length; i++) {
    const prev = sfxTimeline[i - 1]!;
    const curr = sfxTimeline[i]!;
    const deltaMs = curr.absMs - prev.absMs;
    if (deltaMs < SFX_MIN_INTERVAL_MS) {
      errors.push({
        code: "SFX_RATE_LIMIT_EXCEEDED",
        severity: "error",
        chapter_id: curr.chapterId,
        beat_id: curr.beatId,
        message:
          `Excesso de SFX no beat '${curr.beatId}' ('${curr.file}'): intervalo de ` +
          `${(deltaMs / 1000).toFixed(2)}s desde o SFX anterior (beat '${prev.beatId}'). ` +
          `Limite mínimo é ${SFX_MIN_INTERVAL_MS / 1000}s (máx. 1 SFX a cada 4–6s).`,
      });
    } else if (deltaMs < SFX_RECOMMENDED_INTERVAL_MS) {
      warnings.push({
        code: "SFX_DENSE_CADENCE",
        severity: "warning",
        chapter_id: curr.chapterId,
        beat_id: curr.beatId,
        message:
          `Cadência de SFX densa no beat '${curr.beatId}': ` +
          `${(deltaMs / 1000).toFixed(2)}s após o SFX anterior (faixa alvo: 4–6s).`,
      });
    }
  }

  // 8. Faixa de tempo das perguntas centrais (US: 45–65s / BR: 60–110s)
  const [minS, maxS] = CENTRAL_QUESTIONS_WINDOW_S[script.perfil];
  let questionTsS: number | null = script.central_questions_timestamp_s ?? null;
  let questionBeatId: string | undefined;
  let questionChapterId: string | undefined;
  let questionFlatIdx: number | null = null;

  let elapsedMs = 0;
  for (let i = 0; i < flatBeats.length; i++) {
    const { chapter, beat } = flatBeats[i]!;
    if (beat.is_central_question) {
      if (questionTsS === null) {
        questionTsS = elapsedMs / 1000;
      }
      questionBeatId = beat.beat_id;
      questionChapterId = chapter.chapter_id;
      questionFlatIdx = i;
      break;
    }
    elapsedMs += beat.audio.duration_ms;
  }

  if (questionTsS !== null && (questionTsS < minS || questionTsS > maxS)) {
    warnings.push({
      code: "CENTRAL_QUESTIONS_OUT_OF_WINDOW",
      severity: "warning",
      chapter_id: questionChapterId,
      beat_id: questionBeatId,
      message:
        `Perguntas centrais em ${questionTsS.toFixed(1)}s estão fora da faixa recomendada ` +
        `para o perfil ${script.perfil} (${minS}s–${maxS}s).`,
    });
  }

  if (questionFlatIdx !== null && questionFlatIdx > 0) {
    const prev = flatBeats[questionFlatIdx - 1]!;
    if (!prev.beat.black_beat_after) {
      warnings.push({
        code: "MISSING_BLACK_BEAT_BEFORE_QUESTIONS",
        severity: "warning",
        chapter_id: prev.chapter.chapter_id,
        beat_id: prev.beat.beat_id,
        message: `Beat '${prev.beat.beat_id}' precede as perguntas centrais sem black_beat_after=true.`,
      });
    }
  }

  // 9. Posição do CTA / Ponte (40%–45%)
  const totalMs = flatBeats.reduce((acc, item) => acc + item.beat.audio.duration_ms, 0);
  if (totalMs > 0) {
    let accMs = 0;
    for (const { chapter, beat } of flatBeats) {
      if (beat.is_cta_bridge) {
        const pct = (accMs / totalMs) * 100;
        if (pct < CTA_POSITION_MIN_PCT || pct > CTA_POSITION_MAX_PCT) {
          warnings.push({
            code: "CTA_OUT_OF_WINDOW",
            severity: "warning",
            chapter_id: chapter.chapter_id,
            beat_id: beat.beat_id,
            message:
              `CTA/Ponte no beat '${beat.beat_id}' está em ${pct.toFixed(1)}% do vídeo ` +
              `(faixa recomendada: ${CTA_POSITION_MIN_PCT}%–${CTA_POSITION_MAX_PCT}%).`,
          });
        }
      }
      accMs += beat.audio.duration_ms;
    }
  }

  return {
    valid: errors.length === 0,
    errors,
    warnings,
  };
}

"""Validador determinístico do DNA Elementar (PRD v2.1 — Fase 1).

Executa validações estruturais, narrativas, jurídicas e de sound design antes de
qualquer geração de voz ou renderização de vídeo.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from tiplabs.schemas import Beat, Chapter, PerfilCanal, VideoScript

Severity = Literal["error", "warning"]

# Faixa recomendada para as perguntas centrais do Hook (PRD Seção 1 & 8)
CENTRAL_QUESTIONS_WINDOW_S: dict[PerfilCanal, tuple[float, float]] = {
    "US": (45.0, 65.0),
    "BR": (60.0, 110.0),
}

# Economia de SFX (PRD Seção 5 & 8): máximo 1 SFX a cada 4–6 segundos
SFX_MIN_INTERVAL_MS: int = 4000
SFX_RECOMMENDED_INTERVAL_MS: int = 6000

# Janela recomendada para CTA / Ponte (PRD Seção 1)
CTA_POSITION_MIN_PCT: float = 40.0
CTA_POSITION_MAX_PCT: float = 45.0

_URL_RE = re.compile(r"^https?://\S+", re.IGNORECASE)

# Padrões de atribuição documental exigidos quando empresa_nomeada = True (PT + EN)
_LEGAL_ATTRIBUTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        # Português
        r"\bsegundo\b",
        r"\bde acordo com\b",
        r"\bconforme\b",
        r"\brelat[oó]rio\b",
        r"\bprocesso\b",
        r"\ba[cç][aã]o\s+(?:judicial|federal|civil|coletiva)\b",
        r"\bdocumentos?\b",
        r"\binvestiga[cç][aã]o\b",
        r"\bden[uú]ncia\b",
        r"\baponta(?:m|do|da)?\b",
        r"\bacusa(?:m|do|da|[cç][aã]o)?\s+(?:a|o|de|em|por|pela|pelo)\b",
        r"\balega(?:m|do|da|[cç][oõ]es)?\b",
        r"\bestudo\b",
        r"\bauditoria\b",
        r"\bftc\b",
        r"\bfda\b",
        r"\bsec\b",
        r"\bdoj\b",
        r"\bcade\b",
        r"\bprocon\b",
        r"\bminist[eé]rio p[uú]blico\b",
        # Inglês
        r"\baccording to\b",
        r"\ba\s+(?:federal\s+)?(?:lawsuit|complaint|report|study|investigation|filing|audit)\b",
        r"\bcourt\s+filings?\b",
        r"\balleges?\b",
        r"\ballegedly\b",
        r"\bregulators?\s+(?:say|allege|found|report)\b",
        r"\bfederal\s+(?:prosecutors|regulators|lawsuit|complaint)\b",
        r"\bdocuments?\s+(?:show|reveal|obtained)\b",
    )
)

# Saudações e aberturas genéricas proibidas nos primeiros 0:00–0:15 (PRD Seção 1)
_FORBIDDEN_OPENING_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"^\s*(?:ol[aá]|oi|fala\s+galera|e\s+a[ií]\s+pessoal|sejam?\s+bem[- ]vindos?)\b",
        r"\bhoje\s+(?:vamos|eu\s+vou)\s+falar\b",
        r"\bno\s+v[ií]deo\s+de\s+hoje\b",
        r"^\s*(?:hey\s+guys|hello\s+everyone|hi\s+everyone|welcome\s+back|what'?s\s+up\s+guys)\b",
        r"\b(?:today\s+we(?:'re|\s+are)\s+going\s+to\s+talk|in\s+this\s+video\s+we(?:'ll|\s+will)\s+talk)\b",
    )
)

# Clichês de IA proibidos (PRD Seção 1 — Prompt do Agente Roteirista)
_FORBIDDEN_AI_CLICHES: tuple[str, ...] = (
    "em suma",
    "no cenário atual",
    "vale ressaltar",
    "in today's world",
    "delve",
)

# Strings de técnica / placeholder proibidas no texto visível (Trava 7)
FORBIDDEN_VISIBLE_PLACEHOLDERS: tuple[str, ...] = (
    "open loop",
    "produto a",
    "produto b",
    "b-roll",
    "executive summary",
    "lorem ipsum",
    "placeholder",
)

# Tokens de placeholder com fronteira de palavra proibidos na fala/tela (ex.: N/A, TBD)
_FORBIDDEN_PLACEHOLDER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("N/A", re.compile(r"(?<![a-zA-Z0-9])n/a(?![a-zA-Z0-9])", re.IGNORECASE)),
    ("TBD", re.compile(r"\btbd\b", re.IGNORECASE)),
    ("to be determined", re.compile(r"\bto\s+be\s+determined\b", re.IGNORECASE)),
)

# Blocklist ativa de vazamento de fixtures de teste em produção (Regra-mãe 3)
FIXTURE_LEAK_BLOCKLIST: tuple[str, ...] = (
    "abc123",
    "elena vance",
    "produto a",
    "open loop",
    "b-roll",
    "executive summary",
    "example.com",
    "acme",
)

# Limiar mínimo padrão do porteiro visual OpenCLIP (Fase 2)
DEFAULT_MIN_OPENCLIP_SCORE: float = 0.22

# Marcadores lexicais para detectar mistura de idioma entre perfil BR (PT) e US (EN) (Trava 10)
_EN_FUNCTION_WORDS: frozenset[str] = frozenset(
    {
        "the", "this", "that", "with", "from", "were", "have", "been", "their",
        "there", "which", "when", "where", "percent", "samples", "revealed",
        "mislabeled", "arrived", "already", "generic", "white", "labels",
        "according", "federal", "lawsuit", "wholesale", "margins", "higher",
    }
)
_PT_FUNCTION_WORDS: frozenset[str] = frozenset(
    {
        "que", "não", "nao", "com", "uma", "para", "pelo", "pela", "dos", "das",
        "como", "mais", "quando", "porque", "segundo", "relatório", "relatorio",
        "etiqueta", "quilo", "reais", "peixe", "filé", "file", "mercado", "estudo",
    }
)

# Números por extenso comuns (PT/EN) para checar consistência fala <-> tela
_SPOKEN_NUMBER_WORDS: dict[str, int] = {
    "vinte": 20,
    "trinta": 30,
    "quarenta": 40,
    "cinquenta": 50,
    "sessenta": 60,
    "setenta": 70,
    "oitenta": 80,
    "noventa": 90,
    "cem": 100,
    "cento e vinte": 120,
    "cento e cinquenta": 150,
    "cento e oitenta": 180,
    "duzentos": 200,
    "twelve": 12,
    "twenty": 20,
    "forty eight": 48,
    "forty-eight": 48,
}

# Janela máxima sem mudança visual no Hook (Trava 6)
HOOK_MAX_STATIC_WINDOW_MS: int = 4000


class ValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    severity: Severity
    message: str
    beat_id: Optional[str] = None
    chapter_id: Optional[str] = None


class ValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid: bool
    errors: list[ValidationIssue] = Field(default_factory=list)
    warnings: list[ValidationIssue] = Field(default_factory=list)

    @property
    def all_issues(self) -> list[ValidationIssue]:
        return [*self.errors, *self.warnings]


def _has_legal_attribution(text: str) -> bool:
    return any(pattern.search(text) for pattern in _LEGAL_ATTRIBUTION_PATTERNS)


def _is_valid_http_url(value: str) -> bool:
    return bool(_URL_RE.match(value.strip()))


def _flatten_beats(script: VideoScript) -> list[tuple[Chapter, Beat]]:
    items: list[tuple[Chapter, Beat]] = []
    for chapter in script.chapters:
        for beat in chapter.beats:
            items.append((chapter, beat))
    return items


def _check_sandwich_streak(
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
) -> None:
    """Regra: máximo 2 beats seguidos da mesma camada_narrativa; 3 seguidos reprova."""
    if not flat_beats:
        return

    streak_layer = flat_beats[0][1].camada_narrativa
    streak_ids = [flat_beats[0][1].beat_id]

    for chapter, beat in flat_beats[1:]:
        if beat.camada_narrativa == streak_layer:
            streak_ids.append(beat.beat_id)
            if len(streak_ids) == 3:
                errors.append(
                    ValidationIssue(
                        code="NARRATIVE_SANDWICH_STREAK",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Violação do sanduíche narrativo: 3 beats seguidos na camada "
                            f"'{streak_layer}' ({', '.join(streak_ids)}). "
                            "Máximo permitido são 2 beats consecutivos da mesma camada."
                        ),
                    )
                )
        else:
            streak_layer = beat.camada_narrativa
            streak_ids = [beat.beat_id]


def _check_chapter_balance(
    script: VideoScript,
    errors: list[ValidationIssue],
) -> None:
    """Todo capítulo de conteúdo precisa de >=1 dado com fonte, >=1 relato/autoridade e >=1 comentario/mecanismo."""
    for chapter in script.chapters:
        if chapter.kind != "conteudo":
            continue

        has_sourced_dado = any(
            b.camada_narrativa == "dado"
            and b.fonte is not None
            and b.fonte.is_complete()
            for b in chapter.beats
        )
        has_relato_or_autoridade = any(
            b.camada_narrativa in ("relato", "autoridade") for b in chapter.beats
        )
        has_comentario_or_mecanismo = any(
            b.camada_narrativa in ("comentario", "mecanismo") for b in chapter.beats
        )

        missing: list[str] = []
        if not has_sourced_dado:
            missing.append("ao menos 1 'dado' com fonte completa")
        if not has_relato_or_autoridade:
            missing.append("ao menos 1 'relato' ou 'autoridade'")
        if not has_comentario_or_mecanismo:
            missing.append("ao menos 1 'comentario' ou 'mecanismo'")

        if missing:
            errors.append(
                ValidationIssue(
                    code="CHAPTER_BALANCE_INCOMPLETE",
                    severity="error",
                    chapter_id=chapter.chapter_id,
                    message=(
                        f"Capítulo de conteúdo '{chapter.chapter_id}' desequilibrado: "
                        f"faltando {'; '.join(missing)}."
                    ),
                )
            )


def _check_beat_traceability_and_legal(
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
) -> None:
    """Rastreabilidade (dado, relato, autoridade), trava jurídica de empresa nomeada e clichês de IA."""
    for chapter, beat in flat_beats:
        # 1. Dado exige fonte completa
        if beat.camada_narrativa == "dado":
            if beat.fonte is None or not beat.fonte.is_complete():
                errors.append(
                    ValidationIssue(
                        code="DADO_MISSING_SOURCE",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' (camada 'dado') reprovado: "
                            "fonte obrigatória ausente ou incompleta (exige nome, data e url_ou_doi)."
                        ),
                    )
                )

        # 2. Relato exige URL válida, capturado_em e citacao_literal
        if beat.camada_narrativa == "relato":
            if beat.relato is None or not beat.relato.is_complete():
                errors.append(
                    ValidationIssue(
                        code="RELATO_MISSING_FIELDS",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' (camada 'relato') reprovado: "
                            "relato obrigatório ausente ou incompleto (exige url, capturado_em e citacao_literal)."
                        ),
                    )
                )
            elif not _is_valid_http_url(beat.relato.url):
                errors.append(
                    ValidationIssue(
                        code="RELATO_INVALID_URL",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' (camada 'relato') reprovado: "
                            f"URL do relato inválida ('{beat.relato.url}'). Use URL http(s) capturada."
                        ),
                    )
                )

        # 3. Autoridade exige nome + cargo/instituição + fonte
        if beat.camada_narrativa == "autoridade":
            missing_parts: list[str] = []
            if beat.autoridade is None or not beat.autoridade.is_complete():
                missing_parts.append("autoridade (nome + cargo_ou_instituicao)")
            if beat.fonte is None or not beat.fonte.is_complete():
                missing_parts.append("fonte (nome, data, url_ou_doi)")
            if missing_parts:
                errors.append(
                    ValidationIssue(
                        code="AUTORIDADE_MISSING_FIELDS",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' (camada 'autoridade') reprovado: "
                            f"faltando {' e '.join(missing_parts)}."
                        ),
                    )
                )

        # 4. Trava jurídica para empresa nomeada
        if beat.empresa_nomeada:
            has_source = beat.fonte is not None and beat.fonte.is_complete()
            has_attr_text = _has_legal_attribution(beat.narration_text)
            if not has_source or not has_attr_text:
                reasons: list[str] = []
                if not has_attr_text:
                    reasons.append(
                        "narração sem atribuição explícita à fonte documental "
                        "(ex: 'segundo relatório da FTC', 'processo federal aponta', 'according to a report')"
                    )
                if not has_source:
                    reasons.append("campo 'fonte' documental ausente ou incompleto")
                errors.append(
                    ValidationIssue(
                        code="NAMED_COMPANY_NO_ATTRIBUTION",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Trava jurídica violada no beat '{beat.beat_id}' (empresa_nomeada=true): "
                            f"{'; '.join(reasons)}. Nunca afirme fraude em voz própria sem documento."
                        ),
                    )
                )

        # 5. Proibição de clichês de IA
        lowered = beat.narration_text.lower()
        for cliche in _FORBIDDEN_AI_CLICHES:
            if cliche in lowered:
                errors.append(
                    ValidationIssue(
                        code="FORBIDDEN_AI_CLICHE",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' contém clichê de IA proibido: '{cliche}'."
                        ),
                    )
                )


def _check_opening(
    script: VideoScript,
    errors: list[ValidationIssue],
) -> None:
    """Abertura (0:00–0:15) não pode começar com saudação ou 'hoje vamos falar'."""
    if not script.chapters:
        return
    first_chapter = script.chapters[0]
    if not first_chapter.beats:
        return

    first_beat = first_chapter.beats[0]
    for pattern in _FORBIDDEN_OPENING_PATTERNS:
        if pattern.search(first_beat.narration_text):
            errors.append(
                ValidationIssue(
                    code="FORBIDDEN_OPENING",
                    severity="error",
                    chapter_id=first_chapter.chapter_id,
                    beat_id=first_beat.beat_id,
                    message=(
                        f"Abertura reprovada no beat '{first_beat.beat_id}': "
                        "saudações ou frases como 'hoje vamos falar' são proibidas nos primeiros 15s. "
                        "Abra com prop físico, cena concreta ou anomalia numérica real."
                    ),
                )
            )
            break


def _check_hook_questions(
    script: VideoScript,
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
) -> None:
    """Toda pergunta aberta no hook precisa ter beat_id de resposta mapeado até o fim do vídeo."""
    beat_order = {beat.beat_id: idx for idx, (_, beat) in enumerate(flat_beats)}

    for hq in script.hook_questions:
        if hq.beat_id not in beat_order:
            errors.append(
                ValidationIssue(
                    code="HOOK_QUESTION_INVALID_BEAT",
                    severity="error",
                    beat_id=hq.beat_id,
                    message=(
                        f"Pergunta do hook '{hq.question}' referencia beat_id inexistente '{hq.beat_id}'."
                    ),
                )
            )
            continue

        if not hq.answer_beat_id or hq.answer_beat_id not in beat_order:
            errors.append(
                ValidationIssue(
                    code="HOOK_QUESTION_UNANSWERED",
                    severity="error",
                    beat_id=hq.beat_id,
                    message=(
                        f"Pergunta do hook '{hq.question}' (beat '{hq.beat_id}') "
                        "não possui answer_beat_id válido mapeado no roteiro."
                    ),
                )
            )
        elif beat_order[hq.answer_beat_id] <= beat_order[hq.beat_id]:
            errors.append(
                ValidationIssue(
                    code="HOOK_QUESTION_ANSWER_ORDER",
                    severity="error",
                    beat_id=hq.beat_id,
                    message=(
                        f"Resposta '{hq.answer_beat_id}' da pergunta do hook '{hq.question}' "
                        f"aparece antes ou no mesmo beat da pergunta ('{hq.beat_id}')."
                    ),
                )
            )


def _check_adjacent_identical_assets(
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
) -> None:
    """Assets idênticos em beats vizinhos são bloqueados (PRD Seção 2)."""
    for idx in range(1, len(flat_beats)):
        _, prev_beat = flat_beats[idx - 1]
        chapter, curr_beat = flat_beats[idx]

        prev_key = prev_beat.media.asset_id or prev_beat.media.origem_url.strip()
        curr_key = curr_beat.media.asset_id or curr_beat.media.origem_url.strip()

        if prev_key and curr_key and prev_key == curr_key:
            errors.append(
                ValidationIssue(
                    code="ADJACENT_DUPLICATE_ASSET",
                    severity="error",
                    chapter_id=chapter.chapter_id,
                    beat_id=curr_beat.beat_id,
                    message=(
                        f"Asset idêntico ('{curr_key}') repetido em beats vizinhos "
                        f"'{prev_beat.beat_id}' e '{curr_beat.beat_id}'."
                    ),
                )
            )


def _check_sfx_economy(
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
    warnings: list[ValidationIssue],
) -> None:
    """Economia de SFX (PRD Seção 5 & 8): máx. 1 SFX a cada 4–6 segundos.

    - Intervalo < 4000ms entre quaisquer dois SFX consecutivos na linha do tempo global -> ERROR.
    - Intervalo entre 4000ms e 5999ms -> WARNING (zona de atenção da faixa 4–6s).
    """
    timeline_events: list[tuple[int, str, str, str]] = []  # (abs_ms, beat_id, chapter_id, sfx_file)
    cursor_ms = 0

    for chapter, beat in flat_beats:
        for sfx in beat.audio.sfx:
            abs_ms = cursor_ms + sfx.trigger_ms
            timeline_events.append((abs_ms, beat.beat_id, chapter.chapter_id, sfx.file))
        cursor_ms += beat.audio.duration_ms

    timeline_events.sort(key=lambda item: item[0])

    for idx in range(1, len(timeline_events)):
        prev_ms, prev_beat_id, _, _ = timeline_events[idx - 1]
        curr_ms, curr_beat_id, curr_chapter_id, curr_file = timeline_events[idx]
        delta_ms = curr_ms - prev_ms

        if delta_ms < SFX_MIN_INTERVAL_MS:
            errors.append(
                ValidationIssue(
                    code="SFX_RATE_LIMIT_EXCEEDED",
                    severity="error",
                    chapter_id=curr_chapter_id,
                    beat_id=curr_beat_id,
                    message=(
                        f"Excesso de SFX no beat '{curr_beat_id}' ('{curr_file}'): "
                        f"intervalo de {delta_ms / 1000:.2f}s desde o SFX anterior (beat '{prev_beat_id}'). "
                        f"Limite mínimo é {SFX_MIN_INTERVAL_MS / 1000:.0f}s (máx. 1 SFX a cada 4–6s)."
                    ),
                )
            )
        elif delta_ms < SFX_RECOMMENDED_INTERVAL_MS:
            warnings.append(
                ValidationIssue(
                    code="SFX_DENSE_CADENCE",
                    severity="warning",
                    chapter_id=curr_chapter_id,
                    beat_id=curr_beat_id,
                    message=(
                        f"Cadência de SFX densa no beat '{curr_beat_id}': "
                        f"{delta_ms / 1000:.2f}s após o SFX anterior (faixa alvo: 4–6s)."
                    ),
                )
            )


def _check_central_questions_timing(
    script: VideoScript,
    flat_beats: list[tuple[Chapter, Beat]],
    warnings: list[ValidationIssue],
) -> None:
    """Faixa de tempo das perguntas centrais do Hook (PRD Seção 1 & 8):
    - US: 45s a 65s
    - BR: 60s a 110s
    Emite aviso fora dessa faixa.
    """
    min_s, max_s = CENTRAL_QUESTIONS_WINDOW_S[script.perfil]

    timestamp_s: Optional[float] = script.central_questions_timestamp_s
    question_beat_id: Optional[str] = None
    question_chapter_id: Optional[str] = None
    question_flat_idx: Optional[int] = None

    if timestamp_s is None:
        elapsed_ms = 0
        for idx, (chapter, beat) in enumerate(flat_beats):
            if beat.is_central_question:
                timestamp_s = elapsed_ms / 1000.0
                question_beat_id = beat.beat_id
                question_chapter_id = chapter.chapter_id
                question_flat_idx = idx
                break
            elapsed_ms += beat.audio.duration_ms
    else:
        for idx, (chapter, beat) in enumerate(flat_beats):
            if beat.is_central_question:
                question_beat_id = beat.beat_id
                question_chapter_id = chapter.chapter_id
                question_flat_idx = idx
                break

    if timestamp_s is None:
        return

    if timestamp_s < min_s or timestamp_s > max_s:
        warnings.append(
            ValidationIssue(
                code="CENTRAL_QUESTIONS_OUT_OF_WINDOW",
                severity="warning",
                chapter_id=question_chapter_id,
                beat_id=question_beat_id,
                message=(
                    f"Perguntas centrais em {timestamp_s:.1f}s estão fora da faixa recomendada "
                    f"para o perfil {script.perfil} ({min_s:.0f}s–{max_s:.0f}s)."
                ),
            )
        )

    # Verifica Black Beat imediatamente antes das perguntas centrais (PRD Seção 5)
    if question_flat_idx is not None and question_flat_idx > 0:
        prev_chapter, prev_beat = flat_beats[question_flat_idx - 1]
        if not prev_beat.black_beat_after:
            warnings.append(
                ValidationIssue(
                    code="MISSING_BLACK_BEAT_BEFORE_QUESTIONS",
                    severity="warning",
                    chapter_id=prev_chapter.chapter_id,
                    beat_id=prev_beat.beat_id,
                    message=(
                        f"Beat '{prev_beat.beat_id}' precede as perguntas centrais "
                        f"('{question_beat_id}') sem black_beat_after=true."
                    ),
                )
            )


def _check_cta_position(
    flat_beats: list[tuple[Chapter, Beat]],
    warnings: list[ValidationIssue],
) -> None:
    """CTA / Ponte recomendado entre 40% e 45% do vídeo (PRD Seção 1)."""
    total_ms = sum(beat.audio.duration_ms for _, beat in flat_beats)
    if total_ms <= 0:
        return

    elapsed_ms = 0
    for chapter, beat in flat_beats:
        if beat.is_cta_bridge:
            pct = (elapsed_ms / total_ms) * 100.0
            if pct < CTA_POSITION_MIN_PCT or pct > CTA_POSITION_MAX_PCT:
                warnings.append(
                    ValidationIssue(
                        code="CTA_OUT_OF_WINDOW",
                        severity="warning",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"CTA/Ponte no beat '{beat.beat_id}' está em {pct:.1f}% do vídeo "
                            f"(faixa recomendada: {CTA_POSITION_MIN_PCT:.0f}%–{CTA_POSITION_MAX_PCT:.0f}%)."
                        ),
                    )
                )
        elapsed_ms += beat.audio.duration_ms


def _collect_visible_strings(beat: Beat) -> list[tuple[str, str]]:
    """Coleta todos os textos visíveis de um beat como pares (campo, valor)."""
    out: list[tuple[str, str]] = []
    if beat.narration_text.strip():
        out.append(("narration_text", beat.narration_text))
    if beat.media.credito.strip():
        out.append(("media.credito", beat.media.credito))
    if beat.relato and beat.relato.citacao_literal.strip():
        out.append(("relato.citacao_literal", beat.relato.citacao_literal))
    for idx, box in enumerate(beat.media.highlight_boxes):
        if box.text.strip():
            out.append((f"media.highlight_boxes[{idx}].text", box.text))
    vp = beat.media.visual_props
    if vp is not None:
        if vp.collage is not None:
            out.append(("visual_props.collage.left_label", vp.collage.left_label))
            if vp.collage.right_label:
                out.append(("visual_props.collage.right_label", vp.collage.right_label))
        if vp.chart is not None:
            out.append(("visual_props.chart.title", vp.chart.title))
            for idx, item in enumerate(vp.chart.data):
                out.append((f"visual_props.chart.data[{idx}].label", item.label))
        if vp.document is not None:
            out.append(("visual_props.document.orgao", vp.document.orgao))
            out.append(("visual_props.document.titulo", vp.document.titulo))
    return out


def _check_visible_placeholders(
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
) -> None:
    """Trava 7: texto de técnica / placeholder (incl. N/A e TBD) nunca vai pra fala ou tela."""
    for chapter, beat in flat_beats:
        for field_name, text in _collect_visible_strings(beat):
            lowered = text.lower()
            for bad in FORBIDDEN_VISIBLE_PLACEHOLDERS:
                if bad in lowered:
                    errors.append(
                        ValidationIssue(
                            code="FORBIDDEN_PLACEHOLDER_TEXT",
                            severity="error",
                            chapter_id=chapter.chapter_id,
                            beat_id=beat.beat_id,
                            message=(
                                f"Texto de técnica/placeholder proibido ('{bad}') detectado em "
                                f"'{field_name}' no beat '{beat.beat_id}'."
                            ),
                        )
                    )
            for label, pattern in _FORBIDDEN_PLACEHOLDER_PATTERNS:
                if pattern.search(text):
                    errors.append(
                        ValidationIssue(
                            code="FORBIDDEN_PLACEHOLDER_TEXT",
                            severity="error",
                            chapter_id=chapter.chapter_id,
                            beat_id=beat.beat_id,
                            message=(
                                f"Placeholder proibido ('{label}') detectado em "
                                f"'{field_name}' no beat '{beat.beat_id}'. Render abortado."
                            ),
                        )
                    )


def _check_subtitle_script_parity(
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
) -> None:
    """Trava 5: legenda nasce do roteiro aprovado; tokens devem ser idênticos aos do roteiro."""
    for chapter, beat in flat_beats:
        if not beat.audio.word_timestamps:
            continue
        expected_tokens = [tok for tok in beat.narration_text.strip().split() if tok]
        actual_tokens = [w.word for w in beat.audio.word_timestamps]
        if actual_tokens != expected_tokens:
            errors.append(
                ValidationIssue(
                    code="SUBTITLE_SCRIPT_MISMATCH",
                    severity="error",
                    chapter_id=chapter.chapter_id,
                    beat_id=beat.beat_id,
                    message=(
                        f"Divergência entre legenda e roteiro no beat '{beat.beat_id}': "
                        f"esperado {len(expected_tokens)} tokens do roteiro, obtido {len(actual_tokens)} "
                        f"na legenda (amostra: {actual_tokens[:5]} vs {expected_tokens[:5]})."
                    ),
                )
            )


def _check_quote_and_social_proof(
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
) -> None:
    """Trava 9: QuoteCard exige documento-fonte; SocialCard exige URL + citação literal."""
    for chapter, beat in flat_beats:
        if beat.media.visual_type == "quote_card":
            if beat.fonte is None or not beat.fonte.is_complete():
                errors.append(
                    ValidationIssue(
                        code="QUOTE_MISSING_SOURCE_DOCUMENT",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"QuoteCard no beat '{beat.beat_id}' exige documento-fonte completo "
                            "(fonte.nome, fonte.data, fonte.url_ou_doi)."
                        ),
                    )
                )
        if beat.media.visual_type == "social_card":
            if (
                beat.relato is None
                or not beat.relato.is_complete()
                or not _is_valid_http_url(beat.relato.url)
            ):
                errors.append(
                    ValidationIssue(
                        code="SOCIAL_CARD_MISSING_PROOF",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"SocialCard no beat '{beat.beat_id}' exige relato com URL http(s) "
                            "e citação literal."
                        ),
                    )
                )


def _extract_numeric_mentions(text: str) -> set[float]:
    nums: set[float] = set()
    lowered = text.lower()
    for phrase, val in _SPOKEN_NUMBER_WORDS.items():
        if re.search(rf"\b{re.escape(phrase)}\b", lowered):
            nums.add(float(val))
    for match in re.findall(r"\b\d+(?:[.,]\d+)?\b", lowered):
        try:
            nums.add(float(match.replace(",", ".")))
        except ValueError:
            pass
    return nums


def _is_valid_asset_ref(ref: str, *, exts: tuple[str, ...]) -> bool:
    cleaned = ref.strip()
    if not cleaned:
        return False
    if cleaned.startswith(("http://", "https://", "static:")):
        return any(cleaned.lower().split("?")[0].endswith(ext) for ext in exts)
    p = Path(cleaned)
    return p.exists() and p.suffix.lower() in exts


def _check_strict_render_rules(
    script: VideoScript,
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
) -> None:
    """Regras obrigatórias de pré-render (`strict_render=True`): placeholder não renderiza."""
    expected_symbol = script.currency_symbol  # "R$" para BR, "$" para US
    forbidden_symbol = "$" if expected_symbol == "R$" else "R$"

    for chapter, beat in flat_beats:
        vt = beat.media.visual_type
        vp = beat.media.visual_props

        # 1. Props obrigatórias e moeda única (sem defaults hardcoded)
        if vt == "colagem_2_5d":
            if vp is None or vp.collage is None:
                errors.append(
                    ValidationIssue(
                        code="MISSING_REQUIRED_VISUAL_PROPS",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' (colagem_2_5d) sem visual_props.collage "
                            "(left_label e left_price obrigatórios)."
                        ),
                    )
                )
            else:
                spoken_nums = _extract_numeric_mentions(beat.narration_text)
                if spoken_nums and float(vp.collage.left_price) not in spoken_nums:
                    errors.append(
                        ValidationIssue(
                            code="PRICE_SPEECH_SCREEN_MISMATCH",
                            severity="error",
                            chapter_id=chapter.chapter_id,
                            beat_id=beat.beat_id,
                            message=(
                                f"Divergência fala vs tela no beat '{beat.beat_id}': "
                                f"etiqueta mostra {expected_symbol} {vp.collage.left_price:g}, "
                                f"mas a fala menciona {sorted(spoken_nums)}."
                            ),
                        )
                    )

        if vt == "animated_chart":
            if vp is None or vp.chart is None or len(vp.chart.data) < 2:
                errors.append(
                    ValidationIssue(
                        code="MISSING_REQUIRED_VISUAL_PROPS",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' (animated_chart) sem visual_props.chart "
                            "com título e ao menos 2 barras."
                        ),
                    )
                )
            else:
                unit_prefix = vp.chart.unit_prefix.strip()
                if unit_prefix and unit_prefix != expected_symbol:
                    errors.append(
                        ValidationIssue(
                            code="PRICE_CURRENCY_MISMATCH",
                            severity="error",
                            chapter_id=chapter.chapter_id,
                            beat_id=beat.beat_id,
                            message=(
                                f"Moeda divergente no gráfico do beat '{beat.beat_id}': "
                                f"esperado '{expected_symbol}' (perfil {script.perfil}), obtido '{unit_prefix}'."
                            ),
                        )
                    )
                spoken_nums = _extract_numeric_mentions(beat.narration_text)
                chart_vals = {float(d.value) for d in vp.chart.data}
                if spoken_nums and not spoken_nums.intersection(chart_vals):
                    errors.append(
                        ValidationIssue(
                            code="PRICE_SPEECH_SCREEN_MISMATCH",
                            severity="error",
                            chapter_id=chapter.chapter_id,
                            beat_id=beat.beat_id,
                            message=(
                                f"Divergência fala vs gráfico no beat '{beat.beat_id}': "
                                f"barras {sorted(chart_vals)} não correspondem aos valores falados {sorted(spoken_nums)}."
                            ),
                        )
                    )

        # Checa símbolo de moeda incompatível na narração / rótulos
        if forbidden_symbol == "$" and re.search(r"(?<!R)\$\s*\d", beat.narration_text):
            errors.append(
                ValidationIssue(
                    code="PRICE_CURRENCY_MISMATCH",
                    severity="error",
                    chapter_id=chapter.chapter_id,
                    beat_id=beat.beat_id,
                    message=(
                        f"Beat '{beat.beat_id}' usa '$' em perfil {script.perfil} (moeda esperada: {expected_symbol})."
                    ),
                )
            )
        elif forbidden_symbol == "R$" and "R$" in beat.narration_text:
            errors.append(
                ValidationIssue(
                    code="PRICE_CURRENCY_MISMATCH",
                    severity="error",
                    chapter_id=chapter.chapter_id,
                    beat_id=beat.beat_id,
                    message=(
                        f"Beat '{beat.beat_id}' usa 'R$' em perfil {script.perfil} (moeda esperada: {expected_symbol})."
                    ),
                )
            )

        # 2. Assets reais obrigatórios (placeholder não renderiza)
        if vt in ("footage_real", "broll_stock"):
            if not _is_valid_asset_ref(beat.media.origem_url, exts=(".mp4", ".mov", ".webm", ".mkv")):
                errors.append(
                    ValidationIssue(
                        code="MISSING_REAL_ASSET",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' ({vt}) reprovado: clipe de vídeo real ausente "
                            f"em media.origem_url ('{beat.media.origem_url}'). Placeholder não renderiza."
                        ),
                    )
                )
        elif vt == "colagem_2_5d":
            if not _is_valid_asset_ref(beat.media.origem_url, exts=(".png", ".webp")):
                errors.append(
                    ValidationIssue(
                        code="MISSING_REAL_ASSET",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' (colagem_2_5d) reprovado: PNG recortado real ausente "
                            f"em media.origem_url ('{beat.media.origem_url}')."
                        ),
                    )
                )
        elif vt == "pdf_academico":
            if not _is_valid_asset_ref(beat.media.origem_url, exts=(".png", ".jpg", ".jpeg")):
                errors.append(
                    ValidationIssue(
                        code="MISSING_REAL_ASSET",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' (pdf_academico) reprovado: PNG 300 DPI real ausente "
                            f"em media.origem_url ('{beat.media.origem_url}')."
                        ),
                    )
                )
            # Trava 8: Documento com identidade obrigatória
            if vp is None or vp.document is None or not vp.document.is_complete():
                errors.append(
                    ValidationIssue(
                        code="DOCUMENT_MISSING_IDENTITY",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' (pdf_academico) reprovado: identidade do documento "
                            "incompleta em visual_props.document (exige orgao, titulo, data e doi_ou_url)."
                        ),
                    )
                )

        # 6. Ritmo visual no Hook: nenhum trecho > 4s sem mudança visual
        if chapter.kind == "hook" and beat.audio.duration_ms > HOOK_MAX_STATIC_WINDOW_MS:
            marks = sorted(
                {0, beat.audio.duration_ms}
                | {
                    ms
                    for ms in beat.media.visual_events_ms
                    if 0 < ms < beat.audio.duration_ms
                }
            )
            max_gap = max(marks[i + 1] - marks[i] for i in range(len(marks) - 1))
            if max_gap > HOOK_MAX_STATIC_WINDOW_MS:
                errors.append(
                    ValidationIssue(
                        code="HOOK_STATIC_WINDOW_EXCEEDED",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' no Hook permanece {max_gap / 1000:.2f}s sem mudança visual "
                            f"(limite máximo: {HOOK_MAX_STATIC_WINDOW_MS / 1000:.0f}s)."
                        ),
                    )
                )

        # 10. Idioma único por perfil (BR = PT, US = EN)
        for field_name, text in _collect_visible_strings(beat):
            tokens = re.findall(r"[a-zA-ZÀ-ÿ]+", text.lower())
            if len(tokens) < 4:
                continue
            en_hits = sum(1 for t in tokens if t in _EN_FUNCTION_WORDS)
            pt_hits = sum(1 for t in tokens if t in _PT_FUNCTION_WORDS)
            if script.perfil == "BR" and en_hits >= 3 and en_hits > pt_hits:
                errors.append(
                    ValidationIssue(
                        code="LANGUAGE_MIX_DETECTED",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Mistura de idioma detectada no beat '{beat.beat_id}' ({field_name}): "
                            "texto em inglês em roteiro de perfil BR (português obrigatório)."
                        ),
                    )
                )
            elif script.perfil == "US" and pt_hits >= 3 and pt_hits > en_hits:
                errors.append(
                    ValidationIssue(
                        code="LANGUAGE_MIX_DETECTED",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Mistura de idioma detectada no beat '{beat.beat_id}' ({field_name}): "
                            "texto em português em roteiro de perfil US (inglês obrigatório)."
                        ),
                    )
                )


def _is_locally_fabricated_pdf(file_path: Path) -> bool:
    """Detecta PDF fabricado localmente (via PyMuPDF ou sem metadados de origem/produtor)."""
    if not file_path.exists() or file_path.suffix.lower() != ".pdf":
        return False
    try:
        import pymupdf as fitz  # type: ignore[import-not-found]
        doc = fitz.open(str(file_path))
        try:
            meta = doc.metadata or {}
            producer = str(meta.get("producer") or "").strip().lower()
            creator = str(meta.get("creator") or "").strip().lower()
            # PDFs gerados localmente com fitz.open() têm producer vazio ou PyMuPDF/MuPDF
            return (not producer and not creator) or "pymupdf" in producer or "pymupdf" in creator or "mupdf" in producer
        finally:
            doc.close()
    except Exception:
        return False


def _check_fixture_leaks(
    script: VideoScript,
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
) -> None:
    """Regra-mãe 3: fixture de teste nunca entra em script de produção (FIXTURE_LEAK)."""
    for chapter, beat in flat_beats:
        fields_to_scan: list[tuple[str, str]] = [
            *_collect_visible_strings(beat),
            ("media.origem_url", beat.media.origem_url),
        ]
        if beat.fonte:
            fields_to_scan.extend(
                [("fonte.nome", beat.fonte.nome), ("fonte.url_ou_doi", beat.fonte.url_ou_doi)]
            )
        if beat.relato:
            fields_to_scan.append(("relato.url", beat.relato.url))
        if beat.autoridade:
            fields_to_scan.extend(
                [
                    ("autoridade.nome", beat.autoridade.nome),
                    ("autoridade.cargo_ou_instituicao", beat.autoridade.cargo_ou_instituicao),
                ]
            )

        for field_name, value in fields_to_scan:
            low = value.lower()
            for token in FIXTURE_LEAK_BLOCKLIST:
                if token in low:
                    errors.append(
                        ValidationIssue(
                            code="FIXTURE_LEAK",
                            severity="error",
                            chapter_id=chapter.chapter_id,
                            beat_id=beat.beat_id,
                            message=(
                                f"Vazamento de fixture/placeholder proibido ('{token}') em "
                                f"'{field_name}' no beat '{beat.beat_id}'. Render abortado."
                            ),
                        )
                    )


def _check_verified_claims_and_fabricated_assets(
    script: VideoScript,
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
    *,
    min_openclip_score: float = DEFAULT_MIN_OPENCLIP_SCORE,
) -> None:
    """Fases 1 & 2 (strict_render=True):
    - Toda claim referenciada deve estar verified (CLAIM_UNVERIFIED / SOURCE_FETCH_FAILED / QUOTE_NOT_IN_SOURCE).
    - Todo beat de dado/empresa_nomeada/relato/autoridade exige claim verificada quando script.claims é usado
      ou quando em modo strict_render.
    - Bloqueia PDFs fabricados localmente e props desenhados (FABRICATED_ASSET).
    - Bloqueia assets duplicados em QUAISQUER dois beats do vídeo (DUPLICATE_ASSET_IN_SCRIPT).
    - Bloqueia score OpenCLIP abaixo do limiar (OPENCLIP_BELOW_THRESHOLD).
    """
    claims_by_id = {c.claim_id: c for c in script.claims}

    # 1. Verifica status de todas as claims presentes no roteiro
    for claim in script.claims:
        if claim.status_verificacao == "failed_fetch":
            errors.append(
                ValidationIssue(
                    code="SOURCE_FETCH_FAILED",
                    severity="error",
                    message=(
                        f"Claim '{claim.claim_id}' reprovada: falha ao buscar fonte "
                        f"'{claim.fonte.url_ou_doi}' ({claim.erro_verificacao or 'HTTP != 200'})."
                    ),
                )
            )
        elif claim.status_verificacao == "quote_not_found":
            errors.append(
                ValidationIssue(
                    code="QUOTE_NOT_IN_SOURCE",
                    severity="error",
                    message=(
                        f"Claim '{claim.claim_id}' reprovada: trecho literal não encontrado na fonte "
                        f"'{claim.fonte.url_ou_doi}'."
                    ),
                )
            )
        elif claim.status_verificacao != "verified":
            errors.append(
                ValidationIssue(
                    code="CLAIM_UNVERIFIED",
                    severity="error",
                    message=(
                        f"Claim '{claim.claim_id}' não verificada (status='{claim.status_verificacao}')."
                    ),
                )
            )

    seen_asset_keys: dict[str, str] = {}
    seen_hashes: dict[str, str] = {}

    for chapter, beat in flat_beats:
        referenced_cids = [
            c for c in dict.fromkeys([beat.claim_id, beat.media.claim_id]) if c
        ]
        cid = beat.claim_id or beat.media.claim_id
        needs_claim = (
            beat.camada_narrativa in ("dado", "relato", "autoridade")
            or beat.empresa_nomeada
        )
        # Qualquer claim_id citado em qualquer beat precisa existir no dossiê e estar verified
        for ref_cid in referenced_cids:
            if ref_cid not in claims_by_id:
                errors.append(
                    ValidationIssue(
                        code="CLAIM_NOT_FOUND_IN_DOSSIER",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' referencia claim_id '{ref_cid}' "
                            "inexistente no dossiê. Render abortado."
                        ),
                    )
                )
            elif claims_by_id[ref_cid].status_verificacao != "verified":
                errors.append(
                    ValidationIssue(
                        code="CLAIM_UNVERIFIED",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' referencia claim '{ref_cid}' não verificada "
                            f"(status='{claims_by_id[ref_cid].status_verificacao}')."
                        ),
                    )
                )

        if script.claims and needs_claim and not cid:
            errors.append(
                ValidationIssue(
                    code="CLAIM_UNVERIFIED",
                    severity="error",
                    chapter_id=chapter.chapter_id,
                    beat_id=beat.beat_id,
                    message=(
                        f"Beat '{beat.beat_id}' ({beat.camada_narrativa}) exige claim_id "
                        "verificada no dossiê."
                    ),
                )
            )

        # 2. Detecção de PDF fabricado localmente se passando por documento real
        if beat.media.visual_type == "pdf_academico":
            src_doc = beat.fonte.url_ou_doi.strip() if beat.fonte else ""
            if src_doc and not src_doc.startswith(("http://", "https://", "10.")):
                local_pdf = Path(src_doc)
                if _is_locally_fabricated_pdf(local_pdf):
                    errors.append(
                        ValidationIssue(
                            code="FABRICATED_ASSET",
                            severity="error",
                            chapter_id=chapter.chapter_id,
                            beat_id=beat.beat_id,
                            message=(
                                f"Beat '{beat.beat_id}' (pdf_academico) usa PDF gerado localmente "
                                f"via PyMuPDF ('{local_pdf.name}') se passando por documento real."
                            ),
                        )
                    )

        # 3. Prop desenhado/polígono se passando por foto real
        if beat.media.visual_type == "colagem_2_5d":
            if beat.media.asset_origin_kind == "illustration" and not beat.media.is_illustration:
                errors.append(
                    ValidationIssue(
                        code="FABRICATED_ASSET",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Beat '{beat.beat_id}' usa ilustração não rotulada (is_illustration=False) "
                            "como prop fotográfico."
                        ),
                    )
                )

        # 4. Porteiro visual OpenCLIP
        if beat.media.openclip_score is not None and beat.media.openclip_score < min_openclip_score:
            cands_summary = ", ".join(
                f"{c.candidate_id} (clip={c.openclip_score})"
                for c in beat.media.candidates
            )
            errors.append(
                ValidationIssue(
                    code="OPENCLIP_BELOW_THRESHOLD",
                    severity="error",
                    chapter_id=chapter.chapter_id,
                    beat_id=beat.beat_id,
                    message=(
                        f"Beat '{beat.beat_id}' reprovado no porteiro OpenCLIP: "
                        f"score {beat.media.openclip_score:.3f} < limiar {min_openclip_score:.2f}. "
                        f"Candidatos: [{cands_summary}]."
                    ),
                )
            )

        # 5. Trava global de asset repetido (não só adjacentes!)
        asset_key = (beat.media.asset_id or beat.media.origem_url.strip()).lower()
        if asset_key:
            if asset_key in seen_asset_keys:
                errors.append(
                    ValidationIssue(
                        code="DUPLICATE_ASSET_IN_SCRIPT",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Asset repetido ('{asset_key}') nos beats "
                            f"'{seen_asset_keys[asset_key]}' e '{beat.beat_id}'."
                        ),
                    )
                )
            else:
                seen_asset_keys[asset_key] = beat.beat_id

        phash = (beat.media.perceptual_hash or "").strip().lower()
        if phash:
            if phash in seen_hashes:
                errors.append(
                    ValidationIssue(
                        code="DUPLICATE_ASSET_IN_SCRIPT",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Asset visualmente duplicado (perceptual_hash={phash}) nos beats "
                            f"'{seen_hashes[phash]}' e '{beat.beat_id}'."
                        ),
                    )
                )
            else:
                seen_hashes[phash] = beat.beat_id


def _normalize_ngram_tokens(text: str) -> list[str]:
    """Tokeniza texto em palavras normalizadas (lowercase, sem pontuação) para detecção de cópia literal."""
    return re.findall(r"[a-zA-Z0-9À-ÿ]+", text.lower())


def find_reference_ngram_copies(
    labeled_texts: list[tuple[str, str]],
    reference_transcript: str,
    *,
    max_literal_ngram: int = 8,
) -> list[tuple[str, str]]:
    """Retorna lista de `(label, snippet)` para textos que contêm n-grama literal > `max_literal_ngram`
    palavras da transcrição de referência. Usado em Packaging, Esqueleto e Roteiro."""
    ref_tokens = _normalize_ngram_tokens(reference_transcript)
    window = max_literal_ngram + 1
    if len(ref_tokens) < window:
        return []

    ref_ngrams: set[tuple[str, ...]] = {
        tuple(ref_tokens[i : i + window]) for i in range(len(ref_tokens) - window + 1)
    }

    hits: list[tuple[str, str]] = []
    for label, text in labeled_texts:
        tokens = _normalize_ngram_tokens(text)
        if len(tokens) < window:
            continue
        for i in range(len(tokens) - window + 1):
            gram = tuple(tokens[i : i + window])
            if gram in ref_ngrams:
                hits.append((label, " ".join(gram)))
                break
    return hits


def check_reference_ngram_overlap(
    flat_beats: list[tuple[Chapter, Beat]],
    reference_transcript: str,
    errors: list[ValidationIssue],
    *,
    max_literal_ngram: int = 8,
) -> None:
    """Bloqueia qualquer n-grama literal acima de `max_literal_ngram` palavras copiado da referência.

    A transcrição do vídeo de referência serve APENAS para extrair estrutura; nenhuma frase literal
    (> 8 palavras seguidas) pode entrar no roteiro novo.
    """
    ref_tokens = _normalize_ngram_tokens(reference_transcript)
    window = max_literal_ngram + 1  # 9 palavras seguidas já reprova
    if len(ref_tokens) < window:
        return

    ref_ngrams: set[tuple[str, ...]] = {
        tuple(ref_tokens[i : i + window]) for i in range(len(ref_tokens) - window + 1)
    }

    for chapter, beat in flat_beats:
        beat_tokens = _normalize_ngram_tokens(beat.narration_text)
        if len(beat_tokens) < window:
            continue
        for i in range(len(beat_tokens) - window + 1):
            gram = tuple(beat_tokens[i : i + window])
            if gram in ref_ngrams:
                snippet = " ".join(gram)
                errors.append(
                    ValidationIssue(
                        code="REFERENCE_NGRAM_COPY_DETECTED",
                        severity="error",
                        chapter_id=chapter.chapter_id,
                        beat_id=beat.beat_id,
                        message=(
                            f"Cópia literal proibida da transcrição de referência no beat '{beat.beat_id}': "
                            f"n-grama de {window} palavras ('{snippet}') excede o limite de {max_literal_ngram} palavras."
                        ),
                    )
                )
                break


def _check_component_framing_ledger(
    flat_beats: list[tuple[Chapter, Beat]],
    errors: list[ValidationIssue],
    *,
    max_consecutive_same_framing: int = 2,
) -> None:
    """Ledger de componente + enquadramento no validador strict:
    bloqueia 3+ beats consecutivos usando o mesmo `(visual_type, framing/layout)` para evitar
    monotonia visual mesmo quando os arquivos de mídia são diferentes."""
    streak_key: Optional[tuple[str, str]] = None
    streak_count = 0
    for chapter, beat in flat_beats:
        vtype = beat.media.visual_type
        vp = beat.media.visual_props
        if vp is not None:
            if getattr(vp, "city_cards", None):
                framing = "city_cards"
            elif getattr(vp, "brand_stickers", None):
                framing = "brand_stickers"
            elif getattr(vp, "background_image_url", None) and getattr(vp, "secondary_cutout_url", None):
                framing = "dual_prop_layered"
            elif getattr(vp, "background_image_url", None):
                framing = "bg_layered"
            elif getattr(vp, "literal_quote", None):
                framing = "literal_quote"
            else:
                framing = "default"
        else:
            framing = "default"
        key = (vtype, framing)
        if key == streak_key:
            streak_count += 1
        else:
            streak_key = key
            streak_count = 1

        if streak_count > max_consecutive_same_framing:
            errors.append(
                ValidationIssue(
                    code="REPEATED_COMPONENT_FRAMING_STREAK",
                    severity="error",
                    chapter_id=chapter.chapter_id,
                    beat_id=beat.beat_id,
                    message=(
                        f"Beat '{beat.beat_id}' repete componente+enquadramento {key} por {streak_count} beats "
                        f"consecutivos (máx. {max_consecutive_same_framing}). Varie o componente visual ou enquadramento."
                    ),
                )
            )


def validate_script(
    script: VideoScript,
    *,
    strict_render: bool = False,
    min_openclip_score: float = DEFAULT_MIN_OPENCLIP_SCORE,
    reference_transcript: Optional[str] = None,
    max_literal_ngram: int = 8,
) -> ValidationResult:
    """Executa todas as validações do PRD v2.1 sobre um VideoScript.

    Quando `strict_render=True`, bloqueia também qualquer placeholder, fixture leak,
    claim não verificada, asset fabricado, asset repetido globalmente, score OpenCLIP
    abaixo do limiar, divergência fala/tela, mistura de idioma e trecho estático > 4s no hook.
    Quando `reference_transcript` é fornecido, bloqueia qualquer n-grama literal > 8 palavras.
    """
    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []

    flat_beats = _flatten_beats(script)

    _check_opening(script, errors)
    _check_sandwich_streak(flat_beats, errors)
    _check_chapter_balance(script, errors)
    _check_beat_traceability_and_legal(flat_beats, errors)
    _check_visible_placeholders(flat_beats, errors)
    _check_subtitle_script_parity(flat_beats, errors)
    _check_quote_and_social_proof(flat_beats, errors)
    _check_hook_questions(script, flat_beats, errors)
    _check_adjacent_identical_assets(flat_beats, errors)
    _check_sfx_economy(flat_beats, errors, warnings)
    _check_central_questions_timing(script, flat_beats, warnings)
    _check_cta_position(flat_beats, warnings)

    if reference_transcript:
        check_reference_ngram_overlap(
            flat_beats,
            reference_transcript,
            errors,
            max_literal_ngram=max_literal_ngram,
        )

    if strict_render:
        _check_fixture_leaks(script, flat_beats, errors)
        _check_strict_render_rules(script, flat_beats, errors)
        _check_verified_claims_and_fabricated_assets(
            script, flat_beats, errors, min_openclip_score=min_openclip_score
        )
        _check_component_framing_ledger(flat_beats, errors)

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )

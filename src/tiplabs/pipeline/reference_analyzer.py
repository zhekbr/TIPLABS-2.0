"""Etapas 1 e 2 da Ingestão Fina de Link:
- Detecção neural de cortes (TransNetV2 MIT) com fallback PySceneDetect (BSD-3)
- OCR local em 100% das cenas (RapidOCR Apache-2.0) para classificação sem custo de LLM
- Segmentação semântica da transcrição por mudança de tema (sentence-transformers Apache-2.0)
- Impressão Digital Estrutural (`StructuralFingerprint` em `referencia.json`) com Gemini apenas nos beats.
"""

from __future__ import annotations

import math
import re
import subprocess
from pathlib import Path
from typing import Optional

import httpx
from pydantic import BaseModel, ConfigDict, Field

from services.api.agents.llm_client import StructuredLLMClient
from services.api.media.scene_detector import SceneDetectorService, SceneSegment
from tiplabs.pipeline.models import (
    ClassifiedScene,
    FingerprintBeat,
    FingerprintChapter,
    ReferenceChapter,
    ReferenceTranscriptSegment,
    RhythmMetrics,
    SceneNarrativeFunction,
    SceneVisualType,
    StructuralFingerprint,
    SwapSlot,
)


class _SceneClassificationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene_index: int
    visual_type: SceneVisualType
    narrative_function: SceneNarrativeFunction
    visual_summary: str = Field(..., min_length=3)


class _SceneBatchClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    classifications: list[_SceneClassificationItem] = Field(..., min_length=1)


class _FingerprintLLMOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic_domain: str = Field(..., min_length=5)
    core_mechanism_reference: str = Field(..., min_length=15)
    chapters: list[FingerprintChapter] = Field(..., min_length=2)
    beats: list[FingerprintBeat] = Field(..., min_length=5)
    slots_to_swap: list[SwapSlot] = Field(..., min_length=3)


_PRICE_RE = re.compile(r"(?:us\$|r\$|\brs|\$|€|£)\s*\d[\d.,]*|\b\d{1,3}x\b", re.IGNORECASE)
_PERCENT_OR_NUM_RE = re.compile(r"\b\d+(?:[.,]\d+)?%|\b(?:billion|million|bilh[õo]es|milh[õo]es)\b", re.IGNORECASE)
_DOC_KEYWORDS_RE = re.compile(
    r"\b(?:ftc|sec|fda|commission|press\s+release|form\s+20-f|form\s+10-k|report|relat[oó]rio|"
    r"source:|fonte:|court|lawsuit|processo|doi|journal|study|estudo|official|tabela|lei|lgpd|hipaa)\b",
    re.IGNORECASE,
)
_SOCIAL_RE = re.compile(r"\br/[a-z0-9_]+|\bu/[a-z0-9_-]+|@\w+|\breddit\b|\bcomments?\b|\bupvotes?\b", re.IGNORECASE)
_MAP_RE = re.compile(r"\b(?:map|mapa|washington|brussels|bruxelas|europe|europa|united\s+states|brasil|estados\s+unidos)\b", re.IGNORECASE)


def download_reference_thumbnail(thumbnail_url: str, dest_path: Path) -> str:
    """Baixa a thumbnail de referência localmente (para inspeção multimodal do packaging)."""
    if not thumbnail_url.strip():
        return ""
    if dest_path.exists() and dest_path.stat().st_size > 2000:
        return str(dest_path)
    try:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(thumbnail_url)
            if resp.status_code == 200 and len(resp.content) > 2000:
                dest_path.write_bytes(resp.content)
                return str(dest_path)
    except Exception:
        pass
    return ""


def download_reference_proxy(url: str, video_id: str, work_dir: Path) -> Optional[Path]:
    """Baixa proxy leve <=360p via yt-dlp com fallback de player_client para evitar HTTP 403."""
    work_dir.mkdir(parents=True, exist_ok=True)
    existing = [
        p
        for p in work_dir.glob(f"{video_id}_proxy360.*")
        if p.suffix.lower() in (".mp4", ".webm", ".mkv") and p.stat().st_size > 100_000
    ]
    if existing:
        return existing[0]

    target_tpl = str(work_dir / f"{video_id}_proxy360.%(ext)s")
    for extra_args in (
        ["--extractor-args", "youtube:player_client=android,web"],
        ["--extractor-args", "youtube:player_client=tv,web"],
        [],
    ):
        proc = subprocess.run(
            [
                "yt-dlp",
                "--no-playlist",
                "--no-warnings",
                *extra_args,
                "-f",
                "bestvideo[height<=360][ext=mp4]/best[height<=360][ext=mp4]/bestvideo[height<=360]/worst",
                "-o",
                target_tpl,
                url,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        matches = [
            p
            for p in work_dir.glob(f"{video_id}_proxy360.*")
            if p.suffix.lower() in (".mp4", ".webm", ".mkv") and p.stat().st_size > 100_000
        ]
        if proc.returncode == 0 and matches:
            return matches[0]
    return None


def detect_scenes_hybrid(
    proxy_path: Path,
    *,
    min_scene_duration_s: float = 1.5,
    prefer_transnetv2: bool = True,
) -> tuple[list[SceneSegment], str]:
    """Detecção neural de cortes via TransNetV2 (melhor em dissolves/fades) com fallback PySceneDetect."""
    if prefer_transnetv2:
        try:
            from transnetv2_pytorch import TransNetV2  # type: ignore[import-not-found]

            model = TransNetV2(device="auto")
            raw_scenes = model.detect_scenes(str(proxy_path), threshold=0.5)
            segments: list[SceneSegment] = []
            idx = 0
            for item in raw_scenes or []:
                s = float(item.get("start_time", item.get("start", 0.0)))
                e = float(item.get("end_time", item.get("end", 0.0)))
                dur = e - s
                if dur >= min_scene_duration_s:
                    segments.append(
                        SceneSegment(
                            index=idx,
                            start_s=round(s, 3),
                            end_s=round(e, 3),
                            duration_s=round(dur, 3),
                            mid_s=round(s + dur / 2.0, 3),
                        )
                    )
                    idx += 1
            if segments:
                return segments, "transnetv2"
        except Exception:
            pass

    detector = SceneDetectorService(min_scene_duration_s=max(2.0, min_scene_duration_s), content_threshold=27.0)
    return detector.detect_scenes(proxy_path), "pyscenedetect"


def _transcript_slice_for_window(
    segments: list[ReferenceTranscriptSegment],
    start_s: float,
    end_s: float,
    *,
    pad_s: float = 1.5,
) -> str:
    lo = max(0.0, start_s - pad_s)
    hi = end_s + pad_s
    parts = [seg.text.strip() for seg in segments if seg.end_s >= lo and seg.start_s <= hi and seg.text.strip()]
    return " ".join(parts)[:320]


def _classify_visual_from_ocr(ocr_text: str, transcript_excerpt: str) -> SceneVisualType:
    """Classifica visual_type localmente a partir do texto OCR (RapidOCR) e pistas da fala."""
    ocr = ocr_text.strip()
    words = ocr.split()
    combined = f"{ocr} {transcript_excerpt}".strip()

    if "?" in ocr and 3 <= len(words) <= 22:
        return "pergunta"
    if _SOCIAL_RE.search(ocr):
        return "relato"
    if _PRICE_RE.search(ocr):
        return "prop"
    if _DOC_KEYWORDS_RE.search(ocr) or len(words) >= 18:
        return "documento"
    if len(_PERCENT_OR_NUM_RE.findall(ocr)) >= 2 or (ocr and _PERCENT_OR_NUM_RE.search(ocr) and len(words) <= 16):
        return "grafico"
    if _MAP_RE.search(ocr) and len(words) <= 10:
        return "mapa"
    if _DOC_KEYWORDS_RE.search(combined) and len(words) >= 6:
        return "documento"
    return "footage"


def _classify_function_from_context(
    *,
    start_s: float,
    duration_s: float,
    visual_type: SceneVisualType,
    ocr_text: str,
    transcript_excerpt: str,
) -> SceneNarrativeFunction:
    """Classifica função narrativa localmente com base na posição temporal, OCR e transcrição."""
    low = f"{ocr_text} {transcript_excerpt}".lower()
    pct = (start_s / max(1.0, duration_s)) * 100.0 if duration_s > 0 else 0.0

    if any(k in low for k in ("inscreva", "subscribe", "patrocin", "sponsor", "cupom", "link na descri", "click the link", "like no v")):
        return "CTA"
    if visual_type == "pergunta" or any(k in low for k in ("por que", "como isso", "why does", "how can")):
        return "anomalia" if start_s < 110.0 else "ponte"
    if any(k in low for k in ("defesa", "alega", "afirma que", "argumenta", "claims that", "defends", "efficiency", "eficiênc")):
        return "defesa"
    if any(k in low for k in ("processo", "promotor", "ftc", "sec", "comissão", "tribunal", "pesquisador", "professor", "estudo", "journalist")):
        return "autoridade"
    if any(k in low for k in ("consequênc", "custo", "pagam", "consumidor", "adiam", "skip", "afford", "infla")):
        return "consequencia"
    if any(k in low for k in ("bilh", "milh", "mercado", "market", "lojas", "stores", "%")):
        return "escala"
    if start_s < 75.0:
        return "anomalia"
    if pct > 88.0:
        return "ponte"
    if visual_type in ("relato", "prop"):
        return "caso"
    return "mecanismo"


def classify_all_scenes_with_rapidocr(
    all_scenes: list[SceneSegment],
    proxy_path: Path,
    work_dir: Path,
    transcript_segments: list[ReferenceTranscriptSegment],
    *,
    total_duration_s: float,
    video_id: str,
) -> tuple[list[ClassifiedScene], list[Path]]:
    """Extrai keyframe de 100% das cenas detectadas, roda RapidOCR local (Apache-2.0) e classifica
    100% das cenas sem gastar Gemini por cena. Gera também até 3 contact sheets de referência."""
    if not all_scenes:
        return [], []

    detector = SceneDetectorService()
    frames_dir = work_dir / "ref_keyframes"
    frames_dir.mkdir(parents=True, exist_ok=True)

    # Carrega RapidOCR uma única vez para todas as cenas
    ocr_engine = None
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-not-found]

        ocr_engine = RapidOCR()
    except Exception:
        ocr_engine = None

    classified: list[ClassifiedScene] = []
    for scene in all_scenes:
        fp = frames_dir / f"scene_{scene.index:04d}.png"
        if not fp.exists() or fp.stat().st_size < 1000:
            try:
                detector.extract_mid_frame(proxy_path, scene.mid_s, fp)
            except Exception:
                pass
        scene.frame_path = str(fp)

        ocr_text = ""
        if ocr_engine is not None and fp.exists():
            try:
                result, _ = ocr_engine(str(fp))
                if result:
                    texts = [str(item[1]).strip() for item in result if len(item) >= 2 and float(item[2]) >= 0.55]
                    ocr_text = " | ".join(t for t in texts if t)[:240]
            except Exception:
                ocr_text = ""

        exc = _transcript_slice_for_window(transcript_segments, scene.start_s, scene.end_s)
        vtype = _classify_visual_from_ocr(ocr_text, exc)
        nfunc = _classify_function_from_context(
            start_s=scene.start_s,
            duration_s=total_duration_s,
            visual_type=vtype,
            ocr_text=ocr_text,
            transcript_excerpt=exc,
        )
        vsum = f"OCR: {ocr_text[:90]}" if ocr_text else f"{vtype} shot ({scene.duration_s:.1f}s)"

        classified.append(
            ClassifiedScene(
                scene_index=scene.index,
                start_s=scene.start_s,
                end_s=scene.end_s,
                duration_s=scene.duration_s,
                keyframe_path=scene.frame_path,
                ocr_text=ocr_text,
                transcript_excerpt=exc,
                visual_type=vtype,
                narrative_function=nfunc,
                visual_summary=vsum,
                classification_source="rapidocr_local",
            )
        )

    # Monta 1–3 contact sheets visuais de auditoria (amostra uniforme de até 36 cenas)
    step = max(1, len(all_scenes) // 36)
    preview_scenes = all_scenes[::step][:36]
    sheet_paths: list[Path] = []
    for b_idx in range(math.ceil(len(preview_scenes) / 12)):
        batch = preview_scenes[b_idx * 12 : (b_idx + 1) * 12]
        if batch:
            sheet_path = work_dir / f"{video_id}_ref_sheet_{b_idx + 1:02d}.png"
            detector.build_contact_sheet(batch, sheet_path, cols=4, thumb_size=(320, 180))
            sheet_paths.append(sheet_path)

    return classified, sheet_paths


def segment_transcript_semantically(
    transcript_segments: list[ReferenceTranscriptSegment],
    all_scenes: list[SceneSegment],
    *,
    window_s: float = 45.0,
    max_boundaries: int = 5,
    model_name: str = "all-MiniLM-L6-v2",
) -> list[float]:
    """Segmentação semântica da transcrição por mudança de tema via sentence-transformers (Apache-2.0),
    cruzando os vales de similaridade cosseno com as fronteiras reais de cena."""
    if not transcript_segments:
        return []

    # Agrupa transcrição em janelas temporais de ~window_s segundos
    buckets: list[tuple[float, float, str]] = []
    cur_start = transcript_segments[0].start_s
    cur_end = cur_start
    cur_texts: list[str] = []
    for seg in transcript_segments:
        if cur_texts and (seg.end_s - cur_start) >= window_s:
            buckets.append((cur_start, cur_end, " ".join(cur_texts)))
            cur_start = seg.start_s
            cur_texts = []
        cur_texts.append(seg.text.strip())
        cur_end = seg.end_s
    if cur_texts:
        buckets.append((cur_start, cur_end, " ".join(cur_texts)))

    if len(buckets) < 3:
        return []

    try:
        import numpy as np
        from sentence_transformers import SentenceTransformer  # type: ignore[import-not-found]

        model = SentenceTransformer(model_name)
        embeddings = model.encode([b[2] for b in buckets], normalize_embeddings=True, show_progress_bar=False)
        sims = [float(np.dot(embeddings[i], embeddings[i + 1])) for i in range(len(embeddings) - 1)]
    except Exception:
        return []

    # Seleciona os menores vales locais de similaridade (mudanças reais de tema) com distância mínima de 90s
    scored_cuts = sorted(
        [(sims[i], buckets[i + 1][0]) for i in range(len(sims))],
        key=lambda x: x[0],
    )
    chosen: list[float] = []
    for _sim, ts in scored_cuts:
        if ts < 50.0:
            continue
        if all(abs(ts - prev) >= 90.0 for prev in chosen):
            # Alinha com a fronteira de cena mais próxima (dentro de ±10s)
            snapped = ts
            if all_scenes:
                nearest = min(all_scenes, key=lambda sc: abs(sc.start_s - ts))
                if abs(nearest.start_s - ts) <= 10.0:
                    snapped = nearest.start_s
            chosen.append(round(snapped, 1))
        if len(chosen) >= max_boundaries:
            break

    return sorted(chosen)


def compute_rhythm_metrics(
    *,
    duration_s: float,
    total_scenes_detected: int,
    classified_scenes: list[ClassifiedScene],
    fingerprint_beats: list[FingerprintBeat],
    shot_detector_engine: str = "pyscenedetect",
    semantic_chapter_boundaries_s: Optional[list[float]] = None,
) -> RhythmMetrics:
    """Calcula métricas reais de ritmo visual a partir de 100% das cenas detectadas e classificadas."""
    avg_change = round(duration_s / max(1, total_scenes_detected), 2) if duration_s > 0 else 0.0

    counts: dict[str, int] = {}
    for sc in classified_scenes:
        counts[sc.visual_type] = counts.get(sc.visual_type, 0) + 1
    denom = len(classified_scenes)
    if denom == 0 and fingerprint_beats:
        for b in fingerprint_beats:
            counts[b.visual_type] = counts.get(b.visual_type, 0) + 1
        denom = len(fingerprint_beats)

    dist = {k: round((v / denom) * 100.0, 1) for k, v in sorted(counts.items())} if denom > 0 else {}
    pct_footage = round(
        ((counts.get("footage", 0) + counts.get("retrato", 0)) / denom) * 100.0, 1
    ) if denom > 0 else 0.0
    pct_graf_doc = round(
        (
            (
                counts.get("grafico", 0)
                + counts.get("documento", 0)
                + counts.get("mapa", 0)
                + counts.get("relato", 0)
                + counts.get("prop", 0)
            )
            / denom
        )
        * 100.0,
        1,
    ) if denom > 0 else 0.0

    central_q_s: Optional[float] = None
    for b in fingerprint_beats:
        if b.is_central_question:
            central_q_s = round(b.start_s, 1)
            break
    if central_q_s is None:
        for sc in classified_scenes:
            if sc.visual_type == "pergunta" and sc.start_s <= 130.0:
                central_q_s = round(sc.start_s, 1)
                break

    cta_pct: Optional[float] = None
    for b in fingerprint_beats:
        if b.is_cta and duration_s > 0:
            cta_pct = round((b.start_s / duration_s) * 100.0, 1)
            break
    if cta_pct is None and duration_s > 0:
        for sc in classified_scenes:
            if sc.narrative_function == "CTA":
                cta_pct = round((sc.start_s / duration_s) * 100.0, 1)
                break

    open_loops = [round(b.start_s, 1) for b in fingerprint_beats if b.is_open_loop]

    return RhythmMetrics(
        shot_detector_engine=shot_detector_engine,
        total_scenes_detected=total_scenes_detected,
        scenes_classified=len(classified_scenes),
        avg_visual_change_s=avg_change,
        pct_footage=pct_footage,
        pct_grafico_documento=pct_graf_doc,
        visual_type_distribution=dist,
        central_questions_position_s=central_q_s,
        cta_position_pct=cta_pct,
        open_loop_positions_s=open_loops,
        semantic_chapter_boundaries_s=semantic_chapter_boundaries_s or [],
    )


def build_structural_fingerprint(
    *,
    title: str,
    channel: str,
    duration_s: float,
    chapters: list[ReferenceChapter],
    transcript_text: str,
    classified_scenes: list[ClassifiedScene],
    total_scenes_detected: int,
    llm_client: StructuredLLMClient,
    shot_detector_engine: str = "pyscenedetect",
    semantic_chapter_boundaries_s: Optional[list[float]] = None,
) -> StructuralFingerprint:
    """Etapa 2: constrói a Impressão Digital Estrutural usando 100% das cenas classificadas via RapidOCR
    + fronteiras semânticas (sentence-transformers) — chamando o Gemini apenas 1 vez nos beats."""
    chapters_txt = (
        "\n".join(f"- {c.title} ({c.start_s:.0f}s–{c.end_s:.0f}s)" for c in chapters)
        if chapters
        else "(no YouTube chapter markers — use semantic topic-shift boundaries below)"
    )

    sem_txt = (
        ", ".join(f"{t:.1f}s" for t in (semantic_chapter_boundaries_s or []))
        or "(none)"
    )

    # Resumo compacto das cenas com OCR relevante (todas as cenas com texto em tela + marcos temporais)
    ocr_highlights = [s for s in classified_scenes if s.ocr_text.strip() or s.visual_type != "footage"]
    if len(ocr_highlights) > 65:
        step = max(1, len(ocr_highlights) // 65)
        ocr_highlights = ocr_highlights[::step][:65]
    scenes_txt = "\n".join(
        f"- #{s.scene_index} [{s.start_s:.1f}s–{s.end_s:.1f}s] "
        f"visual={s.visual_type} | func={s.narrative_function} | ocr='{s.ocr_text[:90]}' | "
        f"speech='{s.transcript_excerpt[:100]}'"
        for s in ocr_highlights
    ) or "(no scenes)"

    n_chars = len(transcript_text)
    if n_chars <= 9000:
        transcript_sample = transcript_text
    else:
        part = 3000
        mid = n_chars // 2 - part // 2
        transcript_sample = (
            f"[START]\n{transcript_text[:part]}\n\n"
            f"[MIDDLE]\n{transcript_text[mid : mid + part]}\n\n"
            f"[END]\n{transcript_text[-part:]}"
        )

    system_prompt = (
        "You are the Structural Fingerprint Engine of TipLabs 2.0.\n"
        "Analyze the reference video's 100% locally OCR-classified scenes, semantic topic-shift chapter boundaries, "
        "and transcript to extract its EXACT structural fingerprint (`StructuralFingerprint`).\n"
        "Rules:\n"
        "1. `topic_domain` must be specific to THIS video's actual industry/subject.\n"
        "2. `chapters`: list the video's real narrative chapters aligned with YouTube chapters or semantic topic-shift timestamps.\n"
        "3. `beats`: ordered sequence of 12-22 structural beats capturing the video's exact progression "
        "(visual_type, narrative_function, start_s, end_s, duration_s, is_central_question, is_open_loop, is_cta, structural_role). "
        "NEVER copy 8+ word phrases from the transcript.\n"
        "4. `slots_to_swap`: extract EVERY concrete country/company/product/price/law/source/story slot "
        "(slot_type in: pais, empresa, produto, preco, lei, fonte, relato) to be swapped in the target country.\n"
        "5. Be 100% faithful to THIS video's actual content and on-screen OCR evidence."
    )

    user_prompt = (
        f"Reference title: {title}\n"
        f"Channel: {channel} | Duration: {duration_s:.1f}s | Detector: {shot_detector_engine} "
        f"| Total scenes detected & classified: {total_scenes_detected}/{len(classified_scenes)}\n"
        f"Semantic topic-shift boundaries (sentence-transformers): {sem_txt}\n\n"
        f"YouTube chapters:\n{chapters_txt}\n\n"
        f"Key OCR-classified scenes (from 100% RapidOCR pass):\n{scenes_txt}\n\n"
        f"Transcript sample (FOR STRUCTURAL EXTRACTION ONLY — DO NOT COPY PHRASES):\n{transcript_sample}"
    )

    raw = llm_client.generate_structured(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        response_model=_FingerprintLLMOutput,
        temperature=0.15,
        agent_name="structural_fingerprint_builder",
    )

    rhythm = compute_rhythm_metrics(
        duration_s=duration_s,
        total_scenes_detected=total_scenes_detected,
        classified_scenes=classified_scenes,
        fingerprint_beats=raw.beats,
        shot_detector_engine=shot_detector_engine,
        semantic_chapter_boundaries_s=semantic_chapter_boundaries_s,
    )

    return StructuralFingerprint(
        topic_domain=raw.topic_domain,
        core_mechanism_reference=raw.core_mechanism_reference,
        chapters=raw.chapters,
        beats=raw.beats,
        rhythm=rhythm,
        slots_to_swap=raw.slots_to_swap,
    )

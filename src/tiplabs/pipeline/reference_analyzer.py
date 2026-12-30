"""Etapas 1 e 2 da Ingestão de Link: leitura multimodal de cenas (PySceneDetect) e
construção da Impressão Digital Estrutural (`StructuralFingerprint` em `referencia.json`).
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Any, Optional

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


def _sample_scenes_for_classification(
    all_scenes: list[SceneSegment],
    *,
    max_classified: int = 36,
    hook_window_s: float = 95.0,
    max_hook_scenes: int = 12,
) -> list[SceneSegment]:
    """Seleciona cenas representativas: cobertura densa no hook + amostragem uniforme no corpo."""
    if len(all_scenes) <= max_classified:
        return list(all_scenes)

    hook_scenes = [s for s in all_scenes if s.start_s < hook_window_s]
    body_scenes = [s for s in all_scenes if s.start_s >= hook_window_s]

    def _evenly_pick(items: list[SceneSegment], k: int) -> list[SceneSegment]:
        if len(items) <= k or k <= 0:
            return items[: max(0, k)]
        step = (len(items) - 1) / max(1, k - 1)
        picked_idx = sorted({round(i * step) for i in range(k)})
        return [items[i] for i in picked_idx]

    picked_hook = _evenly_pick(hook_scenes, min(max_hook_scenes, len(hook_scenes)))
    remaining = max(1, max_classified - len(picked_hook))
    picked_body = _evenly_pick(body_scenes, remaining)
    return picked_hook + picked_body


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


def detect_and_extract_keyframes(
    proxy_path: Path,
    work_dir: Path,
    *,
    video_id: str,
    max_classified_scenes: int = 36,
    scenes_per_sheet: int = 12,
) -> tuple[int, list[SceneSegment], list[Path]]:
    """Executa PySceneDetect no proxy 360p, extrai frames-chave e monta contact sheets numerados."""
    detector = SceneDetectorService(min_scene_duration_s=2.0, content_threshold=27.0)
    all_scenes = detector.detect_scenes(proxy_path)
    total_detected = len(all_scenes)

    if not all_scenes:
        return 0, [], []

    sampled = _sample_scenes_for_classification(all_scenes, max_classified=max_classified_scenes)
    frames_dir = work_dir / "ref_keyframes"
    frames_dir.mkdir(parents=True, exist_ok=True)

    for scene in sampled:
        fp = frames_dir / f"scene_{scene.index:04d}.png"
        if not fp.exists() or fp.stat().st_size < 1000:
            detector.extract_mid_frame(proxy_path, scene.mid_s, fp)
        scene.frame_path = str(fp)

    sheet_paths: list[Path] = []
    num_sheets = math.ceil(len(sampled) / scenes_per_sheet)
    for b_idx in range(num_sheets):
        batch = sampled[b_idx * scenes_per_sheet : (b_idx + 1) * scenes_per_sheet]
        sheet_path = work_dir / f"{video_id}_ref_sheet_{b_idx + 1:02d}.png"
        detector.build_contact_sheet(batch, sheet_path, cols=4, thumb_size=(320, 180))
        sheet_paths.append(sheet_path)

    return total_detected, sampled, sheet_paths


def classify_scenes_with_vision(
    sampled_scenes: list[SceneSegment],
    sheet_paths: list[Path],
    transcript_segments: list[ReferenceTranscriptSegment],
    llm_client: StructuredLLMClient,
    *,
    scenes_per_sheet: int = 12,
) -> list[ClassifiedScene]:
    """Classifica visual_type + narrative_function de cada cena usando contact sheet + transcrição."""
    classified: list[ClassifiedScene] = []
    if not sampled_scenes:
        return classified

    system_prompt = (
        "You are a documentary film structure analyst for TipLabs 2.0.\n"
        "You will receive a numbered contact sheet of keyframes from a reference documentary video "
        "along with each scene's timestamp and transcript excerpt.\n"
        "For EVERY scene listed, classify:\n"
        "1. `visual_type`: EXACTLY one of: prop, documento, grafico, footage, retrato, mapa, relato, pergunta.\n"
        "   - prop: physical product/object/price comparison cutout or foreground item\n"
        "   - documento: official PDF, court filing, press release, news headline, contract, webpage\n"
        "   - grafico: chart, bar/line graph, financial breakdown, diagram, numbers graphic\n"
        "   - footage: real-world video B-roll (store, factory, street, lab, news clip)\n"
        "   - retrato: portrait/photo/clip of a named person, CEO, regulator, or authority\n"
        "   - mapa: map, geographic transition, locations\n"
        "   - relato: forum/social post, consumer testimonial, quote card from an individual\n"
        "   - pergunta: full-screen question, title card, chapter card, or visual hook prompt\n"
        "2. `narrative_function`: EXACTLY one of: anomalia, escala, mecanismo, caso, autoridade, defesa, consequencia, CTA, ponte.\n"
        "3. `visual_summary`: 5-12 words describing what is visually on screen (neutral structural note)."
    )

    for b_idx, sheet_path in enumerate(sheet_paths):
        batch = sampled_scenes[b_idx * scenes_per_sheet : (b_idx + 1) * scenes_per_sheet]
        if not batch:
            continue

        lines = []
        excerpts_by_idx: dict[int, str] = {}
        for sc in batch:
            exc = _transcript_slice_for_window(transcript_segments, sc.start_s, sc.end_s)
            excerpts_by_idx[sc.index] = exc
            lines.append(
                f"- Scene #{sc.index} ({sc.start_s:.1f}s–{sc.end_s:.1f}s, dur {sc.duration_s:.1f}s): "
                f"transcript='{exc or '(music/visual)'}'"
            )

        user_prompt = (
            f"Classify all {len(batch)} scenes shown in the numbered contact sheet.\n"
            "Match each `#index` badge in the image to the list below:\n"
            + "\n".join(lines)
        )

        if hasattr(llm_client, "generate_structured_multimodal") and sheet_path.exists():
            out: _SceneBatchClassification = llm_client.generate_structured_multimodal(  # type: ignore[attr-defined]
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                image_paths=[sheet_path],
                response_model=_SceneBatchClassification,
                temperature=0.1,
                agent_name=f"scene_classifier_batch_{b_idx + 1}",
            )
        else:
            out = llm_client.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=_SceneBatchClassification,
                temperature=0.1,
                agent_name=f"scene_classifier_batch_{b_idx + 1}",
            )

        by_idx = {item.scene_index: item for item in out.classifications}
        for sc in batch:
            item = by_idx.get(sc.index)
            if item is not None:
                vtype: SceneVisualType = item.visual_type
                nfunc: SceneNarrativeFunction = item.narrative_function
                vsum = item.visual_summary
            else:
                vtype = "footage"
                nfunc = "mecanismo"
                vsum = "Unclassified scene fallback"

            classified.append(
                ClassifiedScene(
                    scene_index=sc.index,
                    start_s=sc.start_s,
                    end_s=sc.end_s,
                    duration_s=sc.duration_s,
                    keyframe_path=sc.frame_path,
                    transcript_excerpt=excerpts_by_idx.get(sc.index, ""),
                    visual_type=vtype,
                    narrative_function=nfunc,
                    visual_summary=vsum,
                )
            )

    return classified


def compute_rhythm_metrics(
    *,
    duration_s: float,
    total_scenes_detected: int,
    classified_scenes: list[ClassifiedScene],
    fingerprint_beats: list[FingerprintBeat],
) -> RhythmMetrics:
    """Calcula métricas reais de ritmo visual a partir das cenas detectadas e classificadas."""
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
        total_scenes_detected=total_scenes_detected,
        scenes_classified=len(classified_scenes),
        avg_visual_change_s=avg_change,
        pct_footage=pct_footage,
        pct_grafico_documento=pct_graf_doc,
        visual_type_distribution=dist,
        central_questions_position_s=central_q_s,
        cta_position_pct=cta_pct,
        open_loop_positions_s=open_loops,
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
) -> StructuralFingerprint:
    """Etapa 2: constrói a Impressão Digital Estrutural completa a partir das cenas e transcrição."""
    chapters_txt = (
        "\n".join(f"- {c.title} ({c.start_s:.0f}s–{c.end_s:.0f}s)" for c in chapters)
        if chapters
        else "(no YouTube chapter markers — infer logical chapters from timestamps)"
    )

    scenes_txt = "\n".join(
        f"- #{s.scene_index} [{s.start_s:.1f}s–{s.end_s:.1f}s, {s.duration_s:.1f}s] "
        f"visual={s.visual_type} | func={s.narrative_function} | note={s.visual_summary} | "
        f"speech='{s.transcript_excerpt[:140]}'"
        for s in classified_scenes
    ) or "(no classified scenes)"

    # Amostra distribuída da transcrição (início, meio e fim) para capturar 100% da estrutura sem cortar o final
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
        "Analyze the reference documentary video's classified scenes, chapters, and transcript to extract its "
        "EXACT structural fingerprint (`StructuralFingerprint`).\n"
        "Rules:\n"
        "1. `topic_domain` must be specific to THIS video's actual industry/subject (e.g. 'Prescription drugs & PBMs' "
        "or 'Eyewear vertical integration'), NEVER generic.\n"
        "2. `chapters`: list the video's real narrative chapters (hook, 2-4 content chapters, CTA/bridge, closing) "
        "with each chapter's narrative function and exact duration.\n"
        "3. `beats`: ordered sequence of 12-22 structural beats capturing the video's exact progression "
        "(visual_type, narrative_function, start_s, end_s, duration_s, is_central_question, is_open_loop, is_cta, structural_role). "
        "Describe each `structural_role` in abstract structural terms — NEVER copy 8+ word phrases from the transcript.\n"
        "4. `slots_to_swap`: extract EVERY concrete country/company/product/price/law/source/story slot "
        "(slot_type in: pais, empresa, produto, preco, lei, fonte, relato) that appears in the reference video "
        "and must be swapped for a real verified equivalent in the target country.\n"
        "5. Be 100% faithful to THIS video's actual content and structure."
    )

    user_prompt = (
        f"Reference title: {title}\n"
        f"Channel: {channel} | Duration: {duration_s:.1f}s | PySceneDetect total scenes: {total_scenes_detected}\n\n"
        f"YouTube chapters:\n{chapters_txt}\n\n"
        f"Classified scenes (from PySceneDetect keyframes):\n{scenes_txt}\n\n"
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
    )

    return StructuralFingerprint(
        topic_domain=raw.topic_domain,
        core_mechanism_reference=raw.core_mechanism_reference,
        chapters=raw.chapters,
        beats=raw.beats,
        rhythm=rhythm,
        slots_to_swap=raw.slots_to_swap,
    )

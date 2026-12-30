"""Pipeline 'link -> vídeo' (TipLabs 2.0) — 7 etapas com 3 Portões Humanos.

Regras permanentes:
- Transcrição da referência serve SÓ para extrair estrutura; validador bloqueia n-grama literal > 8 palavras.
- Placeholder / fixture / N/A nunca renderiza.
- Wikipedia nunca é fonte final; claim sem fonte primária verificada = beat cortado e registrado.
- Relato só com URL e citação literal; aspas só para texto literal; crédito não é licença.
- Para obrigatoriamente nos 3 Portões Humanos (PORTÃO 1 Packaging, PORTÃO 2 Esqueleto, PORTÃO 3 Beat Table)
  e também se o mecanismo não existir no país-alvo.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from pydantic import BaseModel, ConfigDict, Field

from services.api.agents.llm_client import StructuredLLMClient, UnifiedLLMClient
from services.api.agents.source_verifier import SourceVerifier
from services.api.config import load_local_env
from tiplabs.pipeline.models import (
    CutClaimEntry,
    LeanDossierReport,
    PackagingOption,
    PackagingReport,
    PipelineRunResult,
    ReferenceChapter,
    ReferenceTranscriptSegment,
    ReferenceVideo,
    SkeletonReport,
)
from tiplabs.schemas import Beat, Chapter, Claim, Fonte, PerfilCanal, VideoScript
from tiplabs.validator import validate_script


def _slugify(text: str, max_len: int = 48) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return (clean[:max_len].strip("_")) or "projeto"


def _normalize_perfil(raw: str) -> PerfilCanal:
    up = raw.strip().upper()
    if up in ("US", "EN", "USA", "EN-US", "CANAL_US"):
        return "US"
    if up in ("BR", "PT", "PT-BR", "CANAL_BR"):
        return "BR"
    return "US"


def _default_idioma(perfil: PerfilCanal, idioma_arg: Optional[str]) -> str:
    if idioma_arg and idioma_arg.strip():
        low = idioma_arg.strip().lower()
        if low.startswith("en"):
            return "en-US"
        if low.startswith("pt"):
            return "pt-BR"
        return idioma_arg.strip()
    return "en-US" if perfil == "US" else "pt-BR"


class _BeatTableRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat_id: str
    chapter_id: str
    camada_narrativa: str
    claim_id: Optional[str] = None
    fala: str
    visual_pretendido: str
    proibido: str = "placeholder, N/A, fundo escuro vazio, fonte Wikipedia"
    texto_em_tela: str = ""
    movimento: str = "push-in 1.0->1.05 + elemento a cada 2-4s"
    som: str = "trilha ducking -20dB + SFX ancorado ±100ms"
    empresa_nomeada: bool = False
    is_open_loop: bool = False
    is_central_question: bool = False
    black_beat_after: bool = False


class _BeatTableLLMOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    beats: list[_BeatTableRow] = Field(..., min_length=5)


def default_ingest_youtube(
    url: str,
    work_dir: Path,
    *,
    whisper_model: str = "base",
) -> ReferenceVideo:
    """Etapa 1 real: yt-dlp (metadados + capítulos + áudio) + faster-whisper local."""
    work_dir.mkdir(parents=True, exist_ok=True)
    meta_proc = subprocess.run(
        ["yt-dlp", "--dump-single-json", "--no-playlist", "--no-warnings", url],
        capture_output=True,
        text=True,
        check=False,
    )
    if meta_proc.returncode != 0 or not meta_proc.stdout.strip():
        raise RuntimeError(f"yt-dlp falhou ao obter metadados de '{url}': {meta_proc.stderr[:300]}")

    meta = json.loads(meta_proc.stdout)
    video_id = str(meta.get("id") or _slugify(url, 16))
    chapters = [
        ReferenceChapter(
            title=str(ch.get("title") or ""),
            start_s=float(ch.get("start_time") or 0.0),
            end_s=float(ch.get("end_time") or 0.0),
        )
        for ch in (meta.get("chapters") or [])
    ]

    # Baixa áudio leve para transcrever localmente com faster-whisper (com fallback para legendas yt-dlp se áudio der 403)
    audio_out = work_dir / f"{video_id}_ref_audio.m4a"
    audio_ready = audio_out.exists()
    if not audio_ready:
        for extra_args in (
            ["--extractor-args", "youtube:player_client=android,web"],
            ["--extractor-args", "youtube:player_client=tv,web"],
        ):
            dl_proc = subprocess.run(
                [
                    "yt-dlp",
                    "--no-playlist",
                    "--no-warnings",
                    *extra_args,
                    "-f",
                    "bestaudio/worstaudio",
                    "-o",
                    str(work_dir / f"{video_id}_ref_audio.%(ext)s"),
                    url,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            matches = [p for p in work_dir.glob(f"{video_id}_ref_audio.*") if p.stat().st_size > 10_000]
            if dl_proc.returncode == 0 and matches:
                audio_out = matches[0]
                audio_ready = True
                break

    segments: list[ReferenceTranscriptSegment] = []
    texts: list[str] = []
    lang_detected = str(meta.get("language") or "")
    engine_used = f"faster-whisper ({whisper_model})"

    if audio_ready:
        from faster_whisper import WhisperModel

        model = WhisperModel(whisper_model, device="cpu", compute_type="int8")
        segments_iter, info = model.transcribe(str(audio_out), beam_size=1, vad_filter=True)
        lang_detected = str(getattr(info, "language", "") or lang_detected)
        for seg in segments_iter:
            txt = (seg.text or "").strip()
            if txt:
                segments.append(
                    ReferenceTranscriptSegment(
                        start_s=round(float(seg.start), 2),
                        end_s=round(float(seg.end), 2),
                        text=txt,
                    )
                )
                texts.append(txt)
    else:
        # Fallback limpo: legendas timestamped via yt-dlp --write-auto-sub --skip-download
        sub_prefix = work_dir / f"{video_id}_sub"
        subprocess.run(
            [
                "yt-dlp",
                "--no-playlist",
                "--no-warnings",
                "--skip-download",
                "--write-sub",
                "--write-auto-sub",
                "--sub-lang",
                "pt,pt-BR,en",
                "--sub-format",
                "vtt",
                "-o",
                str(sub_prefix),
                url,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        vtt_files = sorted(work_dir.glob(f"{video_id}_sub*.vtt"))
        if not vtt_files:
            raise RuntimeError("Não foi possível obter áudio nem legendas VTT da referência via yt-dlp.")
        engine_used = f"yt-dlp-vtt ({vtt_files[0].name})"
        vtt_text = vtt_files[0].read_text(encoding="utf-8", errors="ignore")
        ts_re = re.compile(r"(\d{2}):(\d{2}):(\d{2}\.\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}\.\d{3})")
        lines = vtt_text.splitlines()
        idx = 0
        last_line = ""
        while idx < len(lines):
            m = ts_re.search(lines[idx])
            if m:
                s = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                e = int(m.group(4)) * 3600 + int(m.group(5)) * 60 + float(m.group(6))
                idx += 1
                buf: list[str] = []
                while idx < len(lines) and lines[idx].strip():
                    cleaned = re.sub(r"<[^>]+>", "", lines[idx]).strip()
                    if cleaned and cleaned != last_line:
                        buf.append(cleaned)
                        last_line = cleaned
                    idx += 1
                joined = " ".join(buf).strip()
                if joined:
                    segments.append(
                        ReferenceTranscriptSegment(start_s=round(s, 2), end_s=round(e, 2), text=joined)
                    )
                    texts.append(joined)
            else:
                idx += 1

    return ReferenceVideo(
        url=str(meta.get("webpage_url") or url),
        video_id=video_id,
        title=str(meta.get("title") or video_id),
        channel=str(meta.get("channel") or meta.get("uploader") or ""),
        duration_s=float(meta.get("duration") or 0.0),
        view_count=int(meta["view_count"]) if meta.get("view_count") is not None else None,
        thumbnail_url=str(meta.get("thumbnail") or ""),
        upload_date=str(meta.get("upload_date") or ""),
        language_detected=lang_detected,
        chapters=chapters,
        transcript_segments=segments,
        transcript_text=" ".join(texts),
        ingested_at=datetime.now(timezone.utc).isoformat(),
        transcription_engine=engine_used,
    )


def _render_packaging_md(pkg: PackagingReport) -> str:
    lines = [
        f"# Packaging — Perfil {pkg.perfil} ({pkg.idioma}) — PORTÃO 1",
        "",
        f"> **Referência:** {pkg.reference_title}",
        f"> **Thumbnail de referência:** {pkg.reference_thumbnail_url or 'N/A'}",
        "> **PORTÃO 1:** Escolha uma opção (`--opcao 1|2|3 --aprovado-portao 1`) para avançar ao Esqueleto.",
        "",
    ]
    for opt in pkg.options:
        chosen = " *(ESCOLHIDA)*" if pkg.selected_option_id == opt.option_id else ""
        lines.extend(
            [
                f"## Opção {opt.option_id}{chosen}",
                f"- **Título:** {opt.title}",
                f"- **Texto da Thumbnail (1–2 palavras):** `{opt.thumbnail_text}`",
                f"- **Promessa:** {opt.promise}",
                f"- **Ângulo:** {opt.angle}",
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def _render_skeleton_md(sk: SkeletonReport) -> str:
    status_pais = (
        "SIM — mecanismo aplicável ao país-alvo"
        if sk.mechanism_exists_in_target_country
        else "NÃO — MECANISMO INEXISTENTE NO PAÍS-ALVO (PIPELINE PARADO)"
    )
    lines = [
        f"# Esqueleto Narrativo — {sk.selected_title} — PORTÃO 2",
        "",
        f"- **Perfil / Idioma:** `{sk.perfil}` / `{sk.idioma}`",
        f"- **Mecanismo em uma frase:** {sk.mechanism_one_sentence}",
        f"- **Aplicabilidade no país-alvo:** {status_pais}",
        f"- **Notas de país:** {sk.country_applicability_notes}",
        f"- **Posição do CTA / Ponte:** `{sk.cta_position_pct:.0f}%` (janela 40–45%)",
        f"- **Duração-alvo:** `{sk.target_total_minutes:.0f} min` (faixa 12–15 min)",
        "",
        "> **PORTÃO 2:** Aprove este esqueleto (`--aprovado-portao 2`) para disparar o Dossiê Enxuto.",
        "",
        "## Estrutura de Capítulos e Beats",
        "",
    ]
    for ch in sk.chapters:
        lines.append(f"### {ch.chapter_id} — {ch.title} (`{ch.kind}`, ~{ch.target_duration_s}s)")
        lines.append("")
        lines.append("| Beat | Camada | Função | Visual Pretendido | Claims | Flags |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for b in ch.beats:
            flags = []
            if b.is_open_loop:
                flags.append("open_loop")
            if b.is_central_question:
                flags.append("central_question")
            if b.black_beat_after:
                flags.append("black_beat_after")
            lines.append(
                f"| `{b.beat_id}` | `{b.camada_narrativa}` | {b.funcao} | `{b.visual_pretendido}` | "
                f"{', '.join(f'`{c}`' for c in b.claim_ids) or '—'} | {', '.join(flags) or '—'} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Claims a Verificar (Dossiê Enxuto — ZERO Wikipedia)",
            "",
            "| Claim ID | Afirmação Alvo | Fonte Primária Exigida | Screenshot? | Beats |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
    )
    for cl in sk.claims_to_verify:
        lines.append(
            f"| `{cl.claim_id}` | {cl.afirmacao_alvo} | {cl.tipo_fonte_primaria} | "
            f"{'Sim' if cl.requires_screenshot else 'Não'} | {', '.join(f'`{b}`' for b in cl.beat_ids)} |"
        )
    lines.append("")
    return "\n".join(lines)


def _render_beat_table_md(rows: list[_BeatTableRow], title: str) -> str:
    lines = [
        f"# Tabela de Beats — {title} — PORTÃO 3",
        "",
        "> **PORTÃO 3:** Aprove esta tabela (`--aprovado-portao 3`) para disparar voz única + captura + render 1080p.",
        "",
        "| Beat | Camada | Claim ID | Fala | Visual Pretendido | Proibido | Texto em Tela | Movimento | Som |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in rows:
        lines.append(
            f"| `{r.beat_id}` | `{r.camada_narrativa}` | `{r.claim_id or '—'}` | {r.fala} | "
            f"`{r.visual_pretendido}` | {r.proibido} | {r.texto_em_tela or '—'} | {r.movimento} | {r.som} |"
        )
    lines.append("")
    return "\n".join(lines)


class LinkToVideoPipeline:
    """Orquestrador das 7 etapas do comando `tiplabs novo <url> --perfil <canal>`."""

    def __init__(
        self,
        *,
        projects_root: Path = Path("projects"),
        output_root: Path = Path("output"),
        llm_client: Optional[StructuredLLMClient] = None,
        source_verifier: Optional[SourceVerifier] = None,
        ingest_fn: Optional[Callable[[str, Path], ReferenceVideo]] = None,
        production_fn: Optional[Callable[[Path, Path], dict[str, Any]]] = None,
    ) -> None:
        load_local_env()
        self.projects_root = projects_root
        self.output_root = output_root
        self._llm = llm_client
        self.source_verifier = source_verifier or SourceVerifier()
        self.ingest_fn = ingest_fn or default_ingest_youtube
        self.production_fn = production_fn

    def _get_llm(self) -> StructuredLLMClient:
        if self._llm is None:
            self._llm = UnifiedLLMClient()
        return self._llm

    # ------------------------------------------------------------------
    # Etapa 1: Ingestão do link
    # ------------------------------------------------------------------
    def stage1_ingest(self, url: str, project_dir: Path, work_dir: Path) -> ReferenceVideo:
        ref_path = project_dir / "referencia.json"
        if ref_path.exists():
            return ReferenceVideo.model_validate_json(ref_path.read_text(encoding="utf-8"))
        ref = self.ingest_fn(url, work_dir)
        project_dir.mkdir(parents=True, exist_ok=True)
        ref_path.write_text(ref.model_dump_json(indent=2), encoding="utf-8")
        return ref

    # ------------------------------------------------------------------
    # Etapa 2: Packaging (PORTÃO 1)
    # ------------------------------------------------------------------
    def stage2_packaging(
        self,
        ref: ReferenceVideo,
        *,
        perfil: PerfilCanal,
        idioma: str,
        project_dir: Path,
        selected_option_id: Optional[int] = None,
    ) -> PackagingReport:
        pkg_json = project_dir / "packaging.json"
        pkg_md = project_dir / "packaging.md"
        if pkg_json.exists():
            pkg = PackagingReport.model_validate_json(pkg_json.read_text(encoding="utf-8"))
            if selected_option_id is not None:
                pkg.selected_option_id = selected_option_id
                pkg_json.write_text(pkg.model_dump_json(indent=2), encoding="utf-8")
                pkg_md.write_text(_render_packaging_md(pkg), encoding="utf-8")
            return pkg

        chapters_txt = "\n".join(f"- {c.title} ({c.start_s:.0f}s-{c.end_s:.0f}s)" for c in ref.chapters) or "(none)"
        system_prompt = (
            "You are a senior YouTube documentary packaging strategist for TipLabs 2.0 (Elementar grammar). "
            "Given a reference viral video's title, thumbnail URL, chapters, and summary, generate EXACTLY 3 original "
            "packaging options adapted to the target channel profile and language. "
            "Rules: NEVER copy sentences from the reference; thumbnail_text must be 1–2 punchy words; "
            "target language must be 100% consistent."
        )
        user_prompt = (
            f"Target profile: {perfil} | Target language: {idioma}\n"
            f"Reference title: {ref.title}\n"
            f"Reference channel: {ref.channel}\n"
            f"Reference duration_s: {ref.duration_s}\n"
            f"Reference thumbnail_url: {ref.thumbnail_url}\n"
            f"Reference chapters:\n{chapters_txt}\n"
            f"Transcript excerpt (for topic understanding ONLY — never copy phrasing):\n"
            f"{ref.transcript_text[:2500]}"
        )
        pkg = self._get_llm().generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=PackagingReport,
            agent_name="packaging_agent",
        )
        pkg.perfil = perfil
        pkg.idioma = idioma
        pkg.reference_title = ref.title
        pkg.reference_thumbnail_url = ref.thumbnail_url
        pkg.selected_option_id = selected_option_id

        pkg_json.write_text(pkg.model_dump_json(indent=2), encoding="utf-8")
        pkg_md.write_text(_render_packaging_md(pkg), encoding="utf-8")
        return pkg

    # ------------------------------------------------------------------
    # Etapa 3: Esqueleto (PORTÃO 2)
    # ------------------------------------------------------------------
    def stage3_skeleton(
        self,
        ref: ReferenceVideo,
        pkg: PackagingReport,
        *,
        project_dir: Path,
    ) -> SkeletonReport:
        sk_json = project_dir / "esqueleto.json"
        sk_md = project_dir / "esqueleto.md"
        if sk_json.exists():
            return SkeletonReport.model_validate_json(sk_json.read_text(encoding="utf-8"))

        opt = next(
            (o for o in pkg.options if o.option_id == (pkg.selected_option_id or 1)),
            pkg.options[0],
        )
        chapters_txt = "\n".join(f"- {c.title} ({c.start_s:.0f}s-{c.end_s:.0f}s)" for c in ref.chapters) or "(none)"

        system_prompt = (
            "You are the Narrative Architect of TipLabs 2.0 (Elementar documentary grammar). "
            "Extract ONLY the structural skeleton from the reference video and transplant the mechanism to the target country/profile. "
            "Mandatory rules:\n"
            "1. State the core mechanism in ONE clear sentence.\n"
            "2. Check honestly if this mechanism exists in the target country (`mechanism_exists_in_target_country`). "
            "If it does NOT exist in the target country, set `mechanism_exists_in_target_country=false` and explain why.\n"
            "3. Structure: Hook (proof ladder: concrete prop/price -> official document -> authority -> paradox -> 2 central questions after black_beat_after) "
            "+ 3 content chapters with narrative sandwich (alternate dado/relato/autoridade/comentario/mecanismo — never 3 of the same layer in a row) "
            "+ CTA/bridge at 40–45% + closing with bridge (12–15 min total).\n"
            "4. List ONLY the specific `claims_to_verify` needed by the beats, requiring PRIMARY sources (regulators like FTC/EC/SEC, official US stores, court filings, annual reports — NEVER Wikipedia).\n"
            "5. NEVER copy any 8+ word phrase from the reference transcript."
        )
        user_prompt = (
            f"Target profile: {pkg.perfil} | Target language: {pkg.idioma}\n"
            f"Approved packaging title: {opt.title}\n"
            f"Thumbnail text: {opt.thumbnail_text} | Promise: {opt.promise}\n"
            f"Reference title: {ref.title} (duration: {ref.duration_s:.0f}s)\n"
            f"Reference chapters:\n{chapters_txt}\n"
            f"Reference transcript (FOR STRUCTURAL ANALYSIS ONLY — NEVER COPY PHRASES):\n"
            f"{ref.transcript_text[:6000]}"
        )
        sk = self._get_llm().generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=SkeletonReport,
            agent_name="skeleton_architect",
        )
        sk.perfil = pkg.perfil
        sk.idioma = pkg.idioma
        sk.selected_title = opt.title

        sk_json.write_text(sk.model_dump_json(indent=2), encoding="utf-8")
        sk_md.write_text(_render_skeleton_md(sk), encoding="utf-8")
        return sk

    # ------------------------------------------------------------------
    # Etapa 4: Dossiê Enxuto (verifica só claims do esqueleto; sem fonte = beat cortado)
    # ------------------------------------------------------------------
    def stage4_lean_dossier(
        self,
        sk: SkeletonReport,
        *,
        project_dir: Path,
    ) -> LeanDossierReport:
        dos_path = project_dir / "dossier.json"
        if dos_path.exists():
            return LeanDossierReport.model_validate_json(dos_path.read_text(encoding="utf-8"))

        verified: list[Claim] = []
        cut: list[CutClaimEntry] = []
        for item in sk.claims_to_verify:
            url = item.suggested_url_or_query.strip()
            if not url.startswith(("http://", "https://", "10.")):
                cut.append(
                    CutClaimEntry(
                        claim_id=item.claim_id,
                        afirmacao_alvo=item.afirmacao_alvo,
                        reason="Sem URL/DOI primário verificável fornecido — beat cortado.",
                        cut_beat_ids=item.beat_ids,
                    )
                )
                continue

            candidate = Claim(
                claim_id=item.claim_id,
                afirmacao=item.afirmacao_alvo,
                fonte=Fonte(nome=item.tipo_fonte_primaria, data="", url_ou_doi=url),
                trecho_literal=item.afirmacao_alvo[:40],
            )
            checked = self.source_verifier.verify_claim(candidate, require_primary_source=True)
            if checked.status_verificacao == "verified":
                verified.append(checked)
            else:
                cut.append(
                    CutClaimEntry(
                        claim_id=item.claim_id,
                        afirmacao_alvo=item.afirmacao_alvo,
                        reason=f"Verificação falhou ({checked.status_verificacao}: {checked.erro_verificacao or 'sem trecho literal'}) — beat cortado.",
                        cut_beat_ids=item.beat_ids,
                    )
                )

        report = LeanDossierReport(
            perfil=sk.perfil,
            idioma=sk.idioma,
            verified_claims=verified,
            cut_claims=cut,
        )
        dos_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        return report

    # ------------------------------------------------------------------
    # Etapa 5: Beat Table completa + Validador strict + anti-cópia 8-gram (PORTÃO 3)
    # ------------------------------------------------------------------
    def stage5_beat_table(
        self,
        ref: ReferenceVideo,
        sk: SkeletonReport,
        dossier: LeanDossierReport,
        *,
        project_dir: Path,
    ) -> tuple[Path, VideoScript]:
        bt_md = project_dir / "tabela_beats.md"
        script_json = project_dir / "script_strict.json"

        verified_summary = json.dumps(
            [c.model_dump(mode="json") for c in dossier.verified_claims],
            indent=2,
            ensure_ascii=False,
        )
        system_prompt = (
            "You are the Scriptwriter of TipLabs 2.0. Write an original 12-15 min documentary beat table "
            "using ONLY verified claims from the dossier. "
            "STRICT RULES: NEVER copy any 9+ word sequence from the reference transcript; "
            "NEVER use N/A, TBD, placeholders, or Wikipedia; alternate sandwich layers; "
            "attribute every named company to its primary document."
        )
        user_prompt = (
            f"Title: {sk.selected_title} | Profile: {sk.perfil} | Language: {sk.idioma}\n"
            f"Mechanism: {sk.mechanism_one_sentence}\n"
            f"Verified claims:\n{verified_summary}\n"
            f"Skeleton chapters:\n{sk.model_dump_json(indent=2)}"
        )
        out = self._get_llm().generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=_BeatTableLLMOutput,
            agent_name="beat_table_writer",
        )

        # Converte em VideoScript para validação anti-cópia (>8 palavras) e regras estruturais
        chapters_map: dict[str, list[Beat]] = {}
        for row in out.beats:
            beat = Beat(
                beat_id=row.beat_id,
                camada_narrativa=row.camada_narrativa,  # type: ignore[arg-type]
                narration_text=row.fala,
                claim_id=row.claim_id,
                empresa_nomeada=row.empresa_nomeada,
                is_open_loop=row.is_open_loop,
                is_central_question=row.is_central_question,
                black_beat_after=row.black_beat_after,
            )
            chapters_map.setdefault(row.chapter_id, []).append(beat)

        script = VideoScript(
            script_id=_slugify(sk.selected_title),
            title=out.title,
            perfil=sk.perfil,
            claims=dossier.verified_claims,
            chapters=[
                Chapter(
                    chapter_id=cid,
                    kind="hook" if idx == 0 else "conteudo",
                    title=cid,
                    beats=blist,
                )
                for idx, (cid, blist) in enumerate(chapters_map.items())
            ],
        )

        # Roda validador com trava anti-cópia de 8 palavras contra a referência
        val = validate_script(
            script,
            strict_render=False,
            reference_transcript=ref.transcript_text,
            max_literal_ngram=8,
        )
        ngram_errors = [e for e in val.errors if e.code == "REFERENCE_NGRAM_COPY_DETECTED"]
        if ngram_errors:
            raise ValueError(
                "Roteiro reprovado na trava anti-cópia (>8 palavras da referência): "
                + "; ".join(e.message for e in ngram_errors)
            )

        bt_md.write_text(_render_beat_table_md(out.beats, out.title), encoding="utf-8")
        script_json.write_text(script.model_dump_json(indent=2), encoding="utf-8")
        return bt_md, script

    # ------------------------------------------------------------------
    # Fluxo unificado com parada nos 3 Portões Humanos
    # ------------------------------------------------------------------
    def run(
        self,
        url: str,
        *,
        perfil_raw: str = "US",
        idioma_arg: Optional[str] = None,
        project_slug: Optional[str] = None,
        selected_option: Optional[int] = None,
        approved_gate: int = 0,
    ) -> PipelineRunResult:
        perfil = _normalize_perfil(perfil_raw)
        idioma = _default_idioma(perfil, idioma_arg)

        # Slug determinístico baseado no ID do vídeo ou informado
        m = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})", url)
        slug = project_slug or f"{_slugify(m.group(1) if m else url, 24)}_{perfil.lower()}"
        project_dir = self.projects_root / slug
        work_dir = self.output_root / slug
        project_dir.mkdir(parents=True, exist_ok=True)

        artifacts: dict[str, str] = {}

        # ETAPA 1: Ingestão do link
        ref = self.stage1_ingest(url, project_dir, work_dir)
        artifacts["referencia.json"] = str(project_dir / "referencia.json")

        # ETAPA 2: Packaging -> PORTÃO 1
        pkg = self.stage2_packaging(
            ref,
            perfil=perfil,
            idioma=idioma,
            project_dir=project_dir,
            selected_option_id=selected_option,
        )
        artifacts["packaging.md"] = str(project_dir / "packaging.md")

        if approved_gate < 1 or pkg.selected_option_id is None:
            return PipelineRunResult(
                project_dir=str(project_dir),
                stopped_at="PORTAO_1_PACKAGING",
                message=(
                    f"PORTÃO 1 atingido. Revise '{project_dir / 'packaging.md'}' e rode novamente com "
                    f"`--opcao 1|2|3 --aprovado-portao 1` para gerar o esqueleto."
                ),
                artifacts=artifacts,
            )

        # ETAPA 3: Esqueleto -> PORTÃO 2
        sk = self.stage3_skeleton(ref, pkg, project_dir=project_dir)
        artifacts["esqueleto.md"] = str(project_dir / "esqueleto.md")
        artifacts["esqueleto.json"] = str(project_dir / "esqueleto.json")

        if not sk.mechanism_exists_in_target_country:
            return PipelineRunResult(
                project_dir=str(project_dir),
                stopped_at="MECANISMO_INEXISTENTE_NO_PAIS",
                message=(
                    f"PIPELINE PARADO: mecanismo não existe no país-alvo ({perfil}). "
                    f"Motivo: {sk.country_applicability_notes}"
                ),
                artifacts=artifacts,
            )

        if approved_gate < 2:
            return PipelineRunResult(
                project_dir=str(project_dir),
                stopped_at="PORTAO_2_ESQUELETO",
                message=(
                    f"PORTÃO 2 atingido. Revise '{project_dir / 'esqueleto.md'}' e rode novamente com "
                    f"`--opcao {pkg.selected_option_id} --aprovado-portao 2` para rodar o Dossiê Enxuto e Beat Table."
                ),
                artifacts=artifacts,
            )

        # ETAPA 4: Dossiê Enxuto
        dossier = self.stage4_lean_dossier(sk, project_dir=project_dir)
        artifacts["dossier.json"] = str(project_dir / "dossier.json")

        # ETAPA 5: Beat Table -> PORTÃO 3
        bt_path, _script = self.stage5_beat_table(ref, sk, dossier, project_dir=project_dir)
        artifacts["tabela_beats.md"] = str(bt_path)
        artifacts["script_strict.json"] = str(project_dir / "script_strict.json")

        if approved_gate < 3:
            return PipelineRunResult(
                project_dir=str(project_dir),
                stopped_at="PORTAO_3_BEAT_TABLE",
                message=(
                    f"PORTÃO 3 atingido. Revise '{bt_path}' antes de disparar voz única e render 1080p "
                    f"(`--opcao {pkg.selected_option_id} --aprovado-portao 3`)."
                ),
                artifacts=artifacts,
            )

        # ETAPAS 6 & 7: Produção + Entrega (somente após PORTÃO 3)
        if self.production_fn is None:
            raise RuntimeError(
                "PORTÃO 3 aprovado: configure `production_fn` ou execute o renderizador strict "
                "sobre `script_strict.json` para produzir MP4 1080p + 720p CRF28 + relatorio_entrega.md."
            )
        prod_out = self.production_fn(project_dir, work_dir)
        report_path = project_dir / "relatorio_entrega.md"
        report_path.write_text(
            json.dumps(prod_out, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        artifacts["relatorio_entrega.md"] = str(report_path)
        return PipelineRunResult(
            project_dir=str(project_dir),
            stopped_at="ENTREGUE",
            message="Produção e entrega concluídas após aprovação de todos os 3 portões.",
            artifacts=artifacts,
        )

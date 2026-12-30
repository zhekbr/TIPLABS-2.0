"""Alinhamento palavra por palavra (WhisperX / faster-whisper fallback) e resolução de SFX."""

from __future__ import annotations

import difflib
import re
import unicodedata
from pathlib import Path
from typing import Literal, Optional, Protocol

from services.api.audio.tts_service import probe_duration_ms
from tiplabs.schemas import Beat, VideoScript, WordTimestamp

AlignerBackend = Literal["auto", "whisperx", "faster-whisper", "proportional"]

_WORD_CLEAN_RE = re.compile(r"[^\w]+", re.UNICODE)


def _normalize_token(token: str) -> str:
    nfkd = unicodedata.normalize("NFKD", token.strip().lower())
    without_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return _WORD_CLEAN_RE.sub("", without_accents)


class WordAligner(Protocol):
    """Interface de alinhamento de palavras para timestamps em milissegundos."""

    def align(
        self,
        *,
        audio_path: Path,
        text: str,
        language: str = "en",
    ) -> list[WordTimestamp]: ...


def align_heard_to_script_tokens(
    script_text: str,
    heard_words: list[WordTimestamp],
    duration_ms: int,
) -> list[WordTimestamp]:
    """Ancora os timestamps ouvidos pelo ASR nos tokens EXATOS do roteiro aprovado.

    Garante que a legenda nunca junte/quebre palavras do roteiro ('agrelha', 'exgerente').
    """
    script_tokens = [tok for tok in script_text.strip().split() if tok]
    if not script_tokens:
        return []
    if not heard_words:
        # Interpolação uniforme se o ASR não devolveu palavras
        step = max(1, duration_ms // len(script_tokens))
        return [
            WordTimestamp(
                word=tok,
                start_ms=min(duration_ms - 1, idx * step),
                end_ms=min(duration_ms, (idx + 1) * step),
            )
            for idx, tok in enumerate(script_tokens)
        ]

    norm_script = [_normalize_token(t) for t in script_tokens]
    norm_heard = [_normalize_token(w.word) for w in heard_words]

    matched: list[Optional[tuple[int, int]]] = [None] * len(script_tokens)
    matcher = difflib.SequenceMatcher(None, norm_script, norm_heard, autojunk=False)
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            hw = heard_words[block.b + k]
            matched[block.a + k] = (hw.start_ms, hw.end_ms)

    # Preenche tokens não casados interpolando entre âncoras vizinhas
    result: list[WordTimestamp] = []
    n = len(script_tokens)
    i = 0
    while i < n:
        if matched[i] is not None:
            s_ms, e_ms = matched[i]  # type: ignore[misc]
            result.append(
                WordTimestamp(
                    word=script_tokens[i],
                    start_ms=max(0, min(duration_ms, s_ms)),
                    end_ms=max(0, min(duration_ms, max(s_ms + 1, e_ms))),
                )
            )
            i += 1
        else:
            run_start = i
            while i < n and matched[i] is None:
                i += 1
            run_end = i  # exclusivo

            t_start = result[-1].end_ms if result else 0
            t_end = (
                matched[run_end][0]  # type: ignore[index]
                if run_end < n and matched[run_end] is not None
                else duration_ms
            )
            if t_end <= t_start:
                t_end = min(duration_ms, t_start + (run_end - run_start) * 80)

            span = max(1, t_end - t_start)
            weights = [max(1, len(_normalize_token(script_tokens[j]))) for j in range(run_start, run_end)]
            total_w = sum(weights)
            cursor = float(t_start)
            for idx_offset, w in enumerate(weights):
                tok = script_tokens[run_start + idx_offset]
                seg = (w / total_w) * span
                s_ms = int(round(cursor))
                e_ms = (
                    t_end
                    if idx_offset == len(weights) - 1
                    else max(s_ms + 1, int(round(cursor + seg)))
                )
                result.append(
                    WordTimestamp(
                        word=tok,
                        start_ms=max(0, min(duration_ms, s_ms)),
                        end_ms=max(0, min(duration_ms, max(s_ms + 1, e_ms))),
                    )
                )
                cursor += seg

    return result


class ProportionalAligner:
    """Alinhador determinístico proporcional à duração real do áudio (ideal para MockTTSProvider)."""

    def align(
        self,
        *,
        audio_path: Path,
        text: str,
        language: str = "en",
    ) -> list[WordTimestamp]:
        duration_ms = probe_duration_ms(audio_path)
        words = [w for w in text.strip().split() if w]
        if not words:
            return []

        # Distribui o tempo proporcionalmente ao peso de caracteres de cada palavra
        weights = [max(1, len(_normalize_token(w))) for w in words]
        total_weight = sum(weights)

        # Margem inicial/final sutil de 2% para simular respiração
        pad_ms = min(80, int(duration_ms * 0.02))
        usable_ms = max(len(words), duration_ms - 2 * pad_ms)

        timestamps: list[WordTimestamp] = []
        cursor = float(pad_ms)
        for idx, (word, weight) in enumerate(zip(words, weights)):
            span = (weight / total_weight) * usable_ms
            start_ms = int(round(cursor))
            end_ms = (
                int(round(pad_ms + usable_ms))
                if idx == len(words) - 1
                else max(start_ms + 1, int(round(cursor + span)))
            )
            timestamps.append(
                WordTimestamp(
                    word=word,
                    start_ms=start_ms,
                    end_ms=min(duration_ms, end_ms),
                )
            )
            cursor += span

        return timestamps


class WhisperXAligner:
    """Integra WhisperX com fallback configurável para faster-whisper (word_timestamps=True)
    ou alinhamento proporcional."""

    def __init__(
        self,
        *,
        backend: AlignerBackend = "auto",
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
        allow_proportional_fallback: bool = True,
    ) -> None:
        self.backend = backend
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.allow_proportional_fallback = allow_proportional_fallback
        self._proportional = ProportionalAligner()

    def _align_with_whisperx(
        self, audio_path: Path, language: str
    ) -> list[WordTimestamp]:
        import whisperx  # type: ignore[import-not-found]

        audio = whisperx.load_audio(str(audio_path))
        model = whisperx.load_model(
            self.model_size, self.device, compute_type=self.compute_type
        )
        result = model.transcribe(audio, language=language)
        align_model, metadata = whisperx.load_align_model(
            language_code=result.get("language", language), device=self.device
        )
        aligned = whisperx.align(
            result["segments"], align_model, metadata, audio, self.device
        )

        words: list[WordTimestamp] = []
        for seg in aligned.get("segments", []):
            for item in seg.get("words", []):
                if "start" in item and "end" in item and item.get("word"):
                    words.append(
                        WordTimestamp(
                            word=str(item["word"]).strip(),
                            start_ms=max(0, int(round(float(item["start"]) * 1000))),
                            end_ms=max(0, int(round(float(item["end"]) * 1000))),
                        )
                    )
        return words

    def _align_with_faster_whisper(
        self, audio_path: Path, language: str
    ) -> list[WordTimestamp]:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]

        model = WhisperModel(
            self.model_size, device=self.device, compute_type=self.compute_type
        )
        segments, _ = model.transcribe(
            str(audio_path),
            language=language,
            word_timestamps=True,
        )
        words: list[WordTimestamp] = []
        for seg in segments:
            for w in seg.words or []:
                token = str(w.word).strip()
                if token:
                    words.append(
                        WordTimestamp(
                            word=token,
                            start_ms=max(0, int(round(float(w.start) * 1000))),
                            end_ms=max(0, int(round(float(w.end) * 1000))),
                        )
                    )
        return words

    def align(
        self,
        *,
        audio_path: Path,
        text: str,
        language: str = "en",
    ) -> list[WordTimestamp]:
        duration_ms = probe_duration_ms(audio_path)

        if self.backend == "proportional":
            return self._proportional.align(
                audio_path=audio_path, text=text, language=language
            )

        if self.backend in ("auto", "whisperx"):
            try:
                words = self._align_with_whisperx(audio_path, language)
                if words:
                    return align_heard_to_script_tokens(text, words, duration_ms)
            except ImportError:
                if self.backend == "whisperx":
                    raise
            except Exception:
                if self.backend == "whisperx":
                    raise

        if self.backend in ("auto", "faster-whisper"):
            try:
                words = self._align_with_faster_whisper(audio_path, language)
                if words:
                    return align_heard_to_script_tokens(text, words, duration_ms)
            except ImportError:
                if self.backend == "faster-whisper" and not self.allow_proportional_fallback:
                    raise
            except Exception:
                if self.backend == "faster-whisper" and not self.allow_proportional_fallback:
                    raise

        if self.allow_proportional_fallback:
            return self._proportional.align(
                audio_path=audio_path, text=text, language=language
            )

        raise RuntimeError(
            "Nenhum backend de alinhamento (whisperx ou faster-whisper) disponível."
        )


def resolve_sfx_triggers(beat: Beat) -> int:
    """Resolve `sfx.trigger_ms` automaticamente quando `sfx.anchor_word` está definido.

    Retorna a quantidade de SFX resolvidos via `word_timestamps`.
    """
    if not beat.audio.sfx or not beat.audio.word_timestamps:
        return 0

    resolved_count = 0
    normalized_words = [
        (_normalize_token(wt.word), wt.start_ms) for wt in beat.audio.word_timestamps
    ]

    for sfx in beat.audio.sfx:
        if not sfx.anchor_word or not sfx.anchor_word.strip():
            continue
        target = _normalize_token(sfx.anchor_word)
        if not target:
            continue

        # 1. Busca exata por token normalizado
        matched_ms: Optional[int] = None
        for norm_word, start_ms in normalized_words:
            if norm_word == target:
                matched_ms = start_ms
                break

        # 2. Fallback por substring (ex: plural ou prefixo)
        if matched_ms is None:
            for norm_word, start_ms in normalized_words:
                if target in norm_word or norm_word in target:
                    matched_ms = start_ms
                    break

        if matched_ms is not None:
            sfx.trigger_ms = matched_ms
            resolved_count += 1

    return resolved_count


def align_beat(
    beat: Beat,
    audio_path: Path,
    aligner: WordAligner,
    *,
    language: str = "en",
) -> Beat:
    """Atualiza audio_url, duration_ms, word_timestamps e resolve trigger_ms de SFX do beat."""
    duration_ms = probe_duration_ms(audio_path)
    beat.audio.audio_url = str(audio_path)
    beat.audio.duration_ms = duration_ms
    beat.audio.word_timestamps = aligner.align(
        audio_path=audio_path,
        text=beat.narration_text,
        language=language,
    )
    resolve_sfx_triggers(beat)
    return beat


def align_script(
    script: VideoScript,
    audio_dir: Path,
    aligner: WordAligner,
    *,
    language: Optional[str] = None,
) -> VideoScript:
    """Alinha todos os beats do VideoScript a partir dos áudios sintetizados."""
    lang = language or ("pt" if script.perfil == "BR" else "en")
    for chapter in script.chapters:
        for beat in chapter.beats:
            audio_path = Path(beat.audio.audio_url) if beat.audio.audio_url else audio_dir / f"{beat.beat_id}.wav"
            if not audio_path.exists():
                # Tenta localizar por beat_id no diretório informado
                candidates = list(audio_dir.glob(f"{beat.beat_id}.*"))
                if not candidates:
                    raise FileNotFoundError(
                        f"Áudio do beat '{beat.beat_id}' não encontrado em '{audio_dir}'."
                    )
                audio_path = candidates[0]
            align_beat(beat, audio_path, aligner, language=lang)
    return script

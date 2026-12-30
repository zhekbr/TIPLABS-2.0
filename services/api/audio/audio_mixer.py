"""Motor de Mixagem & Sound Design via FFmpeg (PRD v2.1 — Seção 5)."""

from __future__ import annotations

import json
import math
import re
import struct
import subprocess
import wave
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from services.api.audio.tts_service import probe_duration_ms
from tiplabs.schemas import VideoScript


class AudioMixerError(RuntimeError):
    """Erro durante a mixagem ou normalização via FFmpeg."""


class TimelineBeatEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat_id: str
    chapter_id: str
    music_mood: str = ""
    start_ms: int = Field(..., ge=0)
    end_ms: int = Field(..., ge=0)
    duration_ms: int = Field(..., ge=0)
    black_beat_after: bool = False
    black_beat_silence_ms: int = Field(default=0, ge=0)
    is_open_loop: bool = False
    audio_path: str


class TimelineMusicSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chapter_id: str
    music_mood: str
    file: str
    start_ms: int = Field(..., ge=0)
    end_ms: int = Field(..., ge=0)


class TimelineRiserEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat_id: str
    file: str
    start_ms: int = Field(..., ge=0)
    duration_ms: int = Field(..., ge=0)


class TimelineSfxEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat_id: str
    file: str
    absolute_ms: int = Field(..., ge=0)
    volume: float = Field(..., ge=0.0, le=1.0)


class TimelineAudioManifest(BaseModel):
    """Manifesto completo de timestamps absolutos da timeline master (`timeline_audio_manifest.json`)."""

    model_config = ConfigDict(extra="forbid")

    script_id: str
    master_audio_path: str
    total_duration_ms: int = Field(..., ge=0)
    target_lufs: float = -14.0
    measured_lufs: Optional[float] = None
    music_present: bool = False
    music_ducking_db: Optional[float] = None
    warnings: list[str] = Field(default_factory=list)
    black_beat_windows_ms: list[tuple[int, int]] = Field(default_factory=list)
    beats: list[TimelineBeatEntry] = Field(default_factory=list)
    music_segments: list[TimelineMusicSegment] = Field(default_factory=list)
    risers: list[TimelineRiserEntry] = Field(default_factory=list)
    sfx_events: list[TimelineSfxEntry] = Field(default_factory=list)


_LOUDNORM_JSON_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)


def _run_ffmpeg(args: list[str], context: str) -> subprocess.CompletedProcess[str]:
    cmd = ["ffmpeg", "-y", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise AudioMixerError(
            f"FFmpeg falhou em '{context}' (exit {proc.returncode}): {proc.stderr[-800:]}"
        )
    return proc


def _rms_dbfs(wav_path: Path, start_ms: int, end_ms: int) -> Optional[float]:
    if not wav_path.exists() or end_ms <= start_ms:
        return None
    try:
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            total_frames = wf.getnframes()
            s_frame = max(0, min(total_frames - 1, int((start_ms / 1000.0) * sr)))
            n_frames = max(1, min(total_frames - s_frame, int(((end_ms - start_ms) / 1000.0) * sr)))
            wf.setpos(s_frame)
            raw = wf.readframes(n_frames)
            samples = struct.unpack(f"<{len(raw) // 2}h", raw)
            if not samples:
                return None
            mean_sq = sum(s * s for s in samples) / len(samples)
            rms = math.sqrt(mean_sq) / 32768.0
            return round(20.0 * math.log10(max(rms, 1e-9)), 2)
    except Exception:
        return None


def _measure_music_ducking_db(
    ducked_music_wav: Path,
    *,
    voice_window_ms: tuple[int, int],
    reference_music_path: Path,
) -> Optional[float]:
    """Retorna a redução em dB (valor positivo) da música sob a voz em relação à trilha original."""
    if reference_music_path.suffix.lower() != ".wav":
        return None
    ref_db = _rms_dbfs(reference_music_path, 200, 1200)
    ducked_db = _rms_dbfs(ducked_music_wav, voice_window_ms[0], voice_window_ms[1])
    if ref_db is None or ducked_db is None:
        return None
    return round(ref_db - ducked_db, 2)


def measure_integrated_lufs(audio_path: Path) -> Optional[float]:
    """Mede o loudness integrado (LUFS) via filtro EBU R128 loudnorm do FFmpeg."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(audio_path),
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    match = _LOUDNORM_JSON_RE.search(proc.stderr)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
        val = float(data["input_i"])
        return val if val > -99.0 else None
    except Exception:
        return None


class AudioMixer:
    """Mixagem completa em 3 camadas (Voz + Música com auto-ducking/black beat + Riser/SFX)
    com normalização final em -14 LUFS via FFmpeg."""

    def __init__(
        self,
        *,
        music_dir: Path = Path("assets/music"),
        sfx_dir: Path = Path("assets/sfx"),
        beat_gap_ms: int = 180,
        black_beat_silence_ms: int = 800,
        riser_duration_ms: int = 2000,
        target_lufs: float = -14.0,
        sample_rate: int = 44100,
    ) -> None:
        if not (600 <= black_beat_silence_ms <= 1000):
            raise ValueError("black_beat_silence_ms deve ficar entre 600ms e 1000ms (0.6s–1.0s).")
        self.music_dir = music_dir
        self.sfx_dir = sfx_dir
        self.beat_gap_ms = beat_gap_ms
        self.black_beat_silence_ms = black_beat_silence_ms
        self.riser_duration_ms = riser_duration_ms
        self.target_lufs = target_lufs
        self.sample_rate = sample_rate

    def _resolve_music_file(self, music_mood: str) -> Optional[Path]:
        candidates = []
        if music_mood.strip():
            candidates.extend(
                [
                    self.music_dir / f"{music_mood}.wav",
                    self.music_dir / f"{music_mood}.mp3",
                ]
            )
        candidates.extend(
            [
                self.music_dir / "default.wav",
                self.music_dir / "default.mp3",
            ]
        )
        for path in candidates:
            if path.exists():
                return path
        return None

    def _resolve_sfx_file(self, filename: str) -> Optional[Path]:
        if not filename.strip():
            return None
        direct = Path(filename)
        if direct.exists():
            return direct
        in_sfx = self.sfx_dir / filename
        if in_sfx.exists():
            return in_sfx
        return None

    def _resolve_riser_file(self) -> Optional[Path]:
        for path in (
            self.sfx_dir / "riser.wav",
            self.sfx_dir / "riser.mp3",
            self.music_dir / "riser.wav",
        ):
            if path.exists():
                return path
        return None

    def _build_voice_track(
        self,
        beat_entries: list[TimelineBeatEntry],
        output_path: Path,
    ) -> None:
        inputs: list[str] = []
        filter_parts: list[str] = []
        concat_labels: list[str] = []

        for idx, entry in enumerate(beat_entries):
            inputs.extend(["-i", entry.audio_path])
            lbl = f"v{idx}"
            filter_parts.append(
                f"[{idx}:a]aresample={self.sample_rate},"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo[{lbl}]"
            )
            concat_labels.append(f"[{lbl}]")

            gap_ms = (
                entry.black_beat_silence_ms
                if entry.black_beat_after
                else (self.beat_gap_ms if idx < len(beat_entries) - 1 else 0)
            )
            if gap_ms > 0:
                sil_lbl = f"sil{idx}"
                filter_parts.append(
                    f"anullsrc=r={self.sample_rate}:cl=stereo,"
                    f"atrim=0:{gap_ms / 1000.0:.4f},"
                    f"aformat=sample_fmts=fltp:channel_layouts=stereo[{sil_lbl}]"
                )
                concat_labels.append(f"[{sil_lbl}]")

        concat_str = "".join(concat_labels)
        filter_parts.append(f"{concat_str}concat=n={len(concat_labels)}:v=0:a=1[voice_out]")

        _run_ffmpeg(
            [
                "-v",
                "error",
                *inputs,
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[voice_out]",
                "-c:a",
                "pcm_s16le",
                str(output_path),
            ],
            context="build_voice_track",
        )

    def _build_music_track(
        self,
        music_segments: list[TimelineMusicSegment],
        black_beat_windows_ms: list[tuple[int, int]],
        voice_track_path: Path,
        total_duration_ms: int,
        output_path: Path,
    ) -> bool:
        """Constrói trilha musical contínua por capítulo, com corte seco no black_beat
        e auto-ducking (-20 dB sob a voz). Retorna False se nenhum arquivo de música existir."""
        if not music_segments:
            return False

        inputs: list[str] = ["-i", str(voice_track_path)]
        filter_parts: list[str] = []
        seg_labels: list[str] = []
        input_idx = 1

        # Preenche eventuais lacunas e cada capítulo na ordem
        cursor_ms = 0
        for seg_idx, seg in enumerate(music_segments):
            if seg.start_ms > cursor_ms:
                gap_s = (seg.start_ms - cursor_ms) / 1000.0
                gap_lbl = f"mgap{seg_idx}"
                filter_parts.append(
                    f"anullsrc=r={self.sample_rate}:cl=stereo,atrim=0:{gap_s:.4f}[{gap_lbl}]"
                )
                seg_labels.append(f"[{gap_lbl}]")

            dur_s = max(0.05, (seg.end_ms - seg.start_ms) / 1000.0)
            fade_s = min(0.25, dur_s / 4.0)
            fade_out_start = max(0.0, dur_s - fade_s)

            inputs.extend(["-stream_loop", "-1", "-i", seg.file])
            mlbl = f"m{seg_idx}"
            filter_parts.append(
                f"[{input_idx}:a]aresample={self.sample_rate},"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"atrim=0:{dur_s:.4f},asetpts=PTS-STARTPTS,"
                f"afade=t=in:st=0:d={fade_s:.3f},"
                f"afade=t=out:st={fade_out_start:.3f}:d={fade_s:.3f}[{mlbl}]"
            )
            seg_labels.append(f"[{mlbl}]")
            input_idx += 1
            cursor_ms = seg.end_ms

        if cursor_ms < total_duration_ms:
            tail_s = (total_duration_ms - cursor_ms) / 1000.0
            filter_parts.append(
                f"anullsrc=r={self.sample_rate}:cl=stereo,atrim=0:{tail_s:.4f}[mtail]"
            )
            seg_labels.append("[mtail]")

        filter_parts.append(
            f"{''.join(seg_labels)}concat=n={len(seg_labels)}:v=0:a=1[music_raw]"
        )

        # Auto-ducking (-14 a -20 dB sob a voz via sidechaincompress) com cama audível nas transições
        filter_parts.append(
            f"[0:a]aresample={self.sample_rate},"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo[voice_sc]"
        )
        filter_parts.append(
            "[music_raw]volume=-6dB[music_lvl];"
            "[music_lvl][voice_sc]sidechaincompress="
            "threshold=0.012:ratio=12:attack=25:release=280:level_sc=1:makeup=1[music_ducked]"
        )

        # Corte seco total (volume=0) durante todas as janelas de black_beat_after
        current_label = "music_ducked"
        for bb_idx, (bb_start_ms, bb_end_ms) in enumerate(black_beat_windows_ms):
            next_label = f"music_bb{bb_idx}"
            s0 = bb_start_ms / 1000.0
            s1 = bb_end_ms / 1000.0
            filter_parts.append(
                f"[{current_label}]volume=0:enable='between(t,{s0:.4f},{s1:.4f})'[{next_label}]"
            )
            current_label = next_label

        _run_ffmpeg(
            [
                "-v",
                "error",
                *inputs,
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                f"[{current_label}]",
                "-c:a",
                "pcm_s16le",
                str(output_path),
            ],
            context="build_music_track",
        )
        return True

    def mix(
        self,
        script: VideoScript,
        output_dir: Path,
    ) -> TimelineAudioManifest:
        """Executa a mixagem completa gerando `master_audio.wav` e `timeline_audio_manifest.json`."""
        output_dir.mkdir(parents=True, exist_ok=True)
        work_dir = output_dir / "_mix_work"
        work_dir.mkdir(parents=True, exist_ok=True)

        # 1. Calcula timeline absoluta de beats, capítulos, black beats, risers e SFX
        beat_entries: list[TimelineBeatEntry] = []
        music_segments: list[TimelineMusicSegment] = []
        risers: list[TimelineRiserEntry] = []
        sfx_events: list[TimelineSfxEntry] = []
        black_beat_windows_ms: list[tuple[int, int]] = []

        flat_beats = [
            (chapter, beat)
            for chapter in script.chapters
            for beat in chapter.beats
        ]
        if not flat_beats:
            raise AudioMixerError("VideoScript não possui beats para mixar.")

        riser_file = self._resolve_riser_file()
        cursor_ms = 0
        chapter_bounds: dict[str, tuple[int, int, str]] = {}

        for idx, (chapter, beat) in enumerate(flat_beats):
            audio_path = Path(beat.audio.audio_url)
            if not audio_path.exists():
                raise AudioMixerError(
                    f"Arquivo de áudio do beat '{beat.beat_id}' não encontrado: '{audio_path}'."
                )

            duration_ms = probe_duration_ms(audio_path)
            start_ms = cursor_ms
            end_ms = start_ms + duration_ms

            bb_silence_ms = self.black_beat_silence_ms if beat.black_beat_after else 0
            if beat.black_beat_after:
                black_beat_windows_ms.append((end_ms, end_ms + bb_silence_ms))

            entry = TimelineBeatEntry(
                beat_id=beat.beat_id,
                chapter_id=chapter.chapter_id,
                music_mood=chapter.music_mood,
                start_ms=start_ms,
                end_ms=end_ms,
                duration_ms=duration_ms,
                black_beat_after=beat.black_beat_after,
                black_beat_silence_ms=bb_silence_ms,
                is_open_loop=beat.is_open_loop,
                audio_path=str(audio_path),
            )
            beat_entries.append(entry)

            # Tension Riser de até 2s no final de todo beat com is_open_loop=True
            # (sem invadir o beat anterior nem janelas de black beat)
            if beat.is_open_loop and riser_file is not None:
                riser_start = max(start_ms, end_ms - self.riser_duration_ms)
                risers.append(
                    TimelineRiserEntry(
                        beat_id=beat.beat_id,
                        file=str(riser_file),
                        start_ms=riser_start,
                        duration_ms=end_ms - riser_start,
                    )
                )

            # SFX posicionados no timestamp absoluto
            for sfx in beat.audio.sfx:
                sfx_path = self._resolve_sfx_file(sfx.file)
                if sfx_path is not None:
                    sfx_events.append(
                        TimelineSfxEntry(
                            beat_id=beat.beat_id,
                            file=str(sfx_path),
                            absolute_ms=start_ms + sfx.trigger_ms,
                            volume=sfx.volume,
                        )
                    )

            gap_ms = (
                bb_silence_ms
                if beat.black_beat_after
                else (self.beat_gap_ms if idx < len(flat_beats) - 1 else 0)
            )
            cursor_ms = end_ms + gap_ms

            if chapter.chapter_id not in chapter_bounds:
                chapter_bounds[chapter.chapter_id] = (start_ms, cursor_ms, chapter.music_mood)
            else:
                ch_start, _, ch_mood = chapter_bounds[chapter.chapter_id]
                chapter_bounds[chapter.chapter_id] = (ch_start, cursor_ms, ch_mood)

        total_duration_ms = cursor_ms

        for ch_id, (ch_start, ch_end, ch_mood) in chapter_bounds.items():
            music_file = self._resolve_music_file(ch_mood)
            if music_file is not None:
                music_segments.append(
                    TimelineMusicSegment(
                        chapter_id=ch_id,
                        music_mood=ch_mood,
                        file=str(music_file),
                        start_ms=ch_start,
                        end_ms=ch_end,
                    )
                )

        # 2. Gera trilha contínua de voz
        voice_track_path = work_dir / "voice_track.wav"
        self._build_voice_track(beat_entries, voice_track_path)

        # 3. Gera trilha musical ducked + black beat cuts (se houver música)
        music_track_path = work_dir / "music_track.wav"
        has_music = self._build_music_track(
            music_segments=music_segments,
            black_beat_windows_ms=black_beat_windows_ms,
            voice_track_path=voice_track_path,
            total_duration_ms=total_duration_ms,
            output_path=music_track_path,
        )

        # 4. Combina voz + música + risers + SFX e aplica loudnorm (-14 LUFS)
        master_path = output_dir / "master_audio.wav"
        mix_inputs: list[str] = ["-i", str(voice_track_path)]
        mix_filters: list[str] = [
            f"[0:a]aresample={self.sample_rate},"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo[mix0]"
        ]
        mix_labels: list[str] = ["[mix0]"]
        idx_counter = 1

        if has_music:
            mix_inputs.extend(["-i", str(music_track_path)])
            mix_filters.append(
                f"[{idx_counter}:a]aresample={self.sample_rate},"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo[mix{idx_counter}]"
            )
            mix_labels.append(f"[mix{idx_counter}]")
            idx_counter += 1

        for riser in risers:
            mix_inputs.extend(["-i", riser.file])
            dur_s = riser.duration_ms / 1000.0
            mix_filters.append(
                f"[{idx_counter}:a]aresample={self.sample_rate},"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"atrim=0:{dur_s:.4f},volume=0.65,"
                f"adelay={riser.start_ms}|{riser.start_ms}[mix{idx_counter}]"
            )
            mix_labels.append(f"[mix{idx_counter}]")
            idx_counter += 1

        for sfx_entry in sfx_events:
            mix_inputs.extend(["-i", sfx_entry.file])
            mix_filters.append(
                f"[{idx_counter}:a]aresample={self.sample_rate},"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"volume={sfx_entry.volume:.3f},"
                f"adelay={sfx_entry.absolute_ms}|{sfx_entry.absolute_ms}[mix{idx_counter}]"
            )
            mix_labels.append(f"[mix{idx_counter}]")
            idx_counter += 1

        if len(mix_labels) == 1:
            mix_filters.append(
                f"{mix_labels[0]}loudnorm=I={self.target_lufs}:TP=-1.5:LRA=11[master_out]"
            )
        else:
            mix_filters.append(
                f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:"
                f"duration=first:dropout_transition=0:normalize=0,"
                f"loudnorm=I={self.target_lufs}:TP=-1.5:LRA=11[master_out]"
            )

        _run_ffmpeg(
            [
                "-v",
                "error",
                *mix_inputs,
                "-filter_complex",
                ";".join(mix_filters),
                "-map",
                "[master_out]",
                "-ar",
                str(self.sample_rate),
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(master_path),
            ],
            context="final_mix_and_loudnorm",
        )

        measured_lufs = measure_integrated_lufs(master_path)
        actual_duration_ms = probe_duration_ms(master_path)
        mix_warnings: list[str] = []
        music_ducking_db: Optional[float] = None

        if not has_music:
            mix_warnings.append(
                f"Sem trilha musical encontrada em '{self.music_dir}' para os capítulos do roteiro "
                "(aviso explícito: não usar silêncio disfarçado em produção)."
            )
        elif music_track_path.exists() and beat_entries:
            # Mede atenuação real (ducking) comparando RMS sob voz com RMS base (-6 dB da música)
            music_ducking_db = _measure_music_ducking_db(
                music_track_path,
                voice_window_ms=(beat_entries[0].start_ms + 150, beat_entries[0].end_ms - 150),
                reference_music_path=Path(music_segments[0].file),
            )

        manifest = TimelineAudioManifest(
            script_id=script.script_id,
            master_audio_path=str(master_path),
            total_duration_ms=actual_duration_ms,
            target_lufs=self.target_lufs,
            measured_lufs=measured_lufs,
            music_present=has_music,
            music_ducking_db=music_ducking_db,
            warnings=mix_warnings,
            black_beat_windows_ms=black_beat_windows_ms,
            beats=beat_entries,
            music_segments=music_segments,
            risers=risers,
            sfx_events=sfx_events,
        )

        manifest_path = output_dir / "timeline_audio_manifest.json"
        manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
        return manifest

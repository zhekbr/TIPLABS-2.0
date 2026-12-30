"""Serviço de TTS por Beat com ElevenLabs API e MockTTSProvider via FFmpeg."""

from __future__ import annotations

import importlib.util
import os
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Literal, Optional

import httpx
from pydantic import BaseModel, ConfigDict, Field

from tiplabs.schemas import Beat, VideoScript, VoiceDirection

TTSProviderKind = Literal["local", "elevenlabs", "mock"]

LOCAL_VOICE_DEFAULT_US = "omnivoice:The Documentarian"
LOCAL_VOICE_DEFAULT_BR = "omnivoice:community_pt_br_lucas"

# Mapeamento de voice_direction -> ajustes de estilo/prosódia para motores locais
# Cadência +10–15% mais ágil no rate nativo do TTS (sem time-stretch destrutivo no Kokoro)
LOCAL_VOICE_DIRECTION_STYLE: dict[VoiceDirection, dict[str, Any]] = {
    "curious": {
        "style_hint": "curious, inquisitive documentary tone, brisk engaged pacing",
        "velocidade": 1.12,
    },
    "ironic_emphasis": {
        "style_hint": "dry ironic emphasis, deadpan observer tone, crisp delivery",
        "velocidade": 1.10,
    },
    "tense": {
        "style_hint": "tense, suspenseful investigative tone, taut rhythmic delivery",
        "velocidade": 1.12,
    },
    "calm_explanatory": {
        "style_hint": "calm, clear explanatory narrator tone, fluent documentary pace",
        "velocidade": 1.11,
    },
}

_LOCAL_SUPPORTED_PREFIXES = ("omnivoice", "kokoro", "qwen", "qwen_design")


class TTSServiceError(RuntimeError):
    """Erro na síntese ou medição de áudio TTS."""


class VoiceSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stability: float = Field(..., ge=0.0, le=1.0)
    similarity_boost: float = Field(..., ge=0.0, le=1.0)
    style: float = Field(..., ge=0.0, le=1.0)
    use_speaker_boost: bool = True


# Mapeamento de prosódia por direção emocional (PRD Seção 5)
VOICE_DIRECTION_SETTINGS: dict[VoiceDirection, VoiceSettings] = {
    "curious": VoiceSettings(stability=0.45, similarity_boost=0.80, style=0.35),
    "ironic_emphasis": VoiceSettings(stability=0.35, similarity_boost=0.82, style=0.55),
    "tense": VoiceSettings(stability=0.30, similarity_boost=0.85, style=0.65),
    "calm_explanatory": VoiceSettings(stability=0.70, similarity_boost=0.78, style=0.15),
}

# Frequências distintas no MockTTSProvider para cada direção emocional (útil em testes)
_MOCK_FREQUENCIES_HZ: dict[VoiceDirection, int] = {
    "curious": 330,
    "ironic_emphasis": 392,
    "tense": 262,
    "calm_explanatory": 294,
}


class TTSResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat_id: str
    audio_path: str
    duration_ms: int = Field(..., ge=0)
    voice_direction: VoiceDirection
    provider: str


def probe_duration_ms(audio_path: Path) -> int:
    """Mede a duração exata de um arquivo de áudio em milissegundos usando ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise TTSServiceError(
            f"Falha ao medir duração via ffprobe em '{audio_path}': {proc.stderr.strip()}"
        )
    seconds = float(proc.stdout.strip())
    return max(1, int(round(seconds * 1000)))


class TTSProvider(ABC):
    """Interface abstrata de provedor TTS por beat."""

    provider_name: str = "base"
    file_extension: str = ".wav"

    @abstractmethod
    def synthesize(
        self,
        *,
        text: str,
        voice_direction: VoiceDirection,
        output_path: Path,
        voice_id: Optional[str] = None,
    ) -> Path:
        """Gera o arquivo de áudio em `output_path` e retorna o Path gerado."""


class ElevenLabsTTSProvider(TTSProvider):
    """Provedor ElevenLabs API mapeando voice_direction -> stability/similarity_boost/style."""

    provider_name = "elevenlabs"
    file_extension = ".mp3"

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        default_voice_id: Optional[str] = None,
        model_id: str = "eleven_multilingual_v2",
        timeout_s: float = 90.0,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.api_key = api_key or os.getenv("ELEVENLABS_API_KEY", "")
        self.default_voice_id = default_voice_id or os.getenv(
            "ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM"
        )
        self.model_id = model_id
        self.timeout_s = timeout_s
        self._http_client = http_client

    def synthesize(
        self,
        *,
        text: str,
        voice_direction: VoiceDirection,
        output_path: Path,
        voice_id: Optional[str] = None,
    ) -> Path:
        if not self.api_key:
            raise TTSServiceError(
                "ELEVENLABS_API_KEY não configurada para ElevenLabsTTSProvider."
            )

        target_voice = voice_id or self.default_voice_id
        settings = VOICE_DIRECTION_SETTINGS[voice_direction]
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{target_voice}"
        headers = {
            "xi-api-key": self.api_key,
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
        }
        payload = {
            "text": text,
            "model_id": self.model_id,
            "voice_settings": settings.model_dump(),
        }

        if self._http_client is not None:
            resp = self._http_client.post(url, json=payload, headers=headers)
        else:
            with httpx.Client(timeout=self.timeout_s) as client:
                resp = client.post(url, json=payload, headers=headers)

        if resp.status_code >= 400:
            raise TTSServiceError(
                f"Erro HTTP {resp.status_code} na ElevenLabs API: {resp.text[:300]}"
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(resp.content)
        return output_path


def _find_voz_local_file(base_path: Optional[Path]) -> Path:
    """Localiza `voz_local.py`: prioriza a cópia standalone em `motores_voz/voz_local.py`
    (que já reutiliza `.venv` e `modelos/` de `TIPLABS1_VOZ_LOCAL_PATH`), com fallback
    para o caminho externo caso a cópia local não exista."""
    repo_root = Path(__file__).resolve().parents[3]
    candidates: list[Path] = [repo_root / "motores_voz" / "voz_local.py"]
    if base_path is not None:
        if base_path.is_file() and base_path.name == "voz_local.py":
            candidates.insert(0, base_path)
        else:
            candidates.extend(
                [
                    base_path / "voz_local.py",
                    base_path / "motores_voz" / "voz_local.py",
                    base_path / "fabrica" / "provedores" / "voz_local.py",
                ]
            )

    for candidate in candidates:
        if candidate.exists():
            return candidate

    raise TTSServiceError(
        "Arquivo 'voz_local.py' não encontrado. Configure TIPLABS1_VOZ_LOCAL_PATH "
        "no .env ou mantenha 'motores_voz/voz_local.py' no diretório do projeto."
    )


def _load_voz_local_module(voz_local_file: Path) -> Any:
    spec = importlib.util.spec_from_file_location("tiplabs_voz_local", str(voz_local_file))
    if spec is None or spec.loader is None:
        raise TTSServiceError(f"Não foi possível carregar o módulo '{voz_local_file}'.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LocalTTSProvider(TTSProvider):
    """Provedor TTS local open-source (OmniVoice, Kokoro, Qwen3-TTS CustomVoice & VoiceDesign).

    Integra `voz_local.py` + `motores_voz/servidor.py` sem precisar de chave ElevenLabs.
    """

    provider_name = "local"
    file_extension = ".wav"

    def __init__(
        self,
        *,
        voz_local_path: Optional[str | Path] = None,
        default_voice_id: Optional[str] = None,
        default_language: str = "pt",
        voz_local_module: Optional[Any] = None,
    ) -> None:
        env_path = os.getenv("TIPLABS1_VOZ_LOCAL_PATH", "").strip()
        resolved_base = voz_local_path or (env_path if env_path else None)
        self.voz_local_path = Path(resolved_base) if resolved_base else None
        self.default_voice_id = (
            default_voice_id
            or os.getenv("LOCAL_VOICE_ID", "").strip()
            or LOCAL_VOICE_DEFAULT_BR
        )
        self.default_language = default_language
        self._voz_local_module = voz_local_module

    def _get_module(self) -> Any:
        if self._voz_local_module is None:
            voz_file = _find_voz_local_file(self.voz_local_path)
            self._voz_local_module = _load_voz_local_module(voz_file)
        return self._voz_local_module

    @staticmethod
    def parse_voice_code(voice_code: str) -> tuple[str, str]:
        """Valida e separa `<motor>:<spec>` nos 4 prefixos suportados."""
        motor, sep, spec = (voice_code or "").strip().partition(":")
        motor = motor.strip().lower()
        spec = spec.strip()
        if not sep or motor not in _LOCAL_SUPPORTED_PREFIXES or not spec:
            raise TTSServiceError(
                f"LOCAL_VOICE_ID inválido: '{voice_code}'. "
                "Use um dos prefixos: omnivoice:*, kokoro:*, qwen:* ou qwen_design:*."
            )
        return motor, spec

    def build_synthesis_plan(
        self,
        *,
        text: str,
        voice_direction: VoiceDirection,
        voice_id: Optional[str] = None,
        language: Optional[str] = None,
    ) -> dict[str, Any]:
        """Resolve motor, voz base e aplica ajustes de `voice_direction` preservando a mesma voz base."""
        raw_code = (voice_id or self.default_voice_id).strip()
        motor, spec = self.parse_voice_code(raw_code)
        style_cfg = LOCAL_VOICE_DIRECTION_STYLE[voice_direction]
        style_hint = str(style_cfg["style_hint"])
        velocidade = float(style_cfg["velocidade"])

        effective_code = raw_code
        voz_opts: dict[str, Any] = {
            "voz_local": raw_code,
            "idioma": (language or self.default_language).strip().lower()[:2],
            "velocidade": velocidade,
        }

        if motor == "qwen_design":
            # Mantém a descrição base da voz e acopla o ajuste emocional do beat
            effective_code = f"qwen_design:{spec}; {style_hint}"
            voz_opts["voz_local"] = effective_code
            voz_opts["instrucao"] = style_hint
        elif motor == "qwen":
            # Qwen3-TTS CustomVoice aceita `instrucao` preservando o speaker base
            voz_opts["instrucao"] = style_hint
        elif motor == "omnivoice":
            # OmniVoice preserva a mesma voz base (galeria, clonada ou atributos) e recebe instrução/prosódia
            voz_opts["instrucao"] = style_hint
        elif motor == "kokoro":
            # Kokoro mantém o mesmo código de voz e aplica variação sutil de velocidade
            pass

        return {
            "motor": motor,
            "base_voice_id": raw_code,
            "effective_voice_code": effective_code,
            "style_hint": style_hint,
            "velocidade": velocidade,
            "voz_opts": voz_opts,
            "text": text,
        }

    def synthesize(
        self,
        *,
        text: str,
        voice_direction: VoiceDirection,
        output_path: Path,
        voice_id: Optional[str] = None,
    ) -> Path:
        plan = self.build_synthesis_plan(
            text=text,
            voice_direction=voice_direction,
            voice_id=voice_id,
        )
        mod = self._get_module()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            preparada = mod.preparar({"voz_local": plan["effective_voice_code"]})
            mod.narrar(plan["text"], plan["voz_opts"], output_path, preparada)
        except Exception as exc:
            raise TTSServiceError(
                f"Falha no LocalTTSProvider ({plan['motor']} / '{plan['base_voice_id']}'): {exc}"
            ) from exc
        return output_path


def create_tts_provider(
    *,
    provider: Optional[str] = None,
    perfil: Optional[str] = None,
) -> TTSProvider:
    """Factory unificada de TTSProvider.

    Ordem de precedência:
    1. Argumento `provider` ou env `TTS_PROVIDER` / `TIPLABS_TTS_PROVIDER` (`local | elevenlabs | mock`).
    2. Se não definido: `elevenlabs` apenas se `ELEVENLABS_API_KEY` estiver preenchido;
       caso contrário, `local` como padrão (sem precisar de chave ElevenLabs).
    """
    chosen = (
        provider
        or os.getenv("TTS_PROVIDER", "").strip()
        or os.getenv("TIPLABS_TTS_PROVIDER", "").strip()
    ).lower()

    if not chosen:
        chosen = "elevenlabs" if os.getenv("ELEVENLABS_API_KEY", "").strip() else "local"

    if chosen == "mock":
        return MockTTSProvider()
    if chosen == "elevenlabs":
        return ElevenLabsTTSProvider()
    if chosen == "local":
        default_voice = os.getenv("LOCAL_VOICE_ID", "").strip()
        if not default_voice:
            default_voice = (
                LOCAL_VOICE_DEFAULT_US
                if (perfil or "").upper() == "US"
                else LOCAL_VOICE_DEFAULT_BR
            )
        default_lang = "en" if (perfil or "").upper() == "US" else "pt"
        return LocalTTSProvider(
            default_voice_id=default_voice,
            default_language=default_lang,
        )

    raise TTSServiceError(
        f"TTS_PROVIDER desconhecido: '{chosen}'. Valores válidos: local, elevenlabs, mock."
    )


class MockTTSProvider(TTSProvider):
    """Provedor mock para testes: gera WAV senoidal válido via FFmpeg real sem gastar créditos."""

    provider_name = "mock_ffmpeg"
    file_extension = ".wav"

    def __init__(
        self,
        *,
        words_per_second: float = 3.0,
        min_duration_s: float = 1.2,
        fixed_duration_s: Optional[float] = None,
        sample_rate: int = 44100,
    ) -> None:
        self.words_per_second = words_per_second
        self.min_duration_s = min_duration_s
        self.fixed_duration_s = fixed_duration_s
        self.sample_rate = sample_rate

    def _estimate_duration_s(self, text: str) -> float:
        if self.fixed_duration_s is not None:
            return self.fixed_duration_s
        word_count = max(1, len(text.split()))
        return max(self.min_duration_s, round(word_count / self.words_per_second, 2))

    def synthesize(
        self,
        *,
        text: str,
        voice_direction: VoiceDirection,
        output_path: Path,
        voice_id: Optional[str] = None,
    ) -> Path:
        duration_s = self._estimate_duration_s(text)
        freq = _MOCK_FREQUENCIES_HZ[voice_direction]
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Gera onda senoidal a -18 dB em stereo PCM 16-bit válido via FFmpeg
        cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:sample_rate={self.sample_rate}:duration={duration_s}",
            "-af",
            "volume=-18dB",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(output_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise TTSServiceError(
                f"Falha ao gerar áudio mock via FFmpeg: {proc.stderr.strip()}"
            )
        return output_path


def _find_beat(script: VideoScript, beat_id: str) -> Beat:
    for chapter in script.chapters:
        for beat in chapter.beats:
            if beat.beat_id == beat_id:
                return beat
    raise TTSServiceError(f"Beat '{beat_id}' não encontrado no roteiro '{script.script_id}'.")


class TTSService:
    """Orquestra síntese de voz por beat e regeração individual."""

    def __init__(self, provider: TTSProvider) -> None:
        self.provider = provider

    def _beat_output_path(self, output_dir: Path, beat_id: str) -> Path:
        return output_dir / f"{beat_id}{self.provider.file_extension}"

    def synthesize_beat(
        self,
        beat: Beat,
        output_dir: Path,
        *,
        voice_id: Optional[str] = None,
    ) -> TTSResult:
        out_path = self._beat_output_path(output_dir, beat.beat_id)
        self.provider.synthesize(
            text=beat.narration_text,
            voice_direction=beat.voice_direction,
            output_path=out_path,
            voice_id=voice_id,
        )
        duration_ms = probe_duration_ms(out_path)
        beat.audio.audio_url = str(out_path)
        beat.audio.duration_ms = duration_ms
        return TTSResult(
            beat_id=beat.beat_id,
            audio_path=str(out_path),
            duration_ms=duration_ms,
            voice_direction=beat.voice_direction,
            provider=self.provider.provider_name,
        )

    def synthesize_script(
        self,
        script: VideoScript,
        output_dir: Path,
        *,
        voice_id: Optional[str] = None,
    ) -> dict[str, TTSResult]:
        output_dir.mkdir(parents=True, exist_ok=True)
        results: dict[str, TTSResult] = {}
        for chapter in script.chapters:
            for beat in chapter.beats:
                results[beat.beat_id] = self.synthesize_beat(
                    beat, output_dir, voice_id=voice_id
                )
        return results

    def regenerate_beat_audio(
        self,
        script: VideoScript,
        beat_id: str,
        new_voice_direction: VoiceDirection,
        output_dir: Path,
        *,
        voice_id: Optional[str] = None,
    ) -> TTSResult:
        beat = _find_beat(script, beat_id)
        beat.voice_direction = new_voice_direction
        return self.synthesize_beat(beat, output_dir, voice_id=voice_id)

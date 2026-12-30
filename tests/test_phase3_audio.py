"""Testes automatizados da Fase 3 — Motor de Áudio, Alinhamento e Mixagem FFmpeg."""

from __future__ import annotations

import json
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from services.api.audio.audio_mixer import AudioMixer, measure_integrated_lufs
from services.api.audio.tts_service import (
    LOCAL_VOICE_DEFAULT_BR,
    LOCAL_VOICE_DEFAULT_US,
    LOCAL_VOICE_DIRECTION_STYLE,
    VOICE_DIRECTION_SETTINGS,
    ElevenLabsTTSProvider,
    LocalTTSProvider,
    MockTTSProvider,
    TTSService,
    TTSServiceError,
    create_tts_provider,
    probe_duration_ms,
)
from services.api.audio.whisperx_align import (
    ProportionalAligner,
    WhisperXAligner,
    align_script,
)
from services.api.main import (
    app,
    get_audio_mixer,
    get_tts_provider,
    get_word_aligner,
)
from tiplabs.schemas import (
    Beat,
    BeatAudio,
    Chapter,
    Fonte,
    SfxEvent,
    VideoScript,
)


def _create_wav_asset(path: Path, *, freq: int, duration_s: float, volume_db: str = "-14dB") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:sample_rate=44100:duration={duration_s}",
            "-af",
            f"volume={volume_db}",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return path


def _setup_temp_audio_assets(base_dir: Path) -> tuple[Path, Path]:
    music_dir = base_dir / "assets" / "music"
    sfx_dir = base_dir / "assets" / "sfx"
    _create_wav_asset(music_dir / "curious_pulse.wav", freq=220, duration_s=4.0, volume_db="-12dB")
    _create_wav_asset(music_dir / "investigative_minimal.wav", freq=185, duration_s=4.0, volume_db="-12dB")
    _create_wav_asset(sfx_dir / "riser.wav", freq=520, duration_s=2.0, volume_db="-16dB")
    _create_wav_asset(sfx_dir / "price_pop.wav", freq=880, duration_s=0.25, volume_db="-10dB")
    return music_dir, sfx_dir


def _sample_audio_script() -> VideoScript:
    return VideoScript(
        script_id="vid_audio_001",
        title="The $48 White Fish Illusion",
        perfil="US",
        concretude="fisico",
        chapters=[
            Chapter(
                chapter_id="ch_hook",
                kind="hook",
                title="A etiqueta",
                music_mood="curious_pulse",
                beats=[
                    Beat(
                        beat_id="b_001",
                        camada_narrativa="comentario",
                        narration_text="Look at this forty eight dollar snapper label on ice.",
                        voice_direction="curious",
                        black_beat_after=True,
                        audio=BeatAudio(
                            sfx=[
                                SfxEvent(
                                    file="price_pop.wav",
                                    trigger_ms=0,
                                    volume=0.8,
                                    anchor_word="dollar",
                                )
                            ]
                        ),
                    ),
                    Beat(
                        beat_id="b_002",
                        camada_narrativa="dado",
                        narration_text="Thirty three percent of samples failed DNA tests.",
                        voice_direction="tense",
                        is_open_loop=True,
                        fonte=Fonte(
                            nome="Oceana",
                            data="2024-03-15",
                            url_ou_doi="https://oceana.org/report",
                        ),
                    ),
                ],
            ),
            Chapter(
                chapter_id="ch_01",
                kind="conteudo",
                title="O caminho do filé",
                music_mood="investigative_minimal",
                beats=[
                    Beat(
                        beat_id="b_003",
                        camada_narrativa="mecanismo",
                        narration_text="Without skin or bones every white fillet looks identical.",
                        voice_direction="calm_explanatory",
                    ),
                ],
            ),
        ],
    )


def _window_peak_amplitude(wav_path: Path, start_ms: int, end_ms: int) -> int:
    """Lê o pico de amplitude absoluta PCM 16-bit dentro de uma janela [start_ms, end_ms]."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        channels = wf.getnchannels()
        # Aplica margem interna de 80ms para evitar bordas de transição do loudnorm
        inner_start = max(0, start_ms + 80)
        inner_end = max(inner_start + 50, end_ms - 80)
        start_frame = int((inner_start / 1000.0) * sr)
        n_frames = int(((inner_end - inner_start) / 1000.0) * sr)
        wf.setpos(min(start_frame, wf.getnframes() - 1))
        raw = wf.readframes(n_frames)
        samples = struct.unpack(f"<{len(raw) // 2}h", raw)
        return max((abs(s) for s in samples), default=0)


def test_elevenlabs_provider_maps_voice_direction_settings(tmp_path: Path) -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, content=b"ID3-fake-mp3-bytes")

    provider = ElevenLabsTTSProvider(
        api_key="el-test-key",
        default_voice_id="voice_abc",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    out = tmp_path / "b_001.mp3"
    provider.synthesize(
        text="Testing ironic emphasis.",
        voice_direction="ironic_emphasis",
        output_path=out,
    )

    assert out.read_bytes() == b"ID3-fake-mp3-bytes"
    assert "voice_abc" in captured["url"]
    expected = VOICE_DIRECTION_SETTINGS["ironic_emphasis"].model_dump()
    assert captured["body"]["voice_settings"] == expected


def test_tts_align_sfx_resolution_and_full_ffmpeg_mix(tmp_path: Path) -> None:
    """Valida pipeline completo da Fase 3 com MockTTSProvider + FFmpeg real:
    - 1 arquivo por beat + word_timestamps preenchidos
    - resolução automática de sfx.trigger_ms por anchor_word
    - aplicação de black_beat_after (silêncio dramático + corte seco da música)
    - tension riser (2s) no open_loop
    - master_audio.wav válido + normalização em torno de -14 LUFS + manifest JSON.
    """
    music_dir, sfx_dir = _setup_temp_audio_assets(tmp_path)
    script = _sample_audio_script()
    out_dir = tmp_path / "out"
    beats_dir = out_dir / "beats"

    # 1. Síntese TTS com MockTTSProvider (FFmpeg real)
    tts_service = TTSService(MockTTSProvider(fixed_duration_s=1.5))
    tts_results = tts_service.synthesize_script(script, beats_dir)
    assert set(tts_results.keys()) == {"b_001", "b_002", "b_003"}
    for beat_id, res in tts_results.items():
        assert Path(res.audio_path).exists()
        assert 1450 <= res.duration_ms <= 1550

    # 2. Alinhamento de palavras + resolução de trigger_ms ancorado em 'dollar'
    aligner = WhisperXAligner(backend="proportional")
    align_script(script, beats_dir, aligner)

    b1 = script.chapters[0].beats[0]
    assert len(b1.audio.word_timestamps) == len(b1.narration_text.split())
    dollar_wt = next(w for w in b1.audio.word_timestamps if w.word.lower() == "dollar")
    assert b1.audio.sfx[0].trigger_ms == dollar_wt.start_ms
    assert b1.audio.sfx[0].trigger_ms > 0

    # 3. Mixagem FFmpeg + Black Beat + Ducking + Riser + -14 LUFS
    mixer = AudioMixer(
        music_dir=music_dir,
        sfx_dir=sfx_dir,
        black_beat_silence_ms=800,
        target_lufs=-14.0,
    )
    manifest = mixer.mix(script, out_dir)

    master_path = Path(manifest.master_audio_path)
    manifest_path = out_dir / "timeline_audio_manifest.json"
    assert master_path.exists()
    assert manifest_path.exists()

    # Verifica WAV válido via ffprobe e duração total coerente
    # 3 beats * 1500ms + 800ms (black beat após b_001) + 180ms (gap após b_002) ≈ 5480ms
    measured_dur = probe_duration_ms(master_path)
    assert 5200 <= measured_dur <= 5800
    assert manifest.total_duration_ms == measured_dur

    # Verifica black_beat_after registrado e silêncio real na janela do black beat
    assert len(manifest.black_beat_windows_ms) == 1
    bb_start, bb_end = manifest.black_beat_windows_ms[0]
    assert bb_end - bb_start == 800
    # A música foi cortada a seco (volume=0) durante o black beat, logo o pico deve ser ~0
    peak_during_black_beat = _window_peak_amplitude(master_path, bb_start, bb_end)
    assert peak_during_black_beat < 500, f"Esperado silêncio no black beat, obtido pico {peak_during_black_beat}"

    # Verifica riser no beat b_002 (is_open_loop=True) e SFX posicionado na timeline
    assert len(manifest.risers) == 1
    assert manifest.risers[0].beat_id == "b_002"
    assert len(manifest.sfx_events) == 1
    assert manifest.sfx_events[0].absolute_ms == manifest.beats[0].start_ms + b1.audio.sfx[0].trigger_ms

    # Verifica segmentos musicais por capítulo
    assert len(manifest.music_segments) == 2
    assert manifest.music_segments[0].music_mood == "curious_pulse"
    assert manifest.music_segments[1].music_mood == "investigative_minimal"

    # Verifica normalização próxima a -14 LUFS (tolerância ampla para sinal curto/senoidal com black beat)
    lufs = manifest.measured_lufs or measure_integrated_lufs(master_path)
    assert lufs is not None
    assert -18.0 <= lufs <= -11.0


def test_regenerate_single_beat_updates_direction_and_audio(tmp_path: Path) -> None:
    script = _sample_audio_script()
    beats_dir = tmp_path / "beats"
    tts_service = TTSService(MockTTSProvider(fixed_duration_s=1.2))
    tts_service.synthesize_script(script, beats_dir)

    b1_path = beats_dir / "b_001.wav"
    old_bytes = b1_path.read_bytes()

    res = tts_service.regenerate_beat_audio(
        script,
        beat_id="b_001",
        new_voice_direction="tense",
        output_dir=beats_dir,
    )
    assert res.voice_direction == "tense"
    assert script.chapters[0].beats[0].voice_direction == "tense"
    # Como MockTTSProvider usa frequência diferente para 'tense' vs 'curious', o WAV muda
    assert b1_path.read_bytes() != old_bytes


def test_fastapi_audio_synthesize_and_regenerate_endpoints(tmp_path: Path) -> None:
    music_dir, sfx_dir = _setup_temp_audio_assets(tmp_path)
    script = _sample_audio_script()
    out_dir = tmp_path / "api_audio_out"

    app.dependency_overrides[get_tts_provider] = lambda: MockTTSProvider(fixed_duration_s=1.2)
    app.dependency_overrides[get_word_aligner] = lambda: ProportionalAligner()
    app.dependency_overrides[get_audio_mixer] = lambda: AudioMixer(
        music_dir=music_dir, sfx_dir=sfx_dir
    )
    try:
        client = TestClient(app)

        # 1. POST /api/v1/audio/synthesize
        resp = client.post(
            "/api/v1/audio/synthesize",
            json={
                "script": script.model_dump(),
                "output_dir": str(out_dir),
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert Path(data["manifest"]["master_audio_path"]).exists()
        assert len(data["script"]["chapters"][0]["beats"][0]["audio"]["word_timestamps"]) > 0
        assert data["script"]["chapters"][0]["beats"][0]["audio"]["sfx"][0]["trigger_ms"] > 0

        # 2. POST /api/v1/audio/regenerate-beat
        regen_resp = client.post(
            "/api/v1/audio/regenerate-beat",
            json={
                "script": data["script"],
                "beat_id": "b_002",
                "new_voice_direction": "ironic_emphasis",
                "output_dir": str(out_dir / "beats"),
            },
        )
        assert regen_resp.status_code == 200, regen_resp.text
        regen_data = regen_resp.json()
        assert regen_data["beat"]["voice_direction"] == "ironic_emphasis"
        assert regen_data["tts_result"]["beat_id"] == "b_002"
        assert len(regen_data["beat"]["audio"]["word_timestamps"]) > 0
    finally:
        app.dependency_overrides.clear()


def test_local_tts_provider_routes_all_prefixes_and_maps_voice_direction(tmp_path: Path) -> None:
    """Valida roteamento de prefixos (omnivoice:, kokoro:, qwen:, qwen_design:) e voice_direction."""
    calls: list[dict[str, Any]] = []

    class FakeVozLocalModule:
        def preparar(self, voz: dict[str, Any]) -> dict[str, Any]:
            codigo = voz["voz_local"]
            motor = codigo.partition(":")[0]
            return {"codigo": codigo, "motor": motor, "voz": {"raw": codigo}, "ambiente": motor}

        def narrar(self, texto: str, voz: dict[str, Any], saida: Path, preparada: dict[str, Any]) -> None:
            calls.append({"texto": texto, "voz": voz, "preparada": preparada, "saida": saida})
            _create_wav_asset(saida, freq=300, duration_s=0.4)

    provider = LocalTTSProvider(
        default_voice_id="omnivoice:The Documentarian",
        voz_local_module=FakeVozLocalModule(),
    )

    test_cases = [
        ("omnivoice:The Documentarian", "omnivoice", "ironic_emphasis"),
        ("omnivoice:community_pt_br_lucas", "omnivoice", "curious"),
        ("omnivoice:male, middle-aged, low pitch", "omnivoice", "calm_explanatory"),
        ("kokoro:pm_alex", "kokoro", "tense"),
        ("qwen:Ryan", "qwen", "ironic_emphasis"),
        ("qwen_design:voz masculina grave e calma", "qwen_design", "tense"),
    ]

    for idx, (voice_code, expected_motor, direction) in enumerate(test_cases):
        out = tmp_path / f"local_{idx}.wav"
        provider.synthesize(
            text="Teste de motor local.",
            voice_direction=direction,  # type: ignore[arg-type]
            output_path=out,
            voice_id=voice_code,
        )
        assert out.exists()
        last = calls[-1]
        assert last["preparada"]["motor"] == expected_motor
        expected_style = LOCAL_VOICE_DIRECTION_STYLE[direction]  # type: ignore[index]
        assert last["voz"]["velocidade"] == expected_style["velocidade"]

        if expected_motor == "qwen_design":
            # Mantém a descrição base + acrescenta estilo da voice_direction
            assert "voz masculina grave e calma" in last["preparada"]["codigo"]
            assert expected_style["style_hint"] in last["preparada"]["codigo"]
        elif expected_motor in ("qwen", "omnivoice"):
            assert last["voz"]["instrucao"] == expected_style["style_hint"]
            assert last["preparada"]["codigo"] == voice_code

    # Prefixo inválido deve reprovar com erro claro
    with pytest.raises(TTSServiceError, match="LOCAL_VOICE_ID inválido"):
        provider.synthesize(
            text="Teste inválido",
            voice_direction="curious",
            output_path=tmp_path / "bad.wav",
            voice_id="invalid_engine:foo",
        )


def test_local_voz_local_module_bundled_resolves_voices() -> None:
    """Garante que a cópia local `motores_voz/voz_local.py` em TIPLABS 2.0 resolve os 4 prefixos."""
    provider = LocalTTSProvider()
    mod = provider._get_module()

    motor_k, dados_k = mod.resolver("kokoro:pm_alex")
    assert motor_k == "kokoro" and dados_k["codigo"] == "pm_alex"

    motor_q, dados_q = mod.resolver("qwen:Ryan")
    assert motor_q == "qwen" and dados_q["codigo"] == "Ryan"

    motor_qd, dados_qd = mod.resolver("qwen_design:voz masculina grave e calma")
    assert motor_qd == "qwen_design" and "grave" in dados_qd["descricao"]

    motor_oa, dados_oa = mod.resolver("omnivoice:male, middle-aged, low pitch")
    assert motor_oa == "omnivoice" and "low pitch" in dados_oa["atributos"]

    motor_doc, dados_doc = mod.resolver("omnivoice:The Documentarian")
    assert motor_doc == "omnivoice" and dados_doc.get("atributos")

    motor_lucas, dados_lucas = mod.resolver("omnivoice:community_pt_br_lucas")
    assert motor_lucas == "omnivoice" and Path(dados_lucas["referencia"]).exists()


def test_create_tts_provider_defaults_to_local_without_elevenlabs_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Quando ELEVENLABS_API_KEY está vazio, factory seleciona LocalTTSProvider por padrão."""
    monkeypatch.delenv("TTS_PROVIDER", raising=False)
    monkeypatch.delenv("TIPLABS_TTS_PROVIDER", raising=False)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.delenv("LOCAL_VOICE_ID", raising=False)

    prov_br = create_tts_provider(perfil="BR")
    assert isinstance(prov_br, LocalTTSProvider)
    assert prov_br.default_voice_id == LOCAL_VOICE_DEFAULT_BR

    prov_us = create_tts_provider(perfil="US")
    assert isinstance(prov_us, LocalTTSProvider)
    assert prov_us.default_voice_id == LOCAL_VOICE_DEFAULT_US

    # Com ELEVENLABS_API_KEY preenchida e sem TTS_PROVIDER forçado -> ElevenLabs
    monkeypatch.setenv("ELEVENLABS_API_KEY", "el-key-123")
    prov_el = create_tts_provider()
    assert isinstance(prov_el, ElevenLabsTTSProvider)

    # Com TTS_PROVIDER=local explicitamente -> Local mesmo com chave presente
    monkeypatch.setenv("TTS_PROVIDER", "local")
    assert isinstance(create_tts_provider(), LocalTTSProvider)

    # Com TTS_PROVIDER=mock -> MockTTSProvider
    monkeypatch.setenv("TTS_PROVIDER", "mock")
    assert isinstance(create_tts_provider(), MockTTSProvider)

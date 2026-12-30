# TipLabs 2.0 — DNA Elementar (PRD v2.1)

Motor completo de produção documental automatizada com **3 Checkpoints Humanos**, replicando a gramática narrativa, ritmo visual, arquitetura sonora e design system do canal Elementar (perfis `BR` e `US`).

---

## Arquitetura das 7 Fases

| Fase | Módulos | Descrição |
| :--- | :--- | :--- |
| **Fase 1** | `src/tiplabs/`, `src/ts/` | Schemas de `Beat` / `VideoScript` (Pydantic v2 + TypeScript) e Validador determinístico (Sanduíche Narrativo, trava jurídica de empresa nomeada, economia de SFX 4–6s, janela de perguntas centrais). |
| **Fase 2** | `services/api/agents/` | Pipeline de 4 agentes (`Researcher → Architect → Scriptwriter → Director`) via OpenRouter/Gemini Structured Outputs com loop de auto-correção conectado ao `validator.py` (até 3 tentativas). |
| **Fase 3** | `services/api/audio/` | TTS por beat (`ElevenLabsTTSProvider` + `MockTTSProvider`), alinhamento palavra por palavra (`WhisperX` / `faster-whisper`), resolução automática de `sfx.trigger_ms` e mixagem FFmpeg em 3 camadas (Voz + Auto-Ducking -20 dB + Black Beat + Tension Riser 2s + normalização **-14 LUFS**). |
| **Fase 4** | `services/api/media/` | Captura visual precisa: `yt-dlp` priorizando canais jornalísticos/US federais, `PySceneDetect` + *contact sheet* Pillow, `VisionRanker` multimodal (Top 3 clean B-roll em 1080p), `PyMuPDF` 300 DPI com `highlight_boxes[]` multi-linha via OpenAlex/Unpaywall e recorte PNG (`rembg`). |
| **Fase 5** | `apps/remotion-engine/` | Biblioteca visual Remotion (10 componentes + `ElementarDocumentary` + `TestHookComposition`) em 1920x1080 @ 30 fps sincronizada por `timeline_audio_manifest.json`. |
| **Fase 6** | `apps/web/`, `services/api/workers/` | Studio UI Next.js (Briefing + 3 Checkpoints Humanos + `@remotion/player` + seletor Top 3 em 1 clique) e worker assíncrono Celery/Redis com fallback local em background. |
| **Fase 7** | `docker-compose.yml`, `scripts/check_env.py`, `tests/test_e2e_smoke.py` | Infraestrutura Docker, checagem de ambiente e Smoke Test End-to-End (Fases 1 → 5). |

---

## Pré-requisitos e Verificação de Ambiente

1. Python 3.12+, Node.js 22+, `ffmpeg`, `ffprobe` e `yt-dlp` no `PATH`.
2. Verifique o ambiente local:

```bash
python scripts/check_env.py
```

---

## Estrutura de `/assets`

Antes de mixar vídeos de produção, popule as pastas locais de áudio e texturas:

```text
assets/
├── music/      # Trilhas por music_mood: curious_pulse.wav, investigative_minimal.wav, default.wav
├── sfx/        # Efeitos pontuais: price_pop.wav, highlighter.wav, card_in.wav, riser.wav (2s)
└── textures/   # Texturas de grade escura, papel pontilhado e cortiça
```

---

## Instalação Local (Desenvolvimento)

```bash
# 1. Copie as variáveis de ambiente e preencha suas chaves
cp .env.example .env

# 2. Instale dependências Python
pip install -e ".[dev]" pymupdf pillow scenedetect yt-dlp

# 3. Instale dependências do Remotion Engine e Studio UI
cd apps/remotion-engine && npm install
cd ../web && npm install
```

### Subir o Studio localmente (sem Docker)

Terminal 1 — API FastAPI:
```bash
PYTHONPATH=src:. uvicorn services.api.main:app --reload --port 8000
```

Terminal 2 — Studio UI Next.js:
```bash
cd apps/web && npm run dev
```

Acesse `http://localhost:3000` (API em `http://localhost:8000/docs`).

### Subir tudo via Docker Compose (FastAPI + Redis + Celery Worker + Next.js)

```bash
docker compose up --build
```

---

## CLI Rápida (sem subir servidor)

```bash
PYTHONPATH=src:. python -m services.api.cli \
  --tema "Fraude de rotulagem de peixes nos EUA" \
  --idioma pt-BR \
  --concretude fisico \
  --out ./output/teste_cli
```

---

## Executar Testes e Builds

```bash
# Testes Python (Fases 1–7, incluindo Smoke Test E2E)
pytest -v

# Testes TypeScript (Validador Fase 1)
npm run test:ts

# Build / Typecheck Remotion Engine (Fase 5)
cd apps/remotion-engine && npm run build

# Build Next.js Studio UI (Fase 6)
cd apps/web && npm run build
```

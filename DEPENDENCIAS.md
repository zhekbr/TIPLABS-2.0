# Dependências e Licenciamento Comercial — TipLabs 2.0

Todas as ferramentas listadas abaixo foram auditadas quanto à compatibilidade com **vídeos monetizados** (YouTube / operação comercial). Qualquer dependência nova deve ser registrada aqui antes de entrar no pipeline.

---

## 1. Ferramentas Core (Já Integradas ao Pipeline)

| Ferramenta | Repositório Oficial | Licença | Uso no Pipeline | Restrições / Notas |
| :--- | :--- | :--- | :--- | :--- |
| **yt-dlp** | https://github.com/yt-dlp/yt-dlp | Unlicense | Busca (`ytsearch5`) e download cirúrgico 1080p (`--download-sections`) em `scene_detector.py` e `vision_ranker.py` | A ferramenta é domínio público; cada clipe baixado exige `licenca` e `credito` verificados (domínio público US / licenciado). |
| **PySceneDetect** | https://github.com/Breakthrough/PySceneDetect | BSD-3-Clause | Corte limpo de planos `>= 3s` (`ContentDetector`) em `scene_detector.py` | Comercial permitido. |
| **rembg** | https://github.com/danielgatis/rembg | MIT | Recorte de fundo transparente (fallback do BiRefNet) em `cutout_service.py` | Comercial permitido (conferir licença do modelo ONNX escolhido). |
| **faster-whisper** | https://github.com/SYSTRAN/faster-whisper | MIT | Extração de `word_timestamps` ancorados nos tokens do roteiro em `whisperx_align.py` | Comercial permitido. |
| **WhisperX** *(opcional)* | https://github.com/m-bain/whisperX | BSD-2-Clause | Alinhamento fino opcional em GPU (`whisperx_align.py`) | Comercial permitido. |
| **Kokoro-82M** | https://github.com/hexgrad/kokoro | Apache-2.0 | Motor TTS local (`kokoro:am_adam`, `kokoro:pm_alex`) com rate nativo em `motores_voz/` | Comercial permitido. |
| **OmniVoice** | https://github.com/k2-fsa/OmniVoice | Apache-2.0 | Motor TTS local (`omnivoice:The Documentarian`, `omnivoice:community_pt_br_lucas`) em `motores_voz/` | Vozes da comunidade são CC-BY-4.0 (exigem crédito na descrição). |
| **Qwen3-TTS** | https://github.com/QwenLM/Qwen3-TTS | Apache-2.0 | Motor TTS local (`qwen:*`, `qwen_design:*`) em `motores_voz/` | Comercial permitido. |
| **PyMuPDF (`pymupdf`)** | https://github.com/pymupdf/PyMuPDF | AGPL-3.0 / Comercial | Renderização 300 DPI de PDFs reais baixados e extração de `highlight_boxes[]` em `article_capture.py` | Uso interno/local permitido; em distribuição SaaS fechada requer licença comercial Artifex ou manter o código sob AGPL. |
| **Pillow** | https://github.com/python-pillow/Pillow | MIT-CMU (HPND) | Montagem do *contact sheet* numerado em `scene_detector.py` | Comercial permitido. Proibido usar para desenhar props falsos. |

---

## 2. Ferramentas Novas (Anti-Fonte-Falsa & Porteiro Visual)

| Ferramenta | Repositório Oficial | Licença | Uso no Pipeline | Restrições / Notas |
| :--- | :--- | :--- | :--- | :--- |
| **trafilatura** | https://github.com/adbar/trafilatura | Apache-2.0 | Extração de texto e metadados de páginas web reais para verificação de claims em `source_verifier.py` | Comercial permitido. |
| **OpenCLIP** *(extra `vision`)* | https://github.com/mlfoundations/open_clip | MIT (código) | Pontuação semântica de cenas contra `search_query_en` em `clip_scorer.py` antes do VisionRanker | **Atenção ao checkpoint:** o código é MIT, mas cada checkpoint pré-treinado pode ter licença própria (preferir checkpoints MIT/Apache-2.0 como `ViT-B-32` LAION-2B/DataComp com uso comercial permitido). |
| **BiRefNet** *(extra `vision`)* | https://github.com/ZhengPeng7/BiRefNet | MIT | Recorte de alta resolução de fotos reais licenciadas para `colagem_2_5d` em `cutout_service.py` | Comercial permitido. |
| **imagededup** *(extra `dedup`)* | https://github.com/idealo/imagededup | Apache-2.0 | Detecção de assets duplicados entre beats (`dedup_service.py`) e auditoria de frames quase idênticos no MP4 final renderizado (`audit_rendered_video_repetition`) | Comercial permitido. |
| **Depth Anything V2 (Small)** *(extra `vision`)* | https://github.com/DepthAnything/Depth-Anything-V2 | **Apache-2.0 (somente Small)** | Mapa de profundidade para parallax 2.5D em fotos reais | **PROIBIDO usar Base ou Large** (são CC-BY-NC — não comerciais). Somente `Depth-Anything-V2-Small` é permitido em vídeo monetizado. |
| **gallery-dl** *(subprocesso)* | https://github.com/mikf/gallery-dl | GPL-2.0 | Captura de galerias públicas em resolução original em `image_capture.py` | **Usar exclusivamente como subprocesso CLI** (`subprocess.run(["gallery-dl", ...])`), nunca importar como biblioteca Python para manter isolamento de licença GPL-2.0. |
| **Playwright** *(extra `capture`)* | https://github.com/microsoft/playwright | Apache-2.0 | Screenshot real em 1920px de página/notícia/loja/processo com URL e data de captura em `page_capture.py` | Comercial permitido. Páginas mockadas ou geradas localmente são proibidas. |
| **TransNetV2** *(extra `ingest`)* | https://github.com/soCzech/TransNetV2 | MIT | Detecção neural de cortes (dissolve/fade) complementando o PySceneDetect em `reference_analyzer.py` | Comercial permitido. Fallback automático para PySceneDetect quando pesos não estão carregados. |
| **RapidOCR** (`rapidocr-onnxruntime`) | https://github.com/RapidAI/RapidOCR | Apache-2.0 | OCR local nos keyframes de 100% das cenas detectadas na ingestão (`reference_analyzer.py`) para ler texto em tela (preços, fontes, títulos, perguntas) sem gastar Gemini em toda cena | Comercial permitido. |
| **sentence-transformers** *(extra `ingest`)* | https://github.com/UKPLab/sentence-transformers | Apache-2.0 | Segmentação semântica da transcrição por mudança de tema cruzada com as cenas detectadas em `reference_analyzer.py` | Comercial permitido. |
| **pdfplumber** | https://github.com/jsvine/pdfplumber | MIT | Coordenadas exatas por caractere/palavra para recorte do parágrafo falado e `highlight_boxes[]` linha a linha em `article_capture.py` (substitui dependência AGPL do PyMuPDF na extração de coordenadas) | Comercial permitido (MIT, zero risco AGPL). |

---

## 3. Motor de Renderização (Remotion)

| Ferramenta | Repositório Oficial | Licença | Enquadramento Comercial |
| :--- | :--- | :--- | :--- |
| **Remotion** (`remotion`, `@remotion/cli`, `@remotion/player`) | https://github.com/remotion-dev/remotion | Remotion License (Free for individuals & companies up to 3 people) | **Gratuito para uso comercial** (incluindo canais monetizados no YouTube) para indivíduos ou empresas com **até 3 pessoas**. Caso a operação ultrapasse 3 pessoas ou ofereça renderização como serviço (SaaS), é obrigatória a aquisição da **Remotion Company License** (https://www.remotion.dev/license). |

---

## 4. Assets de Áudio Licenciados (`assets/music/` e `assets/sfx/`)

| Asset | Origem | Licença | Uso |
| :--- | :--- | :--- | :--- |
| `assets/music/investigative_minimal.mp3` | Mixkit #188 (*Echoes — investigative minimal pulse*) | Mixkit Stock Music Free License (uso comercial/YouTube permitido) | Cama musical com auto-ducking sob a voz e corte seco no Black Beat |
| `assets/sfx/*.wav` (14 arquivos) | Biblioteca editorial Vox/TipLabs (`pop.wav`, `risco.wav`, `subida.wav`, `pagina.wav`, `baque.wav`, etc.) | Livre para uso comercial interno | SFX pontuais respeitando teto de 1 SFX a cada 4–6s |

---

## 5. Ferramentas Explicitamente Fora de Escopo (Não Adicionar)
- Outro motor de animação (Remotion já cobre 100% da composição).
- Upscalers pesados.
- Geradores de música IA / senoides artificiais (trilhas devem ser arquivos reais licenciados em `assets/music/`).
- Scrapers de Google Images.

# Tabela de Beats — Piloto US: Indústria dos Óculos (Aguardando Aprovação Humana)

> **REGRA DO PASSO 5:** Nenhum áudio ou MP4 foi renderizado ainda. Aprove esta tabela para disparar voz + render 1080p.
> **Claims primárias verificadas (ZERO Wikipedia):** 2/3
> **OpenCLIP Prop Vencedor:** `smoke_us_us_2` (score `0.3505`, `Unsplash (Unsplash License) — Claudio Schwarz`) — recortado com `rembg` (`90.4%` transparente)
> **OpenCLIP Footage Vencedor (5 vídeos escaneados):** `Core Process 4.0` `BV8LjNXVKUc` `24.867s–33.1s` (score `0.3630`)
> **Trilha licenciada:** `assets/music/investigative_minimal.mp3` (Mixkit #188 Free License)

| Beat | Camada | Claim ID | Fala (en-US) | Visual Pretendido | Asset Real + Score OpenCLIP |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `b_001` | `comentario` | `claim_price_luxury_us` | Pick up a pair of designer eyeglasses in an American store and the tag reads N/A, while a prescription pair online starts at $30. | `colagem_2_5d` (prop recortado real + preço na palavra falada + multiplicador) | `smoke_us_us_2` recortado com `rembg` (OpenCLIP `0.3505`, `licenciado`) |
| `b_002` | `dado` | `claim_ec_merger_2018` | On March first, twenty eighteen, European antitrust regulators unconditionally approved the merger between lens giant Essilor and eyewear titan Luxottica under Case M.8394. | `page_screenshot` (Playwright 1920px com destaque) | `output/piloto_oculos_us/screenshots/ec_2018_1920px.png` (`verified`, HTTP 200) |
| `b_003` | `mecanismo` | `claim_essilor_brands_spa` | Behind dozens of competing logos on the wall — Ray-Ban, Oakley, LensCrafters, Sunglass Hut — sits a single vertically integrated conglomerate. | `footage_real` (download cirúrgico 1080p do trecho vencedor) | `Core Process 4.0` (`BV8LjNXVKUc`, OpenCLIP `0.3630`) |
| `b_004` | `dado` | `claim_price_budget_us` / `claim_price_zenni_us` | Compare a real U.S. retail frame at N/A against an online competitor starting at $30 — the gap is right there on the store page. | `animated_chart` (barras $30 vs N/A + multiplicador real) | Screenshots reais 1920px das lojas americanas com URL + data de captura |
| `b_005` | `transicao` *(Black Beat 800ms antes)* | `claim_ec_merger_2018` | How did one merger unify frames, lenses, and retail stores across America — and why do you still pay N/A to see clearly? | Pergunta central em tela cheia (`SourceCallout` centralizado) | Black Beat 800ms + `investigative_minimal.mp3` (Mixkit #188) |

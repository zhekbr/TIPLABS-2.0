# Esqueleto Narrativo (Espelho) — The Eyewear Illusion: How One Monopoly Forces You To Pay $300 For Plastic — PORTÃO 2

- **Perfil / Idioma:** `US` / `en-US`
- **Domínio / Tema:** Eyewear vertical integration and market monopoly in the United States
- **Mecanismo em uma frase:** A single dominant conglomerate controls the entire supply chain from frames and lenses to retail stores and luxury brand licensing, creating artificial price inflation across the United States.
- **Aplicabilidade no país-alvo:** SIM — mecanismo aplicável ao país-alvo
- **Notas de país:** EssilorLuxottica operates heavily in the US through massive retail chains like LensCrafters, Pearle Vision, Target Optical, and insurance provider EyeMed.
- **Ritmo espelhado da referência:** 160 cenas detectadas | troca média 5.97s | footage/retrato 75.0% vs gráfico/doc/prop 16.7%
- **Posição do CTA / Ponte:** `42.5%` (janela 40–45%)
- **Duração-alvo:** `15.9 min` (faixa 12–15 min)

> **PORTÃO 2:** Aprove este esqueleto (`--aprovado-portao 2`) para disparar o Dossiê Enxuto.

## Espelhamento de Slots (Método Malandro: Referência → País-Alvo)

| Slot ID | Tipo | Referência Original | Equivalente País-Alvo | Status | Claim ID | Notas |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `slot_pais_1` | `pais` | Brasil | United States | `swapped` | `claim_5` | Adapted from Brazilian market context to the United States retail ecosystem. |
| `slot_empresa_1` | `empresa` | Luxottica / EssilorLuxottica | EssilorLuxottica | `swapped` | `claim_3` | Same global conglomerate operating directly in the US market. |
| `slot_empresa_2` | `empresa` | Ray-Ban | Ray-Ban | `swapped` | `claim_5` | Flagship brand owned by EssilorLuxottica with massive US footprint. |
| `slot_empresa_3` | `empresa` | Óticas Carol | LensCrafters / Pearle Vision | `swapped` | `claim_5` | Swapped to major US retail optical chains owned by the conglomerate. |
| `slot_empresa_4` | `empresa` | Warby Parker | Warby Parker | `swapped` | `claim_9` | Prominent US direct-to-consumer eyewear disruptor. |
| `slot_empresa_5` | `empresa` | Vincit | Zenni Optical | `swapped` | `claim_10` | US-based online optical retailer offering affordable alternatives. |
| `slot_preco_1` | `preco` | 300 reais / 600 reais / 200 dólares | $100 basic / $300 designer frames | `swapped` | `claim_1` | Converted price points to standard US retail dollar amounts. |
| `slot_fonte_1` | `fonte` | IFec RJ | Vision Council of America | `swapped` | `claim_15` | Primary US optical industry market research association. |

## Estrutura de Capítulos e Beats

### ch_1 — The Three-Hundred-Dollar Plastic Dilemma (`hook`, ~91s)

| Beat | Dur. | Função Narrativa | Camada | Papel no Beat | Visual | Slots | Claims | Flags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `beat_1` | `3s` | `caso` | `relato` | Personal anecdote introducing everyday replacement costs | `footage_real` | `slot_preco_1` | `claim_1` | — |
| `beat_2` | `20s` | `caso` | `dado` | Comparing retail tier pricing options | `source_callout` | `slot_preco_1` | `claim_1` | — |
| `beat_3` | `13s` | `anomalia` | `dado` | Contrasting stagnant manufacturing tech with rising prices | `animated_chart` | — | `claim_2` | open_loop, central_question |
| `beat_4` | `15s` | `mecanismo` | `mecanismo` | Revealing illusion of competition hiding unified ownership | `investigation_corkboard` | `slot_empresa_1` | `claim_3` | open_loop |
| `beat_5` | `14s` | `escala` | `comentario` | Explaining how market concentration enables price dictation | `broll_stock` | — | `claim_3` | — |
| `beat_6` | `16s` | `mecanismo` | `comentario` | Teasing the identity of the dominant corporate giant | `quote_card` | `slot_empresa_1` | `claim_3` | — |
| `beat_7` | `14s` | `CTA` | `transicao` | Naming the central monopoly and setting up origins | `chapter_title` | `slot_empresa_1` | — | black_beat_after |

### ch_2 — Architects of the Supply Chain Empire (`conteudo`, ~183s)

| Beat | Dur. | Função Narrativa | Camada | Papel no Beat | Visual | Slots | Claims | Flags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `beat_8` | `32s` | `caso` | `relato` | Tracing founder origins and vertical integration birth | `footage_real` | `slot_empresa_1` | `claim_4` | — |
| `beat_9` | `81s` | `escala` | `dado` | Detailing aggressive acquisitions of retail chains | `documento_destaque` | `slot_pais_1`, `slot_empresa_1`, `slot_empresa_2` | `claim_5` | — |
| `beat_10` | `37s` | `escala` | `comentario` | Expanding empire through regional optical consolidation | `map_flyto_3d` | `slot_empresa_1`, `slot_empresa_3` | `claim_5` | — |
| `beat_11` | `27s` | `mecanismo` | `mecanismo` | Summarizing dual mastery over frames and lenses | `investigation_corkboard` | `slot_empresa_1` | `claim_6` | — |

### ch_3 — The Illusion of Choice Across Retail Shelves (`conteudo`, ~425s)

| Beat | Dur. | Função Narrativa | Camada | Papel no Beat | Visual | Slots | Claims | Flags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `beat_12` | `44s` | `ponte` | `transicao` | Transitioning from history to direct consumer impact | `chapter_title` | — | — | open_loop, central_question |
| `beat_13` | `32s` | `consequencia` | `dado` | Demonstrating how retail dominance eliminates price competition | `animated_chart` | `slot_empresa_1` | `claim_7` | — |
| `beat_14` | `38s` | `consequencia` | `relato` | Highlighting consumer frustration over brand variety illusion | `footage_real` | — | `claim_7` | — |
| `beat_15` | `45s` | `consequencia` | `autoridade` | Showing barriers faced by independent new market entrants | `pdf_academico` | — | `claim_8` | — |
| `beat_16` | `33s` | `mecanismo` | `dado` | Comparative financial breakdown of profit and licensing markups | `animated_chart` | `slot_empresa_1`, `slot_empresa_4`, `slot_preco_1` | `claim_9` | — |
| `beat_17` | `35s` | `escala` | `mecanismo` | Contrasting traditional markups with DTC cost-cutting efficiency | `source_callout` | `slot_empresa_4` | `claim_9` | — |
| `beat_18` | `38s` | `caso` | `relato` | Showcasing independent alternative brands leveraging localized chains | `footage_real` | `slot_empresa_5` | `claim_10` | — |
| `beat_19` | `40s` | `escala` | `dado` | Highlighting domestic independent market participants offering fair prices | `source_callout` | `slot_pais_1`, `slot_empresa_5` | `claim_10` | — |
| `beat_20` | `32s` | `consequencia` | `comentario` | Summarizing cascading inflation of traditional retail models | `animated_chart` | `slot_empresa_1` | `claim_7` | — |
| `beat_21` | `31s` | `autoridade` | `autoridade` | Exposing anti-competitive pressure tactics against independent producers | `documento_destaque` | `slot_empresa_1` | `claim_11` | — |
| `beat_22` | `45s` | `escala` | `dado` | Analyzing shifting consumer perception and regulatory scrutiny | `source_callout` | `slot_empresa_1` | `claim_11` | — |

### ch_4 — Cracks in the Monolithic Facade (`fechamento`, ~256s)

| Beat | Dur. | Função Narrativa | Camada | Papel no Beat | Visual | Slots | Claims | Flags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `beat_23` | `45s` | `mecanismo` | `autoridade` | Examining antitrust interventions and luxury brand migrations | `documento_destaque` | `slot_empresa_1` | `claim_12` | — |
| `beat_24` | `55s` | `caso` | `dado` | Detailing specific high-end brand license shifts as disruption evidence | `source_callout` | — | `claim_12` | — |
| `beat_25` | `21s` | `consequencia` | `comentario` | Interpreting regulatory enforcement signals against monopolistic practices | `animated_chart` | — | `claim_13` | — |
| `beat_26` | `22s` | `mecanismo` | `mecanismo` | Reiterating growth of DTC alternatives challenging traditional structures | `broll_stock` | — | `claim_9` | — |
| `beat_27` | `40s` | `defesa` | `autoridade` | Presenting corporate justifications and defense against monopoly claims | `quote_card` | `slot_empresa_1` | `claim_14` | — |
| `beat_28` | `20s` | `escala` | `dado` | Analyzing market surges in alternative options as inflation symptom | `source_callout` | `slot_fonte_1` | `claim_15` | — |
| `beat_29` | `43s` | `caso` | `relato` | Reflecting on personal purchase choices and balancing price versus quality | `footage_real` | `slot_empresa_2`, `slot_preco_1` | `claim_1` | — |
| `beat_30` | `19s` | `CTA` | `transicao` | Closing community question and promotional sign-off | `social_card` | — | — | — |

## Claims a Verificar (Dossiê Enxuto — ZERO Wikipedia)

| Claim ID | Afirmação Alvo | Fonte Primária Exigida | Screenshot? | Beats |
| :--- | :--- | :--- | :--- | :--- |
| `claim_1` | Average US retail eyewear prices range between $100 for basic models and $300+ for designer frames. | US optical retail pricing surveys and store catalogs | Não | `beat_1`, `beat_2`, `beat_29` |
| `claim_2` | Manufacturing technology for plastic and metal optical frames has remained stable while retail markups increased. | Manufacturing trade association cost analysis | Não | `beat_3` |
| `claim_3` | EssilorLuxottica controls major eyewear brands and retail chains simultaneously. | SEC filings and corporate annual reports | Sim | `beat_4`, `beat_5`, `beat_6` |
| `claim_4` | Leonardo Del Vecchio founded Luxottica in Agordo, Italy in 1961 as a small mold workshop. | Company historical archive and official biographical filings | Não | `beat_8` |
| `claim_5` | Luxottica acquired LensCrafters in 1995 and Ray-Ban in 1999 to establish vertical integration in the US. | Corporate acquisition press releases and SEC filings | Não | `beat_9`, `beat_10` |
| `claim_6` | The 2018 merger of Essilor and Luxottica united lens manufacturing and frame dominance. | European Commission and FTC merger clearance documents | Não | `beat_11` |
| `claim_7` | Retail dominance in optical chains eliminates genuine price competition for consumers. | Federal Trade Commission market competition studies | Não | `beat_13`, `beat_14`, `beat_20` |
| `claim_8` | Independent eyewear brands face distribution barriers due to exclusive licensing agreements. | Antitrust lawsuits and court documents | Não | `beat_15` |
| `claim_9` | Direct-to-consumer brands like Warby Parker bypass traditional retail markups. | Financial disclosures and investor relations reports | Não | `beat_16`, `beat_17`, `beat_26` |
| `claim_10` | Online independent optical retailers offer fair-priced alternatives in the US market. | Consumer Reports market analysis on online glasses | Não | `beat_18`, `beat_19` |
| `claim_11` | Antitrust scrutiny has targeted vision insurance bundling and retail practices in the US. | Class action lawsuits and state attorney general filings | Não | `beat_21`, `beat_22` |
| `claim_12` | Certain luxury brands have migrated licensing agreements away from dominant conglomerates. | Fashion industry business news and brand licensing announcements | Não | `beat_23`, `beat_24` |
| `claim_13` | Regulatory agencies continue monitoring vertical integration in the optical sector. | Federal Trade Commission official policy statements | Não | `beat_25` |
| `claim_14` | Corporate defense statements argue vertical integration improves supply chain efficiency. | EssilorLuxottica official press statements and public defense | Não | `beat_27` |
| `claim_15` | The Vision Council provides annual industry data tracking eyewear purchasing trends in the US. | The Vision Council market research publications | Não | `beat_28` |

# Esqueleto Narrativo (Espelho) — The Pharmacy Data Trap You Fail To Notice Every Single Day — PORTÃO 2

- **Perfil / Idioma:** `US` / `en-US`
- **Domínio / Tema:** Pharmaceutical retail data harvesting & pricing regulation
- **Mecanismo em uma frase:** Retail drugstores manufacture inflated baseline reference prices to frame ordinary market values as massive discounts, trading those illusory price cuts for comprehensive consumer health data harvesting.
- **Aplicabilidade no país-alvo:** SIM — mecanismo aplicável ao país-alvo
- **Notas de país:** Major US pharmacy chains like CVS and Walgreens utilize loyalty programs and manufacturer pricing structures to collect prescription history and biometric profiles, regulated by state privacy laws and FTC guidelines.
- **Ritmo espelhado da referência:** 146 cenas detectadas | troca média 7.1s | footage/retrato 63.9% vs gráfico/doc/prop 36.1%
- **Posição do CTA / Ponte:** `67.0%` (janela 40–45%)
- **Duração-alvo:** `17.3 min` (faixa 12–15 min)

> **PORTÃO 2:** Aprove este esqueleto (`--aprovado-portao 2`) para disparar o Dossiê Enxuto.

## Espelhamento de Slots (Método Malandro: Referência → País-Alvo)

| Slot ID | Tipo | Referência Original | Equivalente País-Alvo | Status | Claim ID | Notas |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `slot_pais` | `pais` | Brasil | United States | `swapped` | `cl_4` | Swapped from Brazil to the United States retail pharmacy ecosystem. |
| `slot_empresa` | `empresa` | RaiaDrogasil e Araújo | CVS Health and Walgreens Boots Alliance | `swapped` | `cl_1` | Replaced Brazilian drugstore chains with major US pharmacy giants. |
| `slot_produto` | `produto` | Nimesulida | Atorvastatin (Generic Lipitor) | `swapped` | `cl_8` | Replaced generic anti-inflammatory with a widely dispensed US generic prescription medication. |
| `slot_preco` | `preco` | R$31,78 para R$8,50 | $45.00 to $10.00 | `swapped` | `cl_2` | Adapted baseline inflated retail price versus promotional club price in US dollars. |
| `slot_lei` | `lei` | Tabela CMED e LGPD | FTC Act Section 5 and HIPAA/CCPA | `swapped` | `cl_9` | Swapped Brazilian drug pricing and data laws for US Federal Trade Commission regulations and state privacy laws. |
| `slot_fonte` | `fonte` | Notícias UOL e jornalista Amanda Rossi | The Markup and investigative journalist Cordoba | `swapped` | `cl_3` | Replaced UOL journalist with recognized US investigative reporting outlets. |
| `slot_relato` | `relato` | Promotor Fernando Abreu e Assembleia Legislativa de São Paulo | FTC Enforcement Division and California Attorney General | `swapped` | `cl_5` | Swapped Brazilian state prosecutors for US federal and state regulatory authorities. |

## Estrutura de Capítulos e Beats

### ch_1 — The Checkout Interrogation You Ignore (`hook`, ~55s)

| Beat | Dur. | Função Narrativa | Camada | Papel no Beat | Visual | Slots | Claims | Flags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `beat_1` | `12s` | `anomalia` | `relato` | Introduce everyday checkout request | `footage_real` | `slot_pais`, `slot_empresa` | `cl_1` | — |
| `beat_2` | `15s` | `escala` | `dado` | Demonstrate widespread perks justification | `broll_stock` | `slot_empresa` | `cl_1` | — |
| `beat_3` | `18s` | `mecanismo` | `mecanismo` | Establish focal anomaly and central question | `animated_chart` | `slot_preco` | `cl_2` | open_loop, central_question |
| `beat_4` | `34s` | `autoridade` | `autoridade` | Cite investigative journalism reports | `source_callout` | `slot_fonte` | `cl_3` | black_beat_after |

### ch_2 — State Tax Compliance Versus Corporate Harvesting (`conteudo`, ~237s)

| Beat | Dur. | Função Narrativa | Camada | Papel no Beat | Visual | Slots | Claims | Flags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `beat_5` | `47s` | `defesa` | `comentario` | Contrast tax schemes with pharmacy data extraction | `footage_real` | `slot_pais` | `cl_4` | — |
| `beat_6` | `38s` | `escala` | `dado` | Trace geographic rollout of incentive programs | `map_flyto_3d` | `slot_pais` | `cl_4` | — |
| `beat_7` | `127s` | `caso` | `relato` | Analyze expert testimonies on behavioral profiles | `documento_destaque` | `slot_fonte`, `slot_relato` | `cl_5` | — |

### ch_3 — Inside the Pharmacy Data Monetization Engine (`conteudo`, ~170s)

| Beat | Dur. | Função Narrativa | Camada | Papel no Beat | Visual | Slots | Claims | Flags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `beat_8` | `141s` | `autoridade` | `autoridade` | Expose business model of monetizing consumer data | `quote_card` | `slot_empresa` | `cl_6` | — |
| `beat_9` | `29s` | `escala` | `dado` | Quantify magnitude of captured consumer profiles | `pdf_academico` | `slot_empresa` | `cl_6` | black_beat_after |

### ch_4 — The Illusion of Massive Retail Discounts (`cta_ponte`, ~574s)

| Beat | Dur. | Função Narrativa | Camada | Papel no Beat | Visual | Slots | Claims | Flags |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `beat_10` | `80s` | `mecanismo` | `mecanismo` | Unpack psychological friction of data collection | `colagem_2_5d` | `slot_preco` | `cl_7` | — |
| `beat_11` | `115s` | `caso` | `relato` | Deconstruct pricing tables versus actual market values | `investigation_corkboard` | `slot_empresa`, `slot_produto`, `slot_preco` | `cl_8` | — |
| `beat_12` | `37s` | `consequencia` | `comentario` | Reveal core deception of baseline reference prices | `footage_real` | `slot_preco` | `cl_8` | — |
| `beat_13` | `95s` | `CTA` | `transicao` | Integrate sponsor advertisement | `colagem_2_5d` | — | — | — |
| `beat_14` | `141s` | `mecanismo` | `autoridade` | Examine institutional pushback and legal investigations | `documento_destaque` | `slot_lei`, `slot_relato` | `cl_9` | — |
| `beat_15` | `55s` | `defesa` | `comentario` | Provide actionable consumer defense steps | `footage_real` | `slot_empresa`, `slot_lei` | `cl_9` | — |
| `beat_16` | `36s` | `ponte` | `transicao` | Summarize systemic ethical concerns and transition | `broll_stock` | — | — | open_loop |
| `beat_17` | `15s` | `CTA` | `transicao` | Deliver closing sign-off and end-screen direction | `social_card` | — | — | — |

## Claims a Verificar (Dossiê Enxuto — ZERO Wikipedia)

| Claim ID | Afirmação Alvo | Fonte Primária Exigida | Screenshot? | Beats |
| :--- | :--- | :--- | :--- | :--- |
| `cl_1` | Major US pharmacy chains collect customer loyalty identifiers and phone numbers at nearly every point of sale. | CVS Health and Walgreens Corporate Annual Reports (SEC Form 10-K) | Não | `beat_1`, `beat_2` |
| `cl_2` | Retail drugstores advertise steep percentage discounts exceeding 70% off baseline cash prices. | Official US pharmacy retail pricing disclosures and GoodRx market analysis | Sim | `beat_3` |
| `cl_3` | Investigative reports reveal that loyalty programs track granular purchasing habits and medical history. | The Markup / ProPublica investigative reporting on health data tracking | Não | `beat_4` |
| `cl_4` | State tax compliance programs differ fundamentally from private corporate data harvesting models. | State Department of Revenue official guidelines on tax identification programs | Não | `beat_5`, `beat_6` |
| `cl_5` | Consumer profiles retained by retail networks span years of transaction records and specific medication purchases. | Federal Trade Commission (FTC) policy statement on health data privacy breaches | Não | `beat_7` |
| `cl_6` | Retail media subsidiaries monetize aggregated consumer health profiles to third-party data brokers and advertisers. | SEC Filings regarding Retail Media Networks (CVS Media Exchange / Walgreens Advertising Group) | Não | `beat_8`, `beat_9` |
| `cl_7` | Psychological friction of sharing personal data is easily bypassed by offering immediate percentage discounts. | Journal of Consumer Research study on retail discount perception and privacy trade-offs | Não | `beat_10` |
| `cl_8` | Baseline cash prices for common generic medications are artificially inflated to create an illusion of massive savings. | Centers for Medicare & Medicaid Services (CMS) National Health Expenditure Data | Sim | `beat_11`, `beat_12` |
| `cl_9` | Regulatory bodies and state attorneys general have initiated investigations into abusive retail health data harvesting practices. | Federal Trade Commission (FTC) enforcement actions and State Attorney General press releases | Não | `beat_14`, `beat_15` |

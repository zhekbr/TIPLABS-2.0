import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { VideoScript } from "../../src/ts/schemas.ts";
import { validateScript } from "../../src/ts/validator.ts";

function makeValidScript(perfil: "US" | "BR" = "US"): VideoScript {
  const hookSetupMs = perfil === "US" ? 25000 : 37500;
  return {
    script_id: "vid_001",
    title: "The $12 Tilapia Illusion",
    perfil,
    concretude: "fisico",
    hook_questions: [
      {
        question: "Por que um peixe barato custa o triplo no restaurante?",
        beat_id: "b_003",
        answer_beat_id: "b_006",
      },
    ],
    chapters: [
      {
        chapter_id: "ch_hook",
        kind: "hook",
        title: "A etiqueta que não fecha",
        music_mood: "curious_pulse",
        beats: [
          {
            beat_id: "b_001",
            camada_narrativa: "comentario",
            narration_text: "Olha essa etiqueta de peixe no balcão: quarenta e oito dólares o quilo.",
            voice_direction: "curious",
            empresa_nomeada: false,
            is_open_loop: false,
            black_beat_after: false,
            media: {
              visual_type: "colagem_2_5d",
              origem_url: "https://assets.example.com/price-tag-01.png",
              credito: "",
              licenca: "proprio",
              highlight_boxes: [],
            },
            audio: {
              audio_url: "https://cdn.example.com/b_001.wav",
              duration_ms: hookSetupMs,
              word_timestamps: [{ word: "Olha", start_ms: 0, end_ms: 250 }],
              sfx: [{ file: "price_pop.wav", trigger_ms: 1000, volume: 0.8 }],
            },
          },
          {
            beat_id: "b_002",
            camada_narrativa: "dado",
            narration_text: "Segundo relatório da Oceana, 33% das amostras testadas estavam rotuladas errado.",
            voice_direction: "ironic_emphasis",
            empresa_nomeada: false,
            is_open_loop: false,
            black_beat_after: true,
            fonte: {
              nome: "Oceana National Seafood Fraud Study",
              data: "2024-03-15",
              url_ou_doi: "https://oceana.org/reports/seafood-fraud-2024",
            },
            media: {
              visual_type: "pdf_academico",
              origem_url: "https://oceana.org/reports/seafood-fraud-2024.pdf",
              credito: "Oceana",
              licenca: "dominio_publico",
              highlight_boxes: [{ x0: 12, y0: 40, x1: 220, y1: 58, page: 1, text: "33%" }],
            },
            audio: {
              audio_url: "https://cdn.example.com/b_002.wav",
              duration_ms: hookSetupMs,
              word_timestamps: [],
              sfx: [{ file: "highlighter.wav", trigger_ms: 2000, volume: 0.7 }],
            },
          },
          {
            beat_id: "b_003",
            camada_narrativa: "transicao",
            narration_text: "Como isso acontece sem ninguém notar — e quem fica com a diferença?",
            voice_direction: "tense",
            empresa_nomeada: false,
            is_open_loop: true,
            black_beat_after: false,
            is_central_question: true,
            media: {
              visual_type: "source_callout",
              origem_url: "https://assets.example.com/hook-q.png",
              credito: "",
              licenca: "proprio",
              highlight_boxes: [],
            },
            audio: {
              audio_url: "https://cdn.example.com/b_003.wav",
              duration_ms: 10000,
              word_timestamps: [],
              sfx: [{ file: "riser_hit.wav", trigger_ms: 1000, volume: 0.8 }],
            },
          },
        ],
      },
      {
        chapter_id: "ch_01",
        kind: "conteudo",
        title: "O caminho invisível do filé",
        music_mood: "investigative_minimal",
        beats: [
          {
            beat_id: "b_004",
            camada_narrativa: "dado",
            narration_text: "De acordo com processo federal do DOJ, a Acme Seafood trocou rótulos em 18 toneladas.",
            voice_direction: "calm_explanatory",
            empresa_nomeada: true,
            is_open_loop: false,
            black_beat_after: false,
            fonte: {
              nome: "US Department of Justice — Case 24-CR-109",
              data: "2025-01-10",
              url_ou_doi: "https://www.justice.gov/opa/pr/acme-seafood-2025",
            },
            media: {
              visual_type: "footage_real",
              origem_url: "https://assets.example.com/reuters-port.mp4",
              credito: "Reuters",
              licenca: "licenciado",
              highlight_boxes: [],
            },
            audio: {
              audio_url: "https://cdn.example.com/b_004.wav",
              duration_ms: 15000,
              word_timestamps: [],
              sfx: [],
            },
          },
          {
            beat_id: "b_005",
            camada_narrativa: "relato",
            narration_text: "Um ex-gerente contou no Reddit que o peixe chegava sem pele já embalado.",
            voice_direction: "curious",
            empresa_nomeada: false,
            is_open_loop: false,
            black_beat_after: false,
            relato: {
              url: "https://www.reddit.com/r/KitchenConfidential/comments/abc123/fish_labels/",
              capturado_em: "2026-12-01T14:20:00Z",
              citacao_literal: "Half the boxes arrived already filleted with generic white labels.",
            },
            media: {
              visual_type: "social_card",
              origem_url: "https://assets.example.com/reddit-card-01.png",
              credito: "",
              licenca: "proprio",
              highlight_boxes: [],
            },
            audio: {
              audio_url: "https://cdn.example.com/b_005.wav",
              duration_ms: 12000,
              word_timestamps: [],
              sfx: [{ file: "card_in.wav", trigger_ms: 500, volume: 0.75 }],
            },
          },
          {
            beat_id: "b_006",
            camada_narrativa: "mecanismo",
            narration_text: "Sem pele nem cabeça, dois filés brancos ficam indistinguíveis a olho nu.",
            voice_direction: "calm_explanatory",
            empresa_nomeada: false,
            is_open_loop: false,
            black_beat_after: false,
            media: {
              visual_type: "animated_chart",
              origem_url: "https://assets.example.com/margin-chart.json",
              credito: "",
              licenca: "proprio",
              highlight_boxes: [],
            },
            audio: {
              audio_url: "https://cdn.example.com/b_006.wav",
              duration_ms: 14000,
              word_timestamps: [],
              sfx: [{ file: "bar_grow.wav", trigger_ms: 3000, volume: 0.7 }],
            },
          },
        ],
      },
    ],
  };
}

describe("DNA Elementar Validator (TypeScript)", () => {
  it("approves a valid script with zero errors and zero warnings", () => {
    const res = validateScript(makeValidScript("US"));
    assert.equal(res.valid, true);
    assert.equal(res.errors.length, 0);
    assert.equal(res.warnings.length, 0);
  });

  it("rejects 3 consecutive dados (narrative sandwich)", () => {
    const script = makeValidScript("US");
    const baseDado = script.chapters[1]!.beats[0]!;
    script.chapters[1]!.beats.unshift(
      { ...baseDado, beat_id: "b_d1", empresa_nomeada: false, media: { ...baseDado.media, origem_url: "https://a/1" } },
      { ...baseDado, beat_id: "b_d2", empresa_nomeada: false, media: { ...baseDado.media, origem_url: "https://a/2" } },
    );
    const res = validateScript(script);
    assert.equal(res.valid, false);
    assert.ok(res.errors.some((e) => e.code === "NARRATIVE_SANDWICH_STREAK"));
  });

  it("rejects relato without URL", () => {
    const script = makeValidScript("US");
    const relatoBeat = script.chapters[1]!.beats.find((b) => b.camada_narrativa === "relato")!;
    relatoBeat.relato = { url: "", capturado_em: "2026-12-01", citacao_literal: "Texto" };

    const res = validateScript(script);
    assert.equal(res.valid, false);
    assert.ok(res.errors.some((e) => e.code === "RELATO_MISSING_FIELDS"));
  });

  it("rejects dado without fonte", () => {
    const script = makeValidScript("US");
    script.chapters[0]!.beats[1]!.fonte = null;

    const res = validateScript(script);
    assert.equal(res.valid, false);
    assert.ok(res.errors.some((e) => e.code === "DADO_MISSING_SOURCE"));
  });

  it("rejects named company without documentary attribution", () => {
    const script = makeValidScript("US");
    const companyBeat = script.chapters[1]!.beats.find((b) => b.empresa_nomeada)!;
    companyBeat.narration_text = "A Acme Seafood frauda clientes todos os dias.";

    const res = validateScript(script);
    assert.equal(res.valid, false);
    assert.ok(res.errors.some((e) => e.code === "NAMED_COMPANY_NO_ATTRIBUTION"));
  });

  it("enforces SFX rate limit (< 4s fails)", () => {
    const script = makeValidScript("US");
    script.chapters[0]!.beats[0]!.audio.sfx = [
      { file: "a.wav", trigger_ms: 1000, volume: 0.8 },
      { file: "b.wav", trigger_ms: 3000, volume: 0.8 },
    ];

    const res = validateScript(script);
    assert.equal(res.valid, false);
    assert.ok(res.errors.some((e) => e.code === "SFX_RATE_LIMIT_EXCEEDED"));
  });

  it("warns when central questions fall outside US/BR windows", () => {
    const usScript = makeValidScript("US");
    usScript.central_questions_timestamp_s = 72;
    const usRes = validateScript(usScript);
    assert.equal(usRes.valid, true);
    assert.ok(usRes.warnings.some((w) => w.code === "CENTRAL_QUESTIONS_OUT_OF_WINDOW"));

    const brScript = makeValidScript("BR");
    assert.equal(validateScript(brScript).warnings.length, 0);
    brScript.central_questions_timestamp_s = 40;
    const brRes = validateScript(brScript);
    assert.equal(brRes.valid, true);
    assert.ok(brRes.warnings.some((w) => w.code === "CENTRAL_QUESTIONS_OUT_OF_WINDOW"));
  });
});

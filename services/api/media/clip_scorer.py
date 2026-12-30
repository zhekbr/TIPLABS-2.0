"""Porteiro visual semântico via OpenCLIP (Fase 2).

Pontua cada imagem/cena contra `search_query_en` / intenção do beat e reprova
qualquer asset abaixo do limiar — nunca substitui por genérico.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from tiplabs.schemas import MediaCandidate
from tiplabs.validator import DEFAULT_MIN_OPENCLIP_SCORE


class ClipGateError(RuntimeError):
    """Beat reprovado no porteiro visual OpenCLIP (retorna candidatos e scores)."""

    def __init__(self, beat_id: str, threshold: float, candidates: list[MediaCandidate]) -> None:
        self.beat_id = beat_id
        self.threshold = threshold
        self.candidates = candidates
        summary = ", ".join(
            f"{c.candidate_id}={c.openclip_score}" for c in candidates
        ) or "nenhum candidato"
        super().__init__(
            f"Beat '{beat_id}' reprovado no OpenCLIP (limiar={threshold:.2f}): [{summary}]"
        )


class ClipGateResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat_id: str
    query: str
    threshold: float
    passed: bool
    best_score: float = 0.0
    candidates: list[MediaCandidate] = Field(default_factory=list)


class ImageTextScorer(Protocol):
    def score_image(self, image_path: Path, text_query: str) -> float: ...


class OpenCLIPScorer:
    """Wrapper OpenCLIP (código MIT; checkpoint padrão `ViT-B-32` / `laion2b_s34b_b79k`)."""

    def __init__(
        self,
        *,
        model_name: str = "ViT-B-32",
        pretrained: str = "laion2b_s34b_b79k",
        device: str = "cpu",
    ) -> None:
        self.model_name = model_name
        self.pretrained = pretrained
        self.device = device
        self._model = None
        self._preprocess = None
        self._tokenizer = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        import open_clip  # type: ignore[import-not-found]
        import torch  # type: ignore[import-not-found]

        dev = "cuda" if self.device == "cuda" and torch.cuda.is_available() else "cpu"
        model, _, preprocess = open_clip.create_model_and_transforms(
            self.model_name, pretrained=self.pretrained, device=dev
        )
        model.eval()
        self._model = model
        self._preprocess = preprocess
        self._tokenizer = open_clip.get_tokenizer(self.model_name)
        self.device = dev

    def score_image(self, image_path: Path, text_query: str) -> float:
        import torch  # type: ignore[import-not-found]
        from PIL import Image

        self._ensure_loaded()
        assert self._model is not None and self._preprocess is not None and self._tokenizer is not None

        with Image.open(image_path) as img:
            image_tensor = self._preprocess(img.convert("RGB")).unsqueeze(0).to(self.device)
        text_tokens = self._tokenizer([text_query]).to(self.device)

        with torch.no_grad():
            img_feat = self._model.encode_image(image_tensor)
            txt_feat = self._model.encode_text(text_tokens)
            img_feat = img_feat / img_feat.norm(dim=-1, keepdim=True)
            txt_feat = txt_feat / txt_feat.norm(dim=-1, keepdim=True)
            sim = float((img_feat @ txt_feat.T).squeeze().item())
        return max(0.0, min(1.0, round(sim, 4)))


def evaluate_candidates_with_clip(
    *,
    beat_id: str,
    query: str,
    candidates: list[MediaCandidate],
    scorer: ImageTextScorer,
    min_threshold: float = DEFAULT_MIN_OPENCLIP_SCORE,
    raise_on_fail: bool = True,
) -> ClipGateResult:
    """Pontua cada candidato via OpenCLIP, ordena por score e reprova se o melhor < min_threshold."""
    for cand in candidates:
        img_ref = Path(cand.thumbnail_path or cand.local_path)
        if img_ref.exists():
            score = scorer.score_image(img_ref, query)
        else:
            score = 0.0
        cand.openclip_score = round(max(0.0, min(1.0, score)), 4)
        cand.score = cand.openclip_score

    candidates.sort(key=lambda c: c.openclip_score or 0.0, reverse=True)
    for idx, cand in enumerate(candidates, start=1):
        cand.rank = idx

    best_score = candidates[0].openclip_score or 0.0 if candidates else 0.0
    passed = bool(candidates) and best_score >= min_threshold

    result = ClipGateResult(
        beat_id=beat_id,
        query=query,
        threshold=min_threshold,
        passed=passed,
        best_score=best_score,
        candidates=candidates,
    )
    if not passed and raise_on_fail:
        raise ClipGateError(beat_id=beat_id, threshold=min_threshold, candidates=candidates)
    return result

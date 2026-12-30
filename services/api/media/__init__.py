"""Pipeline de Captura Visual Precisa do TipLabs 2.0 (PRD v2.1 — Fase 4)."""

from services.api.media.article_capture import (
    ArticleCaptureResult,
    ArticleCaptureService,
    extract_doi,
)
from services.api.media.cutout_service import CutoutService
from services.api.media.media_hunter import (
    BeatHuntSummary,
    MediaHunter,
    MediaHunterError,
    MediaHuntResult,
    StockMediaClient,
)
from services.api.media.scene_detector import (
    PRIORITY_NEWS_CHANNELS,
    PRIORITY_PUBLIC_DOMAIN_CHANNELS,
    ContactSheetResult,
    SceneDetectorError,
    SceneDetectorService,
    SceneSegment,
    VideoSearchResult,
    classify_channel,
)
from services.api.media.vision_ranker import (
    RankedSceneDecision,
    VisionRanker,
    VisionRankerError,
    VisionRankingResponse,
)

__all__ = [
    "ArticleCaptureResult",
    "ArticleCaptureService",
    "BeatHuntSummary",
    "ContactSheetResult",
    "CutoutService",
    "MediaHuntResult",
    "MediaHunter",
    "MediaHunterError",
    "PRIORITY_NEWS_CHANNELS",
    "PRIORITY_PUBLIC_DOMAIN_CHANNELS",
    "RankedSceneDecision",
    "SceneDetectorError",
    "SceneDetectorService",
    "SceneSegment",
    "StockMediaClient",
    "VideoSearchResult",
    "VisionRanker",
    "VisionRankerError",
    "VisionRankingResponse",
    "classify_channel",
    "extract_doi",
]

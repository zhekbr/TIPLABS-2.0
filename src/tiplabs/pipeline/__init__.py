"""Pipeline unificado 'link -> vídeo' da TipLabs 2.0 (Método Malandro + 3 Portões Humanos)."""

from tiplabs.pipeline.link_to_video import LinkToVideoPipeline
from tiplabs.pipeline.models import (
    ClaimToVerify,
    LeanDossierReport,
    PackagingOption,
    PackagingReport,
    PipelineRunResult,
    ReferenceChapter,
    ReferenceTranscriptSegment,
    ReferenceVideo,
    SkeletonBeatPlan,
    SkeletonChapterPlan,
    SkeletonReport,
)

__all__ = [
    "ClaimToVerify",
    "LeanDossierReport",
    "LinkToVideoPipeline",
    "PackagingOption",
    "PackagingReport",
    "PipelineRunResult",
    "ReferenceChapter",
    "ReferenceTranscriptSegment",
    "ReferenceVideo",
    "SkeletonBeatPlan",
    "SkeletonChapterPlan",
    "SkeletonReport",
]

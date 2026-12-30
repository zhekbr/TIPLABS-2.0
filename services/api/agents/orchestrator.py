"""Orquestrador multi-agente com loop de auto-correção conectado ao validator.py (Fase 1)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from services.api.agents.architect import ArchitectAgent
from services.api.agents.director import DirectorAgent
from services.api.agents.llm_client import StructuredLLMClient
from services.api.agents.models import (
    Dossier,
    Idioma,
    Outline,
    PipelineResult,
    RepairAttemptLog,
)
from services.api.agents.researcher import ResearcherAgent
from services.api.agents.scriptwriter import ScriptwriterAgent
from tiplabs.schemas import ConcretudeTema, VideoScript
from tiplabs.validator import ValidationIssue, validate_script

# Códigos de erro de responsabilidade exclusiva do DirectorAgent
DIRECTOR_ERROR_CODES: frozenset[str] = frozenset(
    {
        "SFX_RATE_LIMIT_EXCEEDED",
        "ADJACENT_DUPLICATE_ASSET",
    }
)


class ScriptOrchestrator:
    """Executa Researcher -> Architect -> Scriptwriter -> Director -> validate_script()
    com loop de auto-correção (até `max_repair_attempts` tentativas)."""

    def __init__(
        self,
        llm: StructuredLLMClient,
        *,
        researcher: Optional[ResearcherAgent] = None,
        architect: Optional[ArchitectAgent] = None,
        scriptwriter: Optional[ScriptwriterAgent] = None,
        director: Optional[DirectorAgent] = None,
    ) -> None:
        self.researcher = researcher or ResearcherAgent(llm)
        self.architect = architect or ArchitectAgent(llm)
        self.scriptwriter = scriptwriter or ScriptwriterAgent(llm)
        self.director = director or DirectorAgent(llm)

    @staticmethod
    def _partition_errors(
        errors: list[ValidationIssue],
    ) -> tuple[list[ValidationIssue], list[ValidationIssue]]:
        """Separa erros entre (scriptwriter_errors, director_errors)."""
        scriptwriter_errors: list[ValidationIssue] = []
        director_errors: list[ValidationIssue] = []
        for issue in errors:
            if issue.code in DIRECTOR_ERROR_CODES:
                director_errors.append(issue)
            else:
                scriptwriter_errors.append(issue)
        return scriptwriter_errors, director_errors

    @staticmethod
    def _save_artifacts(
        output_dir: Path,
        dossier: Dossier,
        outline: Outline,
        script: VideoScript,
    ) -> None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "dossier.json").write_text(
            dossier.model_dump_json(indent=2), encoding="utf-8"
        )
        (output_dir / "outline.json").write_text(
            outline.model_dump_json(indent=2), encoding="utf-8"
        )
        (output_dir / "script.json").write_text(
            script.model_dump_json(indent=2), encoding="utf-8"
        )

    def run(
        self,
        *,
        tema: str,
        idioma: Idioma = "pt-BR",
        concretude: ConcretudeTema = "fisico",
        max_repair_attempts: int = 3,
        output_dir: Optional[Path] = None,
    ) -> PipelineResult:
        # 1. Agente 1 — Researcher
        dossier = self.researcher.run(
            tema=tema, idioma=idioma, concretude=concretude
        )

        # 2. Agente 2 — Architect
        outline = self.architect.run(dossier)

        # 3. Agente 3 — Scriptwriter
        draft_script = self.scriptwriter.run(outline=outline, dossier=dossier)

        # 4. Agente 4 — Director
        script = self.director.run(draft_script)

        # 5. Validação da Fase 1 + Loop de Auto-Correção (máx. N tentativas de correção)
        validation = validate_script(script)
        repair_history: list[RepairAttemptLog] = []

        while not validation.valid and len(repair_history) < max_repair_attempts:
            sw_errors, dir_errors = self._partition_errors(validation.errors)
            routed_to: list[str] = []

            if sw_errors:
                routed_to.append("scriptwriter")
                script = self.scriptwriter.repair(
                    script=script,
                    errors=sw_errors,
                    dossier=dossier,
                )

            if dir_errors:
                routed_to.append("director")
                script = self.director.repair(
                    script=script,
                    errors=dir_errors,
                )

            repair_history.append(
                RepairAttemptLog(
                    attempt=len(repair_history) + 1,
                    routed_to=routed_to,
                    error_codes=[e.code for e in validation.errors],
                    errors_count=len(validation.errors),
                )
            )

            validation = validate_script(script)

        attempts_used = 1 + len(repair_history)

        if output_dir is not None:
            self._save_artifacts(output_dir, dossier, outline, script)

        return PipelineResult(
            dossier=dossier,
            outline=outline,
            script=script,
            validation=validation,
            attempts_used=attempts_used,
            repair_history=repair_history,
        )

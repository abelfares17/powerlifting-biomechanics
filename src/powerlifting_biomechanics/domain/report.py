"""Contrat du rapport d'analyse final sérialisable."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List

from powerlifting_biomechanics.domain.metrics import SquatKinematicMetrics
from powerlifting_biomechanics.domain.phases import SquatPhaseSegmentation


@dataclass(frozen=True)
class AnalysisReport:
    """Rapport complet et structuré d'une analyse de squat."""
    report_id: str
    lift_id: str
    created_at_iso: str
    input_summary: Dict[str, Any]
    metrics: SquatKinematicMetrics
    segmentation: SquatPhaseSegmentation
    warnings: List[str] = field(default_factory=list)
    artifacts: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id": self.report_id,
            "lift_id": self.lift_id,
            "created_at_iso": self.created_at_iso,
            "input_summary": self.input_summary,
            "metrics": self.metrics.to_dict(),
            "segmentation": self.segmentation.to_dict(),
            "warnings": list(self.warnings),
            "artifacts": dict(self.artifacts),
        }

    def to_json(self, indent: int = 2) -> str:
        """Sérialisation en chaîne JSON formatée."""
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> AnalysisReport:
        return cls(
            report_id=str(data["report_id"]),
            lift_id=str(data["lift_id"]),
            created_at_iso=str(data["created_at_iso"]),
            input_summary=dict(data.get("input_summary", {})),
            metrics=SquatKinematicMetrics.from_dict(data["metrics"]),
            segmentation=SquatPhaseSegmentation.from_dict(data["segmentation"]),
            warnings=list(data.get("warnings", [])),
            artifacts=dict(data.get("artifacts", {})),
        )

    @classmethod
    def from_json(cls, json_str: str) -> AnalysisReport:
        """Désérialisation depuis une chaîne JSON."""
        data = json.loads(json_str)
        return cls.from_dict(data)

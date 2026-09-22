"""Métriques cinématiques et indicateurs quantitatifs de performance."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from powerlifting_biomechanics.domain.types import ProofStatus


@dataclass(frozen=True)
class MetricValue:
    """Valeur quantifiée avec unité, incertitude type et statut de preuve."""
    name: str
    value: float
    unit: str
    uncertainty: float = 0.0
    proof_status: ProofStatus = ProofStatus.ESTIMATED
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "unit": self.unit,
            "uncertainty": self.uncertainty,
            "proof_status": self.proof_status.value,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> MetricValue:
        return cls(
            name=str(data["name"]),
            value=float(data["value"]),
            unit=str(data["unit"]),
            uncertainty=float(data.get("uncertainty", 0.0)),
            proof_status=ProofStatus(data.get("proof_status", ProofStatus.ESTIMATED.value)),
            description=str(data.get("description", "")),
        )


@dataclass(frozen=True)
class SquatKinematicMetrics:
    """Ensemble complet des métriques cinématiques calculées sur une répétition."""
    bar_horizontal_drift_mm: MetricValue
    mean_propulsive_velocity_mps: MetricValue
    peak_concentric_velocity_mps: MetricValue
    depth_margin_mm: MetricValue
    is_depth_valid: bool
    eccentric_duration_s: MetricValue
    concentric_duration_s: MetricValue
    total_rep_duration_s: MetricValue
    sticking_min_velocity_mps: Optional[MetricValue] = None
    min_knee_angle_deg: Optional[MetricValue] = None
    min_hip_angle_deg: Optional[MetricValue] = None
    max_trunk_inclination_deg: Optional[MetricValue] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "bar_horizontal_drift_mm": self.bar_horizontal_drift_mm.to_dict(),
            "mean_propulsive_velocity_mps": self.mean_propulsive_velocity_mps.to_dict(),
            "peak_concentric_velocity_mps": self.peak_concentric_velocity_mps.to_dict(),
            "depth_margin_mm": self.depth_margin_mm.to_dict(),
            "is_depth_valid": self.is_depth_valid,
            "eccentric_duration_s": self.eccentric_duration_s.to_dict(),
            "concentric_duration_s": self.concentric_duration_s.to_dict(),
            "total_rep_duration_s": self.total_rep_duration_s.to_dict(),
            "sticking_min_velocity_mps": (
                self.sticking_min_velocity_mps.to_dict() if self.sticking_min_velocity_mps else None
            ),
            "min_knee_angle_deg": (
                self.min_knee_angle_deg.to_dict() if self.min_knee_angle_deg else None
            ),
            "min_hip_angle_deg": (
                self.min_hip_angle_deg.to_dict() if self.min_hip_angle_deg else None
            ),
            "max_trunk_inclination_deg": (
                self.max_trunk_inclination_deg.to_dict() if self.max_trunk_inclination_deg else None
            ),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> SquatKinematicMetrics:
        sticking = (
            MetricValue.from_dict(data["sticking_min_velocity_mps"])
            if data.get("sticking_min_velocity_mps") is not None
            else None
        )
        min_knee = (
            MetricValue.from_dict(data["min_knee_angle_deg"])
            if data.get("min_knee_angle_deg") is not None
            else None
        )
        min_hip = (
            MetricValue.from_dict(data["min_hip_angle_deg"])
            if data.get("min_hip_angle_deg") is not None
            else None
        )
        max_trunk = (
            MetricValue.from_dict(data["max_trunk_inclination_deg"])
            if data.get("max_trunk_inclination_deg") is not None
            else None
        )
        return cls(
            bar_horizontal_drift_mm=MetricValue.from_dict(data["bar_horizontal_drift_mm"]),
            mean_propulsive_velocity_mps=MetricValue.from_dict(data["mean_propulsive_velocity_mps"]),
            peak_concentric_velocity_mps=MetricValue.from_dict(data["peak_concentric_velocity_mps"]),
            depth_margin_mm=MetricValue.from_dict(data["depth_margin_mm"]),
            is_depth_valid=bool(data["is_depth_valid"]),
            eccentric_duration_s=MetricValue.from_dict(data["eccentric_duration_s"]),
            concentric_duration_s=MetricValue.from_dict(data["concentric_duration_s"]),
            total_rep_duration_s=MetricValue.from_dict(data["total_rep_duration_s"]),
            sticking_min_velocity_mps=sticking,
            min_knee_angle_deg=min_knee,
            min_hip_angle_deg=min_hip,
            max_trunk_inclination_deg=max_trunk,
        )

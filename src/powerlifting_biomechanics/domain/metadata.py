"""Contrats de métadonnées et paramètres d'entrée d'analyse."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict

from powerlifting_biomechanics.domain.types import CameraView


@dataclass(frozen=True)
class Anthropometry:
    """Mesures anthropométriques externes mesurées sur l'athlète."""
    femur_length_m: float
    tibia_length_m: float
    torso_length_m: float
    foot_length_m: float
    measurement_tolerance_m: float = 0.01

    def __post_init__(self) -> None:
        if self.femur_length_m <= 0 or self.tibia_length_m <= 0:
            raise ValueError("Les longueurs segmentaires doivent être strictement positives.")
        if self.torso_length_m <= 0 or self.foot_length_m <= 0:
            raise ValueError("Les longueurs de tronc et pied doivent être strictement positives.")

    def to_dict(self) -> Dict[str, float]:
        return {
            "femur_length_m": self.femur_length_m,
            "tibia_length_m": self.tibia_length_m,
            "torso_length_m": self.torso_length_m,
            "foot_length_m": self.foot_length_m,
            "measurement_tolerance_m": self.measurement_tolerance_m,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Anthropometry:
        return cls(
            femur_length_m=float(data["femur_length_m"]),
            tibia_length_m=float(data["tibia_length_m"]),
            torso_length_m=float(data["torso_length_m"]),
            foot_length_m=float(data["foot_length_m"]),
            measurement_tolerance_m=float(data.get("measurement_tolerance_m", 0.01)),
        )


@dataclass(frozen=True)
class CameraMetadata:
    """Informations sur l'enregistrement vidéo et le cadrage."""
    nominal_framerate_fps: float
    resolution_width: int
    resolution_height: int
    view_type: CameraView = CameraView.SAGITTAL_LEFT

    def __post_init__(self) -> None:
        if self.nominal_framerate_fps <= 0:
            raise ValueError("Le framerate doit être strictement positif.")
        if self.resolution_width <= 0 or self.resolution_height <= 0:
            raise ValueError("La résolution vidéo doit être strictement positive.")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nominal_framerate_fps": self.nominal_framerate_fps,
            "resolution_width": self.resolution_width,
            "resolution_height": self.resolution_height,
            "view_type": self.view_type.value,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> CameraMetadata:
        return cls(
            nominal_framerate_fps=float(data["nominal_framerate_fps"]),
            resolution_width=int(data["resolution_width"]),
            resolution_height=int(data["resolution_height"]),
            view_type=CameraView(data.get("view_type", CameraView.SAGITTAL_LEFT.value)),
        )


@dataclass(frozen=True)
class AnalysisInput:
    """Contrat complet d'entrée d'une analyse de lift."""
    athlete_id: str
    lift_id: str
    video_path: str
    barbell_mass_kg: float
    athlete_mass_kg: float
    athlete_height_m: float
    anthropometry: Anthropometry
    camera_metadata: CameraMetadata
    config_version: str = "1.0.0"
    extra_metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.barbell_mass_kg <= 0:
            raise ValueError("La charge sur la barre doit être positive.")
        if self.athlete_mass_kg <= 0 or self.athlete_height_m <= 0:
            raise ValueError("La masse et la taille de l'athlète doivent être positives.")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "athlete_id": self.athlete_id,
            "lift_id": self.lift_id,
            "video_path": self.video_path,
            "barbell_mass_kg": self.barbell_mass_kg,
            "athlete_mass_kg": self.athlete_mass_kg,
            "athlete_height_m": self.athlete_height_m,
            "anthropometry": self.anthropometry.to_dict(),
            "camera_metadata": self.camera_metadata.to_dict(),
            "config_version": self.config_version,
            "extra_metadata": self.extra_metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> AnalysisInput:
        return cls(
            athlete_id=str(data["athlete_id"]),
            lift_id=str(data["lift_id"]),
            video_path=str(data["video_path"]),
            barbell_mass_kg=float(data["barbell_mass_kg"]),
            athlete_mass_kg=float(data["athlete_mass_kg"]),
            athlete_height_m=float(data["athlete_height_m"]),
            anthropometry=Anthropometry.from_dict(data["anthropometry"]),
            camera_metadata=CameraMetadata.from_dict(data["camera_metadata"]),
            config_version=str(data.get("config_version", "1.0.0")),
            extra_metadata=dict(data.get("extra_metadata", {})),
        )

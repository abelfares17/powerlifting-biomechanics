"""Structures des observations optiques brutes (perception)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from powerlifting_biomechanics.domain.geometry import BoundingBox2D, Keypoint2D, Point2D
from powerlifting_biomechanics.domain.types import AnatomicalLandmark, TrackingStatus


@dataclass(frozen=True)
class BarbellObservation:
    """Observation brute de la barre sur une frame en coordonnées pixels."""
    center_px: Point2D
    plate_diameter_px: Optional[float] = None
    confidence: float = 1.0
    tracking_status: TrackingStatus = TrackingStatus.TRACKED
    bbox_px: Optional[BoundingBox2D] = None

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(f"Confiance invalide : {self.confidence}")
        if self.plate_diameter_px is not None and self.plate_diameter_px <= 0:
            raise ValueError("Le diamètre du disque doit être positif.")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "center_px": self.center_px.to_dict(),
            "plate_diameter_px": self.plate_diameter_px,
            "confidence": self.confidence,
            "tracking_status": self.tracking_status.value,
            "bbox_px": self.bbox_px.to_dict() if self.bbox_px else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> BarbellObservation:
        return cls(
            center_px=Point2D.from_dict(data["center_px"]),
            plate_diameter_px=(
                float(data["plate_diameter_px"]) if data.get("plate_diameter_px") is not None else None
            ),
            confidence=float(data.get("confidence", 1.0)),
            tracking_status=TrackingStatus(data.get("tracking_status", TrackingStatus.TRACKED.value)),
            bbox_px=(
                BoundingBox2D.from_dict(data["bbox_px"]) if data.get("bbox_px") is not None else None
            ),
        )


@dataclass(frozen=True)
class FrameObservation:
    """Ensemble des observations optiques brutes pour une frame unique."""
    frame_index: int
    timestamp_s: float
    barbell: Optional[BarbellObservation] = None
    keypoints: Dict[AnatomicalLandmark, Keypoint2D] = field(default_factory=dict)
    quality_flags: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.frame_index < 0:
            raise ValueError("L'index de frame ne peut pas être négatif.")
        if self.timestamp_s < 0:
            raise ValueError("Le timestamp ne peut pas être négatif.")

    def get_landmark(self, landmark: AnatomicalLandmark) -> Optional[Keypoint2D]:
        """Récupère un keypoint par son landmark."""
        return self.keypoints.get(landmark)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "frame_index": self.frame_index,
            "timestamp_s": self.timestamp_s,
            "barbell": self.barbell.to_dict() if self.barbell else None,
            "keypoints": {
                lm.value: kp.to_dict() for lm, kp in self.keypoints.items()
            },
            "quality_flags": list(self.quality_flags),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> FrameObservation:
        kps_raw = data.get("keypoints", {})
        kps = {
            AnatomicalLandmark(k): Keypoint2D.from_dict(v)
            for k, v in kps_raw.items()
        }
        barbell = (
            BarbellObservation.from_dict(data["barbell"])
            if data.get("barbell") is not None
            else None
        )
        return cls(
            frame_index=int(data["frame_index"]),
            timestamp_s=float(data["timestamp_s"]),
            barbell=barbell,
            keypoints=kps,
            quality_flags=list(data.get("quality_flags", [])),
        )


@dataclass
class RawTimeSeries:
    """Série temporelle complète des observations brutes d'une vidéo."""
    frames: List[FrameObservation] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.frames)

    @property
    def duration_s(self) -> float:
        if not self.frames:
            return 0.0
        return self.frames[-1].timestamp_s - self.frames[0].timestamp_s

    def validate_monotonicity(self) -> bool:
        """Vérifie que les timestamps et indices de frames sont strictement croissants."""
        for i in range(1, len(self.frames)):
            if self.frames[i].timestamp_s <= self.frames[i - 1].timestamp_s:
                return False
            if self.frames[i].frame_index <= self.frames[i - 1].frame_index:
                return False
        return True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "frame_count": len(self.frames),
            "duration_s": self.duration_s,
            "frames": [f.to_dict() for f in self.frames],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> RawTimeSeries:
        frames = [FrameObservation.from_dict(f) for f in data.get("frames", [])]
        ts = cls(frames=frames)
        if not ts.validate_monotonicity():
            raise ValueError("La série temporelle contient des timestamps non strictement croissants.")
        return ts

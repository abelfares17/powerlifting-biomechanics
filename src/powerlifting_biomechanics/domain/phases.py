"""Segmentation temporelle des phases et événements du squat."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from powerlifting_biomechanics.domain.types import SquatPhase


@dataclass(frozen=True)
class PhaseEvent:
    """Événement instantané ponctuel marquant une transition de phase."""
    phase: SquatPhase
    timestamp_s: float
    frame_index: int
    confidence: float = 1.0
    description: str = ""

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(f"Confiance invalide : {self.confidence}")
        if self.timestamp_s < 0:
            raise ValueError("Le timestamp ne peut pas être négatif.")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "phase": self.phase.value,
            "timestamp_s": self.timestamp_s,
            "frame_index": self.frame_index,
            "confidence": self.confidence,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PhaseEvent:
        return cls(
            phase=SquatPhase(data["phase"]),
            timestamp_s=float(data["timestamp_s"]),
            frame_index=int(data["frame_index"]),
            confidence=float(data.get("confidence", 1.0)),
            description=str(data.get("description", "")),
        )


@dataclass(frozen=True)
class PhaseInterval:
    """Intervalle temporel délimitant la durée d'une phase continue."""
    phase: SquatPhase
    start_timestamp_s: float
    end_timestamp_s: float
    start_frame_index: int
    end_frame_index: int

    def __post_init__(self) -> None:
        if self.end_timestamp_s < self.start_timestamp_s:
            raise ValueError("La fin d'une phase ne peut précéder son début.")
        if self.end_frame_index < self.start_frame_index:
            raise ValueError("L'index de frame terminal ne peut précéder l'index initial.")

    @property
    def duration_s(self) -> float:
        """Durée de l'intervalle en secondes."""
        return self.end_timestamp_s - self.start_timestamp_s

    def to_dict(self) -> Dict[str, Any]:
        return {
            "phase": self.phase.value,
            "start_timestamp_s": self.start_timestamp_s,
            "end_timestamp_s": self.end_timestamp_s,
            "start_frame_index": self.start_frame_index,
            "end_frame_index": self.end_frame_index,
            "duration_s": self.duration_s,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PhaseInterval:
        return cls(
            phase=SquatPhase(data["phase"]),
            start_timestamp_s=float(data["start_timestamp_s"]),
            end_timestamp_s=float(data["end_timestamp_s"]),
            start_frame_index=int(data["start_frame_index"]),
            end_frame_index=int(data["end_frame_index"]),
        )


@dataclass
class SquatPhaseSegmentation:
    """Découpage complet des événements et intervalles d'une répétition."""
    lift_id: str
    events: List[PhaseEvent] = field(default_factory=list)
    intervals: List[PhaseInterval] = field(default_factory=list)

    def get_event(self, phase: SquatPhase) -> Optional[PhaseEvent]:
        """Recherche le premier événement correspondant à la phase demandée."""
        for ev in self.events:
            if ev.phase == phase:
                return ev
        return None

    def get_interval(self, phase: SquatPhase) -> Optional[PhaseInterval]:
        """Recherche l'intervalle correspondant à la phase demandée."""
        for it in self.intervals:
            if it.phase == phase:
                return it
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "lift_id": self.lift_id,
            "events": [ev.to_dict() for ev in self.events],
            "intervals": [it.to_dict() for it in self.intervals],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> SquatPhaseSegmentation:
        return cls(
            lift_id=str(data["lift_id"]),
            events=[PhaseEvent.from_dict(ev) for ev in data.get("events", [])],
            intervals=[PhaseInterval.from_dict(it) for it in data.get("intervals", [])],
        )

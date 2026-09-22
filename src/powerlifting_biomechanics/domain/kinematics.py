"""États cinématiques reconstruits et filtrés dans le repère monde."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.types import AnatomicalLandmark, JointType, ProofStatus


@dataclass(frozen=True)
class KinematicState1D:
    """État cinématique 1D d'une coordonnée (position, vitesse, accélération)."""
    position: float
    velocity: float
    acceleration: float
    uncertainty_position: float = 0.0
    uncertainty_velocity: float = 0.0
    uncertainty_acceleration: float = 0.0
    proof_status: ProofStatus = ProofStatus.ESTIMATED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "position": self.position,
            "velocity": self.velocity,
            "acceleration": self.acceleration,
            "uncertainty_position": self.uncertainty_position,
            "uncertainty_velocity": self.uncertainty_velocity,
            "uncertainty_acceleration": self.uncertainty_acceleration,
            "proof_status": self.proof_status.value,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> KinematicState1D:
        return cls(
            position=float(data["position"]),
            velocity=float(data["velocity"]),
            acceleration=float(data["acceleration"]),
            uncertainty_position=float(data.get("uncertainty_position", 0.0)),
            uncertainty_velocity=float(data.get("uncertainty_velocity", 0.0)),
            uncertainty_acceleration=float(data.get("uncertainty_acceleration", 0.0)),
            proof_status=ProofStatus(data.get("proof_status", ProofStatus.ESTIMATED.value)),
        )


@dataclass(frozen=True)
class KinematicPoint2D:
    """Position, vitesse et accélération 2D d'un point dans le plan sagittal."""
    x: KinematicState1D
    y: KinematicState1D

    @property
    def speed(self) -> float:
        """Vitesse scalaire euclidienne."""
        import math
        return math.hypot(self.x.velocity, self.y.velocity)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "x": self.x.to_dict(),
            "y": self.y.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> KinematicPoint2D:
        return cls(
            x=KinematicState1D.from_dict(data["x"]),
            y=KinematicState1D.from_dict(data["y"]),
        )


@dataclass(frozen=True)
class JointAngleState:
    """État angulaire d'une articulation (angle, vitesse et accélération angulaires)."""
    joint_type: JointType
    angle_deg: float
    angular_velocity_deg_s: float
    angular_acceleration_deg_s2: float
    uncertainty_deg: float = 0.0
    proof_status: ProofStatus = ProofStatus.ESTIMATED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "joint_type": self.joint_type.value,
            "angle_deg": self.angle_deg,
            "angular_velocity_deg_s": self.angular_velocity_deg_s,
            "angular_acceleration_deg_s2": self.angular_acceleration_deg_s2,
            "uncertainty_deg": self.uncertainty_deg,
            "proof_status": self.proof_status.value,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> JointAngleState:
        return cls(
            joint_type=JointType(data["joint_type"]),
            angle_deg=float(data["angle_deg"]),
            angular_velocity_deg_s=float(data["angular_velocity_deg_s"]),
            angular_acceleration_deg_s2=float(data["angular_acceleration_deg_s2"]),
            uncertainty_deg=float(data.get("uncertainty_deg", 0.0)),
            proof_status=ProofStatus(data.get("proof_status", ProofStatus.ESTIMATED.value)),
        )


@dataclass(frozen=True)
class FilteredFrameState:
    """État cinématique complet reconstruit et calibré pour une frame."""
    frame_index: int
    timestamp_s: float
    scale_m_per_px: float
    barbell: KinematicPoint2D
    joints: Dict[JointType, JointAngleState] = field(default_factory=dict)
    landmarks: Dict[AnatomicalLandmark, Point2D] = field(default_factory=dict)
    constraint_violations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "frame_index": self.frame_index,
            "timestamp_s": self.timestamp_s,
            "scale_m_per_px": self.scale_m_per_px,
            "barbell": self.barbell.to_dict(),
            "joints": {jt.value: js.to_dict() for jt, js in self.joints.items()},
            "landmarks": {lm.value: pt.to_dict() for lm, pt in self.landmarks.items()},
            "constraint_violations": list(self.constraint_violations),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> FilteredFrameState:
        joints = {
            JointType(k): JointAngleState.from_dict(v)
            for k, v in data.get("joints", {}).items()
        }
        landmarks = {
            AnatomicalLandmark(k): Point2D.from_dict(v)
            for k, v in data.get("landmarks", {}).items()
        }
        return cls(
            frame_index=int(data["frame_index"]),
            timestamp_s=float(data["timestamp_s"]),
            scale_m_per_px=float(data["scale_m_per_px"]),
            barbell=KinematicPoint2D.from_dict(data["barbell"]),
            joints=joints,
            landmarks=landmarks,
            constraint_violations=list(data.get("constraint_violations", [])),
        )

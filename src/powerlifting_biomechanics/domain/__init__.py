"""Package domain : Contrats de données, types et entités du système."""

from powerlifting_biomechanics.domain.geometry import (
    BoundingBox2D,
    Keypoint2D,
    Point2D,
    Vector2D,
)
from powerlifting_biomechanics.domain.kinematics import (
    FilteredFrameState,
    JointAngleState,
    KinematicPoint2D,
    KinematicState1D,
)
from powerlifting_biomechanics.domain.metadata import (
    AnalysisInput,
    Anthropometry,
    CameraMetadata,
)
from powerlifting_biomechanics.domain.metrics import (
    MetricValue,
    SquatKinematicMetrics,
)
from powerlifting_biomechanics.domain.observations import (
    BarbellObservation,
    FrameObservation,
    RawTimeSeries,
)
from powerlifting_biomechanics.domain.phases import (
    PhaseEvent,
    PhaseInterval,
    SquatPhaseSegmentation,
)
from powerlifting_biomechanics.domain.report import AnalysisReport
from powerlifting_biomechanics.domain.types import (
    AnatomicalLandmark,
    CameraView,
    JointType,
    ProofStatus,
    SquatPhase,
    TrackingStatus,
)

__all__ = [
    # Types
    "ProofStatus",
    "CameraView",
    "SquatPhase",
    "JointType",
    "AnatomicalLandmark",
    "TrackingStatus",
    # Geometry
    "Point2D",
    "Vector2D",
    "BoundingBox2D",
    "Keypoint2D",
    # Metadata
    "Anthropometry",
    "CameraMetadata",
    "AnalysisInput",
    # Observations
    "BarbellObservation",
    "FrameObservation",
    "RawTimeSeries",
    # Kinematics
    "KinematicState1D",
    "KinematicPoint2D",
    "JointAngleState",
    "FilteredFrameState",
    # Phases
    "PhaseEvent",
    "PhaseInterval",
    "SquatPhaseSegmentation",
    # Metrics
    "MetricValue",
    "SquatKinematicMetrics",
    # Report
    "AnalysisReport",
]

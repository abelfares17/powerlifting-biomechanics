"""Orchestration bout-en-bout du Jalon 2A (analyse cinématique barre seule)."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from powerlifting_biomechanics.barbell.tracker import (
    BarbellTracker,
    BarbellTrackerConfig,
    InitialBarbellSelection,
    select_initial_barbell_interactive,
)
from powerlifting_biomechanics.biomechanics.barbell_phases import (
    BarbellPhaseSegmenter,
    BarbellRepMetrics,
    PhaseDetectionConfig,
)
from powerlifting_biomechanics.calibration.barbell_plane import (
    STANDARD_OLYMPIC_PLATE_DIAMETER_M,
    BarbellPlaneCalibration,
)
from powerlifting_biomechanics.domain.kinematics import FilteredFrameState
from powerlifting_biomechanics.domain.observations import RawTimeSeries
from powerlifting_biomechanics.domain.phases import SquatPhaseSegmentation
from powerlifting_biomechanics.state_estimation.barbell_kinematics import (
    BarbellFilterConfig,
    BarbellKinematicsEstimator,
)
from powerlifting_biomechanics.video.reader import (
    VideoMetadata,
    VideoReader,
    probe_video_metadata,
)


@dataclass(frozen=True)
class BarbellPipelineConfig:
    """Configuration complète et reproductible d'une exécution du Jalon 2A."""

    lift_id: str
    video_path: Path
    output_dir: Path
    facing_sign: int = -1
    plate_diameter_m: float = STANDARD_OLYMPIC_PLATE_DIAMETER_M
    camera_roll_rad: float = 0.0
    diameter_uncertainty_px: float = 3.0
    detection_uncertainty_px: float = 2.0
    tracker: BarbellTrackerConfig = BarbellTrackerConfig()
    filtering: BarbellFilterConfig = BarbellFilterConfig()
    phases: PhaseDetectionConfig = PhaseDetectionConfig()


@dataclass(frozen=True)
class BarbellPipelineResult:
    """Artefacts en mémoire produits par le pipeline du Jalon 2A."""

    metadata: VideoMetadata
    raw_series: RawTimeSeries
    filtered_states: list[FilteredFrameState]
    segmentation: SquatPhaseSegmentation
    metrics: BarbellRepMetrics


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def run_barbell_pipeline(
    config: BarbellPipelineConfig,
    initial_selection: InitialBarbellSelection | None = None,
) -> BarbellPipelineResult:
    """Exécute le pipeline complet Jalon 2A : vidéo -> tracking -> cinématique -> phases."""
    video_path = Path(config.video_path)
    output_dir = Path(config.output_dir)

    # 1. Métadonnées et lecteur vidéo
    metadata = probe_video_metadata(video_path)
    reader = VideoReader(video_path)

    # 2. Sélection initiale (interactive si non fournie)
    if initial_selection is None:
        first_frame = reader.read_frame(0)
        initial_selection = select_initial_barbell_interactive(
            first_frame.image_bgr,
            frame_index=first_frame.frame_index,
        )

    # 3. Suivi optique de la barre
    tracker = BarbellTracker(config=config.tracker)
    raw_series = tracker.track_sequence(reader.iter_frames(), initial_selection)

    # 4. Calibration du plan de la barre
    calibration = BarbellPlaneCalibration(
        plate_diameter_px=initial_selection.plate_diameter_px,
        origin_px=initial_selection.sleeve_bbox_px.center,
        facing_sign=config.facing_sign,
        camera_roll_rad=config.camera_roll_rad,
        plate_diameter_m=config.plate_diameter_m,
        diameter_uncertainty_px=config.diameter_uncertainty_px,
        detection_uncertainty_px=config.detection_uncertainty_px,
    )

    # 5. Filtrage et cinématique (position, vitesse, accélération)
    estimator = BarbellKinematicsEstimator(config=config.filtering)
    filtered_states = estimator.estimate(raw_series, calibration)

    # 6. Segmentation des phases et calcul des métriques
    segmenter = BarbellPhaseSegmenter(config=config.phases)
    segmentation = segmenter.segment(config.lift_id, filtered_states)
    metrics = segmenter.compute_metrics(filtered_states, segmentation)

    # 7. Export des artefacts JSON
    output_dir.mkdir(parents=True, exist_ok=True)
    _write_json(output_dir / "raw_barbell.json", raw_series.to_dict())
    _write_json(
        output_dir / "filtered_states.json",
        [state.to_dict() for state in filtered_states],
    )
    _write_json(output_dir / "phases.json", segmentation.to_dict())
    _write_json(output_dir / "metrics.json", metrics.to_dict())

    return BarbellPipelineResult(
        metadata=metadata,
        raw_series=raw_series,
        filtered_states=filtered_states,
        segmentation=segmentation,
        metrics=metrics,
    )

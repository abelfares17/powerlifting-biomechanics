"""Orchestration bout-en-bout du Jalon 2B (squat sagittal 2D complet sans épaule)."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Optional, Sequence

from powerlifting_biomechanics.barbell.tracker import InitialBarbellSelection
from powerlifting_biomechanics.biomechanics.barbell_phases import (
    BarbellPhaseSegmenter,
    BarbellRepMetrics,
)
from powerlifting_biomechanics.biomechanics.squat_kinematics import (
    Squat2DBiomechanicsSummary,
    compute_squat_biomechanics_summary,
)
from powerlifting_biomechanics.calibration.athlete_plane import (
    AthletePlaneCalibration,
    anchor_barbell_in_athlete_frame,
)
from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.kinematics import FilteredFrameState
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.phases import SquatPhaseSegmentation
from powerlifting_biomechanics.domain.types import AnatomicalLandmark, JointType, SquatPhase
from powerlifting_biomechanics.pipelines.barbell_pipeline import (
    BarbellPipelineConfig,
    run_barbell_pipeline,
)
from powerlifting_biomechanics.pose.lower_body import (
    InitialLowerBodySelection,
    LowerBodyFrameObservation,
    LowerBodyTracker,
    LowerBodyTrackerConfig,
    save_lower_body_observations,
    select_lower_body_interactive,
)
from powerlifting_biomechanics.state_estimation.constrained_ik import (
    ConstrainedIKConfig,
    ConstrainedSquatIK,
    IKDiagnostics,
)
from powerlifting_biomechanics.video.reader import (
    VideoMetadata,
    VideoReader,
    probe_video_metadata,
)


@dataclass(frozen=True)
class Squat2DPipelineConfig:
    """Configuration complète du Jalon 2B (membre inférieur + IK + quasi statique)."""

    lift_id: str
    video_path: Path
    output_dir: Path
    anthropometry: Anthropometry
    athlete_mass_kg: float
    barbell_mass_kg: float
    facing_sign: int = -1
    relative_bar_position: float = 0.85
    standing_trunk_angle_deg: float = 87.0
    camera_roll_rad: float = 0.0
    reuse_barbell_dir: Optional[Path] = None
    lower_body_tracker: LowerBodyTrackerConfig = LowerBodyTrackerConfig()
    ik: ConstrainedIKConfig = ConstrainedIKConfig()
    render_overlay_video: bool = True


@dataclass(frozen=True)
class Squat2DPipelineResult:
    """Ensemble des résultats en mémoire du Jalon 2B."""

    metadata: VideoMetadata
    athlete_calibration: AthletePlaneCalibration
    lower_body_observations: list[LowerBodyFrameObservation]
    enriched_states: list[FilteredFrameState]
    ik_diagnostics: IKDiagnostics
    segmentation: SquatPhaseSegmentation
    barbell_metrics: BarbellRepMetrics
    biomechanics: Squat2DBiomechanicsSummary
    overlay_video_path: Optional[Path] = None


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _load_existing_barbell_stage(
    barbell_dir: Path,
) -> tuple[list[FilteredFrameState], SquatPhaseSegmentation, BarbellRepMetrics]:
    """Recharge les sorties du Jalon 2A pour éviter de ré-annoter la barre."""
    states_raw = json.loads((barbell_dir / "filtered_states.json").read_text(encoding="utf-8"))
    phases_raw = json.loads((barbell_dir / "phases.json").read_text(encoding="utf-8"))

    barbell_states = [FilteredFrameState.from_dict(item) for item in states_raw]
    segmentation = SquatPhaseSegmentation.from_dict(phases_raw)
    barbell_metrics = BarbellPhaseSegmenter().compute_metrics(barbell_states, segmentation)
    return barbell_states, segmentation, barbell_metrics


def render_skeleton_overlay_video(
    video_path: Path,
    enriched_states: Sequence[FilteredFrameState],
    athlete_calib: AthletePlaneCalibration,
    output_video_path: Path,
    fps: float,
) -> Path:
    """Superpose le squelette rigide reconstruit (tibia/fémur/tronc/barre) sur la vidéo."""
    import cv2

    reader = VideoReader(video_path)
    first = reader.read_frame(0)
    img_h, img_w = first.image_bgr.shape[:2]

    output_video_path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(output_video_path), fourcc, fps, (img_w, img_h))
    if not writer.isOpened():
        raise RuntimeError(f"Impossible de créer la vidéo overlay : {output_video_path}")

    state_by_frame = {s.frame_index: s for s in enriched_states}
    segments = (
        (AnatomicalLandmark.HEEL, AnatomicalLandmark.TOE, (255, 190, 0)),
        (AnatomicalLandmark.ANKLE, AnatomicalLandmark.KNEE, (0, 255, 120)),
        (AnatomicalLandmark.KNEE, AnatomicalLandmark.HIP, (0, 220, 255)),
        (AnatomicalLandmark.HIP, AnatomicalLandmark.SHOULDER, (255, 100, 220)),
    )

    try:
        for frame in reader.iter_frames():
            img = frame.image_bgr.copy()
            state = state_by_frame.get(frame.frame_index)
            if state is not None and state.landmarks:
                px_map = {
                    lm: athlete_calib.world_to_pixel(pt_w)
                    for lm, pt_w in state.landmarks.items()
                }
                for lm_a, lm_b, color in segments:
                    pa, pb = px_map[lm_a], px_map[lm_b]
                    cv2.line(
                        img,
                        (int(round(pa.x)), int(round(pa.y))),
                        (int(round(pb.x)), int(round(pb.y))),
                        color,
                        4,
                        cv2.LINE_AA,
                    )
                for lm, pt in px_map.items():
                    c = (0, 0, 255) if lm == AnatomicalLandmark.BARBELL_CENTER else (255, 255, 255)
                    r = 8 if lm == AnatomicalLandmark.BARBELL_CENTER else 6
                    cv2.circle(img, (int(round(pt.x)), int(round(pt.y))), r, c, -1)

                # Bandeau télémétrie en direct
                knee_deg = state.joints[JointType.KNEE].angle_deg
                hip_deg = state.joints[JointType.HIP].angle_deg
                trunk_deg = state.joints[JointType.TRUNK].angle_deg
                vy = state.barbell.y.velocity
                cv2.rectangle(img, (0, 0), (img_w, 68), (20, 20, 20), -1)
                hud = (
                    f"t={state.timestamp_s:4.2f}s | Vy={vy:+5.2f} m/s | "
                    f"Genou={knee_deg:5.1f} deg | Hanche={hip_deg:5.1f} deg | Tronc={trunk_deg:4.1f} deg"
                )
                cv2.putText(img, hud, (15, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (255, 255, 255), 2, cv2.LINE_AA)
            writer.write(img)
    finally:
        writer.release()

    return output_video_path


def run_squat_2d_pipeline(
    config: Squat2DPipelineConfig,
    lower_body_selection: InitialLowerBodySelection | None = None,
    barbell_selection: InitialBarbellSelection | None = None,
) -> Squat2DPipelineResult:
    """Exécute le pipeline complet Jalon 2B sur un clip de squat de profil."""
    video_path = Path(config.video_path)
    output_dir = Path(config.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    metadata = probe_video_metadata(video_path)
    reader = VideoReader(video_path)

    # 1. Récupérer ou exécuter le Jalon 2A (trajectoire métrique de la barre + phases)
    reuse_dir = config.reuse_barbell_dir or output_dir
    if (reuse_dir / "filtered_states.json").exists() and (reuse_dir / "phases.json").exists():
        barbell_states, segmentation, barbell_metrics = _load_existing_barbell_stage(reuse_dir)
    else:
        barbell_result = run_barbell_pipeline(
            BarbellPipelineConfig(
                lift_id=config.lift_id,
                video_path=video_path,
                output_dir=output_dir,
                facing_sign=config.facing_sign,
                camera_roll_rad=config.camera_roll_rad,
            ),
            initial_selection=barbell_selection,
        )
        barbell_states = barbell_result.filtered_states
        segmentation = barbell_result.segmentation
        barbell_metrics = barbell_result.metrics

    # 2. Sélection initiale du membre inférieur (5 points sur la frame 0)
    if lower_body_selection is None:
        first_frame = reader.read_frame(0)
        lower_body_selection = select_lower_body_interactive(
            first_frame.image_bgr,
            frame_index=first_frame.frame_index,
            anthropometry=config.anthropometry,
        )

    # 3. Suivi optique de knee et hip (heel/toe/ankle fixes au sol)
    lb_tracker = LowerBodyTracker(config=config.lower_body_tracker)
    lower_body_obs = lb_tracker.track_sequence(reader.iter_frames(), lower_body_selection)

    # 4. Calibration du plan athlète (L_tibia, L_femur) + ancrage 2-plans de la barre
    # On ancre la barre sur DESCENT_START (après le brace, quand la barre est plaquée sur le dos)
    athlete_calib = AthletePlaneCalibration.from_standing_landmarks(
        heel_px=lower_body_selection.heel_px,
        ankle_px=lower_body_selection.ankle_px,
        knee_px=lower_body_selection.knee_px,
        hip_px=lower_body_selection.hip_px,
        anthropometry=config.anthropometry,
        facing_sign=config.facing_sign,
        camera_roll_rad=config.camera_roll_rad,
    )
    idx_by_frame = {s.frame_index: i for i, s in enumerate(barbell_states)}
    ev_descent = segmentation.get_event(SquatPhase.DESCENT_START)
    anchor_index = (
        idx_by_frame[ev_descent.frame_index]
        if ev_descent is not None and ev_descent.frame_index in idx_by_frame
        else 0
    )
    hip_anchor_world = athlete_calib.pixel_to_world(lower_body_obs[anchor_index].hip_px)
    ankle_world = athlete_calib.pixel_to_world(lower_body_selection.ankle_px)

    barbell_disps = [
        Point2D(s.barbell.x.position, s.barbell.y.position)
        for s in barbell_states
    ]
    barbell_world_positions = anchor_barbell_in_athlete_frame(
        barbell_displacements_m=barbell_disps,
        hip_start_world=hip_anchor_world,
        torso_length_m=config.anthropometry.torso_length_m,
        relative_bar_position=config.relative_bar_position,
        standing_trunk_angle_deg=config.standing_trunk_angle_deg,
        anchor_index=anchor_index,
    )

    # 5. Cinématique inverse contrainte (sans shoulder) + filtrage angulaire
    ik_solver = ConstrainedSquatIK(
        anthropometry=config.anthropometry,
        athlete_mass_kg=config.athlete_mass_kg,
        ankle_world=ankle_world,
        relative_bar_position=config.relative_bar_position,
        config=config.ik,
    )
    enriched_states, ik_diag = ik_solver.reconstruct_sequence(
        barbell_states=barbell_states,
        lower_body_obs=lower_body_obs,
        athlete_calib=athlete_calib,
        barbell_world_positions=barbell_world_positions,
    )

    # 6. Métriques cinématiques complètes, hip shoot & moments quasi statiques
    biomechanics = compute_squat_biomechanics_summary(
        states=enriched_states,
        segment_angles_deg=ik_diag.segment_angles_deg,
        segmentation=segmentation,
        barbell_metrics=barbell_metrics,
        anthropometry=config.anthropometry,
        athlete_mass_kg=config.athlete_mass_kg,
        barbell_mass_kg=config.barbell_mass_kg,
        relative_bar_position=config.relative_bar_position,
    )

    # 7. Exports JSON + vidéo overlay optionnelle
    _write_json(output_dir / "lower_body_selection.json", lower_body_selection.to_dict())
    _write_json(output_dir / "lower_body_raw.json", save_lower_body_observations(lower_body_obs))
    _write_json(
        output_dir / "squat_2d_states.json",
        [state.to_dict() for state in enriched_states],
    )
    _write_json(
        output_dir / "squat_2d_summary.json",
        {
            "lift_id": config.lift_id,
            "athlete_scale_m_per_px": athlete_calib.scale_m_per_px,
            "scale_discrepancy_ratio": athlete_calib.scale_discrepancy_ratio,
            "ik_mean_rmse_m": ik_diag.mean_rmse_m,
            "ik_max_rmse_m": ik_diag.max_rmse_m,
            "ik_flagged_frames": ik_diag.flagged_frame_count,
            "biomechanics": biomechanics.to_dict(),
        },
    )

    overlay_path: Optional[Path] = None
    if config.render_overlay_video:
        overlay_path = render_skeleton_overlay_video(
            video_path=video_path,
            enriched_states=enriched_states,
            athlete_calib=athlete_calib,
            output_video_path=output_dir / "skeleton_overlay.mp4",
            fps=metadata.avg_fps,
        )

    return Squat2DPipelineResult(
        metadata=metadata,
        athlete_calibration=athlete_calib,
        lower_body_observations=lower_body_obs,
        enriched_states=enriched_states,
        ik_diagnostics=ik_diag,
        segmentation=segmentation,
        barbell_metrics=barbell_metrics,
        biomechanics=biomechanics,
        overlay_video_path=overlay_path,
    )

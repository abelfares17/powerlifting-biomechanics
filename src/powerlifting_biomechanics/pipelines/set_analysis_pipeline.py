"""Pipeline Jalon 4 : séries multi-répétitions, pose auto YOLO et suivi de bloc."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

import numpy as np

from powerlifting_biomechanics.barbell.tracker import (
    BarbellTracker,
    BarbellTrackerConfig,
    InitialBarbellSelection,
    select_initial_barbell_interactive,
)
from powerlifting_biomechanics.biomechanics.multi_rep import (
    BarbellMultiRepSegmenter,
    DetectedRepWindow,
    MultiRepConfig,
    SetBarbellSummary,
)
from powerlifting_biomechanics.biomechanics.squat_kinematics import (
    Squat2DBiomechanicsSummary,
    compute_squat_biomechanics_summary,
)
from powerlifting_biomechanics.calibration.athlete_plane import (
    AthletePlaneCalibration,
    anchor_barbell_in_athlete_frame,
)
from powerlifting_biomechanics.calibration.barbell_plane import (
    STANDARD_OLYMPIC_PLATE_DIAMETER_M,
    BarbellPlaneCalibration,
)
from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.kinematics import FilteredFrameState
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.observations import RawTimeSeries
from powerlifting_biomechanics.domain.types import SquatPhase
from powerlifting_biomechanics.pipelines.squat_2d_pipeline import (
    render_skeleton_overlay_video,
)
from powerlifting_biomechanics.pose.lower_body import (
    InitialLowerBodySelection,
    LowerBodyFrameObservation,
    LowerBodyTracker,
    save_lower_body_observations,
    select_lower_body_interactive,
)
from powerlifting_biomechanics.pose.yolo_lower_body import (
    YoloLowerBodyDetector,
    YoloPoseConfig,
)
from powerlifting_biomechanics.state_estimation.barbell_kinematics import (
    BarbellFilterConfig,
    BarbellKinematicsEstimator,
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
class SquatSetPipelineConfig:
    """Configuration complète d'analyse d'une série (1 à N reps)."""

    set_id: str
    video_path: Path
    output_dir: Path
    anthropometry: Anthropometry
    athlete_mass_kg: float
    barbell_mass_kg: float
    session_date: str = ""
    block_week: Optional[int] = None
    facing_sign: int = -1
    relative_bar_position: float = 0.85
    standing_trunk_angle_deg: float = 87.0
    plate_diameter_m: float = STANDARD_OLYMPIC_PLATE_DIAMETER_M
    pose_backend: str = "yolo"  # "yolo" (auto, 0 clic jambe) ou "csrt" (manuel)
    yolo_model_name: str = "data/reference/models/yolo11s-pose.pt"
    estimate_knee_out_angle: bool = True
    reuse_barbell_dir: Optional[Path] = None
    reuse_pose_dir: Optional[Path] = None
    barbell_tracker: BarbellTrackerConfig = BarbellTrackerConfig()
    barbell_filter: BarbellFilterConfig = BarbellFilterConfig(max_consecutive_missing_frames=20)
    multi_rep: MultiRepConfig = MultiRepConfig()
    ik: ConstrainedIKConfig = ConstrainedIKConfig(
        weight_knee=1.5,
        weight_hip=1.0,
        weight_hip_with_shoulder=0.6,
        weight_shoulder=1.5,
        bar_posterior_offset_m=0.05,
        weight_smoothness=0.005,
        angle_cutoff_hz=3.0,
        estimate_knee_out_angle=True,
        weight_cop=0.5,
    )
    render_overlay_video: bool = True


@dataclass(frozen=True)
class RepBiomechanicsResult:
    """Résultats complets pour une répétition au sein d'une série."""

    rep_number: int
    window: DetectedRepWindow
    biomechanics: Squat2DBiomechanicsSummary
    mean_ik_rmse_m: float
    occluded_frames: int

    def to_summary_dict(self) -> Dict[str, Any]:
        bm = self.biomechanics
        km = bm.kinematic_metrics
        bar = self.window.barbell_metrics
        return {
            "rep_number": self.rep_number,
            "mcv_mps": bar.mean_concentric_velocity_mps.value,
            "v_peak_mps": bar.peak_concentric_velocity_mps.value,
            "rom_m": bar.bar_vertical_rom_m.value,
            "drift_x_mm": bar.bar_horizontal_drift_mm.value,
            "t_ecc_s": bar.eccentric_duration_s.value,
            "t_conc_s": bar.concentric_duration_s.value,
            "sticking_v_min_mps": (
                bar.sticking_min_velocity_mps.value
                if bar.sticking_min_velocity_mps is not None
                else None
            ),
            "sticking_duration_s": (
                bar.sticking_duration_s.value
                if bar.sticking_duration_s is not None
                else None
            ),
            "depth_proxy_mm": km.depth_margin_mm.value,
            "min_knee_angle_deg": km.min_knee_angle_deg.value if km.min_knee_angle_deg else None,
            "min_hip_angle_deg": km.min_hip_angle_deg.value if km.min_hip_angle_deg else None,
            "max_trunk_inclination_deg": (
                km.max_trunk_inclination_deg.value if km.max_trunk_inclination_deg else None
            ),
            "knee_hip_lead_s": (
                bm.knee_hip_extension_lead_s.value if bm.knee_hip_extension_lead_s else None
            ),
            "trunk_pitch_drop_deg": (
                bm.trunk_pitch_drop_out_of_hole_deg.value
                if bm.trunk_pitch_drop_out_of_hole_deg
                else None
            ),
            "bottom_knee_torque_nm": bm.bottom_knee_torque_nm.value,
            "bottom_hip_torque_nm": bm.bottom_hip_torque_nm.value,
            "sticking_knee_torque_nm": (
                bm.sticking_knee_torque_nm.value if bm.sticking_knee_torque_nm else None
            ),
            "sticking_hip_torque_nm": (
                bm.sticking_hip_torque_nm.value if bm.sticking_hip_torque_nm else None
            ),
            "peak_knee_torque_nm": bm.peak_knee_torque_nm.value,
            "peak_hip_torque_nm": bm.peak_hip_torque_nm.value,
            "mean_ik_rmse_cm": self.mean_ik_rmse_m * 100.0,
            "occluded_frames": self.occluded_frames,
        }


@dataclass(frozen=True)
class SquatSetPipelineResult:
    """Résultat complet d'une analyse de série multi-reps."""

    metadata: VideoMetadata
    pose_backend: str
    athlete_calibration: AthletePlaneCalibration
    barbell_set_summary: SetBarbellSummary
    enriched_states: list[FilteredFrameState]
    ik_diagnostics: IKDiagnostics
    reps: tuple[RepBiomechanicsResult, ...]
    overlay_video_path: Optional[Path] = None
    barbell_mass_kg: float = 0.0


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_squat_set_pipeline(
    config: SquatSetPipelineConfig,
    barbell_selection: InitialBarbellSelection | None = None,
    lower_body_selection: InitialLowerBodySelection | None = None,
) -> SquatSetPipelineResult:
    """Exécute le pipeline multi-reps sur une série complète (1 clic barre, 0 clic jambe en mode YOLO)."""
    video_path = Path(config.video_path)
    output_dir = Path(config.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    metadata = probe_video_metadata(video_path)
    reader = VideoReader(video_path)

    # 1. Trajectoire barre (réutilise raw_barbell.json si déjà suivi ; recalcule toujours le filtrage si barbell_selection est fourni)
    reuse_dir = config.reuse_barbell_dir or output_dir
    raw_path = reuse_dir / "raw_barbell.json"
    filt_path = reuse_dir / "filtered_states.json"
    if raw_path.exists() and barbell_selection is not None:
        raw_series = RawTimeSeries.from_dict(json.loads(raw_path.read_text(encoding="utf-8")))
        bar_calib = BarbellPlaneCalibration(
            plate_diameter_px=barbell_selection.plate_diameter_px,
            origin_px=barbell_selection.sleeve_bbox_px.center,
            facing_sign=config.facing_sign,
            plate_diameter_m=config.plate_diameter_m,
        )
        barbell_states = BarbellKinematicsEstimator(config=config.barbell_filter).estimate(
            raw_series, bar_calib
        )
        _write_json(output_dir / "filtered_states.json", [s.to_dict() for s in barbell_states])
    elif raw_path.exists() and filt_path.exists():
        raw_series = RawTimeSeries.from_dict(json.loads(raw_path.read_text(encoding="utf-8")))
        barbell_states = [
            FilteredFrameState.from_dict(item)
            for item in json.loads(filt_path.read_text(encoding="utf-8"))
        ]
    else:
        if barbell_selection is None:
            f0 = reader.read_frame(0)
            barbell_selection = select_initial_barbell_interactive(f0.image_bgr, frame_index=0)
        tracker = BarbellTracker(config=config.barbell_tracker)
        raw_series = tracker.track_sequence(reader.iter_frames(), barbell_selection)
        bar_calib = BarbellPlaneCalibration(
            plate_diameter_px=barbell_selection.plate_diameter_px,
            origin_px=barbell_selection.sleeve_bbox_px.center,
            facing_sign=config.facing_sign,
            plate_diameter_m=config.plate_diameter_m,
        )
        barbell_states = BarbellKinematicsEstimator(config=config.barbell_filter).estimate(
            raw_series, bar_calib
        )
        _write_json(output_dir / "raw_barbell.json", raw_series.to_dict())
        _write_json(output_dir / "filtered_states.json", [s.to_dict() for s in barbell_states])

    # 2. Segmentation automatique multi-reps sur Y_bar(t)
    set_barbell_summary = BarbellMultiRepSegmenter(config=config.multi_rep).segment_set(
        config.set_id, barbell_states
    )

    # Fenêtre active de la série (jusqu'à la fin du lockout de la dernière rep, hors rerack)
    active_end_idx = set_barbell_summary.reps[-1].window_end_idx
    active_end_frame_index = barbell_states[active_end_idx].frame_index

    # 3. Détection membre inférieur (YOLO-Pose auto ou CSRT manuel) sur la fenêtre active
    def _iter_active_frames():
        for frame in reader.iter_frames():
            yield frame
            if frame.frame_index >= active_end_frame_index:
                break

    backend = config.pose_backend.lower()
    lower_body_obs: list[LowerBodyFrameObservation] | None = None
    if config.reuse_pose_dir is not None:
        cached_pose_path = Path(config.reuse_pose_dir) / f"lower_body_{backend}.json"
        if cached_pose_path.exists():
            raw_pose = json.loads(cached_pose_path.read_text(encoding="utf-8"))
            if (
                isinstance(raw_pose, list)
                and len(raw_pose) == active_end_idx + 1
                and any(item.get("shoulder_px") is not None for item in raw_pose)
            ):
                lower_body_obs = [LowerBodyFrameObservation.from_dict(item) for item in raw_pose]

    if lower_body_obs is not None:
        pass
    elif backend == "yolo":
        detector = YoloLowerBodyDetector(
            config=YoloPoseConfig(
                model_name=config.yolo_model_name,
                facing_sign=config.facing_sign,
            )
        )
        lower_body_obs = detector.detect_sequence(
            frames=_iter_active_frames(),
            anthropometry=config.anthropometry,
            barbell_series=raw_series,
            active_end_frame_index=active_end_frame_index,
        )
    elif backend == "csrt":
        if lower_body_selection is None:
            f0 = reader.read_frame(0)
            lower_body_selection = select_lower_body_interactive(
                f0.image_bgr, frame_index=0, anthropometry=config.anthropometry
            )
        lower_body_obs = LowerBodyTracker().track_sequence(_iter_active_frames(), lower_body_selection)
    else:
        raise ValueError(f"pose_backend inconnu : {config.pose_backend} (attendu 'yolo' ou 'csrt').")

    active_barbell_states = barbell_states[: len(lower_body_obs)]
    active_raw_frames = raw_series.frames[: len(lower_body_obs)]

    # 4. Calibration plan athlète sur la posture debout de DESCENT_START de la Rep 1
    first_rep = set_barbell_summary.reps[0]
    idx_by_frame = {s.frame_index: i for i, s in enumerate(active_barbell_states)}
    ev_d1 = first_rep.segmentation.get_event(SquatPhase.DESCENT_START)
    anchor_idx = idx_by_frame[ev_d1.frame_index] if ev_d1 is not None else 0

    # Choisit des frames debout propres (entre 0 et anchor_idx) pour calibrer échelle et longueurs effectives
    standing_candidates = [
        k for k in range(0, anchor_idx + 1)
        if lower_body_obs[k].knee_confidence > 0.0 and lower_body_obs[k].hip_confidence > 0.0
    ]
    calib_idx = standing_candidates[-1] if standing_candidates else 0
    calib_obs = lower_body_obs[calib_idx]

    # Médiane des repères debout (réduit le bruit frame-à-frame sur la calibration)
    standing_slice = standing_candidates[-min(15, len(standing_candidates)) :] if standing_candidates else [0]
    med_ankle_px = calib_obs.ankle_px
    med_heel_px = calib_obs.heel_px
    med_knee_px = Point2D(
        x=float(np.median([lower_body_obs[k].knee_px.x for k in standing_slice])),
        y=float(np.median([lower_body_obs[k].knee_px.y for k in standing_slice])),
    )
    med_hip_px = Point2D(
        x=float(np.median([lower_body_obs[k].hip_px.x for k in standing_slice])),
        y=float(np.median([lower_body_obs[k].hip_px.y for k in standing_slice])),
    )
    standing_sh = [
        lower_body_obs[k].shoulder_px
        for k in standing_slice
        if lower_body_obs[k].shoulder_px is not None and lower_body_obs[k].shoulder_confidence > 0.0
    ]
    med_shoulder_px = (
        Point2D(
            x=float(np.median([p.x for p in standing_sh])),
            y=float(np.median([p.y for p in standing_sh])),
        )
        if standing_sh
        else None
    )

    if backend == "yolo":
        athlete_calib, effective_anthro = AthletePlaneCalibration.calibrate_with_effective_anthropometry(
            heel_px=med_heel_px,
            ankle_px=med_ankle_px,
            knee_px=med_knee_px,
            hip_px=med_hip_px,
            anthropometry=config.anthropometry,
            facing_sign=config.facing_sign,
            shoulder_px=med_shoulder_px,
        )
    else:
        effective_anthro = config.anthropometry
        athlete_calib = AthletePlaneCalibration.from_standing_landmarks(
            heel_px=calib_obs.heel_px,
            ankle_px=calib_obs.ankle_px,
            knee_px=calib_obs.knee_px,
            hip_px=calib_obs.hip_px,
            anthropometry=effective_anthro,
            facing_sign=config.facing_sign,
        )

    hip_anchor_world = athlete_calib.pixel_to_world(lower_body_obs[anchor_idx].hip_px)
    ankle_world = athlete_calib.pixel_to_world(calib_obs.ankle_px)

    # Estime l'angle réel du tronc debout depuis YOLO shoulder si visible (évite le biais 87° en dur)
    standing_trunk_used_deg = config.standing_trunk_angle_deg
    standing_sh_angles: list[float] = []
    for k in range(max(0, anchor_idx - 10), anchor_idx + 1):
        obs_k = lower_body_obs[k]
        if obs_k.shoulder_px is not None and obs_k.shoulder_confidence > 0.0 and obs_k.hip_confidence > 0.0:
            hw = athlete_calib.pixel_to_world(obs_k.hip_px)
            sw = athlete_calib.pixel_to_world(obs_k.shoulder_px)
            ang = hw.vector_to(sw).angle_to_horizontal_deg()
            if 60.0 <= ang <= 92.0:
                standing_sh_angles.append(ang)
    if standing_sh_angles:
        standing_trunk_used_deg = float(np.clip(np.median(standing_sh_angles), 65.0, 90.0))

    bar_disps = [Point2D(s.barbell.x.position, s.barbell.y.position) for s in active_barbell_states]
    bar_world_positions = anchor_barbell_in_athlete_frame(
        barbell_displacements_m=bar_disps,
        hip_start_world=hip_anchor_world,
        torso_length_m=effective_anthro.torso_length_m,
        relative_bar_position=config.relative_bar_position,
        standing_trunk_angle_deg=standing_trunk_used_deg,
        anchor_index=anchor_idx,
    )

    # 5. IK contrainte sur la fenêtre active (fusion shoulder 2D + repli barre + garde-fou CoP)
    ik_cfg = ConstrainedIKConfig(
        weight_knee=config.ik.weight_knee,
        weight_hip=config.ik.weight_hip,
        weight_hip_with_shoulder=config.ik.weight_hip_with_shoulder,
        weight_barbell=config.ik.weight_barbell,
        weight_shoulder=config.ik.weight_shoulder,
        barbell_weight_with_shoulder=config.ik.barbell_weight_with_shoulder,
        bar_posterior_offset_m=config.ik.bar_posterior_offset_m,
        weight_cop=config.ik.weight_cop,
        cop_min_foot_ratio=config.ik.cop_min_foot_ratio,
        cop_max_foot_ratio=config.ik.cop_max_foot_ratio,
        weight_smoothness=config.ik.weight_smoothness,
        angle_cutoff_hz=config.ik.angle_cutoff_hz,
        angle_filter_order=config.ik.angle_filter_order,
        max_acceptable_residual_m=config.ik.max_acceptable_residual_m,
        knee_out_angle_deg=config.ik.knee_out_angle_deg,
        estimate_knee_out_angle=config.estimate_knee_out_angle,
        max_knee_out_angle_deg=config.ik.max_knee_out_angle_deg,
    )
    ik_solver = ConstrainedSquatIK(
        anthropometry=effective_anthro,
        athlete_mass_kg=config.athlete_mass_kg,
        ankle_world=ankle_world,
        relative_bar_position=config.relative_bar_position,
        config=ik_cfg,
    )
    enriched_states, ik_diag = ik_solver.reconstruct_sequence(
        barbell_states=active_barbell_states,
        lower_body_obs=lower_body_obs,
        athlete_calib=athlete_calib,
        barbell_world_positions=bar_world_positions,
        barbell_mass_kg=config.barbell_mass_kg,
    )

    # 6. Métriques biomécaniques rep par rep (RMSE et occlusions mesurés strictement entre DESCENT_START et LOCKOUT)
    rep_results: list[RepBiomechanicsResult] = []
    all_cops_cm: list[float] = []
    for rep_win in set_barbell_summary.reps:
        w0 = rep_win.window_start_idx
        w1 = min(rep_win.window_end_idx, len(enriched_states) - 1)
        sub_states = enriched_states[w0 : w1 + 1]
        sub_angles = ik_diag.segment_angles_deg[w0 : w1 + 1]

        ev_start = rep_win.segmentation.get_event(SquatPhase.DESCENT_START)
        ev_lock = rep_win.segmentation.get_event(SquatPhase.LOCKOUT)
        m0 = idx_by_frame.get(ev_start.frame_index, w0) if ev_start is not None else w0
        m1 = idx_by_frame.get(ev_lock.frame_index, w1) if ev_lock is not None else w1
        m0 = max(w0, min(m0, w1))
        m1 = max(m0, min(m1, w1))

        rep_rmses = ik_diag.frame_rmse_m[m0 : m1 + 1]
        occluded = sum(
            1
            for k in range(m0, m1 + 1)
            if lower_body_obs[k].knee_confidence == 0.0
            or lower_body_obs[k].hip_confidence == 0.0
            or active_raw_frames[k].barbell is None
        )
        bm = compute_squat_biomechanics_summary(
            states=sub_states,
            segment_angles_deg=sub_angles,
            segmentation=rep_win.segmentation,
            barbell_metrics=rep_win.barbell_metrics,
            anthropometry=effective_anthro,
            athlete_mass_kg=config.athlete_mass_kg,
            barbell_mass_kg=config.barbell_mass_kg,
            relative_bar_position=config.relative_bar_position,
            knee_out_angle_deg=ik_diag.knee_out_angle_deg,
            bar_posterior_offset_m=ik_cfg.bar_posterior_offset_m,
        )
        all_cops_cm.extend([q.cop_x_from_heel_m * 100.0 for q in bm.quasi_static_series])
        rep_results.append(
            RepBiomechanicsResult(
                rep_number=rep_win.rep_number,
                window=rep_win,
                biomechanics=bm,
                mean_ik_rmse_m=float(np.mean(rep_rmses)),
                occluded_frames=occluded,
            )
        )

    shoulder_observed_pct = 100.0 * (
        sum(1 for obs in lower_body_obs if obs.shoulder_confidence > 0.0) / max(1, len(lower_body_obs))
    )
    median_cop_cm = float(np.median(all_cops_cm)) if all_cops_cm else 0.0

    # 7. Exports JSON + vidéo overlay
    _write_json(output_dir / f"lower_body_{backend}.json", save_lower_body_observations(lower_body_obs))
    _write_json(output_dir / f"squat_2d_states_{backend}.json", [s.to_dict() for s in enriched_states])
    _write_json(
        output_dir / "set_summary.json",
        {
            "set_id": config.set_id,
            "session_date": config.session_date,
            "block_week": config.block_week,
            "barbell_mass_kg": config.barbell_mass_kg,
            "athlete_mass_kg": config.athlete_mass_kg,
            "pose_backend": backend,
            "athlete_scale_m_per_px": athlete_calib.scale_m_per_px,
            "scale_discrepancy_ratio": athlete_calib.scale_discrepancy_ratio,
            "effective_anthropometry": effective_anthro.to_dict(),
            "standing_trunk_angle_used_deg": standing_trunk_used_deg,
            "shoulder_observed_pct": shoulder_observed_pct,
            "median_cop_from_heel_cm": median_cop_cm,
            "estimated_knee_out_angle_deg": ik_diag.knee_out_angle_deg,
            "ik_mean_rmse_cm": ik_diag.mean_rmse_m * 100.0,
            "ik_max_rmse_cm": ik_diag.max_rmse_m * 100.0,
            "rep_count": set_barbell_summary.rep_count,
            "velocity_loss_pct": set_barbell_summary.velocity_loss_pct,
            "mean_rom_m": set_barbell_summary.mean_rom_m,
            "reps": [r.to_summary_dict() for r in rep_results],
        },
    )

    overlay_path: Optional[Path] = None
    if config.render_overlay_video:
        overlay_path = render_skeleton_overlay_video(
            video_path=video_path,
            enriched_states=enriched_states,
            athlete_calib=athlete_calib,
            output_video_path=output_dir / f"skeleton_overlay_{backend}.mp4",
            fps=metadata.avg_fps,
        )

    return SquatSetPipelineResult(
        metadata=metadata,
        pose_backend=backend,
        athlete_calibration=athlete_calib,
        barbell_set_summary=set_barbell_summary,
        enriched_states=enriched_states,
        ik_diagnostics=ik_diag,
        reps=tuple(rep_results),
        overlay_video_path=overlay_path,
        barbell_mass_kg=config.barbell_mass_kg,
    )


def aggregate_block_sessions(set_summary_paths: Sequence[Path]) -> Dict[str, Any]:
    """Agrège plusieurs séances datées : progression de force et bornes de capacités."""
    sessions = [json.loads(Path(p).read_text(encoding="utf-8")) for p in set_summary_paths]
    sessions.sort(key=lambda s: (s.get("session_date") or "", s.get("block_week") or 0, s["set_id"]))

    hard_rep_knee_bounds: list[float] = []
    hard_rep_hip_bounds: list[float] = []
    hard_rep_ratios: list[float] = []
    timeline: list[Dict[str, Any]] = []

    for s in sessions:
        reps = s.get("reps", [])
        if not reps:
            continue
        rep1 = reps[0]
        last_rep = reps[-1]
        ratios = [
            r["peak_hip_torque_nm"] / max(1.0, r["peak_knee_torque_nm"])
            for r in reps
        ]
        timeline.append(
            {
                "set_id": s["set_id"],
                "session_date": s.get("session_date", ""),
                "block_week": s.get("block_week"),
                "barbell_mass_kg": s["barbell_mass_kg"],
                "rep_count": s["rep_count"],
                "t_conc_rep1_s": rep1["t_conc_s"],
                "t_conc_last_s": last_rep["t_conc_s"],
                "mcv_rep1_mps": rep1["mcv_mps"],
                "mcv_last_mps": last_rep["mcv_mps"],
                "velocity_loss_pct": s["velocity_loss_pct"],
                "knee_out_angle_deg": s.get("estimated_knee_out_angle_deg", 0.0),
                "ik_mean_rmse_cm": s.get("ik_mean_rmse_cm", 0.0),
                "median_cop_from_heel_cm": s.get("median_cop_from_heel_cm", 0.0),
                "median_hip_to_knee_ratio": float(np.median(ratios)),
                "last_rep_trunk_drop_deg": last_rep.get("trunk_pitch_drop_deg"),
                "last_rep_knee_hip_lead_s": last_rep.get("knee_hip_lead_s"),
            }
        )
        # Les reps lentes (MCV <= 0.45 m/s ou sticking présent) renseignent les bornes inférieures de capacité
        for r in reps:
            if r["mcv_mps"] <= 0.45 or r.get("sticking_v_min_mps") is not None:
                pk = float(r["peak_knee_torque_nm"])
                ph = float(r["peak_hip_torque_nm"])
                hard_rep_knee_bounds.append(pk)
                hard_rep_hip_bounds.append(ph)
                if pk > 1e-3:
                    hard_rep_ratios.append(ph / pk)

    return {
        "session_count": len(timeline),
        "timeline": timeline,
        "empirical_capacity_lower_bounds": {
            "max_observed_knee_torque_nm": max(hard_rep_knee_bounds) if hard_rep_knee_bounds else None,
            "max_observed_hip_torque_nm": max(hard_rep_hip_bounds) if hard_rep_hip_bounds else None,
            "median_peak_hip_to_knee_demand_ratio": (
                float(np.median(hard_rep_ratios)) if hard_rep_ratios else None
            ),
            "hard_reps_analyzed": len(hard_rep_knee_bounds),
        },
    }

"""Métriques cinématiques articulaires, coordination hanche/genou et analyse quasi statique."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Sequence

import numpy as np

from powerlifting_biomechanics.biomechanics.barbell_phases import BarbellRepMetrics
from powerlifting_biomechanics.biomechanics.dempster import SegmentMassDistribution
from powerlifting_biomechanics.biomechanics.planar_kinematics import PlanarSquatModel
from powerlifting_biomechanics.biomechanics.quasi_static import QuasiStaticAnalyzer
from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.kinematics import FilteredFrameState
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.metrics import MetricValue, SquatKinematicMetrics
from powerlifting_biomechanics.domain.phases import SquatPhaseSegmentation
from powerlifting_biomechanics.domain.types import (
    AnatomicalLandmark,
    JointType,
    ProofStatus,
    SquatPhase,
)


@dataclass(frozen=True)
class QuasiStaticFrameSample:
    """Grandeurs mécaniques quasi statiques inférées sur une frame (``INFERRED``)."""

    frame_index: int
    timestamp_s: float
    knee_torque_nm: float
    hip_torque_nm: float
    hip_to_knee_ratio: float
    cop_x_from_heel_m: float
    cop_offset_from_midfoot_m: float
    depth_proxy_mm: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "frame_index": self.frame_index,
            "timestamp_s": self.timestamp_s,
            "knee_torque_nm": self.knee_torque_nm,
            "hip_torque_nm": self.hip_torque_nm,
            "hip_to_knee_ratio": self.hip_to_knee_ratio,
            "cop_x_from_heel_m": self.cop_x_from_heel_m,
            "cop_offset_from_midfoot_m": self.cop_offset_from_midfoot_m,
            "depth_proxy_mm": self.depth_proxy_mm,
        }


@dataclass(frozen=True)
class Squat2DBiomechanicsSummary:
    """Synthèse cinématique et quasi statique d'une répétition de squat 2D."""

    kinematic_metrics: SquatKinematicMetrics
    knee_hip_extension_lead_s: Optional[MetricValue]
    trunk_pitch_drop_out_of_hole_deg: Optional[MetricValue]
    peak_knee_torque_nm: MetricValue
    peak_hip_torque_nm: MetricValue
    bottom_knee_torque_nm: MetricValue
    bottom_hip_torque_nm: MetricValue
    sticking_knee_torque_nm: Optional[MetricValue]
    sticking_hip_torque_nm: Optional[MetricValue]
    quasi_static_series: tuple[QuasiStaticFrameSample, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kinematic_metrics": self.kinematic_metrics.to_dict(),
            "knee_hip_extension_lead_s": (
                self.knee_hip_extension_lead_s.to_dict()
                if self.knee_hip_extension_lead_s is not None
                else None
            ),
            "trunk_pitch_drop_out_of_hole_deg": (
                self.trunk_pitch_drop_out_of_hole_deg.to_dict()
                if self.trunk_pitch_drop_out_of_hole_deg is not None
                else None
            ),
            "peak_knee_torque_nm": self.peak_knee_torque_nm.to_dict(),
            "peak_hip_torque_nm": self.peak_hip_torque_nm.to_dict(),
            "bottom_knee_torque_nm": self.bottom_knee_torque_nm.to_dict(),
            "bottom_hip_torque_nm": self.bottom_hip_torque_nm.to_dict(),
            "sticking_knee_torque_nm": (
                self.sticking_knee_torque_nm.to_dict()
                if self.sticking_knee_torque_nm is not None
                else None
            ),
            "sticking_hip_torque_nm": (
                self.sticking_hip_torque_nm.to_dict()
                if self.sticking_hip_torque_nm is not None
                else None
            ),
            "quasi_static_series": [sample.to_dict() for sample in self.quasi_static_series],
        }


def compute_quasi_static_series(
    states: Sequence[FilteredFrameState],
    segment_angles_deg: Sequence[tuple[float, float, float]],
    anthropometry: Anthropometry,
    athlete_mass_kg: float,
    barbell_mass_kg: float,
    relative_bar_position: float = 0.85,
    knee_out_angle_deg: float = 0.0,
    bar_posterior_offset_m: float = 0.0,
) -> tuple[QuasiStaticFrameSample, ...]:
    """Évalue ``QuasiStaticAnalyzer`` sur chaque frame reconstruite."""
    if len(states) != len(segment_angles_deg):
        raise ValueError("states et segment_angles_deg doivent avoir la même longueur.")
    if not states:
        raise ValueError("states ne peut pas être vide.")

    import math

    ankle0 = states[0].landmarks[AnatomicalLandmark.ANKLE]
    aligned_heel = Point2D(
        x=ankle0.x - 0.2 * anthropometry.foot_length_m,
        y=ankle0.y - 0.08,
    )
    masses = SegmentMassDistribution(athlete_mass_kg, anthropometry)
    model = PlanarSquatModel(
        anthropometry=anthropometry,
        segment_mass_distribution=masses,
        heel_position=aligned_heel,
        relative_bar_position=relative_bar_position,
    )
    analyzer = QuasiStaticAnalyzer()
    cos_beta = math.cos(math.radians(knee_out_angle_deg))

    samples: list[QuasiStaticFrameSample] = []
    for state, q_deg in zip(states, segment_angles_deg):
        if abs(knee_out_angle_deg) < 1e-9 and abs(bar_posterior_offset_m) < 1e-9:
            pos = model.forward_kinematics(q_deg)
        else:
            # Positions projetées dans le plan sagittal (bras de levier exacts en stance large + offset low-bar)
            base = model.forward_kinematics(q_deg)
            p_heel, p_toe, p_ankle = base["heel"], base["toe"], base["ankle"]
            r_s, r_f, r_t = (math.radians(a) for a in q_deg)
            p_knee = Point2D(
                p_ankle.x + model.shank.length_m * math.cos(r_s) * cos_beta,
                p_ankle.y + model.shank.length_m * math.sin(r_s),
            )
            p_hip = Point2D(
                p_knee.x + model.thigh.length_m * math.cos(r_f) * cos_beta,
                p_knee.y + model.thigh.length_m * math.sin(r_f),
            )
            p_shoulder = Point2D(
                p_hip.x + model.upper_body.length_m * math.cos(r_t),
                p_hip.y + model.upper_body.length_m * math.sin(r_t),
            )
            p_bar = Point2D(
                p_hip.x
                + relative_bar_position * model.upper_body.length_m * math.cos(r_t)
                - bar_posterior_offset_m * math.sin(r_t),
                p_hip.y
                + relative_bar_position * model.upper_body.length_m * math.sin(r_t)
                + bar_posterior_offset_m * math.cos(r_t),
            )
            pos = {
                "heel": p_heel,
                "toe": p_toe,
                "ankle": p_ankle,
                "knee": p_knee,
                "hip": p_hip,
                "shoulder": p_shoulder,
                "barbell": p_bar,
                "com_foot": p_heel + model.foot.com_fraction_from_proximal * (p_toe - p_heel),
                "com_shank": p_knee + model.shank.com_fraction_from_proximal * (p_ankle - p_knee),
                "com_thigh": p_hip + model.thigh.com_fraction_from_proximal * (p_knee - p_hip),
                "com_upper": p_hip + model.upper_body.com_fraction_from_proximal * (p_shoulder - p_hip),
            }
        torques = analyzer.compute_joint_torques(pos, masses, barbell_mass_kg)
        cop_x = analyzer.compute_cop(pos, masses, barbell_mass_kg)
        midfoot_x = 0.5 * (pos["heel"].x + pos["toe"].x)
        ratio = (
            abs(torques.hip_nm) / abs(torques.knee_nm)
            if abs(torques.knee_nm) > 1e-3
            else 0.0
        )
        depth_mm = 1000.0 * model.ipf_depth_margin(pos)
        samples.append(
            QuasiStaticFrameSample(
                frame_index=state.frame_index,
                timestamp_s=state.timestamp_s,
                knee_torque_nm=torques.knee_nm,
                hip_torque_nm=torques.hip_nm,
                hip_to_knee_ratio=ratio,
                cop_x_from_heel_m=cop_x - pos["heel"].x,
                cop_offset_from_midfoot_m=cop_x - midfoot_x,
                depth_proxy_mm=depth_mm,
            )
        )
    return tuple(samples)


def compute_squat_biomechanics_summary(
    states: Sequence[FilteredFrameState],
    segment_angles_deg: Sequence[tuple[float, float, float]],
    segmentation: SquatPhaseSegmentation,
    barbell_metrics: BarbellRepMetrics,
    anthropometry: Anthropometry,
    athlete_mass_kg: float,
    barbell_mass_kg: float,
    relative_bar_position: float = 0.85,
    extension_velocity_threshold_deg_s: float = 15.0,
    knee_out_angle_deg: float = 0.0,
    bar_posterior_offset_m: float = 0.0,
) -> Squat2DBiomechanicsSummary:
    """Calcule les métriques complètes du Jalon 2B (cinématique + quasi statique)."""
    idx_by_frame = {s.frame_index: i for i, s in enumerate(states)}

    ev_descent = segmentation.get_event(SquatPhase.DESCENT_START)
    ev_bottom = segmentation.get_event(SquatPhase.BOTTOM_INFLECTION)
    ev_lockout = segmentation.get_event(SquatPhase.LOCKOUT)
    if ev_descent is None or ev_bottom is None or ev_lockout is None:
        raise ValueError("Segmentation incomplète pour le calcul biomécanique.")

    i_descent = idx_by_frame[ev_descent.frame_index]
    i_bottom = idx_by_frame[ev_bottom.frame_index]
    i_lockout = idx_by_frame[ev_lockout.frame_index]

    qs_series = compute_quasi_static_series(
        states=states,
        segment_angles_deg=segment_angles_deg,
        anthropometry=anthropometry,
        athlete_mass_kg=athlete_mass_kg,
        barbell_mass_kg=barbell_mass_kg,
        relative_bar_position=relative_bar_position,
        knee_out_angle_deg=knee_out_angle_deg,
        bar_posterior_offset_m=bar_posterior_offset_m,
    )

    t = np.array([s.timestamp_s for s in states], dtype=float)
    dt = float(np.median(np.diff(t)))

    knee_deg = np.array([s.joints[JointType.KNEE].angle_deg for s in states], dtype=float)
    hip_deg = np.array([s.joints[JointType.HIP].angle_deg for s in states], dtype=float)
    trunk_deg = np.array([s.joints[JointType.TRUNK].angle_deg for s in states], dtype=float)
    knee_vel = np.array([s.joints[JointType.KNEE].angular_velocity_deg_s for s in states], dtype=float)
    hip_vel = np.array([s.joints[JointType.HIP].angular_velocity_deg_s for s in states], dtype=float)

    # Angles extrêmes sur la fenêtre active [i_descent, i_lockout]
    active = slice(i_descent, i_lockout + 1)
    i_min_knee = i_descent + int(np.argmin(knee_deg[active]))
    i_min_hip = i_descent + int(np.argmin(hip_deg[active]))
    i_min_trunk = i_descent + int(np.argmin(trunk_deg[active]))

    # Proxy de profondeur au bottom (y_knee - y_hip en mm, statut INFERRED)
    depth_bottom_mm = qs_series[i_bottom].depth_proxy_mm
    depth_metric = MetricValue(
        name="depth_proxy_mm",
        value=depth_bottom_mm,
        unit="mm",
        uncertainty=15.0,
        proof_status=ProofStatus.INFERRED,
        description="Proxy projeté y_genou - y_hanche (centres articulaires, non réglementaire IPF)",
    )

    kinematic_metrics = SquatKinematicMetrics(
        bar_horizontal_drift_mm=barbell_metrics.bar_horizontal_drift_mm,
        mean_propulsive_velocity_mps=barbell_metrics.mean_propulsive_velocity_mps,
        peak_concentric_velocity_mps=barbell_metrics.peak_concentric_velocity_mps,
        depth_margin_mm=depth_metric,
        is_depth_valid=depth_bottom_mm >= 0.0,
        eccentric_duration_s=barbell_metrics.eccentric_duration_s,
        concentric_duration_s=barbell_metrics.concentric_duration_s,
        total_rep_duration_s=barbell_metrics.total_rep_duration_s,
        sticking_min_velocity_mps=barbell_metrics.sticking_min_velocity_mps,
        min_knee_angle_deg=MetricValue(
            name="min_knee_angle_deg",
            value=float(knee_deg[i_min_knee]),
            unit="deg",
            uncertainty=float(states[i_min_knee].joints[JointType.KNEE].uncertainty_deg),
            proof_status=ProofStatus.ESTIMATED,
            description="Angle inclus minimal du genou (180° = extension complète)",
        ),
        min_hip_angle_deg=MetricValue(
            name="min_hip_angle_deg",
            value=float(hip_deg[i_min_hip]),
            unit="deg",
            uncertainty=float(states[i_min_hip].joints[JointType.HIP].uncertainty_deg),
            proof_status=ProofStatus.ESTIMATED,
            description="Angle inclus minimal cuisse-tronc (proxy de flexion de hanche)",
        ),
        max_trunk_inclination_deg=MetricValue(
            name="max_trunk_inclination_deg",
            value=float(90.0 - trunk_deg[i_min_trunk]),
            unit="deg",
            uncertainty=float(states[i_min_trunk].joints[JointType.TRUNK].uncertainty_deg),
            proof_status=ProofStatus.ESTIMATED,
            description="Inclinaison maximale du tronc par rapport à la verticale (0° = vertical)",
        ),
    )

    # Coordination genou / hanche en sortie du trou (hip shoot diagnostic)
    t_knee_ext: Optional[float] = None
    t_hip_ext: Optional[float] = None
    for k in range(i_bottom, i_lockout + 1):
        if t_knee_ext is None and knee_vel[k] >= extension_velocity_threshold_deg_s:
            t_knee_ext = float(t[k])
        if t_hip_ext is None and hip_vel[k] >= extension_velocity_threshold_deg_s:
            t_hip_ext = float(t[k])
        if t_knee_ext is not None and t_hip_ext is not None:
            break

    lead_metric: Optional[MetricValue] = None
    if t_knee_ext is not None and t_hip_ext is not None:
        # Positif si le genou s'étend AVANT la hanche (hip shoot / good-morning)
        lead_metric = MetricValue(
            name="knee_hip_extension_lead_s",
            value=t_hip_ext - t_knee_ext,
            unit="s",
            uncertainty=dt,
            proof_status=ProofStatus.ESTIMATED,
            description="Décalage t_extension_hanche - t_extension_genou (>0 : genou s'étend en premier)",
        )

    # Variation d'inclinaison du tronc en sortie du trou (bottom -> sticking ou +0.5 s)
    ev_sticking = segmentation.get_event(SquatPhase.STICKING_REGION)
    if ev_sticking is not None:
        i_ref = idx_by_frame[ev_sticking.frame_index]
    else:
        i_ref = min(i_lockout, int(np.searchsorted(t, t[i_bottom] + 0.5)))

    # Négatif si le tronc s'incline encore plus vers l'horizontale en remontant (chest drop)
    trunk_drop_deg = float(trunk_deg[i_ref] - trunk_deg[i_bottom])
    trunk_drop_metric = MetricValue(
        name="trunk_pitch_drop_out_of_hole_deg",
        value=trunk_drop_deg,
        unit="deg",
        uncertainty=float(states[i_ref].joints[JointType.TRUNK].uncertainty_deg),
        proof_status=ProofStatus.ESTIMATED,
        description="Variation de l'angle tronc/horizontale entre bottom et sticking (<0 : buste pique du nez)",
    )

    # Moments quasi statiques (INFERRED)
    knee_torques = np.array([q.knee_torque_nm for q in qs_series[active]], dtype=float)
    hip_torques = np.array([q.hip_torque_nm for q in qs_series[active]], dtype=float)

    peak_knee = MetricValue(
        name="peak_knee_torque_nm",
        value=float(np.max(np.abs(knee_torques))),
        unit="N.m",
        uncertainty=0.0,
        proof_status=ProofStatus.INFERRED,
        description="Demande bilatérale quasi statique maximale au genou",
    )
    peak_hip = MetricValue(
        name="peak_hip_torque_nm",
        value=float(np.max(np.abs(hip_torques))),
        unit="N.m",
        uncertainty=0.0,
        proof_status=ProofStatus.INFERRED,
        description="Demande bilatérale quasi statique maximale à la hanche",
    )
    bottom_knee = MetricValue(
        name="bottom_knee_torque_nm",
        value=float(qs_series[i_bottom].knee_torque_nm),
        unit="N.m",
        uncertainty=0.0,
        proof_status=ProofStatus.INFERRED,
        description="Demande bilatérale quasi statique au genou au bottom",
    )
    bottom_hip = MetricValue(
        name="bottom_hip_torque_nm",
        value=float(qs_series[i_bottom].hip_torque_nm),
        unit="N.m",
        uncertainty=0.0,
        proof_status=ProofStatus.INFERRED,
        description="Demande bilatérale quasi statique à la hanche au bottom",
    )

    sticking_knee: Optional[MetricValue] = None
    sticking_hip: Optional[MetricValue] = None
    if ev_sticking is not None:
        i_st = idx_by_frame[ev_sticking.frame_index]
        sticking_knee = MetricValue(
            name="sticking_knee_torque_nm",
            value=float(qs_series[i_st].knee_torque_nm),
            unit="N.m",
            uncertainty=0.0,
            proof_status=ProofStatus.INFERRED,
            description="Demande bilatérale quasi statique au genou au sticking point",
        )
        sticking_hip = MetricValue(
            name="sticking_hip_torque_nm",
            value=float(qs_series[i_st].hip_torque_nm),
            unit="N.m",
            uncertainty=0.0,
            proof_status=ProofStatus.INFERRED,
            description="Demande bilatérale quasi statique à la hanche au sticking point",
        )

    return Squat2DBiomechanicsSummary(
        kinematic_metrics=kinematic_metrics,
        knee_hip_extension_lead_s=lead_metric,
        trunk_pitch_drop_out_of_hole_deg=trunk_drop_metric,
        peak_knee_torque_nm=peak_knee,
        peak_hip_torque_nm=peak_hip,
        bottom_knee_torque_nm=bottom_knee,
        bottom_hip_torque_nm=bottom_hip,
        sticking_knee_torque_nm=sticking_knee,
        sticking_hip_torque_nm=sticking_hip,
        quasi_static_series=qs_series,
    )

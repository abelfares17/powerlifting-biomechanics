"""Optimisation contrefactuelle locale autour d'une trajectoire de squat observée."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Dict, Sequence

import numpy as np
from scipy.optimize import minimize

from powerlifting_biomechanics.biomechanics.dempster import SegmentMassDistribution
from powerlifting_biomechanics.biomechanics.planar_kinematics import PlanarSquatModel
from powerlifting_biomechanics.biomechanics.quasi_static import (
    JointCapacities,
    QuasiStaticAnalyzer,
)
from powerlifting_biomechanics.biomechanics.squat_optimizer import SquatPostureOptimizer
from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.kinematics import FilteredFrameState
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.phases import SquatPhaseSegmentation
from powerlifting_biomechanics.domain.types import (
    AnatomicalLandmark,
    ProofStatus,
    SquatPhase,
)


@dataclass(frozen=True)
class CounterfactualConfig:
    """Paramètres d'optimisation d'une trajectoire concentrique voisine.

    Fonction objectif :
        J = w_bottleneck * J_U + w_deviation * J_D + w_balance * J_E + w_smooth * J_S

    Attributes:
        w_bottleneck: Poids du coût d'utilisation articulaire (norme Lp lisse).
        w_deviation: Poids de proximité à la trajectoire observée (contrôle le
            compromis optimum voisin vs optimum théorique).
        w_balance: Poids du centrage quasi statique du CoP autour du midfoot.
        w_smooth: Poids de lissage sur l'accélération angulaire discrète.
        lp_norm_order: Exposant ``p`` de la norme Lp lisse approchant ``max U_j(t)``.
        max_angle_deviation_deg: Rayon de la région de confiance locale autour
            de chaque angle segmentaire observé (en degrés).
        angle_deviation_scale_deg: Échelle adimensionnelle de ``J_D`` (degrés).
        smooth_scale_deg: Échelle adimensionnelle de ``J_S`` (degrés/frame²).
        cop_band_half_width_ratio: Demi-bande centrale tolérée sans pénalité
            autour du midfoot (en fraction de la longueur du pied).
        balance_margin_m: Marge dure minimale entre CoP et extrémités du pied (m).
        max_knots: Nombre maximal de nœuds temporels utilisés par SLSQP sur la
            phase concentrique (garantit une convergence rapide à tout framerate).
    """

    w_bottleneck: float = 1.0
    w_deviation: float = 0.15
    w_balance: float = 1.0
    w_smooth: float = 0.10
    lp_norm_order: float = 8.0
    max_angle_deviation_deg: float = 15.0
    angle_deviation_scale_deg: float = 10.0
    smooth_scale_deg: float = 6.0
    cop_band_half_width_ratio: float = 0.15
    balance_margin_m: float = 0.01
    knee_min_deg: float = 40.0
    hip_min_deg: float = 40.0
    max_knots: int = 21
    max_iterations: int = 400
    function_tolerance: float = 1e-7

    def __post_init__(self) -> None:
        if self.lp_norm_order < 2.0:
            raise ValueError("lp_norm_order doit être >= 2.")
        if self.max_angle_deviation_deg <= 0.0:
            raise ValueError("max_angle_deviation_deg doit être strictement positif.")
        if self.max_knots < 5:
            raise ValueError("max_knots doit être >= 5.")


@dataclass(frozen=True)
class TrajectorySample:
    """État mécanique d'une posture (observée ou simulée) à un instant donné."""

    frame_index: int
    timestamp_s: float
    segment_angles_deg: tuple[float, float, float]
    knee_angle_deg: float
    hip_angle_deg: float
    trunk_angle_deg: float
    bar_x_m: float
    bar_y_m: float
    cop_x_m: float
    knee_torque_nm: float
    hip_torque_nm: float
    knee_utilization: float
    hip_utilization: float
    bottleneck_utilization: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "frame_index": self.frame_index,
            "timestamp_s": self.timestamp_s,
            "segment_angles_deg": list(self.segment_angles_deg),
            "knee_angle_deg": self.knee_angle_deg,
            "hip_angle_deg": self.hip_angle_deg,
            "trunk_angle_deg": self.trunk_angle_deg,
            "bar_x_m": self.bar_x_m,
            "bar_y_m": self.bar_y_m,
            "cop_x_m": self.cop_x_m,
            "knee_torque_nm": self.knee_torque_nm,
            "hip_torque_nm": self.hip_torque_nm,
            "knee_utilization": self.knee_utilization,
            "hip_utilization": self.hip_utilization,
            "bottleneck_utilization": self.bottleneck_utilization,
        }


@dataclass(frozen=True)
class TrajectoryComparison:
    """Comparaison complète entre la remontée observée et son contre-factuel local."""

    lift_id: str
    capacities: JointCapacities
    success: bool
    solver_message: str
    iterations: int
    observed: tuple[TrajectorySample, ...]
    counterfactual: tuple[TrajectorySample, ...]
    sticking_knot_index: int
    observed_peak_bottleneck: float
    counterfactual_peak_bottleneck: float
    bottleneck_reduction_pct: float
    sticking_hip_torque_delta_nm: float
    sticking_knee_torque_delta_nm: float
    sticking_trunk_angle_delta_deg: float
    sticking_shank_angle_delta_deg: float
    max_segment_deviation_deg: float
    max_bar_height_error_m: float
    proof_status: ProofStatus = ProofStatus.SIMULATED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "lift_id": self.lift_id,
            "proof_status": self.proof_status.value,
            "capacities": {
                "knee_max_nm": self.capacities.knee_max_nm,
                "hip_max_nm": self.capacities.hip_max_nm,
                "hip_to_knee_ratio": self.capacities.hip_max_nm / self.capacities.knee_max_nm,
            },
            "success": self.success,
            "solver_message": self.solver_message,
            "iterations": self.iterations,
            "sticking_knot_index": self.sticking_knot_index,
            "observed_peak_bottleneck": self.observed_peak_bottleneck,
            "counterfactual_peak_bottleneck": self.counterfactual_peak_bottleneck,
            "bottleneck_reduction_pct": self.bottleneck_reduction_pct,
            "sticking_hip_torque_delta_nm": self.sticking_hip_torque_delta_nm,
            "sticking_knee_torque_delta_nm": self.sticking_knee_torque_delta_nm,
            "sticking_trunk_angle_delta_deg": self.sticking_trunk_angle_delta_deg,
            "sticking_shank_angle_delta_deg": self.sticking_shank_angle_delta_deg,
            "max_segment_deviation_deg": self.max_segment_deviation_deg,
            "max_bar_height_error_m": self.max_bar_height_error_m,
            "observed": [s.to_dict() for s in self.observed],
            "counterfactual": [s.to_dict() for s in self.counterfactual],
        }


@dataclass(frozen=True)
class SensitivityReport:
    """Analyse de sensibilité du contre-factuel sur une grille de capacités articulaires."""

    lift_id: str
    comparisons: tuple[TrajectoryComparison, ...]
    consistent_trunk_direction: bool
    consistent_shank_direction: bool
    recommendation_stability: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "lift_id": self.lift_id,
            "consistent_trunk_direction": self.consistent_trunk_direction,
            "consistent_shank_direction": self.consistent_shank_direction,
            "recommendation_stability": self.recommendation_stability,
            "summary_by_ratio": [
                {
                    "hip_to_knee_ratio": c.capacities.hip_max_nm / c.capacities.knee_max_nm,
                    "knee_max_nm": c.capacities.knee_max_nm,
                    "hip_max_nm": c.capacities.hip_max_nm,
                    "success": c.success,
                    "bottleneck_reduction_pct": c.bottleneck_reduction_pct,
                    "sticking_trunk_angle_delta_deg": c.sticking_trunk_angle_delta_deg,
                    "sticking_shank_angle_delta_deg": c.sticking_shank_angle_delta_deg,
                    "sticking_hip_torque_delta_nm": c.sticking_hip_torque_delta_nm,
                    "sticking_knee_torque_delta_nm": c.sticking_knee_torque_delta_nm,
                }
                for c in self.comparisons
            ],
        }


def reconstruct_segment_angles_from_states(
    states: Sequence[FilteredFrameState],
) -> list[tuple[float, float, float]]:
    """Extrait ``(phi_shank, phi_thigh, phi_torso)`` (degrés) depuis ``FilteredFrameState.landmarks``."""
    angles: list[tuple[float, float, float]] = []
    for state in states:
        lm = state.landmarks
        phi_s = lm[AnatomicalLandmark.ANKLE].vector_to(lm[AnatomicalLandmark.KNEE]).angle_to_horizontal_deg()
        phi_f = lm[AnatomicalLandmark.KNEE].vector_to(lm[AnatomicalLandmark.HIP]).angle_to_horizontal_deg()
        if phi_f < 0.0:
            phi_f += 360.0
        phi_t = lm[AnatomicalLandmark.HIP].vector_to(lm[AnatomicalLandmark.SHOULDER]).angle_to_horizontal_deg()
        angles.append((phi_s, phi_f, phi_t))
    return angles


class LocalCounterfactualOptimizer:
    """Recherche une trajectoire concentrique voisine réduisant le bottleneck mécanique."""

    def __init__(
        self,
        anthropometry: Anthropometry,
        athlete_mass_kg: float,
        barbell_mass_kg: float,
        ankle_world: Point2D,
        relative_bar_position: float = 0.85,
        config: CounterfactualConfig | None = None,
    ) -> None:
        self.anthropometry = anthropometry
        self.athlete_mass_kg = athlete_mass_kg
        self.barbell_mass_kg = barbell_mass_kg
        self.relative_bar_position = relative_bar_position
        self.config = config or CounterfactualConfig()

        aligned_heel = Point2D(
            x=ankle_world.x - 0.2 * anthropometry.foot_length_m,
            y=ankle_world.y - 0.08,
        )
        self.masses = SegmentMassDistribution(athlete_mass_kg, anthropometry)
        self.model = PlanarSquatModel(
            anthropometry=anthropometry,
            segment_mass_distribution=self.masses,
            heel_position=aligned_heel,
            relative_bar_position=relative_bar_position,
        )
        self.analyzer = QuasiStaticAnalyzer()

    def _evaluate_sample(
        self,
        frame_index: int,
        timestamp_s: float,
        q_deg: tuple[float, float, float],
        capacities: JointCapacities,
    ) -> TrajectorySample:
        pos = self.model.forward_kinematics(q_deg)
        joint_angles = SquatPostureOptimizer.compute_joint_angles(pos)
        cop_x = self.analyzer.compute_cop(pos, self.masses, self.barbell_mass_kg)
        torques = self.analyzer.compute_joint_torques(pos, self.masses, self.barbell_mass_kg)
        util = self.analyzer.compute_utilization(torques, capacities)
        return TrajectorySample(
            frame_index=frame_index,
            timestamp_s=timestamp_s,
            segment_angles_deg=q_deg,
            knee_angle_deg=joint_angles.knee_deg,
            hip_angle_deg=joint_angles.hip_deg,
            trunk_angle_deg=q_deg[2],
            bar_x_m=pos["barbell"].x,
            bar_y_m=pos["barbell"].y,
            cop_x_m=cop_x,
            knee_torque_nm=torques.knee_nm,
            hip_torque_nm=torques.hip_nm,
            knee_utilization=util.knee,
            hip_utilization=util.hip,
            bottleneck_utilization=util.bottleneck,
        )

    @staticmethod
    def _select_knot_indices(
        i_bottom: int,
        i_lockout: int,
        i_sticking: int | None,
        max_knots: int,
    ) -> list[int]:
        """Sélectionne des nœuds réguliers sur [i_bottom, i_lockout] incluant exactement le sticking point."""
        total = i_lockout - i_bottom + 1
        if total <= max_knots:
            return list(range(i_bottom, i_lockout + 1))

        grid = np.linspace(i_bottom, i_lockout, max_knots)
        indices = sorted({int(round(v)) for v in grid})
        if i_sticking is not None and i_bottom < i_sticking < i_lockout and i_sticking not in indices:
            # Remplace le nœud intérieur le plus proche pour garantir la présence exacte du sticking point
            nearest = min(indices[1:-1], key=lambda idx: abs(idx - i_sticking))
            indices.remove(nearest)
            indices.append(i_sticking)
            indices.sort()
        return indices

    def optimize_concentric(
        self,
        observed_states: Sequence[FilteredFrameState],
        observed_segment_angles_deg: Sequence[tuple[float, float, float]],
        segmentation: SquatPhaseSegmentation,
        capacities: JointCapacities,
    ) -> TrajectoryComparison:
        """Optimise une trajectoire concentrique voisine à hauteur de barre identique."""
        idx_by_frame = {s.frame_index: i for i, s in enumerate(observed_states)}
        ev_bottom = segmentation.get_event(SquatPhase.BOTTOM_INFLECTION)
        ev_lockout = segmentation.get_event(SquatPhase.LOCKOUT)
        if ev_bottom is None or ev_lockout is None:
            raise ValueError("Segmentation incomplète : BOTTOM_INFLECTION et LOCKOUT sont requis.")

        i_bottom = idx_by_frame[ev_bottom.frame_index]
        i_lockout = idx_by_frame[ev_lockout.frame_index]
        ev_sticking = segmentation.get_event(SquatPhase.STICKING_REGION)
        i_sticking = (
            idx_by_frame[ev_sticking.frame_index]
            if ev_sticking is not None and ev_sticking.frame_index in idx_by_frame
            else (i_bottom + i_lockout) // 2
        )

        knots = self._select_knot_indices(i_bottom, i_lockout, i_sticking, self.config.max_knots)
        m = len(knots)
        if m < 3:
            raise ValueError("La phase concentrique contient trop peu de frames pour optimiser.")

        sticking_knot = min(range(m), key=lambda k: abs(knots[k] - i_sticking))

        obs_samples = tuple(
            self._evaluate_sample(
                frame_index=observed_states[idx].frame_index,
                timestamp_s=observed_states[idx].timestamp_s,
                q_deg=observed_segment_angles_deg[idx],
                capacities=capacities,
            )
            for idx in knots
        )
        q_obs = np.array([s.segment_angles_deg for s in obs_samples], dtype=float)
        target_bar_y = np.array([s.bar_y_m for s in obs_samples], dtype=float)

        # Bornes géométriques globales + région de confiance locale +/- max_angle_deviation_deg
        cfg = self.config
        global_lower = np.array([35.0, 70.0, 20.0], dtype=float)
        global_upper = np.array([115.0, 230.0, 100.0], dtype=float)

        interior_count = m - 2
        bounds: list[tuple[float, float]] = []
        for k in range(1, m - 1):
            for j in range(3):
                lo = max(float(global_lower[j]), float(q_obs[k, j]) - cfg.max_angle_deviation_deg)
                hi = min(float(global_upper[j]), float(q_obs[k, j]) + cfg.max_angle_deviation_deg)
                bounds.append((lo, hi))

        foot_positions = self.model.forward_kinematics(tuple(float(v) for v in q_obs[0]))
        heel_x = foot_positions["heel"].x
        toe_x = foot_positions["toe"].x
        foot_min_x = min(heel_x, toe_x)
        foot_max_x = max(heel_x, toe_x)
        foot_len = abs(toe_x - heel_x)
        midfoot_x = 0.5 * (heel_x + toe_x)
        band_half_m = cfg.cop_band_half_width_ratio * foot_len

        # Borne de sécurité CoP respectant la trajectoire observée si celle-ci approche déjà le bord
        obs_cops = [s.cop_x_m for s in obs_samples[1:-1]]
        cop_lo = min(foot_min_x + cfg.balance_margin_m, min(obs_cops) - 0.005)
        cop_hi = max(foot_max_x - cfg.balance_margin_m, max(obs_cops) + 0.005)

        def unpack_full(x_flat: np.ndarray) -> np.ndarray:
            q_full = np.empty((m, 3), dtype=float)
            q_full[0] = q_obs[0]
            q_full[-1] = q_obs[-1]
            q_full[1:-1] = x_flat.reshape((interior_count, 3))
            return q_full

        def objective(x_flat: np.ndarray) -> float:
            q_full = unpack_full(x_flat)

            utils_interior: list[float] = []
            bal_sum = 0.0
            for k in range(1, m - 1):
                pos = self.model.forward_kinematics((float(q_full[k, 0]), float(q_full[k, 1]), float(q_full[k, 2])))
                torques = self.analyzer.compute_joint_torques(pos, self.masses, self.barbell_mass_kg)
                util = self.analyzer.compute_utilization(torques, capacities)
                utils_interior.append(util.knee)
                utils_interior.append(util.hip)

                cop_x = self.analyzer.compute_cop(pos, self.masses, self.barbell_mass_kg)
                excess = max(0.0, abs(cop_x - midfoot_x) - band_half_m) / foot_len
                bal_sum += excess * excess

            # Approximation lisse (LogSumExp) du pic maximal d'utilisation sur les nœuds intérieurs
            u_arr = np.asarray(utils_interior, dtype=float)
            tau_lse = 0.04
            u_max = float(np.max(u_arr))
            smooth_peak = u_max + tau_lse * math.log(float(np.mean(np.exp((u_arr - u_max) / tau_lse))))
            # Combine pic lisse + moyenne quadratique des pics pour lisser toute la zone critique
            j_bottleneck = smooth_peak ** 2 + 0.15 * float(np.mean(u_arr ** 2))
            j_balance = bal_sum / interior_count
            j_deviation = float(np.mean(((q_full - q_obs) / cfg.angle_deviation_scale_deg) ** 2))

            second_diff = q_full[2:] - 2.0 * q_full[1:-1] + q_full[:-2]
            j_smooth = float(np.mean((second_diff / cfg.smooth_scale_deg) ** 2))

            return (
                cfg.w_bottleneck * j_bottleneck
                + cfg.w_deviation * j_deviation
                + cfg.w_balance * j_balance
                + cfg.w_smooth * j_smooth
            )

        def eq_bar_height(x_flat: np.ndarray) -> np.ndarray:
            q_full = unpack_full(x_flat)
            res = np.empty(interior_count, dtype=float)
            for k in range(1, m - 1):
                pos = self.model.forward_kinematics((float(q_full[k, 0]), float(q_full[k, 1]), float(q_full[k, 2])))
                res[k - 1] = pos["barbell"].y - target_bar_y[k]
            return res

        def ineq_constraints(x_flat: np.ndarray) -> np.ndarray:
            q_full = unpack_full(x_flat)
            res: list[float] = []
            for k in range(1, m - 1):
                pos = self.model.forward_kinematics((float(q_full[k, 0]), float(q_full[k, 1]), float(q_full[k, 2])))
                cop_x = self.analyzer.compute_cop(pos, self.masses, self.barbell_mass_kg)
                ja = SquatPostureOptimizer.compute_joint_angles(pos)
                res.extend(
                    [
                        cop_x - cop_lo,
                        cop_hi - cop_x,
                        ja.knee_deg - cfg.knee_min_deg,
                        180.0 - ja.knee_deg,
                        ja.hip_deg - cfg.hip_min_deg,
                        180.0 - ja.hip_deg,
                    ]
                )
            return np.asarray(res, dtype=float)

        x0 = q_obs[1:-1].reshape(-1)
        sol = minimize(
            fun=objective,
            x0=x0,
            method="SLSQP",
            bounds=bounds,
            constraints=(
                {"type": "eq", "fun": eq_bar_height},
                {"type": "ineq", "fun": ineq_constraints},
            ),
            options={
                "maxiter": cfg.max_iterations,
                "ftol": cfg.function_tolerance,
                "disp": False,
            },
        )

        q_opt = unpack_full(sol.x)
        cf_samples = tuple(
            self._evaluate_sample(
                frame_index=observed_states[knots[k]].frame_index,
                timestamp_s=observed_states[knots[k]].timestamp_s,
                q_deg=(float(q_opt[k, 0]), float(q_opt[k, 1]), float(q_opt[k, 2])),
                capacities=capacities,
            )
            for k in range(m)
        )

        obs_peak = max(s.bottleneck_utilization for s in obs_samples)
        cf_peak = max(s.bottleneck_utilization for s in cf_samples)
        reduction_pct = 100.0 * (obs_peak - cf_peak) / obs_peak if obs_peak > 1e-9 else 0.0

        obs_st = obs_samples[sticking_knot]
        cf_st = cf_samples[sticking_knot]
        max_dev_deg = float(np.max(np.abs(q_opt - q_obs)))
        max_h_err_m = max(abs(cf_samples[k].bar_y_m - target_bar_y[k]) for k in range(m))
        success = bool(sol.success and max_h_err_m <= 5e-3)

        return TrajectoryComparison(
            lift_id=segmentation.lift_id,
            capacities=capacities,
            success=success,
            solver_message=str(sol.message),
            iterations=int(sol.nit),
            observed=obs_samples,
            counterfactual=cf_samples,
            sticking_knot_index=sticking_knot,
            observed_peak_bottleneck=obs_peak,
            counterfactual_peak_bottleneck=cf_peak,
            bottleneck_reduction_pct=reduction_pct,
            sticking_hip_torque_delta_nm=cf_st.hip_torque_nm - obs_st.hip_torque_nm,
            sticking_knee_torque_delta_nm=cf_st.knee_torque_nm - obs_st.knee_torque_nm,
            sticking_trunk_angle_delta_deg=cf_st.trunk_angle_deg - obs_st.trunk_angle_deg,
            sticking_shank_angle_delta_deg=cf_st.segment_angles_deg[0] - obs_st.segment_angles_deg[0],
            max_segment_deviation_deg=max_dev_deg,
            max_bar_height_error_m=max_h_err_m,
            proof_status=ProofStatus.SIMULATED,
        )

    def run_capacity_sensitivity(
        self,
        observed_states: Sequence[FilteredFrameState],
        observed_segment_angles_deg: Sequence[tuple[float, float, float]],
        segmentation: SquatPhaseSegmentation,
        capacity_profiles: Sequence[JointCapacities],
    ) -> SensitivityReport:
        """Évalue la robustesse du contre-factuel sur plusieurs profils de capacité."""
        if not capacity_profiles:
            raise ValueError("capacity_profiles ne peut pas être vide.")

        comparisons = tuple(
            self.optimize_concentric(
                observed_states=observed_states,
                observed_segment_angles_deg=observed_segment_angles_deg,
                segmentation=segmentation,
                capacities=cap,
            )
            for cap in capacity_profiles
        )
        trunk_deltas = [c.sticking_trunk_angle_delta_deg for c in comparisons if c.success]
        shank_deltas = [c.sticking_shank_angle_delta_deg for c in comparisons if c.success]

        consistent_trunk = bool(
            trunk_deltas
            and (all(d > 0.5 for d in trunk_deltas) or all(d < -0.5 for d in trunk_deltas))
        )
        consistent_shank = bool(
            shank_deltas
            and (all(d > 0.5 for d in shank_deltas) or all(d < -0.5 for d in shank_deltas))
        )

        if consistent_trunk and consistent_shank:
            stability = "ROBUSTE : même direction technique sur toute la grille de capacités."
        elif consistent_trunk or consistent_shank:
            stability = "PARTIELLEMENT ROBUSTE : l'amplitude varie selon le ratio hanche/genou."
        else:
            stability = (
                "SENSIBLE AU PROFIL : la direction optimale s'inverse selon que l'athlète "
                "est quad-dominant ou hip-dominant (ne pas annoncer une technique unique)."
            )

        return SensitivityReport(
            lift_id=segmentation.lift_id,
            comparisons=comparisons,
            consistent_trunk_direction=consistent_trunk,
            consistent_shank_direction=consistent_shank,
            recommendation_stability=stability,
        )

"""Tests synthétiques du Jalon 3 : contre-factuel local et sensibilité aux capacités."""

from __future__ import annotations

import math
import unittest

import numpy as np

from powerlifting_biomechanics.biomechanics.dempster import SegmentMassDistribution
from powerlifting_biomechanics.biomechanics.planar_kinematics import PlanarSquatModel
from powerlifting_biomechanics.biomechanics.quasi_static import JointCapacities
from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.kinematics import (
    FilteredFrameState,
    KinematicPoint2D,
    KinematicState1D,
)
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.phases import (
    PhaseEvent,
    PhaseInterval,
    SquatPhaseSegmentation,
)
from powerlifting_biomechanics.domain.types import (
    AnatomicalLandmark,
    ProofStatus,
    SquatPhase,
)
from powerlifting_biomechanics.optimization.local_counterfactual import (
    CounterfactualConfig,
    LocalCounterfactualOptimizer,
    reconstruct_segment_angles_from_states,
)


def _build_hip_shoot_concentric_fixture() -> tuple[
    Anthropometry,
    list[FilteredFrameState],
    list[tuple[float, float, float]],
    SquatPhaseSegmentation,
]:
    """Construit une remontée synthétique présentant un hip shoot marqué à mi-course."""
    anthro = Anthropometry(
        femur_length_m=0.47,
        tibia_length_m=0.40,
        torso_length_m=0.54,
        foot_length_m=0.26,
    )
    masses = SegmentMassDistribution(70.0, anthro)
    model = PlanarSquatModel(anthro, masses, Point2D(0.0, 0.0), 0.85)

    n = 31  # 1.0 s de remontée (0 -> 30)
    t = np.linspace(0.0, 1.0, n)
    states: list[FilteredFrameState] = []
    angles: list[tuple[float, float, float]] = []

    for k, ti in enumerate(t):
        u = float(ti)
        # Progression de base équilibrée du bottom (60°, 182°, 52°) au lockout (87°, 87°, 87°)
        s = 0.5 * (1.0 - math.cos(math.pi * u))
        # Hip shoot réaliste équilibré vers u=0.5 : le genou recule trop tôt (tibia +15°, cuisse +12°)
        # et le tronc pique vers l'avant (-18°) pour garder le CoP sur le pied -> surcharge hanche !
        bump = math.sin(math.pi * u) ** 2
        phi_s = 60.0 + 27.0 * s + 15.0 * bump
        phi_f = 182.0 - 95.0 * s + 12.0 * bump
        phi_t = 52.0 + 35.0 * s - 18.0 * bump

        q = (phi_s, phi_f, phi_t)
        pos = model.forward_kinematics(q)
        angles.append(q)

        bar_kin = KinematicPoint2D(
            x=KinematicState1D(pos["barbell"].x, 0.0, 0.0),
            y=KinematicState1D(pos["barbell"].y, 0.4, 0.0),
        )
        landmarks = {
            AnatomicalLandmark.HEEL: pos["heel"],
            AnatomicalLandmark.TOE: pos["toe"],
            AnatomicalLandmark.ANKLE: pos["ankle"],
            AnatomicalLandmark.KNEE: pos["knee"],
            AnatomicalLandmark.HIP: pos["hip"],
            AnatomicalLandmark.SHOULDER: pos["shoulder"],
            AnatomicalLandmark.BARBELL_CENTER: pos["barbell"],
        }
        states.append(
            FilteredFrameState(
                frame_index=k,
                timestamp_s=float(ti),
                scale_m_per_px=0.002,
                barbell=bar_kin,
                landmarks=landmarks,
            )
        )

    seg = SquatPhaseSegmentation(
        lift_id="synthetic_hip_shoot",
        events=[
            PhaseEvent(SquatPhase.BOTTOM_INFLECTION, float(t[0]), 0),
            PhaseEvent(SquatPhase.STICKING_REGION, float(t[10]), 10),
            PhaseEvent(SquatPhase.LOCKOUT, float(t[-1]), n - 1),
        ],
        intervals=[
            PhaseInterval(SquatPhase.CONCENTRIC_INITIAL, float(t[0]), float(t[-1]), 0, n - 1)
        ],
    )
    return anthro, states, angles, seg


class TestLocalCounterfactualOptimizer(unittest.TestCase):
    def test_reconstruct_segment_angles_roundtrip(self) -> None:
        _, states, angles, _ = _build_hip_shoot_concentric_fixture()
        recovered = reconstruct_segment_angles_from_states(states)
        for q_true, q_rec in zip(angles, recovered):
            for a, b in zip(q_true, q_rec):
                self.assertAlmostEqual(a, b, places=5)

    def test_counterfactual_reduces_hip_shoot_bottleneck_at_same_bar_height(self) -> None:
        anthro, states, angles, seg = _build_hip_shoot_concentric_fixture()
        ankle_world = states[0].landmarks[AnatomicalLandmark.ANKLE]

        opt = LocalCounterfactualOptimizer(
            anthropometry=anthro,
            athlete_mass_kg=70.0,
            barbell_mass_kg=130.0,
            ankle_world=ankle_world,
            relative_bar_position=0.85,
            config=CounterfactualConfig(w_deviation=0.15, max_angle_deviation_deg=15.0),
        )
        # Profil équilibré -> le hip shoot surcharge clairement la hanche
        cap = JointCapacities(knee_max_nm=550.0, hip_max_nm=650.0)
        comp = opt.optimize_concentric(states, angles, seg, cap)

        self.assertTrue(comp.success)
        self.assertEqual(comp.proof_status, ProofStatus.SIMULATED)
        # Réduction réelle du bottleneck maximal
        self.assertLess(comp.counterfactual_peak_bottleneck, comp.observed_peak_bottleneck)
        self.assertGreater(comp.bottleneck_reduction_pct, 2.0)
        # Hauteur de barre conservée au millimètre près
        self.assertLess(comp.max_bar_height_error_m, 2e-3)
        # Direction biomécanique cohérente : tronc redressé (>0) et moment hanche réduit (<0)
        self.assertGreater(comp.sticking_trunk_angle_delta_deg, 1.0)
        self.assertLess(comp.sticking_hip_torque_delta_nm, -10.0)
        self.assertGreater(comp.sticking_knee_torque_delta_nm, 10.0)
        # Postures bottom et lockout strictement conservées
        self.assertEqual(comp.observed[0].segment_angles_deg, comp.counterfactual[0].segment_angles_deg)
        self.assertEqual(comp.observed[-1].segment_angles_deg, comp.counterfactual[-1].segment_angles_deg)

    def test_capacity_sensitivity_grid_runs_cleanly(self) -> None:
        anthro, states, angles, seg = _build_hip_shoot_concentric_fixture()
        ankle_world = states[0].landmarks[AnatomicalLandmark.ANKLE]
        opt = LocalCounterfactualOptimizer(
            anthropometry=anthro,
            athlete_mass_kg=70.0,
            barbell_mass_kg=130.0,
            ankle_world=ankle_world,
            relative_bar_position=0.85,
        )
        profiles = [
            JointCapacities(knee_max_nm=550.0, hip_max_nm=550.0),
            JointCapacities(knee_max_nm=550.0, hip_max_nm=750.0),
            JointCapacities(knee_max_nm=550.0, hip_max_nm=1000.0),
        ]
        report = opt.run_capacity_sensitivity(states, angles, seg, profiles)
        self.assertEqual(len(report.comparisons), 3)
        self.assertTrue(all(c.success for c in report.comparisons))
        # Quand la hanche devient beaucoup plus forte que le genou, on réduit moins τ_hanche
        self.assertLess(
            report.comparisons[0].sticking_hip_torque_delta_nm,
            report.comparisons[-1].sticking_hip_torque_delta_nm,
        )


if __name__ == "__main__":
    unittest.main()

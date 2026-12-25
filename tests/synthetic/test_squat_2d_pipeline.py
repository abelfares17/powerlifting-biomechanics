"""Tests synthétiques du Jalon 2B : calibration athlète, IK contrainte sans épaule et occlusion hanche."""

from __future__ import annotations

import math
import unittest

import numpy as np

from powerlifting_biomechanics.biomechanics.barbell_phases import BarbellPhaseSegmenter
from powerlifting_biomechanics.biomechanics.dempster import SegmentMassDistribution
from powerlifting_biomechanics.biomechanics.planar_kinematics import PlanarSquatModel
from powerlifting_biomechanics.biomechanics.squat_kinematics import (
    compute_squat_biomechanics_summary,
)
from powerlifting_biomechanics.calibration.athlete_plane import (
    AthletePlaneCalibration,
    anchor_barbell_in_athlete_frame,
)
from powerlifting_biomechanics.calibration.barbell_plane import BarbellPlaneCalibration
from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.observations import (
    BarbellObservation,
    FrameObservation,
    RawTimeSeries,
)
from powerlifting_biomechanics.domain.types import JointType, TrackingStatus
from powerlifting_biomechanics.pose.lower_body import LowerBodyFrameObservation
from powerlifting_biomechanics.state_estimation.barbell_kinematics import (
    BarbellFilterConfig,
    BarbellKinematicsEstimator,
)
from powerlifting_biomechanics.state_estimation.constrained_ik import (
    ConstrainedIKConfig,
    ConstrainedSquatIK,
)


class TestSquat2DPipelineSynthetic(unittest.TestCase):
    def _generate_ground_truth_squat(
        self,
        hip_occluded_range: tuple[int, int] | None = None,
    ) -> dict[str, object]:
        """Génère une répétition synthétique avec 2 plans de profondeur distincts (parallaxe)."""
        anthro = Anthropometry(
            femur_length_m=0.47,
            tibia_length_m=0.40,
            torso_length_m=0.54,
            foot_length_m=0.26,
        )
        athlete_mass = 70.0
        barbell_mass = 130.0
        rel_bar = 0.85
        masses = SegmentMassDistribution(athlete_mass, anthro)
        model = PlanarSquatModel(anthro, masses, Point2D(0.0, 0.0), rel_bar)

        fps = 30.0
        n = 135  # 4.5 s
        t = np.arange(n, dtype=float) / fps

        # Trajectoire connue des 3 angles segmentaires (shank, thigh, torso)
        true_q: list[tuple[float, float, float]] = []
        true_pos: list[dict[str, Point2D]] = []
        for ti in t:
            if ti < 0.7:
                s_val = 0.0
            elif ti < 2.2:
                u = (ti - 0.7) / 1.5
                s_val = 0.5 * (1.0 - math.cos(math.pi * u))
            elif ti < 3.7:
                u = (ti - 2.2) / 1.5
                s_val = 0.5 * (1.0 + math.cos(math.pi * u))
            else:
                s_val = 0.0

            phi_s = 87.0 - 27.0 * s_val          # 87° -> 60°
            phi_f = 87.0 + 98.0 * s_val          # 87° -> 185° (hanche sous le genou)
            phi_t = 87.0 - 38.0 * s_val          # 87° -> 49°
            q = (phi_s, phi_f, phi_t)
            true_q.append(q)
            true_pos.append(model.forward_kinematics(q))

        # Simulation de 2 échelles différentes (parallaxe disque vs jambe : 1.35 vs 1.65 mm/px)
        bar_scale = 0.00135
        leg_scale = 0.00165
        facing_sign = -1
        heel_px = Point2D(600.0, 1500.0)
        bar0_px = Point2D(540.0, 450.0)

        def leg_world_to_px(pt: Point2D) -> Point2D:
            return Point2D(
                x=heel_px.x + facing_sign * (pt.x / leg_scale),
                y=heel_px.y - (pt.y / leg_scale),
            )

        bar0_world = true_pos[0]["barbell"]
        raw_bar_frames: list[FrameObservation] = []
        lb_obs: list[LowerBodyFrameObservation] = []

        for k in range(n):
            p = true_pos[k]
            db_x = p["barbell"].x - bar0_world.x
            db_y = p["barbell"].y - bar0_world.y
            b_px = Point2D(
                x=bar0_px.x + facing_sign * (db_x / bar_scale),
                y=bar0_px.y - (db_y / bar_scale),
            )
            raw_bar_frames.append(
                FrameObservation(
                    frame_index=k,
                    timestamp_s=float(t[k]),
                    barbell=BarbellObservation(
                        center_px=b_px,
                        plate_diameter_px=0.450 / bar_scale,
                        confidence=1.0,
                        tracking_status=TrackingStatus.TRACKED,
                    ),
                )
            )

            hip_occluded = (
                hip_occluded_range is not None
                and hip_occluded_range[0] <= k <= hip_occluded_range[1]
            )
            # En cas d'occlusion simulée, on injecte une fausse coordonnée hanche avec confiance 0
            hip_px = Point2D(0.0, 0.0) if hip_occluded else leg_world_to_px(p["hip"])
            lb_obs.append(
                LowerBodyFrameObservation(
                    frame_index=k,
                    timestamp_s=float(t[k]),
                    heel_px=leg_world_to_px(p["heel"]),
                    toe_px=leg_world_to_px(p["toe"]),
                    ankle_px=leg_world_to_px(p["ankle"]),
                    knee_px=leg_world_to_px(p["knee"]),
                    hip_px=hip_px,
                    knee_confidence=1.0,
                    hip_confidence=0.0 if hip_occluded else 1.0,
                )
            )

        bar_calib = BarbellPlaneCalibration(
            plate_diameter_px=0.450 / bar_scale,
            origin_px=bar0_px,
            facing_sign=facing_sign,
        )
        bar_states = BarbellKinematicsEstimator(BarbellFilterConfig(cutoff_hz=5.0)).estimate(
            RawTimeSeries(frames=raw_bar_frames),
            bar_calib,
        )
        seg = BarbellPhaseSegmenter().segment("synth_2b", bar_states)
        bar_metrics = BarbellPhaseSegmenter().compute_metrics(bar_states, seg)

        return {
            "anthro": anthro,
            "athlete_mass": athlete_mass,
            "barbell_mass": barbell_mass,
            "rel_bar": rel_bar,
            "true_q": true_q,
            "true_pos": true_pos,
            "leg_scale": leg_scale,
            "facing_sign": facing_sign,
            "lb_obs": lb_obs,
            "bar_states": bar_states,
            "seg": seg,
            "bar_metrics": bar_metrics,
        }

    def test_two_plane_calibration_and_ik_without_shoulder(self) -> None:
        data = self._generate_ground_truth_squat(hip_occluded_range=None)
        lb_obs = data["lb_obs"]
        anthro = data["anthro"]

        athlete_calib = AthletePlaneCalibration.from_standing_landmarks(
            heel_px=lb_obs[0].heel_px,
            ankle_px=lb_obs[0].ankle_px,
            knee_px=lb_obs[0].knee_px,
            hip_px=lb_obs[0].hip_px,
            anthropometry=anthro,
            facing_sign=data["facing_sign"],
        )
        self.assertAlmostEqual(athlete_calib.scale_m_per_px, data["leg_scale"], places=6)
        self.assertAlmostEqual(athlete_calib.scale_discrepancy_ratio, 0.0, places=6)

        # Round-trip pixel <-> monde
        p_test = Point2D(0.25, 0.72)
        p_back = athlete_calib.pixel_to_world(athlete_calib.world_to_pixel(p_test))
        self.assertAlmostEqual(p_back.x, p_test.x, places=6)
        self.assertAlmostEqual(p_back.y, p_test.y, places=6)

        bar_disps = [Point2D(s.barbell.x.position, s.barbell.y.position) for s in data["bar_states"]]
        bar_world = anchor_barbell_in_athlete_frame(
            barbell_displacements_m=bar_disps,
            hip_start_world=athlete_calib.pixel_to_world(lb_obs[0].hip_px),
            torso_length_m=anthro.torso_length_m,
            relative_bar_position=data["rel_bar"],
            standing_trunk_angle_deg=87.0,
        )

        ik = ConstrainedSquatIK(
            anthropometry=anthro,
            athlete_mass_kg=data["athlete_mass"],
            ankle_world=athlete_calib.pixel_to_world(lb_obs[0].ankle_px),
            relative_bar_position=data["rel_bar"],
            config=ConstrainedIKConfig(angle_cutoff_hz=5.0),
        )
        enriched, diag = ik.reconstruct_sequence(
            barbell_states=data["bar_states"],
            lower_body_obs=lb_obs,
            athlete_calib=athlete_calib,
            barbell_world_positions=bar_world,
        )

        # Vérifie que l'IK reconstruit fidèlement les 3 angles sans jamais voir l'épaule
        self.assertLess(diag.mean_rmse_m, 0.005)
        self.assertEqual(diag.flagged_frame_count, 0)

        # Au bottom (frame 66, t=2.2 s), tronc vrai = 49°
        bottom_trunk = enriched[66].joints[JointType.TRUNK].angle_deg
        self.assertAlmostEqual(bottom_trunk, 49.0, delta=1.5)

        summary = compute_squat_biomechanics_summary(
            states=enriched,
            segment_angles_deg=diag.segment_angles_deg,
            segmentation=data["seg"],
            barbell_metrics=data["bar_metrics"],
            anthropometry=anthro,
            athlete_mass_kg=data["athlete_mass"],
            barbell_mass_kg=data["barbell_mass"],
            relative_bar_position=data["rel_bar"],
        )
        self.assertTrue(summary.kinematic_metrics.is_depth_valid)
        self.assertGreater(summary.bottom_hip_torque_nm.value, 100.0)
        self.assertGreater(summary.bottom_knee_torque_nm.value, 50.0)

    def test_ik_recovers_angles_under_total_hip_occlusion_at_bottom(self) -> None:
        # Occulte totalement la hanche autour du bottom (frames 55..75)
        data = self._generate_ground_truth_squat(hip_occluded_range=(55, 75))
        lb_obs = data["lb_obs"]
        anthro = data["anthro"]

        athlete_calib = AthletePlaneCalibration.from_standing_landmarks(
            heel_px=lb_obs[0].heel_px,
            ankle_px=lb_obs[0].ankle_px,
            knee_px=lb_obs[0].knee_px,
            hip_px=lb_obs[0].hip_px,
            anthropometry=anthro,
            facing_sign=data["facing_sign"],
        )
        bar_disps = [Point2D(s.barbell.x.position, s.barbell.y.position) for s in data["bar_states"]]
        bar_world = anchor_barbell_in_athlete_frame(
            barbell_displacements_m=bar_disps,
            hip_start_world=athlete_calib.pixel_to_world(lb_obs[0].hip_px),
            torso_length_m=anthro.torso_length_m,
            relative_bar_position=data["rel_bar"],
            standing_trunk_angle_deg=87.0,
        )

        ik = ConstrainedSquatIK(
            anthropometry=anthro,
            athlete_mass_kg=data["athlete_mass"],
            ankle_world=athlete_calib.pixel_to_world(lb_obs[0].ankle_px),
            relative_bar_position=data["rel_bar"],
            config=ConstrainedIKConfig(angle_cutoff_hz=5.0),
        )
        enriched, diag = ik.reconstruct_sequence(
            barbell_states=data["bar_states"],
            lower_body_obs=lb_obs,
            athlete_calib=athlete_calib,
            barbell_world_positions=bar_world,
        )

        # Malgré la perte totale de hip au bottom, knee + barbell + longueurs reconstruisent hip & tronc !
        bottom_trunk = enriched[66].joints[JointType.TRUNK].angle_deg
        self.assertAlmostEqual(bottom_trunk, 49.0, delta=2.0)
        self.assertIn("hip_occluded_reconstructed_from_bar", enriched[66].constraint_violations)
        self.assertLess(diag.max_rmse_m, 0.01)

    def test_anchor_at_descent_start_eliminates_pre_brace_bar_drop(self) -> None:
        # Simule un tassement de 4 cm de la barre pendant le brace avant anchor_index=10
        disps = [Point2D(0.0, 0.04 if k < 10 else 0.0) for k in range(20)]
        hip_anchor = Point2D(0.10, 0.85)
        anchored = anchor_barbell_in_athlete_frame(
            barbell_displacements_m=disps,
            hip_start_world=hip_anchor,
            torso_length_m=0.54,
            relative_bar_position=0.85,
            standing_trunk_angle_deg=85.0,
            anchor_index=10,
        )
        # À anchor_index=10, la distance hip -> bar doit valoir exactement 0.85 * 0.54
        self.assertAlmostEqual(hip_anchor.distance_to(anchored[10]), 0.85 * 0.54, places=6)
        # Avant le brace (k=0), la barre est bien 4 cm plus haut que la position bracée
        self.assertAlmostEqual(anchored[0].y - anchored[10].y, 0.04, places=6)


if __name__ == "__main__":
    unittest.main()

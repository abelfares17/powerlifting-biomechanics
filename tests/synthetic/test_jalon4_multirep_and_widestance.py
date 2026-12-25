"""Tests synthétiques du Jalon 4 : multi-reps, stance large (beta) et verrouillage lifter YOLO."""

from __future__ import annotations

import math
import unittest

import numpy as np

from powerlifting_biomechanics.biomechanics.dempster import SegmentMassDistribution
from powerlifting_biomechanics.biomechanics.multi_rep import (
    BarbellMultiRepSegmenter,
    MultiRepConfig,
)
from powerlifting_biomechanics.biomechanics.planar_kinematics import PlanarSquatModel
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
from powerlifting_biomechanics.domain.types import TrackingStatus
from powerlifting_biomechanics.pose.lower_body import LowerBodyFrameObservation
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
)


class TestMultiRepSegmentation(unittest.TestCase):
    def test_detects_three_reps_with_progressive_velocity_loss(self) -> None:
        fps = 30.0
        # 3 reps successives de plus en plus lentes (fatiguées) sur 11 s
        rep_specs = [
            (0.6, 1.8, 2.8),   # rep 1 : concentrique 1.0 s (rapide)
            (3.4, 4.7, 6.1),   # rep 2 : concentrique 1.4 s (moyenne)
            (6.8, 8.2, 10.2),  # rep 3 : concentrique 2.0 s (lente)
        ]
        n = int(round(11.0 * fps))
        t = np.arange(n, dtype=float) / fps
        y_m = np.zeros(n, dtype=float)
        rom = 0.65

        for i, ti in enumerate(t):
            for t_start, t_bot, t_end in rep_specs:
                if t_start <= ti < t_bot:
                    u = (ti - t_start) / (t_bot - t_start)
                    y_m[i] = -0.5 * rom * (1.0 - math.cos(math.pi * u))
                elif t_bot <= ti <= t_end:
                    u = (ti - t_bot) / (t_end - t_bot)
                    y_m[i] = -0.5 * rom * (1.0 + math.cos(math.pi * u))

        scale = 0.0015
        origin = Point2D(500.0, 400.0)
        frames = [
            FrameObservation(
                frame_index=i,
                timestamp_s=float(t[i]),
                barbell=BarbellObservation(
                    center_px=Point2D(origin.x, origin.y - y_m[i] / scale),
                    plate_diameter_px=0.450 / scale,
                    confidence=1.0,
                    tracking_status=TrackingStatus.TRACKED,
                ),
            )
            for i in range(n)
        ]
        calib = BarbellPlaneCalibration(0.450 / scale, origin, facing_sign=-1)
        states = BarbellKinematicsEstimator(BarbellFilterConfig(cutoff_hz=5.0)).estimate(
            RawTimeSeries(frames=frames), calib
        )

        summary = BarbellMultiRepSegmenter(MultiRepConfig()).segment_set("synth_3x", states)
        self.assertEqual(summary.rep_count, 3)
        mcvs = [r.barbell_metrics.mean_concentric_velocity_mps.value for r in summary.reps]
        self.assertGreater(mcvs[0], mcvs[1])
        self.assertGreater(mcvs[1], mcvs[2])
        self.assertGreater(summary.velocity_loss_pct, 30.0)

    def test_handles_trailing_missing_frames_and_post_lockout_rerack_drop(self) -> None:
        fps = 30.0
        n = int(round(9.0 * fps))
        t = np.arange(n, dtype=float) / fps
        y_m = np.zeros(n, dtype=float)
        rom = 0.65
        # 2 reps suivies d'un rerack qui fait chuter la barre puis de 25 frames perdues en fin de clip
        for i, ti in enumerate(t):
            if 0.6 <= ti < 1.8:
                y_m[i] = -0.5 * rom * (1.0 - math.cos(math.pi * (ti - 0.6) / 1.2))
            elif 1.8 <= ti <= 2.9:
                y_m[i] = -0.5 * rom * (1.0 + math.cos(math.pi * (ti - 1.8) / 1.1))
            elif 3.5 <= ti < 4.7:
                y_m[i] = -0.5 * rom * (1.0 - math.cos(math.pi * (ti - 3.5) / 1.2))
            elif 4.7 <= ti <= 6.0:
                y_m[i] = -0.5 * rom * (1.0 + math.cos(math.pi * (ti - 4.7) / 1.3))
            elif ti > 6.8:
                # Chute de rerack vers les crochets (-0.25 m)
                y_m[i] = -0.25 * min(1.0, (ti - 6.8) / 0.8)

        scale = 0.0015
        origin = Point2D(500.0, 400.0)
        frames = []
        for i in range(n):
            if i >= n - 25:
                frames.append(FrameObservation(i, float(t[i]), barbell=None, quality_flags=["barbell_lost"]))
            else:
                frames.append(
                    FrameObservation(
                        frame_index=i,
                        timestamp_s=float(t[i]),
                        barbell=BarbellObservation(
                            center_px=Point2D(origin.x, origin.y - y_m[i] / scale),
                            plate_diameter_px=0.450 / scale,
                            confidence=1.0,
                            tracking_status=TrackingStatus.TRACKED,
                        ),
                    )
                )

        calib = BarbellPlaneCalibration(0.450 / scale, origin, facing_sign=-1)
        states = BarbellKinematicsEstimator(BarbellFilterConfig(cutoff_hz=5.0, max_consecutive_missing_frames=5)).estimate(
            RawTimeSeries(frames=frames), calib
        )
        # Aucune divergence cubique en fin de série
        self.assertGreater(states[-1].barbell.y.position, -0.40)

        summary = BarbellMultiRepSegmenter(MultiRepConfig()).segment_set("synth_rerack", states)
        self.assertEqual(summary.rep_count, 2)
        # La fenêtre de la rep 2 doit s'arrêter juste après le lockout (~6.35 s), bien avant la fin (9.0 s)
        self.assertLess(summary.reps[-1].window_end_idx, int(round(6.9 * fps)))


class TestWideStanceBetaEstimation(unittest.TestCase):
    def test_estimates_true_knee_out_angle_and_eliminates_bottom_rmse(self) -> None:
        anthro = Anthropometry(0.47, 0.40, 0.54, 0.26)
        athlete_mass = 70.0
        rel_bar = 0.85
        true_beta_deg = 30.0

        ik_ref = ConstrainedSquatIK(
            anthropometry=anthro,
            athlete_mass_kg=athlete_mass,
            ankle_world=Point2D(0.052, 0.08),
            relative_bar_position=rel_bar,
            config=ConstrainedIKConfig(knee_out_angle_deg=true_beta_deg),
        )

        fps = 30.0
        n = 120
        t = np.arange(n, dtype=float) / fps
        leg_scale = 0.0020
        bar_scale = 0.0015
        heel_px = Point2D(600.0, 1500.0)
        bar0_px = Point2D(540.0, 450.0)

        true_pos = []
        for ti in t:
            if ti < 0.6 or ti > 3.4:
                s = 0.0
            elif ti < 2.0:
                s = 0.5 * (1.0 - math.cos(math.pi * (ti - 0.6) / 1.4))
            else:
                s = 0.5 * (1.0 + math.cos(math.pi * (ti - 2.0) / 1.4))
            q = (87.0 - 27.0 * s, 87.0 + 96.0 * s, 87.0 - 37.0 * s)
            true_pos.append(ik_ref.forward_kinematics_projected(q, knee_out_angle_deg=true_beta_deg))

        def leg_to_px(p: Point2D) -> Point2D:
            return Point2D(heel_px.x - p.x / leg_scale, heel_px.y - p.y / leg_scale)

        bar0_w = true_pos[0]["barbell"]
        bar_frames = []
        lb_obs = []
        for k, p in enumerate(true_pos):
            b_px = Point2D(
                bar0_px.x - (p["barbell"].x - bar0_w.x) / bar_scale,
                bar0_px.y - (p["barbell"].y - bar0_w.y) / bar_scale,
            )
            bar_frames.append(
                FrameObservation(
                    frame_index=k,
                    timestamp_s=float(t[k]),
                    barbell=BarbellObservation(b_px, 0.450 / bar_scale, 1.0, TrackingStatus.TRACKED),
                )
            )
            lb_obs.append(
                LowerBodyFrameObservation(
                    frame_index=k,
                    timestamp_s=float(t[k]),
                    heel_px=leg_to_px(p["heel"]),
                    toe_px=leg_to_px(p["toe"]),
                    ankle_px=leg_to_px(p["ankle"]),
                    knee_px=leg_to_px(p["knee"]),
                    hip_px=leg_to_px(p["hip"]),
                )
            )

        bar_calib = BarbellPlaneCalibration(0.450 / bar_scale, bar0_px, facing_sign=-1)
        bar_states = BarbellKinematicsEstimator(BarbellFilterConfig(cutoff_hz=5.0)).estimate(
            RawTimeSeries(frames=bar_frames), bar_calib
        )
        ath_calib = AthletePlaneCalibration.from_standing_landmarks(
            lb_obs[0].heel_px, lb_obs[0].ankle_px, lb_obs[0].knee_px, lb_obs[0].hip_px, anthro, -1
        )
        bar_world = anchor_barbell_in_athlete_frame(
            [Point2D(s.barbell.x.position, s.barbell.y.position) for s in bar_states],
            ath_calib.pixel_to_world(lb_obs[0].hip_px),
            anthro.torso_length_m,
            rel_bar,
            87.0,
        )

        # Sans correction beta -> résidu élevé au bottom (> 2 cm)
        ik_naive = ConstrainedSquatIK(
            anthro, athlete_mass, ath_calib.pixel_to_world(lb_obs[0].ankle_px), rel_bar,
            ConstrainedIKConfig(estimate_knee_out_angle=False, angle_cutoff_hz=5.0),
        )
        _, diag_naive = ik_naive.reconstruct_sequence(bar_states, lb_obs, ath_calib, bar_world)

        # Avec estimation automatique de beta -> retrouve ~30° et écrase le résidu
        ik_auto = ConstrainedSquatIK(
            anthro, athlete_mass, ath_calib.pixel_to_world(lb_obs[0].ankle_px), rel_bar,
            ConstrainedIKConfig(estimate_knee_out_angle=True, angle_cutoff_hz=5.0),
        )
        _, diag_auto = ik_auto.reconstruct_sequence(bar_states, lb_obs, ath_calib, bar_world)

        self.assertAlmostEqual(diag_auto.knee_out_angle_deg, true_beta_deg, delta=1.5)
        self.assertLess(diag_auto.max_rmse_m, diag_naive.max_rmse_m * 0.2)
        self.assertLess(diag_auto.mean_rmse_m, 0.002)

    def test_shoulder_direction_fusion_rejects_sleeve_yaw_and_bar_parallax(self) -> None:
        anthro = Anthropometry(0.47, 0.40, 0.54, 0.26)
        ik = ConstrainedSquatIK(
            anthropometry=anthro,
            athlete_mass_kg=70.0,
            ankle_world=Point2D(0.052, 0.08),
            relative_bar_position=0.85,
            config=ConstrainedIKConfig(weight_shoulder=1.5, barbell_weight_with_shoulder=0.0, weight_cop=0.5),
        )
        # Posture réelle équilibrée (CoP au milieu du pied) : tronc incliné à 48°
        true_q = (60.0, 180.0, 48.0)
        pos = ik.forward_kinematics_projected(true_q, knee_out_angle_deg=0.0)
        # Barre contaminée par -10 cm de torsion thoracique + -15 cm de parallaxe verticale !
        corrupted_bar = Point2D(pos["barbell"].x - 0.10, pos["barbell"].y - 0.15)
        # Hanche légèrement tirée vers le haut (+6 cm, artéfact short noir)
        noisy_hip = Point2D(pos["hip"].x, pos["hip"].y + 0.06)

        q_opt, rmse = ik.solve_frame(
            knee_obs=pos["knee"],
            hip_obs=noisy_hip,
            barbell_world=corrupted_bar,
            q_initial_deg=(70.0, 170.0, 60.0),
            knee_confidence=1.0,
            hip_confidence=1.0,
            shoulder_obs=pos["shoulder"],
            shoulder_confidence=0.95,
            barbell_mass_kg=115.0,
        )
        # L'épaule 2D + genou ancrent le tronc et corrigent largement la dérive de hanche
        self.assertAlmostEqual(q_opt[2], 48.0, delta=3.0)
        self.assertAlmostEqual(q_opt[1], 180.0, delta=5.0)
        self.assertLess(rmse, 0.04)

    def test_effective_anthropometry_preserves_total_leg_and_fixes_frame0_knee(self) -> None:
        anthro = Anthropometry(0.47, 0.40, 0.54, 0.26)
        # Géométrie réelle observée sur squat_110x6 : tibia=284 px, femur=270 px, torso=319 px
        calib, eff = AthletePlaneCalibration.calibrate_with_effective_anthropometry(
            heel_px=Point2D(700.0, 1500.0),
            ankle_px=Point2D(680.0, 1450.0),
            knee_px=Point2D(680.0, 1166.0),
            hip_px=Point2D(680.0, 896.0),
            anthropometry=anthro,
            facing_sign=-1,
            shoulder_px=Point2D(660.0, 577.0),
        )
        # Somme tibia + femur conservée à 0.87 m
        self.assertAlmostEqual(eff.tibia_length_m + eff.femur_length_m, 0.87, places=5)
        # Le genou projeté retombe à 0 px d'erreur sur le genou observé !
        self.assertAlmostEqual(eff.tibia_length_m / calib.scale_m_per_px, 284.0, delta=1.0)
        self.assertAlmostEqual(eff.torso_length_m / calib.scale_m_per_px, 319.6, delta=2.0)


class TestYoloPersonSelection(unittest.TestCase):
    def test_selects_lifter_closest_to_bar_and_ignores_background_people(self) -> None:
        detector = YoloLowerBodyDetector(YoloPoseConfig(facing_sign=-1))
        # Personne 0 = arrière-plan à droite (u=750), Personne 1 = lifter au centre (u=520)
        boxes = np.array([[680, 600, 820, 1100], [400, 400, 640, 1400]], dtype=float)
        kps_xy = np.zeros((2, 17, 2), dtype=float)
        kps_conf = np.full((2, 17), 0.9, dtype=float)

        chosen = detector._select_lifter_person_index(boxes, kps_xy, kps_conf, bar_u_px=510.0, prev_person_center=None)
        self.assertEqual(chosen, 1)

    def test_prefers_foreground_lifter_over_closer_smaller_background_person(self) -> None:
        # Reproduit exactement la géométrie de squat_112p5x3 (facing_sign=+1, bar_u=444)
        detector = YoloLowerBodyDetector(YoloPoseConfig(facing_sign=1))
        boxes = np.array(
            [
                [455, 388, 815, 1535],  # P0 : lifter au premier plan (h=1147, cx=635)
                [308, 721, 460, 1229],  # P1 : arrière-plan plus proche de bar_u=444 (h=508, cx=384)
            ],
            dtype=float,
        )
        kps_xy = np.zeros((2, 17, 2), dtype=float)
        kps_conf = np.full((2, 17), 0.98, dtype=float)

        chosen = detector._select_lifter_person_index(
            boxes, kps_xy, kps_conf, bar_u_px=444.0, prev_person_center=None
        )
        self.assertEqual(chosen, 0)

    def test_floor_lock_keeps_squatting_lifter_with_shrunk_box_and_smooths_flicker(self) -> None:
        # Reproduit squat_107p5x2 au bottom : boîte lifter réduite à 357 px (vs 920 debout) mais pieds fixes à y1=1399
        detector = YoloLowerBodyDetector(YoloPoseConfig(facing_sign=-1))
        boxes = np.array(
            [
                [456, 1041, 766, 1399],  # Lifter au bottom (h=358, y1=1399)
                [736, 824, 832, 1035],   # Arrière-plan (h=211, y1=1035)
            ],
            dtype=float,
        )
        kps_xy = np.zeros((2, 17, 2), dtype=float)
        kps_conf = np.full((2, 17), 0.92, dtype=float)
        chosen = detector._select_lifter_person_index(
            boxes,
            kps_xy,
            kps_conf,
            bar_u_px=580.0,
            prev_person_center=Point2D(610.0, 1180.0),
            ref_floor_y=1398.0,
        )
        self.assertEqual(chosen, 0)

        # Vérifie que Hampel + Butterworth 3 Hz élimine les pics alternés ±35 px sans écraser le mouvement réel
        n = 90
        t = np.arange(n, dtype=float) / 30.0
        true_y = 900.0 + 220.0 * np.sin(math.pi * t / 3.0)
        true_x = 650.0 + 40.0 * np.sin(math.pi * t / 3.0)
        noisy_pts = [
            Point2D(
                float(true_x[i] + (35.0 if i % 2 == 0 and 20 <= i <= 70 else 0.0)),
                float(true_y[i] + (-20.0 if i % 2 == 0 and 20 <= i <= 70 else 0.0)),
            )
            for i in range(n)
        ]
        # Note : si les pics alternent 1 frame sur 2, la médiane glissante 5-frames les supprime net
        smoothed = YoloLowerBodyDetector._smooth_keypoint_series(
            noisy_pts, [0.95] * n, t, median_window=5, hampel_threshold_px=12.0, cutoff_hz=3.0
        )
        max_jump_raw = max(noisy_pts[i].distance_to(noisy_pts[i - 1]) for i in range(1, n))
        max_jump_smooth = max(smoothed[i].distance_to(smoothed[i - 1]) for i in range(1, n))  # type: ignore[union-attr]
        self.assertGreater(max_jump_raw, 35.0)
        self.assertLess(max_jump_smooth, 12.0)


if __name__ == "__main__":
    unittest.main()

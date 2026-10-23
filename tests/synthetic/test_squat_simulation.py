import unittest

from powerlifting_biomechanics.biomechanics.dempster import (
    SegmentMassDistribution,
)
from powerlifting_biomechanics.biomechanics.planar_kinematics import (
    PlanarSquatModel,
)
from powerlifting_biomechanics.biomechanics.quasi_static import (
    JointCapacities,
    QuasiStaticAnalyzer,
)
from powerlifting_biomechanics.biomechanics.squat_optimizer import (
    SolverSettings,
    SquatPostureOptimizer,
)
from powerlifting_biomechanics.biomechanics.squat_simulation import (
    SquatPhase,
    SquatRepetitionSimulator,
    TrajectoryRegularization,
)
from powerlifting_biomechanics.biomechanics.trajectory_diagnostics import (
    analyze_repetition,
)
from powerlifting_biomechanics.domain import Anthropometry, Point2D


class TestSquatRepetitionSimulator(unittest.TestCase):
    def setUp(self) -> None:
        anthropometry = Anthropometry(
            femur_length_m=0.45,
            tibia_length_m=0.42,
            torso_length_m=0.50,
            foot_length_m=0.26,
        )
        self.masses = SegmentMassDistribution(
            athlete_mass_kg=100.0,
            anthropometry=anthropometry,
        )
        self.model = PlanarSquatModel(
            anthropometry=anthropometry,
            segment_mass_distribution=self.masses,
            heel_position=Point2D(0.0, 0.0),
            relative_bar_position=0.85,
        )
        self.analyzer = QuasiStaticAnalyzer()
        self.settings = SolverSettings(balance_margin_m=0.005)
        optimizer = SquatPostureOptimizer(
            model=self.model,
            masses=self.masses,
            analyzer=self.analyzer,
            barbell_mass_kg=200.0,
            capacities=JointCapacities(
                knee_max_nm=700.0,
                hip_max_nm=900.0,
            ),
            settings=self.settings,
        )
        self.simulator = SquatRepetitionSimulator(optimizer)

    def test_height_profile_is_cosine_monotonic_and_symmetric(self) -> None:
        heights = self.simulator.generate_target_heights(
            standing_height_m=1.40,
            bottom_height_m=0.80,
            half_steps=4,
        )

        self.assertEqual(len(heights), 9)
        self.assertAlmostEqual(heights[0], 1.40)
        self.assertAlmostEqual(heights[4], 0.80)
        self.assertAlmostEqual(heights[-1], 1.40)
        self.assertEqual(heights, tuple(reversed(heights)))
        self.assertTrue(
            all(left > right for left, right in zip(heights[:4], heights[1:5]))
        )
        self.assertTrue(
            all(left < right for left, right in zip(heights[4:8], heights[5:]))
        )

    def test_full_repetition_respects_targets_and_constraints(self) -> None:
        standing_angles = (90.0, 90.0, 90.0)
        bottom_height = self.model.forward_kinematics((50.0, 180.0, 50.0))[
            "barbell"
        ].y

        repetition = self.simulator.simulate(
            standing_angles_deg=standing_angles,
            bottom_bar_height_m=bottom_height,
            half_steps=6,
            reference_torso_deg=90.0,
        )

        self.assertTrue(repetition.success)
        self.assertEqual(len(repetition.frames), 13)
        self.assertEqual(repetition.frames[0].phase, SquatPhase.STANDING)
        self.assertEqual(repetition.frames[6].phase, SquatPhase.BOTTOM)
        self.assertEqual(repetition.frames[-1].phase, SquatPhase.STANDING)
        self.assertEqual(
            [frame.phase for frame in repetition.frames[1:6]],
            [SquatPhase.DESCENT] * 5,
        )
        self.assertEqual(
            [frame.phase for frame in repetition.frames[7:12]],
            [SquatPhase.ASCENT] * 5,
        )

        targets = tuple(frame.target_bar_height_m for frame in repetition.frames)
        self.assertEqual(targets, tuple(reversed(targets)))
        self.assertAlmostEqual(
            repetition.frames[6].posture.positions["barbell"].y,
            bottom_height,
            places=5,
        )
        self.assertLessEqual(
            repetition.maximum_height_error_m,
            self.settings.height_tolerance_m,
        )

        for frame in repetition.frames:
            self.assertTrue(
                self.analyzer.is_balanced(
                    frame.posture.cop_x_m,
                    frame.posture.positions,
                    safety_margin_m=self.settings.balance_margin_m,
                )
            )
            self.assertGreaterEqual(frame.posture.positions["knee"].y, -1e-6)
            self.assertGreaterEqual(frame.posture.positions["hip"].y, -1e-6)

        self.assertEqual(
            repetition.frames[0].posture.segment_angles_deg,
            repetition.frames[-1].posture.segment_angles_deg,
        )
        # Cette API historique optimise encore les frames separement.
        self.assertLess(repetition.maximum_segment_angle_step_deg, 50.0)

    def test_normalized_time_covers_closed_unit_interval(self) -> None:
        bottom_height = self.model.forward_kinematics((60.0, 160.0, 60.0))[
            "barbell"
        ].y

        repetition = self.simulator.simulate(
            standing_angles_deg=(90.0, 90.0, 90.0),
            bottom_bar_height_m=bottom_height,
            half_steps=4,
        )
        times = tuple(frame.normalized_time for frame in repetition.frames)

        self.assertAlmostEqual(times[0], 0.0)
        self.assertAlmostEqual(times[-1], 1.0)
        self.assertTrue(all(left < right for left, right in zip(times, times[1:])))

    def test_repetition_can_target_ipf_depth_proxy(self) -> None:
        target_margin_m = 0.01

        repetition = self.simulator.simulate_to_ipf_depth(
            standing_angles_deg=(90.0, 90.0, 90.0),
            half_steps=6,
            depth_margin_m=target_margin_m,
        )

        self.assertTrue(repetition.success)
        self.assertGreaterEqual(
            repetition.bottom_depth_margin_m,
            target_margin_m - self.settings.constraint_tolerance,
        )
        self.assertGreater(
            repetition.frames[repetition.half_steps].posture.positions["knee"].y,
            repetition.frames[repetition.half_steps].posture.positions["hip"].y,
        )
        self.assertEqual(
            repetition.frames[0].posture.segment_angles_deg,
            repetition.frames[-1].posture.segment_angles_deg,
        )
        self.assertNotEqual(
            repetition.frames[0].posture.segment_angles_deg,
            (90.0, 90.0, 90.0),
        )
        descent = tuple(
            frame.posture.segment_angles_deg
            for frame in repetition.frames[: repetition.half_steps + 1]
        )
        ascent = tuple(
            frame.posture.segment_angles_deg
            for frame in repetition.frames[repetition.half_steps :]
        )
        self.assertEqual(descent, tuple(reversed(ascent)))

        diagnostics = analyze_repetition(repetition)
        self.assertTrue(diagnostics.cop_stays_in_support)
        self.assertAlmostEqual(
            diagnostics.bottom_depth_margin_m,
            target_margin_m,
            places=5,
        )
        self.assertAlmostEqual(diagnostics.lockout_closure_error_deg, 0.0)
        self.assertEqual(diagnostics.to_dict()["frame_count"], len(repetition.frames))

    def test_invalid_height_profile_parameters_are_rejected(self) -> None:
        invalid_arguments = (
            {"standing_height_m": 1.4, "bottom_height_m": 0.8, "half_steps": 1},
            {"standing_height_m": 0.0, "bottom_height_m": 0.8, "half_steps": 4},
            {"standing_height_m": 1.4, "bottom_height_m": 0.0, "half_steps": 4},
            {"standing_height_m": 1.4, "bottom_height_m": 1.4, "half_steps": 4},
            {"standing_height_m": 1.4, "bottom_height_m": 1.5, "half_steps": 4},
        )

        for arguments in invalid_arguments:
            with self.subTest(arguments=arguments):
                with self.assertRaises(ValueError):
                    self.simulator.generate_target_heights(**arguments)

        with self.assertRaises(ValueError):
            TrajectoryRegularization(angle_acceleration=-1.0)


if __name__ == "__main__":
    unittest.main()

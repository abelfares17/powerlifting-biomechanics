import math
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
    AngleInterval,
    OptimizationWeights,
    PostureBounds,
    SolverSettings,
    SquatPostureOptimizer,
)
from powerlifting_biomechanics.domain import Anthropometry, Point2D


class TestSquatPostureOptimizer(unittest.TestCase):
    def setUp(self) -> None:
        self.anthropometry = Anthropometry(
            femur_length_m=0.45,
            tibia_length_m=0.42,
            torso_length_m=0.50,
            foot_length_m=0.26,
        )
        self.masses = SegmentMassDistribution(
            athlete_mass_kg=100.0,
            anthropometry=self.anthropometry,
        )
        self.model = PlanarSquatModel(
            anthropometry=self.anthropometry,
            segment_mass_distribution=self.masses,
            heel_position=Point2D(0.0, 0.0),
            relative_bar_position=0.85,
        )
        self.analyzer = QuasiStaticAnalyzer()
        self.settings = SolverSettings(balance_margin_m=0.01)
        self.optimizer = SquatPostureOptimizer(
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

    def test_joint_angles_are_computed_from_segment_geometry(self) -> None:
        positions = self.model.forward_kinematics((50.0, 180.0, 50.0))

        angles = self.optimizer.compute_joint_angles(positions)

        self.assertAlmostEqual(angles.knee_deg, 50.0)
        self.assertAlmostEqual(angles.hip_deg, 50.0)

    def test_known_upright_posture_can_be_evaluated_without_solver(self) -> None:
        solution = self.optimizer.evaluate_posture(
            (90.0, 90.0, 90.0),
            reference_torso_deg=90.0,
        )

        self.assertTrue(solution.success)
        self.assertEqual(solution.iterations, 0)
        self.assertAlmostEqual(solution.bar_height_error_m, 0.0)
        self.assertAlmostEqual(solution.joint_angles.knee_deg, 180.0)
        self.assertAlmostEqual(solution.joint_angles.hip_deg, 180.0)

    def test_lockout_is_extended_and_better_centered_than_vertical_chain(self) -> None:
        vertical = self.optimizer.evaluate_posture((90.0, 90.0, 90.0))
        lockout = self.optimizer.solve_lockout()
        midfoot_x = (
            lockout.positions["heel"].x + lockout.positions["toe"].x
        ) / 2.0

        self.assertTrue(lockout.success, lockout.message)
        self.assertAlmostEqual(lockout.joint_angles.knee_deg, 180.0, places=5)
        self.assertAlmostEqual(lockout.joint_angles.hip_deg, 180.0, places=5)
        self.assertEqual(len(set(lockout.segment_angles_deg)), 1)
        self.assertLess(
            abs(lockout.cop_x_m - midfoot_x),
            abs(vertical.cop_x_m - midfoot_x),
        )

    def test_solver_reaches_target_and_respects_all_constraints(self) -> None:
        feasible_angles = (60.0, 160.0, 60.0)
        target_height = self.model.forward_kinematics(feasible_angles)[
            "barbell"
        ].y

        solution = self.optimizer.solve(
            target_bar_height_m=target_height,
            initial_angles_deg=feasible_angles,
            reference_torso_deg=60.0,
        )

        self.assertTrue(solution.success, solution.message)
        self.assertLessEqual(
            abs(solution.bar_height_error_m),
            self.settings.height_tolerance_m,
        )
        self.assertAlmostEqual(
            solution.positions["barbell"].y,
            target_height,
            places=5,
        )

        bounds = self.settings.bounds
        shank, thigh, torso = solution.segment_angles_deg
        self.assertTrue(bounds.shank.contains(shank, tolerance_deg=1e-6))
        self.assertTrue(bounds.thigh.contains(thigh, tolerance_deg=1e-6))
        self.assertTrue(bounds.torso.contains(torso, tolerance_deg=1e-6))
        self.assertTrue(
            bounds.knee.contains(
                solution.joint_angles.knee_deg,
                tolerance_deg=1e-6,
            )
        )
        self.assertTrue(
            bounds.hip.contains(
                solution.joint_angles.hip_deg,
                tolerance_deg=1e-6,
            )
        )

        foot_min_x = min(
            solution.positions["heel"].x,
            solution.positions["toe"].x,
        )
        foot_max_x = max(
            solution.positions["heel"].x,
            solution.positions["toe"].x,
        )
        self.assertGreaterEqual(
            solution.cop_x_m,
            foot_min_x + self.settings.balance_margin_m - 1e-6,
        )
        self.assertLessEqual(
            solution.cop_x_m,
            foot_max_x - self.settings.balance_margin_m + 1e-6,
        )
        self.assertGreaterEqual(solution.positions["knee"].y, -1e-6)
        self.assertGreaterEqual(solution.positions["hip"].y, -1e-6)
        self.assertTrue(math.isfinite(solution.objective_value))

    def test_solution_diagnostics_match_quasi_static_analyzer(self) -> None:
        initial_angles = (80.0, 110.0, 80.0)
        target_height = self.model.forward_kinematics(initial_angles)[
            "barbell"
        ].y

        solution = self.optimizer.solve(
            target_bar_height_m=target_height,
            initial_angles_deg=initial_angles,
            reference_torso_deg=80.0,
        )

        expected_cop = self.analyzer.compute_cop(
            solution.positions,
            self.masses,
            barbell_mass_kg=200.0,
        )
        expected_torques = self.analyzer.compute_joint_torques(
            solution.positions,
            self.masses,
            barbell_mass_kg=200.0,
        )

        self.assertTrue(solution.success, solution.message)
        self.assertAlmostEqual(solution.cop_x_m, expected_cop)
        self.assertAlmostEqual(
            solution.torques.knee_nm,
            expected_torques.knee_nm,
        )
        self.assertAlmostEqual(
            solution.torques.hip_nm,
            expected_torques.hip_nm,
        )
        self.assertAlmostEqual(
            solution.utilization.bottleneck,
            max(
                solution.utilization.knee,
                solution.utilization.hip,
            ),
        )

    def test_solver_finds_bottom_posture_at_ipf_depth_proxy(self) -> None:
        target_margin_m = 0.01

        solution = self.optimizer.solve_for_depth(
            target_depth_margin_m=target_margin_m,
            initial_angles_deg=(60.0, 190.0, 60.0),
            reference_torso_deg=90.0,
        )

        depth_margin_m = self.model.ipf_depth_margin(dict(solution.positions))
        self.assertTrue(solution.success, solution.message)
        self.assertAlmostEqual(depth_margin_m, target_margin_m, places=5)
        self.assertGreater(solution.positions["knee"].y, solution.positions["hip"].y)
        self.assertGreater(solution.segment_angles_deg[1], 180.0)

    def test_invalid_configuration_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            AngleInterval(90.0, 90.0)
        with self.assertRaises(ValueError):
            AngleInterval(100.0, 90.0)
        with self.assertRaises(ValueError):
            OptimizationWeights(cop=0.0, bottleneck=0.0, trunk=0.0)
        with self.assertRaises(ValueError):
            SolverSettings(balance_margin_m=-0.01)
        with self.assertRaises(ValueError):
            SolverSettings(cop_preference_half_width_ratio=0.5)
        with self.assertRaises(ValueError):
            SquatPostureOptimizer(
                model=self.model,
                masses=self.masses,
                analyzer=self.analyzer,
                barbell_mass_kg=-1.0,
                capacities=JointCapacities(700.0, 900.0),
            )

    def test_invalid_solver_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.optimizer.solve(0.0, (60.0, 160.0, 60.0))
        with self.assertRaises(ValueError):
            self.optimizer.solve(1.0, (60.0, 160.0))
        with self.assertRaises(ValueError):
            self.optimizer.solve(1.0, (20.0, 160.0, 60.0))
        with self.assertRaises(ValueError):
            self.optimizer.solve(
                1.0,
                (60.0, 160.0, 60.0),
                reference_torso_deg=math.nan,
            )
        with self.assertRaises(ValueError):
            self.optimizer.solve(
                1.0,
                (60.0, 160.0, 60.0),
                minimum_depth_margin_m=-0.01,
            )
        with self.assertRaises(ValueError):
            self.optimizer.solve_for_depth(
                0.0,
                (60.0, 190.0, 60.0),
            )

    def test_missing_joint_position_is_rejected(self) -> None:
        positions = self.model.forward_kinematics((60.0, 160.0, 60.0))
        del positions["ankle"]

        with self.assertRaisesRegex(
            ValueError,
            "Positions manquantes : ankle",
        ):
            self.optimizer.compute_joint_angles(positions)

    def test_custom_anatomical_bounds_are_enforced(self) -> None:
        settings = SolverSettings(
            bounds=PostureBounds(
                knee=AngleInterval(70.0, 180.0),
                hip=AngleInterval(70.0, 180.0),
            )
        )
        optimizer = SquatPostureOptimizer(
            model=self.model,
            masses=self.masses,
            analyzer=self.analyzer,
            barbell_mass_kg=200.0,
            capacities=JointCapacities(700.0, 900.0),
            settings=settings,
        )
        initial_angles = (70.0, 140.0, 70.0)
        target_height = self.model.forward_kinematics(initial_angles)[
            "barbell"
        ].y

        solution = optimizer.solve(target_height, initial_angles)

        self.assertTrue(solution.success, solution.message)
        self.assertGreaterEqual(solution.joint_angles.knee_deg, 70.0 - 1e-6)
        self.assertGreaterEqual(solution.joint_angles.hip_deg, 70.0 - 1e-6)


if __name__ == "__main__":
    unittest.main()

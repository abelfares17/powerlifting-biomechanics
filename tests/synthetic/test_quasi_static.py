import unittest

from powerlifting_biomechanics.biomechanics.dempster import (
    SegmentMassDistribution,
)
from powerlifting_biomechanics.biomechanics.planar_kinematics import (
    PlanarSquatModel,
)
from powerlifting_biomechanics.biomechanics.quasi_static import (
    JointCapacities,
    JointTorques,
    QuasiStaticAnalyzer,
)
from powerlifting_biomechanics.domain import Anthropometry, Point2D


class TestQuasiStaticAnalyzer(unittest.TestCase):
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
        # Une gravite arrondie rend les resultats analytiques plus lisibles.
        self.analyzer = QuasiStaticAnalyzer(gravity_m_s2=10.0)

    @staticmethod
    def complete_positions() -> dict[str, Point2D]:
        """Posture artificielle simple, exprimee dans le repere monde."""
        return {
            "heel": Point2D(0.0, 0.0),
            "toe": Point2D(0.30, 0.0),
            "knee": Point2D(0.60, 0.50),
            "hip": Point2D(0.20, 0.80),
            "barbell": Point2D(0.50, 1.40),
            "com_upper": Point2D(0.40, 1.00),
            "com_thigh": Point2D(0.30, 0.65),
            "com_shank": Point2D(0.20, 0.30),
            "com_foot": Point2D(0.15, 0.0),
        }

    def test_system_com_is_mass_weighted_average(self) -> None:
        positions = self.complete_positions()
        barbell_mass_kg = 20.0

        expected_weighted_x = (
            barbell_mass_kg * 0.50
            + self.masses.upper_body.mass_kg * 0.40
            + 2.0 * self.masses.thigh.mass_kg * 0.30
            + 2.0 * self.masses.shank.mass_kg * 0.20
            + 2.0 * self.masses.foot.mass_kg * 0.15
        )
        expected_total_mass = (
            barbell_mass_kg + self.masses.total_modeled_mass_kg
        )

        actual = self.analyzer.compute_system_com_x(
            positions,
            self.masses,
            barbell_mass_kg,
        )

        self.assertAlmostEqual(
            actual,
            expected_weighted_x / expected_total_mass,
        )

    def test_cop_is_alias_of_static_system_com(self) -> None:
        positions = self.complete_positions()

        system_com_x = self.analyzer.compute_system_com_x(
            positions,
            self.masses,
            barbell_mass_kg=20.0,
        )
        cop_x = self.analyzer.compute_cop(
            positions,
            self.masses,
            barbell_mass_kg=20.0,
        )

        self.assertEqual(cop_x, system_com_x)

    def test_balance_includes_foot_boundaries(self) -> None:
        positions = self.complete_positions()

        self.assertTrue(self.analyzer.is_balanced(0.00, positions))
        self.assertTrue(self.analyzer.is_balanced(0.15, positions))
        self.assertTrue(self.analyzer.is_balanced(0.30, positions))
        self.assertFalse(self.analyzer.is_balanced(-0.001, positions))
        self.assertFalse(self.analyzer.is_balanced(0.301, positions))

    def test_balance_applies_safety_margin(self) -> None:
        positions = self.complete_positions()

        self.assertTrue(
            self.analyzer.is_balanced(
                0.05,
                positions,
                safety_margin_m=0.05,
            )
        )
        self.assertFalse(
            self.analyzer.is_balanced(
                0.049,
                positions,
                safety_margin_m=0.05,
            )
        )

    def test_balance_is_independent_of_foot_point_order(self) -> None:
        positions = self.complete_positions()
        positions["heel"], positions["toe"] = (
            positions["toe"],
            positions["heel"],
        )

        self.assertTrue(self.analyzer.is_balanced(0.15, positions))

    def test_joint_torques_follow_analytical_equations(self) -> None:
        positions = self.complete_positions()

        torques = self.analyzer.compute_joint_torques(
            positions,
            self.masses,
            barbell_mass_kg=20.0,
        )

        # Hanche : 10 * [20*(0.50-0.20) + 67.8*(0.40-0.20)]
        self.assertAlmostEqual(torques.hip_nm, 195.6)
        # Genou : 10 * [20*(0.60-0.50) + 67.8*(0.60-0.40)
        #                + 2*10*(0.60-0.30)]
        self.assertAlmostEqual(torques.knee_nm, 215.6)

    def test_barbell_shift_changes_torques_by_force_times_distance(self) -> None:
        initial_positions = self.complete_positions()
        shifted_positions = dict(initial_positions)
        shifted_positions["barbell"] = Point2D(0.60, 1.40)
        barbell_mass_kg = 20.0

        initial = self.analyzer.compute_joint_torques(
            initial_positions,
            self.masses,
            barbell_mass_kg,
        )
        shifted = self.analyzer.compute_joint_torques(
            shifted_positions,
            self.masses,
            barbell_mass_kg,
        )
        expected_delta = barbell_mass_kg * 10.0 * 0.10

        self.assertAlmostEqual(
            shifted.hip_nm - initial.hip_nm,
            expected_delta,
        )
        self.assertAlmostEqual(
            shifted.knee_nm - initial.knee_nm,
            -expected_delta,
        )

    def test_utilization_uses_absolute_torques_and_maximum_ratio(self) -> None:
        ratios = self.analyzer.compute_utilization(
            torques=JointTorques(
                knee_nm=-100.0,
                hip_nm=300.0,
            ),
            capacities=JointCapacities(
                knee_max_nm=200.0,
                hip_max_nm=400.0,
            ),
        )

        self.assertAlmostEqual(ratios.knee, 0.50)
        self.assertAlmostEqual(ratios.hip, 0.75)
        self.assertAlmostEqual(ratios.bottleneck, 0.75)

    def test_upright_planar_model_has_negligible_joint_torques(self) -> None:
        model = PlanarSquatModel(
            anthropometry=self.anthropometry,
            segment_mass_distribution=self.masses,
            heel_position=Point2D(0.0, 0.0),
            relative_bar_position=0.85,
        )
        positions = model.forward_kinematics((90.0, 90.0, 90.0))

        torques = self.analyzer.compute_joint_torques(
            positions,
            self.masses,
            barbell_mass_kg=200.0,
        )
        cop_x = self.analyzer.compute_cop(
            positions,
            self.masses,
            barbell_mass_kg=200.0,
        )

        self.assertAlmostEqual(torques.knee_nm, 0.0, places=10)
        self.assertAlmostEqual(torques.hip_nm, 0.0, places=10)
        self.assertTrue(self.analyzer.is_balanced(cop_x, positions))

    def test_invalid_physical_parameters_raise_value_error(self) -> None:
        positions = self.complete_positions()

        for gravity in (0.0, -9.81):
            with self.subTest(gravity=gravity):
                with self.assertRaises(ValueError):
                    QuasiStaticAnalyzer(gravity_m_s2=gravity)

        invalid_capacities = (
            {"knee_max_nm": 0.0, "hip_max_nm": 100.0},
            {"knee_max_nm": 100.0, "hip_max_nm": -1.0},
        )
        for capacity_values in invalid_capacities:
            with self.subTest(capacity_values=capacity_values):
                with self.assertRaises(ValueError):
                    JointCapacities(**capacity_values)

        with self.assertRaises(ValueError):
            self.analyzer.compute_system_com_x(
                positions,
                self.masses,
                barbell_mass_kg=-1.0,
            )

        with self.assertRaises(ValueError):
            self.analyzer.is_balanced(
                0.15,
                positions,
                safety_margin_m=-0.01,
            )

        with self.assertRaises(ValueError):
            self.analyzer.is_balanced(
                0.15,
                positions,
                safety_margin_m=0.16,
            )

    def test_missing_positions_raise_clear_value_error(self) -> None:
        positions = self.complete_positions()
        del positions["com_upper"]

        with self.assertRaisesRegex(
            ValueError,
            "Positions manquantes : com_upper",
        ):
            self.analyzer.compute_joint_torques(
                positions,
                self.masses,
                barbell_mass_kg=20.0,
            )


if __name__ == "__main__":
    unittest.main()

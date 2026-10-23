import unittest

import matplotlib

matplotlib.use("Agg", force=True)

from matplotlib import pyplot as plt
from matplotlib.animation import FuncAnimation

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
    SquatPostureOptimizer,
)
from powerlifting_biomechanics.biomechanics.squat_simulation import (
    SquatRepetitionSimulator,
)
from powerlifting_biomechanics.domain import Anthropometry, Point2D
from powerlifting_biomechanics.visualization import (
    SquatVisualizationStyle,
    animate_squat_repetition,
    draw_squat_posture,
    plot_squat_trajectory,
    select_frame_indices,
)


class TestSquatVisualization(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        anthropometry = Anthropometry(
            femur_length_m=0.47,
            tibia_length_m=0.40,
            torso_length_m=0.54,
            foot_length_m=0.26,
        )
        masses = SegmentMassDistribution(
            athlete_mass_kg=70.0,
            anthropometry=anthropometry,
        )
        model = PlanarSquatModel(
            anthropometry=anthropometry,
            segment_mass_distribution=masses,
            heel_position=Point2D(0.0, 0.0),
            relative_bar_position=0.85,
        )
        optimizer = SquatPostureOptimizer(
            model=model,
            masses=masses,
            analyzer=QuasiStaticAnalyzer(),
            barbell_mass_kg=140.0,
            capacities=JointCapacities(
                knee_max_nm=700.0,
                hip_max_nm=900.0,
            ),
        )
        bottom_height = model.forward_kinematics((60.0, 160.0, 60.0))[
            "barbell"
        ].y
        cls.repetition = SquatRepetitionSimulator(optimizer).simulate(
            standing_angles_deg=(90.0, 90.0, 90.0),
            bottom_bar_height_m=bottom_height,
            half_steps=4,
        )

    def tearDown(self) -> None:
        plt.close("all")

    def test_frame_selection_keeps_start_bottom_and_end(self) -> None:
        indices = select_frame_indices(self.repetition, skeleton_count=5)

        self.assertEqual(len(indices), 5)
        self.assertEqual(indices[0], 0)
        self.assertIn(self.repetition.half_steps, indices)
        self.assertEqual(indices[-1], len(self.repetition.frames) - 1)
        self.assertEqual(indices, tuple(sorted(indices)))

    def test_static_plot_contains_exact_bar_trajectory(self) -> None:
        figure, axes = plot_squat_trajectory(
            self.repetition,
            skeleton_count=5,
        )

        trajectory = next(
            line for line in axes.lines if line.get_label() == "Trajectoire de barre"
        )
        expected_x = [
            frame.posture.positions["barbell"].x
            for frame in self.repetition.frames
        ]
        expected_y = [
            frame.posture.positions["barbell"].y
            for frame in self.repetition.frames
        ]
        self.assertIs(figure, axes.figure)
        self.assertEqual(list(trajectory.get_xdata()), expected_x)
        self.assertEqual(list(trajectory.get_ydata()), expected_y)
        self.assertEqual(axes.get_aspect(), 1.0)
        self.assertGreater(figure.get_figwidth(), figure.get_figheight())
        self.assertTrue(
            any(
                text.get_text() == "CoP (centre de pression)"
                for text in axes.get_legend().get_texts()
            )
        )

    def test_posture_drawer_returns_all_skeleton_artists(self) -> None:
        figure, axes = plt.subplots()
        frame = self.repetition.frames[0]

        artists = draw_squat_posture(
            axes,
            frame.posture.positions,
            cop_x_m=frame.posture.cop_x_m,
        )

        self.assertEqual(
            set(artists),
            {"foot", "shank", "thigh", "torso", "joints", "barbell", "cop"},
        )
        self.assertIs(figure, axes.figure)

    def test_animation_has_one_step_per_repetition_frame(self) -> None:
        figure, animation = animate_squat_repetition(
            self.repetition,
            interval_ms=50,
            repeat=False,
        )

        self.assertIsInstance(animation, FuncAnimation)
        self.assertEqual(len(list(animation.new_frame_seq())), len(self.repetition.frames))
        animation._func(self.repetition.half_steps)
        self.assertIn("bottom", figure.axes[0].texts[0].get_text())
        animation._draw_was_started = True

    def test_invalid_visualization_parameters_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            select_frame_indices(self.repetition, skeleton_count=2)
        with self.assertRaises(ValueError):
            SquatVisualizationStyle(line_width=0.0)
        with self.assertRaises(ValueError):
            animate_squat_repetition(self.repetition, interval_ms=0)


if __name__ == "__main__":
    unittest.main()

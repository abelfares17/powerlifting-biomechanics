"""Exemple interactif de visualisation d'un squat optimise."""

import argparse
from collections.abc import Sequence

from matplotlib import pyplot as plt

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
    SquatRepetition,
    SquatRepetitionSimulator,
)
from powerlifting_biomechanics.biomechanics.trajectory_diagnostics import (
    analyze_repetition,
)
from powerlifting_biomechanics.domain import Anthropometry, Point2D
from powerlifting_biomechanics.visualization import (
    animate_squat_repetition,
    plot_squat_trajectory,
)


def build_example_repetition(
    *,
    femur_length_m: float = 0.47,
    tibia_length_m: float = 0.40,
    torso_length_m: float = 0.54,
    foot_length_m: float = 0.26,
    athlete_mass_kg: float = 70.0,
    barbell_mass_kg: float = 140.0,
    knee_capacity_nm: float = 700.0,
    hip_capacity_nm: float = 900.0,
    relative_bar_position: float = 0.85,
    bottom_bar_height_m: float | None = None,
    ipf_depth_margin_m: float = 0.01,
    half_steps: int = 20,
) -> SquatRepetition:
    """Construit une repetition avec les mensurations fournies."""

    if athlete_mass_kg <= 0:
        raise ValueError("athlete_mass_kg doit etre strictement positif.")
    if not 0.0 <= relative_bar_position <= 1.0:
        raise ValueError("relative_bar_position doit etre compris entre 0 et 1.")

    anthropometry = Anthropometry(
        femur_length_m=femur_length_m,
        tibia_length_m=tibia_length_m,
        torso_length_m=torso_length_m,
        foot_length_m=foot_length_m,
    )
    masses = SegmentMassDistribution(
        athlete_mass_kg=athlete_mass_kg,
        anthropometry=anthropometry,
    )
    model = PlanarSquatModel(
        anthropometry=anthropometry,
        segment_mass_distribution=masses,
        heel_position=Point2D(0.0, 0.0),
        relative_bar_position=relative_bar_position,
    )
    optimizer = SquatPostureOptimizer(
        model=model,
        masses=masses,
        analyzer=QuasiStaticAnalyzer(),
        barbell_mass_kg=barbell_mass_kg,
        capacities=JointCapacities(
            knee_max_nm=knee_capacity_nm,
            hip_max_nm=hip_capacity_nm,
        ),
    )
    simulator = SquatRepetitionSimulator(optimizer)
    return simulator.simulate_to_ipf_depth(
        standing_angles_deg=(90.0, 90.0, 90.0),
        bottom_bar_height_m=bottom_bar_height_m,
        half_steps=half_steps,
        depth_margin_m=ipf_depth_margin_m,
    )


def _positive_float(value: str) -> float:
    parsed = float(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("la valeur doit etre strictement positive")
    return parsed


def parse_arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Optimise et visualise un squat sagittal 2D.",
    )
    parser.add_argument("--femur", type=_positive_float, default=0.47, help="m")
    parser.add_argument("--tibia", type=_positive_float, default=0.40, help="m")
    parser.add_argument("--torso", type=_positive_float, default=0.54, help="m")
    parser.add_argument("--foot", type=_positive_float, default=0.26, help="m")
    parser.add_argument(
        "--athlete-mass", type=_positive_float, default=70.0, help="kg"
    )
    parser.add_argument(
        "--barbell-mass", type=_positive_float, default=140.0, help="kg"
    )
    parser.add_argument(
        "--knee-capacity", type=_positive_float, default=700.0, help="N.m"
    )
    parser.add_argument(
        "--hip-capacity", type=_positive_float, default=900.0, help="N.m"
    )
    parser.add_argument(
        "--bar-position",
        type=float,
        default=0.85,
        help="position relative de la barre sur le tronc, de 0 a 1",
    )
    parser.add_argument(
        "--bottom-height",
        type=_positive_float,
        default=None,
        help=(
            "hauteur de barre au bottom en m "
            "(calculee depuis la profondeur IPF sinon)"
        ),
    )
    parser.add_argument(
        "--depth-margin",
        type=_positive_float,
        default=0.01,
        help="ecart vertical hanche sous genou au bottom en m",
    )
    parser.add_argument("--half-steps", type=int, default=20)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    arguments = parse_arguments(argv)
    repetition = build_example_repetition(
        femur_length_m=arguments.femur,
        tibia_length_m=arguments.tibia,
        torso_length_m=arguments.torso,
        foot_length_m=arguments.foot,
        athlete_mass_kg=arguments.athlete_mass,
        barbell_mass_kg=arguments.barbell_mass,
        knee_capacity_nm=arguments.knee_capacity,
        hip_capacity_nm=arguments.hip_capacity,
        relative_bar_position=arguments.bar_position,
        bottom_bar_height_m=arguments.bottom_height,
        ipf_depth_margin_m=arguments.depth_margin,
        half_steps=arguments.half_steps,
    )
    print(analyze_repetition(repetition).to_text())
    plot_squat_trajectory(repetition)
    _, animation = animate_squat_repetition(repetition, interval_ms=60)
    # Conserver la reference pendant l'affichage interactif.
    _ = animation
    plt.show()


if __name__ == "__main__":
    main()

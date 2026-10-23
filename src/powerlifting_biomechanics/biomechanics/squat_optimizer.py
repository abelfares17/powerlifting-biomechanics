"""Optimisation sous contraintes d'une posture de squat sagittale 2D."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Mapping, Sequence

from scipy.optimize import minimize, minimize_scalar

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
    UtilizationRatios,
)
from powerlifting_biomechanics.domain import Point2D


@dataclass(frozen=True)
class OptimizationWeights:
    """Poids des termes de la fonction objectif."""

    cop: float = 100.0
    bottleneck: float = 1.0
    trunk: float = 0.001

    def __post_init__(self) -> None:
        if self.cop < 0 or self.bottleneck < 0 or self.trunk < 0:
            raise ValueError("Les poids d'optimisation doivent etre positifs ou nuls.")
        if self.cop == self.bottleneck == self.trunk == 0:
            raise ValueError("Au moins un poids d'optimisation doit etre non nul.")


@dataclass(frozen=True)
class AngleInterval:
    """Intervalle ferme exprime en degres."""

    minimum_deg: float
    maximum_deg: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.minimum_deg) or not math.isfinite(self.maximum_deg):
            raise ValueError("Les bornes angulaires doivent etre finies.")
        if self.minimum_deg >= self.maximum_deg:
            raise ValueError("La borne minimale doit etre inferieure a la borne maximale.")

    def contains(self, value_deg: float, tolerance_deg: float = 0.0) -> bool:
        return (
            self.minimum_deg - tolerance_deg
            <= value_deg
            <= self.maximum_deg + tolerance_deg
        )


@dataclass(frozen=True)
class PostureBounds:
    """Bornes des variables et des angles anatomiques."""

    shank: AngleInterval = field(
        default_factory=lambda: AngleInterval(45.0, 100.0)
    )
    thigh: AngleInterval = field(
        # Une valeur legerement superieure a 180 deg est necessaire pour que
        # le point de hanche puisse passer sous le point de genou. La borne
        # basse autorise aussi un lockout etendu legerement incline.
        default_factory=lambda: AngleInterval(80.0, 220.0)
    )
    torso: AngleInterval = field(
        default_factory=lambda: AngleInterval(30.0, 90.0)
    )
    knee: AngleInterval = field(
        default_factory=lambda: AngleInterval(50.0, 180.0)
    )
    hip: AngleInterval = field(
        default_factory=lambda: AngleInterval(45.0, 180.0)
    )

    @property
    def segment_bounds(self) -> tuple[tuple[float, float], ...]:
        return (
            (self.shank.minimum_deg, self.shank.maximum_deg),
            (self.thigh.minimum_deg, self.thigh.maximum_deg),
            (self.torso.minimum_deg, self.torso.maximum_deg),
        )


@dataclass(frozen=True)
class SolverSettings:
    """Parametres numeriques et marge d'equilibre du solveur."""

    weights: OptimizationWeights = field(default_factory=OptimizationWeights)
    bounds: PostureBounds = field(default_factory=PostureBounds)
    balance_margin_m: float = 0.0
    cop_preference_half_width_ratio: float = 0.05
    height_tolerance_m: float = 1e-5
    constraint_tolerance: float = 1e-6
    max_iterations: int = 500
    function_tolerance: float = 1e-10

    def __post_init__(self) -> None:
        if self.balance_margin_m < 0:
            raise ValueError("balance_margin_m ne peut pas etre negatif.")
        if not 0 <= self.cop_preference_half_width_ratio < 0.5:
            raise ValueError(
                "cop_preference_half_width_ratio doit etre dans [0, 0.5[."
            )
        if self.height_tolerance_m <= 0 or self.constraint_tolerance <= 0:
            raise ValueError("Les tolerances doivent etre strictement positives.")
        if self.max_iterations <= 0:
            raise ValueError("max_iterations doit etre strictement positif.")
        if self.function_tolerance <= 0:
            raise ValueError("function_tolerance doit etre strictement positif.")


@dataclass(frozen=True)
class JointAngles:
    """Angles anatomiques inclus reconstruits depuis les points."""

    knee_deg: float
    hip_deg: float


@dataclass(frozen=True)
class PostureSolution:
    """Resultat complet d'une optimisation de posture."""

    success: bool
    message: str
    segment_angles_deg: tuple[float, float, float]
    joint_angles: JointAngles
    positions: Mapping[str, Point2D]
    cop_x_m: float
    torques: JointTorques
    utilization: UtilizationRatios
    objective_value: float
    target_bar_height_m: float
    bar_height_error_m: float
    iterations: int


class SquatPostureOptimizer:
    """Resout une posture sagittale pour une hauteur de barre cible."""

    def __init__(
        self,
        model: PlanarSquatModel,
        masses: SegmentMassDistribution,
        analyzer: QuasiStaticAnalyzer,
        barbell_mass_kg: float,
        capacities: JointCapacities,
        settings: SolverSettings | None = None,
    ) -> None:
        if barbell_mass_kg < 0:
            raise ValueError("barbell_mass_kg ne peut pas etre negatif.")

        self.model = model
        self.masses = masses
        self.analyzer = analyzer
        self.barbell_mass_kg = barbell_mass_kg
        self.capacities = capacities
        self.settings = settings or SolverSettings()

    @staticmethod
    def _included_angle_deg(
        first: Point2D,
        vertex: Point2D,
        second: Point2D,
    ) -> float:
        first_vector = vertex.vector_to(first)
        second_vector = vertex.vector_to(second)

        if first_vector.norm <= 1e-12 or second_vector.norm <= 1e-12:
            raise ValueError("Impossible de calculer un angle sur un segment nul.")

        return first_vector.angle_with(second_vector)

    @classmethod
    def compute_joint_angles(
        cls,
        positions: Mapping[str, Point2D],
    ) -> JointAngles:
        required = {"ankle", "knee", "hip", "shoulder"}
        missing = required.difference(positions)
        if missing:
            names = ", ".join(sorted(missing))
            raise ValueError(f"Positions manquantes : {names}")

        return JointAngles(
            knee_deg=cls._included_angle_deg(
                positions["ankle"],
                positions["knee"],
                positions["hip"],
            ),
            hip_deg=cls._included_angle_deg(
                positions["knee"],
                positions["hip"],
                positions["shoulder"],
            ),
        )

    def _evaluate(
        self,
        angles_deg: Sequence[float],
    ) -> tuple[
        dict[str, Point2D],
        JointAngles,
        float,
        JointTorques,
        UtilizationRatios,
    ]:
        angles = tuple(float(value) for value in angles_deg)
        positions = self.model.forward_kinematics(angles)
        joint_angles = self.compute_joint_angles(positions)
        cop_x = self.analyzer.compute_cop(
            positions,
            self.masses,
            self.barbell_mass_kg,
        )
        torques = self.analyzer.compute_joint_torques(
            positions,
            self.masses,
            self.barbell_mass_kg,
        )
        utilization = self.analyzer.compute_utilization(
            torques,
            self.capacities,
        )
        return positions, joint_angles, cop_x, torques, utilization

    def _objective(
        self,
        angles_deg: Sequence[float],
        reference_torso_deg: float,
    ) -> float:
        positions, _, cop_x, _, utilization = self._evaluate(angles_deg)
        return self._objective_from_evaluation(
            angles_deg,
            reference_torso_deg,
            positions,
            cop_x,
            utilization,
        )

    def _objective_from_evaluation(
        self,
        angles_deg: Sequence[float],
        reference_torso_deg: float,
        positions: Mapping[str, Point2D],
        cop_x: float,
        utilization: UtilizationRatios,
    ) -> float:
        """Calcule l'objectif a partir de diagnostics deja disponibles."""

        midfoot_x = (positions["heel"].x + positions["toe"].x) / 2.0
        foot_length_m = abs(positions["toe"].x - positions["heel"].x)
        cop_deviation_m = abs(cop_x - midfoot_x)
        preferred_half_width_m = (
            self.settings.cop_preference_half_width_ratio * foot_length_m
        )
        normalized_cop_excess = (
            max(0.0, cop_deviation_m - preferred_half_width_m)
            / foot_length_m
        )
        weights = self.settings.weights

        return (
            weights.cop * normalized_cop_excess**2
            + weights.bottleneck * utilization.bottleneck**2
            + weights.trunk * (float(angles_deg[2]) - reference_torso_deg) ** 2
        )

    def _height_residual(
        self,
        angles_deg: Sequence[float],
        target_bar_height_m: float,
    ) -> float:
        positions = self.model.forward_kinematics(
            tuple(float(value) for value in angles_deg)
        )
        return positions["barbell"].y - target_bar_height_m

    def _depth_residual(
        self,
        angles_deg: Sequence[float],
        target_depth_margin_m: float,
    ) -> float:
        positions = self.model.forward_kinematics(
            tuple(float(value) for value in angles_deg)
        )
        return self.model.ipf_depth_margin(positions) - target_depth_margin_m

    def _inequality_residuals(self, angles_deg: Sequence[float]) -> tuple[float, ...]:
        positions, joint_angles, cop_x, _, _ = self._evaluate(angles_deg)
        bounds = self.settings.bounds
        foot_min_x = min(positions["heel"].x, positions["toe"].x)
        foot_max_x = max(positions["heel"].x, positions["toe"].x)
        lower_cop_x = foot_min_x + self.settings.balance_margin_m
        upper_cop_x = foot_max_x - self.settings.balance_margin_m

        return (
            cop_x - lower_cop_x,
            upper_cop_x - cop_x,
            joint_angles.knee_deg - bounds.knee.minimum_deg,
            bounds.knee.maximum_deg - joint_angles.knee_deg,
            joint_angles.hip_deg - bounds.hip.minimum_deg,
            bounds.hip.maximum_deg - joint_angles.hip_deg,
            positions["knee"].y,
            positions["hip"].y,
        )

    def _validate_initial_angles(self, initial_angles_deg: Sequence[float]) -> tuple[float, ...]:
        if len(initial_angles_deg) != 3:
            raise ValueError(
                "initial_angles_deg doit contenir shank, thigh et torso."
            )

        values = tuple(float(value) for value in initial_angles_deg)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Les angles initiaux doivent etre finis.")

        for value, interval in zip(values, self.settings.bounds.segment_bounds):
            if not interval[0] <= value <= interval[1]:
                raise ValueError(
                    f"Angle initial {value} hors de l'intervalle {interval}."
                )
        return values

    def evaluate_posture(
        self,
        angles_deg: Sequence[float],
        reference_torso_deg: float | None = None,
        target_bar_height_m: float | None = None,
    ) -> PostureSolution:
        """Evalue une posture connue sans lancer d'optimisation.

        Cette methode sert notamment aux positions debout parfaitement
        verticales, pour lesquelles le gradient de hauteur est nul.
        """

        angles = self._validate_initial_angles(angles_deg)
        torso_reference = (
            angles[2]
            if reference_torso_deg is None
            else float(reference_torso_deg)
        )
        if not math.isfinite(torso_reference):
            raise ValueError("reference_torso_deg doit etre fini.")

        positions, joint_angles, cop_x, torques, utilization = self._evaluate(
            angles
        )
        actual_height = positions["barbell"].y
        target_height = (
            actual_height
            if target_bar_height_m is None
            else float(target_bar_height_m)
        )
        if not math.isfinite(target_height) or target_height <= 0:
            raise ValueError("target_bar_height_m doit etre positif et fini.")

        height_error = actual_height - target_height
        minimum_constraint = min(self._inequality_residuals(angles))
        success = bool(
            abs(height_error) <= self.settings.height_tolerance_m
            and minimum_constraint >= -self.settings.constraint_tolerance
        )

        return PostureSolution(
            success=success,
            message="Posture evaluee sans optimisation.",
            segment_angles_deg=angles,
            joint_angles=joint_angles,
            positions=positions,
            cop_x_m=cop_x,
            torques=torques,
            utilization=utilization,
            objective_value=self._objective(angles, torso_reference),
            target_bar_height_m=target_height,
            bar_height_error_m=height_error,
            iterations=0,
        )

    def solve(
        self,
        target_bar_height_m: float,
        initial_angles_deg: Sequence[float],
        reference_torso_deg: float | None = None,
        minimum_depth_margin_m: float | None = None,
    ) -> PostureSolution:
        """Optimise une posture et retourne aussi les diagnostics physiques."""

        if not math.isfinite(target_bar_height_m) or target_bar_height_m <= 0:
            raise ValueError("target_bar_height_m doit etre positif et fini.")

        initial = self._validate_initial_angles(initial_angles_deg)
        torso_reference = (
            initial[2]
            if reference_torso_deg is None
            else float(reference_torso_deg)
        )
        if not math.isfinite(torso_reference):
            raise ValueError("reference_torso_deg doit etre fini.")

        if minimum_depth_margin_m is not None:
            if (
                not math.isfinite(minimum_depth_margin_m)
                or minimum_depth_margin_m < 0
            ):
                raise ValueError(
                    "minimum_depth_margin_m doit etre positif ou nul et fini."
                )

        constraints: list[dict[str, object]] = [
            {
                "type": "eq",
                "fun": lambda q: self._height_residual(
                    q,
                    target_bar_height_m,
                ),
            },
            {
                "type": "ineq",
                "fun": self._inequality_residuals,
            },
        ]
        if minimum_depth_margin_m is not None:
            constraints.append(
                {
                    "type": "ineq",
                    "fun": lambda q: self._depth_residual(
                        q,
                        minimum_depth_margin_m,
                    ),
                }
            )

        result = minimize(
            fun=lambda q: self._objective(q, torso_reference),
            x0=initial,
            bounds=self.settings.bounds.segment_bounds,
            constraints=constraints,
            method="SLSQP",
            options={
                "maxiter": self.settings.max_iterations,
                "ftol": self.settings.function_tolerance,
                "disp": False,
            },
        )

        optimized_angles = tuple(float(value) for value in result.x)
        positions, joint_angles, cop_x, torques, utilization = self._evaluate(
            optimized_angles
        )
        height_error = positions["barbell"].y - target_bar_height_m
        minimum_constraint = min(self._inequality_residuals(optimized_angles))
        depth_constraint = (
            math.inf
            if minimum_depth_margin_m is None
            else self.model.ipf_depth_margin(positions)
            - minimum_depth_margin_m
        )
        success = bool(
            result.success
            and abs(height_error) <= self.settings.height_tolerance_m
            and minimum_constraint >= -self.settings.constraint_tolerance
            and depth_constraint >= -self.settings.constraint_tolerance
        )

        return PostureSolution(
            success=success,
            message=str(result.message),
            segment_angles_deg=optimized_angles,
            joint_angles=joint_angles,
            positions=positions,
            cop_x_m=cop_x,
            torques=torques,
            utilization=utilization,
            objective_value=float(result.fun),
            target_bar_height_m=target_bar_height_m,
            bar_height_error_m=height_error,
            iterations=int(result.nit),
        )

    def solve_for_depth(
        self,
        target_depth_margin_m: float,
        initial_angles_deg: Sequence[float],
        reference_torso_deg: float | None = None,
    ) -> PostureSolution:
        """Optimise une posture pour une profondeur sagittale donnee.

        La marge est ``y_genou - y_hanche``. Une valeur strictement positive
        place donc le point de hanche sous le point de genou. Il s'agit d'un
        proxy geometrique du critere IPF, pas d'une certification video.
        """

        if (
            not math.isfinite(target_depth_margin_m)
            or target_depth_margin_m <= 0
        ):
            raise ValueError(
                "target_depth_margin_m doit etre strictement positif et fini."
            )

        initial = self._validate_initial_angles(initial_angles_deg)
        torso_reference = (
            initial[2]
            if reference_torso_deg is None
            else float(reference_torso_deg)
        )
        if not math.isfinite(torso_reference):
            raise ValueError("reference_torso_deg doit etre fini.")

        result = minimize(
            fun=lambda q: self._objective(q, torso_reference),
            x0=initial,
            bounds=self.settings.bounds.segment_bounds,
            constraints=(
                {
                    "type": "eq",
                    "fun": lambda q: self._depth_residual(
                        q,
                        target_depth_margin_m,
                    ),
                },
                {
                    "type": "ineq",
                    "fun": self._inequality_residuals,
                },
            ),
            method="SLSQP",
            options={
                "maxiter": self.settings.max_iterations,
                "ftol": self.settings.function_tolerance,
                "disp": False,
            },
        )

        optimized_angles = tuple(float(value) for value in result.x)
        positions, joint_angles, cop_x, torques, utilization = self._evaluate(
            optimized_angles
        )
        actual_height = positions["barbell"].y
        depth_error = self._depth_residual(
            optimized_angles,
            target_depth_margin_m,
        )
        minimum_constraint = min(self._inequality_residuals(optimized_angles))
        success = bool(
            result.success
            and abs(depth_error) <= self.settings.height_tolerance_m
            and minimum_constraint >= -self.settings.constraint_tolerance
        )

        return PostureSolution(
            success=success,
            message=str(result.message),
            segment_angles_deg=optimized_angles,
            joint_angles=joint_angles,
            positions=positions,
            cop_x_m=cop_x,
            torques=torques,
            utilization=utilization,
            objective_value=float(result.fun),
            target_bar_height_m=actual_height,
            bar_height_error_m=0.0,
            iterations=int(result.nit),
        )

    def solve_lockout(
        self,
        reference_torso_deg: float = 90.0,
    ) -> PostureSolution:
        """Optimise un lockout avec genou et hanche completement etendus.

        Les trois segments partagent le meme angle, ce qui maintient les
        angles anatomiques du genou et de la hanche a 180 deg. Le seul degre
        de liberte restant aligne au mieux le systeme avec la base d'appui.
        """

        if not math.isfinite(reference_torso_deg):
            raise ValueError("reference_torso_deg doit etre fini.")

        segment_bounds = self.settings.bounds.segment_bounds
        lower = max(interval[0] for interval in segment_bounds)
        upper = min(interval[1] for interval in segment_bounds)
        if lower >= upper:
            raise ValueError(
                "Les bornes segmentaires ne permettent aucun lockout etendu."
            )

        result = minimize_scalar(
            fun=lambda angle: self._objective(
                (float(angle), float(angle), float(angle)),
                reference_torso_deg,
            ),
            bounds=(lower, upper),
            method="bounded",
            options={"xatol": self.settings.function_tolerance},
        )
        angle = float(result.x)
        angles = (angle, angle, angle)
        positions, joint_angles, cop_x, torques, utilization = self._evaluate(
            angles
        )
        minimum_constraint = min(self._inequality_residuals(angles))
        success = bool(
            result.success
            and minimum_constraint >= -self.settings.constraint_tolerance
        )
        height = positions["barbell"].y

        return PostureSolution(
            success=success,
            message=str(result.message),
            segment_angles_deg=angles,
            joint_angles=joint_angles,
            positions=positions,
            cop_x_m=cop_x,
            torques=torques,
            utilization=utilization,
            objective_value=float(result.fun),
            target_bar_height_m=height,
            bar_height_error_m=0.0,
            iterations=int(result.nfev),
        )

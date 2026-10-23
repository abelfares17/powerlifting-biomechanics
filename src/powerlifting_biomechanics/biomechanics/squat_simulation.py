"""Generation d'une repetition de squat a partir de postures optimisees."""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from enum import Enum
from typing import Sequence

import numpy as np
from scipy.optimize import minimize

from powerlifting_biomechanics.biomechanics.squat_optimizer import (
    PostureSolution,
    SquatPostureOptimizer,
)


class SquatPhase(str, Enum):
    """Phase cinematique d'un echantillon de la repetition."""

    STANDING = "standing"
    DESCENT = "descent"
    BOTTOM = "bottom"
    ASCENT = "ascent"


@dataclass(frozen=True)
class RepetitionFrame:
    """Posture et metadonnees d'un echantillon de repetition."""

    index: int
    normalized_time: float
    phase: SquatPhase
    target_bar_height_m: float
    posture: PostureSolution


@dataclass(frozen=True)
class SquatRepetition:
    """Sequence complete descente, bottom et remontee."""

    frames: tuple[RepetitionFrame, ...]
    half_steps: int
    standing_bar_height_m: float
    bottom_bar_height_m: float

    @property
    def success(self) -> bool:
        return all(frame.posture.success for frame in self.frames)

    @property
    def maximum_height_error_m(self) -> float:
        return max(abs(frame.posture.bar_height_error_m) for frame in self.frames)

    @property
    def maximum_segment_angle_step_deg(self) -> float:
        maximum = 0.0
        for previous, current in zip(self.frames, self.frames[1:]):
            step = max(
                abs(current_angle - previous_angle)
                for previous_angle, current_angle in zip(
                    previous.posture.segment_angles_deg,
                    current.posture.segment_angles_deg,
                )
            )
            maximum = max(maximum, step)
        return maximum

    @property
    def bottom_depth_margin_m(self) -> float:
        """Marge y_genou - y_hanche de la frame basse."""

        positions = self.frames[self.half_steps].posture.positions
        return positions["knee"].y - positions["hip"].y


class RepetitionSimulationError(RuntimeError):
    """Signale l'echec d'une posture au cours de la repetition."""


@dataclass(frozen=True)
class TrajectoryRegularization:
    """Poids adimensionnels de coherence entre les frames."""

    angle_step: float = 0.05
    angle_acceleration: float = 2.0
    cop_step: float = 0.5
    angle_step_scale_deg: float = 30.0
    angle_acceleration_scale_deg: float = 15.0
    max_iterations: int = 500
    function_tolerance: float = 1e-8

    def __post_init__(self) -> None:
        weights = (self.angle_step, self.angle_acceleration, self.cop_step)
        if any(weight < 0 or not math.isfinite(weight) for weight in weights):
            raise ValueError(
                "Les poids de regularisation doivent etre positifs ou nuls."
            )
        if self.angle_step_scale_deg <= 0:
            raise ValueError("angle_step_scale_deg doit etre positif.")
        if self.angle_acceleration_scale_deg <= 0:
            raise ValueError("angle_acceleration_scale_deg doit etre positif.")
        if self.max_iterations <= 0 or self.function_tolerance <= 0:
            raise ValueError("Les parametres numeriques doivent etre positifs.")


class SquatRepetitionSimulator:
    """Construit une repetition par continuation de postures optimisees."""

    def __init__(self, optimizer: SquatPostureOptimizer) -> None:
        self.optimizer = optimizer

    @staticmethod
    def generate_target_heights(
        standing_height_m: float,
        bottom_height_m: float,
        half_steps: int,
    ) -> tuple[float, ...]:
        """Genere 2*N+1 hauteurs avec un profil cosinus symetrique."""

        if half_steps < 2:
            raise ValueError("half_steps doit etre superieur ou egal a 2.")
        if not math.isfinite(standing_height_m) or standing_height_m <= 0:
            raise ValueError("standing_height_m doit etre positif et fini.")
        if not math.isfinite(bottom_height_m) or bottom_height_m <= 0:
            raise ValueError("bottom_height_m doit etre positif et fini.")
        if bottom_height_m >= standing_height_m:
            raise ValueError(
                "bottom_height_m doit etre inferieur a standing_height_m."
            )

        drop_m = standing_height_m - bottom_height_m
        descent = tuple(
            standing_height_m
            - drop_m * (1.0 - math.cos(math.pi * step / half_steps)) / 2.0
            for step in range(half_steps + 1)
        )
        # Le bottom ne doit apparaitre qu'une fois.
        return descent + descent[-2::-1]

    def _seed_toward_height(
        self,
        angles_deg: Sequence[float],
        target_height_m: float,
        perturbation_deg: float = 1.0,
    ) -> tuple[float, float, float]:
        """Ecarte un point singulier vers le prochain niveau de hauteur."""

        current = tuple(float(value) for value in angles_deg)
        bounds = self.optimizer.settings.bounds.segment_bounds
        choices: list[tuple[float, ...]] = []
        for value, (lower, upper) in zip(current, bounds):
            choices.append(
                tuple(
                    sorted(
                        {
                            max(lower, value - perturbation_deg),
                            value,
                            min(upper, value + perturbation_deg),
                        }
                    )
                )
            )

        best_angles = current
        best_error = abs(
            self.optimizer.model.forward_kinematics(current)["barbell"].y
            - target_height_m
        )
        for candidate in itertools.product(*choices):
            candidate_height = self.optimizer.model.forward_kinematics(candidate)[
                "barbell"
            ].y
            candidate_error = abs(candidate_height - target_height_m)
            if candidate_error < best_error:
                best_angles = tuple(float(value) for value in candidate)
                best_error = candidate_error

        return best_angles

    def _optimize_descent_trajectory(
        self,
        seed_postures: Sequence[PostureSolution],
        target_heights_m: Sequence[float],
        depth_margin_m: float,
        reference_torso_deg: float,
        regularization: TrajectoryRegularization,
    ) -> tuple[PostureSolution, ...]:
        """Optimise conjointement lockout -> bottom avec lissage temporel."""

        if len(seed_postures) != len(target_heights_m):
            raise ValueError(
                "seed_postures et target_heights_m doivent avoir la meme taille."
            )
        if len(seed_postures) < 3:
            raise ValueError("La trajectoire doit contenir au moins trois frames.")

        fixed_lockout = np.asarray(
            seed_postures[0].segment_angles_deg,
            dtype=float,
        )
        variable_count = len(seed_postures) - 1
        initial = np.asarray(
            [posture.segment_angles_deg for posture in seed_postures[1:]],
            dtype=float,
        ).reshape(-1)
        bounds = self.optimizer.settings.bounds.segment_bounds * variable_count
        foot_length_m = abs(
            seed_postures[0].positions["toe"].x
            - seed_postures[0].positions["heel"].x
        )
        if foot_length_m <= 0:
            raise ValueError("La longueur du pied doit etre positive.")

        def unpack(values: np.ndarray) -> np.ndarray:
            variables = np.asarray(values, dtype=float).reshape(variable_count, 3)
            return np.vstack((fixed_lockout, variables))

        def objective(values: np.ndarray) -> float:
            angles = unpack(values)
            evaluations = [
                self.optimizer._evaluate(frame_angles)
                for frame_angles in angles
            ]
            base_cost = sum(
                self.optimizer._objective_from_evaluation(
                    angles[index],
                    reference_torso_deg,
                    evaluations[index][0],
                    evaluations[index][2],
                    evaluations[index][4],
                )
                for index in range(1, len(angles))
            ) / variable_count

            angle_steps = (
                np.diff(angles, axis=0) / regularization.angle_step_scale_deg
            )
            angle_accelerations = (
                np.diff(angles, n=2, axis=0)
                / regularization.angle_acceleration_scale_deg
            )
            cop_positions = np.asarray(
                [evaluation[2] for evaluation in evaluations]
            )
            cop_steps = np.diff(cop_positions) / foot_length_m

            step_cost = float(np.mean(np.sum(angle_steps**2, axis=1)))
            acceleration_cost = float(
                np.mean(np.sum(angle_accelerations**2, axis=1))
            )
            cop_cost = float(np.mean(cop_steps**2))
            return (
                base_cost
                + regularization.angle_step * step_cost
                + regularization.angle_acceleration * acceleration_cost
                + regularization.cop_step * cop_cost
            )

        def height_equalities(values: np.ndarray) -> np.ndarray:
            angles = unpack(values)
            return np.asarray(
                [
                    self.optimizer._height_residual(
                        angles[index],
                        target_heights_m[index],
                    )
                    for index in range(1, len(angles))
                ]
            )

        def physical_inequalities(values: np.ndarray) -> np.ndarray:
            angles = unpack(values)
            residuals: list[float] = []
            for frame_angles in angles[1:]:
                residuals.extend(
                    self.optimizer._inequality_residuals(frame_angles)
                )
            residuals.append(
                self.optimizer._depth_residual(angles[-1], depth_margin_m)
            )
            return np.asarray(residuals)

        result = minimize(
            fun=objective,
            x0=initial,
            bounds=bounds,
            constraints=(
                {"type": "eq", "fun": height_equalities},
                {"type": "ineq", "fun": physical_inequalities},
            ),
            method="SLSQP",
            options={
                "maxiter": regularization.max_iterations,
                "ftol": regularization.function_tolerance,
                "disp": False,
            },
        )

        maximum_height_error = float(
            np.max(np.abs(height_equalities(result.x)))
        )
        minimum_constraint = float(np.min(physical_inequalities(result.x)))
        tolerances = self.optimizer.settings
        if (
            not result.success
            or maximum_height_error > tolerances.height_tolerance_m
            or minimum_constraint < -tolerances.constraint_tolerance
        ):
            raise RepetitionSimulationError(
                "Echec de l'optimisation temporelle : "
                f"{result.message}; erreur hauteur={maximum_height_error:.3e} m; "
                f"contrainte minimale={minimum_constraint:.3e}."
            )

        optimized_angles = unpack(result.x)
        postures: list[PostureSolution] = [seed_postures[0]]
        for index, frame_angles in enumerate(optimized_angles[1:], start=1):
            posture = self.optimizer.evaluate_posture(
                frame_angles,
                reference_torso_deg=reference_torso_deg,
                target_bar_height_m=target_heights_m[index],
            )
            if not posture.success:
                raise RepetitionSimulationError(
                    "La trajectoire regularisee contient une posture invalide "
                    f"a la frame {index}."
                )
            postures.append(posture)

        return tuple(postures)

    @staticmethod
    def _phase_for_index(index: int, half_steps: int) -> SquatPhase:
        if index == 0 or index == 2 * half_steps:
            return SquatPhase.STANDING
        if index < half_steps:
            return SquatPhase.DESCENT
        if index == half_steps:
            return SquatPhase.BOTTOM
        return SquatPhase.ASCENT

    def simulate(
        self,
        standing_angles_deg: Sequence[float],
        bottom_bar_height_m: float,
        half_steps: int = 20,
        reference_torso_deg: float | None = None,
        bottom_depth_margin_m: float | None = None,
    ) -> SquatRepetition:
        """Simule une descente et une remontee avec warm-start temporel."""

        initial_posture = self.optimizer.evaluate_posture(
            standing_angles_deg,
            reference_torso_deg=reference_torso_deg,
        )
        if not initial_posture.success:
            raise ValueError(
                "La posture debout initiale ne respecte pas les contraintes."
            )

        standing_height = initial_posture.positions["barbell"].y
        heights = self.generate_target_heights(
            standing_height,
            bottom_bar_height_m,
            half_steps,
        )
        frame_count = len(heights)
        frames: list[RepetitionFrame] = [
            RepetitionFrame(
                index=0,
                normalized_time=0.0,
                phase=SquatPhase.STANDING,
                target_bar_height_m=standing_height,
                posture=initial_posture,
            )
        ]

        previous_angles = self._seed_toward_height(
            initial_posture.segment_angles_deg,
            heights[1],
        )
        torso_reference = (
            initial_posture.segment_angles_deg[2]
            if reference_torso_deg is None
            else float(reference_torso_deg)
        )

        # La derniere posture est la posture initiale retrouvee au lockout.
        for index, target_height in enumerate(heights[1:-1], start=1):
            posture = self.optimizer.solve(
                target_bar_height_m=target_height,
                initial_angles_deg=previous_angles,
                reference_torso_deg=torso_reference,
                minimum_depth_margin_m=(
                    bottom_depth_margin_m
                    if index == half_steps
                    else None
                ),
            )
            if not posture.success:
                raise RepetitionSimulationError(
                    "Echec de l'optimisation a l'echantillon "
                    f"{index}/{frame_count - 1}, hauteur cible "
                    f"{target_height:.6f} m : {posture.message}"
                )

            frames.append(
                RepetitionFrame(
                    index=index,
                    normalized_time=index / (frame_count - 1),
                    phase=self._phase_for_index(index, half_steps),
                    target_bar_height_m=target_height,
                    posture=posture,
                )
            )
            previous_angles = posture.segment_angles_deg

        frames.append(
            RepetitionFrame(
                index=frame_count - 1,
                normalized_time=1.0,
                phase=SquatPhase.STANDING,
                target_bar_height_m=standing_height,
                posture=initial_posture,
            )
        )

        return SquatRepetition(
            frames=tuple(frames),
            half_steps=half_steps,
            standing_bar_height_m=standing_height,
            bottom_bar_height_m=bottom_bar_height_m,
        )

    def simulate_to_ipf_depth(
        self,
        standing_angles_deg: Sequence[float],
        half_steps: int = 20,
        depth_margin_m: float = 0.01,
        bottom_bar_height_m: float | None = None,
        reference_torso_deg: float | None = None,
        bottom_initial_angles_deg: Sequence[float] | None = None,
        regularization: TrajectoryRegularization | None = None,
    ) -> SquatRepetition:
        """Calcule une hauteur basse puis simule jusqu'au proxy IPF.

        Le proxy impose ``y_genou - y_hanche == depth_margin_m`` au bottom.
        """

        if len(standing_angles_deg) != 3:
            raise ValueError(
                "standing_angles_deg doit contenir shank, thigh et torso."
            )

        bounds = self.optimizer.settings.bounds.segment_bounds
        if bottom_initial_angles_deg is None:
            preferred = (60.0, 190.0, 60.0)
            bottom_initial_angles_deg = tuple(
                max(lower, min(value, upper))
                for value, (lower, upper) in zip(preferred, bounds)
            )

        torso_reference = (
            float(standing_angles_deg[2])
            if reference_torso_deg is None
            else reference_torso_deg
        )
        lockout_posture = self.optimizer.solve_lockout(
            reference_torso_deg=torso_reference,
        )
        if not lockout_posture.success:
            raise RepetitionSimulationError(
                "Impossible d'optimiser le lockout : "
                f"{lockout_posture.message}"
            )

        bottom_posture = self.optimizer.solve_for_depth(
            target_depth_margin_m=depth_margin_m,
            initial_angles_deg=bottom_initial_angles_deg,
            reference_torso_deg=torso_reference,
        )
        if not bottom_posture.success:
            raise RepetitionSimulationError(
                "Impossible de trouver une posture basse au proxy IPF : "
                f"{bottom_posture.message}"
            )

        standing_height = lockout_posture.positions["barbell"].y
        bottom_height = (
            bottom_posture.positions["barbell"].y
            if bottom_bar_height_m is None
            else float(bottom_bar_height_m)
        )
        all_heights = self.generate_target_heights(
            standing_height,
            bottom_height,
            half_steps,
        )
        descent_heights = all_heights[: half_steps + 1]

        seed_postures: list[PostureSolution] = [lockout_posture]
        previous_angles = self._seed_toward_height(
            lockout_posture.segment_angles_deg,
            descent_heights[1],
        )
        for index, target_height in enumerate(descent_heights[1:], start=1):
            posture = self.optimizer.solve(
                target_bar_height_m=target_height,
                initial_angles_deg=previous_angles,
                reference_torso_deg=torso_reference,
                minimum_depth_margin_m=(
                    depth_margin_m if index == half_steps else None
                ),
            )
            if not posture.success:
                raise RepetitionSimulationError(
                    "Echec de la trajectoire initiale a la frame "
                    f"{index}/{half_steps} : {posture.message}"
                )
            seed_postures.append(posture)
            previous_angles = posture.segment_angles_deg

        descent_postures = self._optimize_descent_trajectory(
            seed_postures=seed_postures,
            target_heights_m=descent_heights,
            depth_margin_m=depth_margin_m,
            reference_torso_deg=torso_reference,
            regularization=regularization or TrajectoryRegularization(),
        )
        full_postures = descent_postures + descent_postures[-2::-1]
        frame_count = len(full_postures)
        frames = tuple(
            RepetitionFrame(
                index=index,
                normalized_time=index / (frame_count - 1),
                phase=self._phase_for_index(index, half_steps),
                target_bar_height_m=all_heights[index],
                posture=posture,
            )
            for index, posture in enumerate(full_postures)
        )

        return SquatRepetition(
            frames=frames,
            half_steps=half_steps,
            standing_bar_height_m=standing_height,
            bottom_bar_height_m=bottom_height,
        )

"""Analyse mécanique sagittale quasi statique."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from powerlifting_biomechanics.biomechanics.dempster import (
    SegmentMassDistribution,
)
from powerlifting_biomechanics.domain import Point2D


@dataclass(frozen=True)
class JointTorques:
    """Demandes d'extension bilatérales quasi statiques, en N.m.

    Une valeur positive représente une demande d'extension.
    Une valeur négative représente une demande dans le sens opposé.
    """

    knee_nm: float
    hip_nm: float


@dataclass(frozen=True)
class JointCapacities:
    """Capacités bilatérales supposées, en N.m."""

    knee_max_nm: float
    hip_max_nm: float

    def __post_init__(self) -> None:
        if self.knee_max_nm <= 0:
            raise ValueError("knee_max_nm doit être strictement positif.")
        if self.hip_max_nm <= 0:
            raise ValueError("hip_max_nm doit être strictement positif.")


@dataclass(frozen=True)
class UtilizationRatios:
    """Ratios adimensionnels entre demande et capacité."""

    knee: float
    hip: float
    bottleneck: float


class QuasiStaticAnalyzer:
    """Analyse gravitaire d'une posture sagittale supposée statique."""

    def __init__(self, gravity_m_s2: float = 9.81) -> None:
        if gravity_m_s2 <= 0:
            raise ValueError(
                "gravity_m_s2 doit être strictement positif."
            )

        self.gravity_m_s2 = gravity_m_s2

    @staticmethod
    def _require_positions(
        positions: Mapping[str, Point2D],
        required: set[str],
    ) -> None:
        missing = required.difference(positions)

        if missing:
            missing_names = ", ".join(sorted(missing))
            raise ValueError(
                f"Positions manquantes : {missing_names}"
            )

    @staticmethod
    def _validate_barbell_mass(barbell_mass_kg: float) -> None:
        if barbell_mass_kg < 0:
            raise ValueError(
                "barbell_mass_kg ne peut pas être négatif."
            )

    def compute_system_com_x(
        self,
        positions: Mapping[str, Point2D],
        masses: SegmentMassDistribution,
        barbell_mass_kg: float,
    ) -> float:
        """Projection horizontale du centre de masse athlète + barre."""

        required = {
            "barbell",
            "com_upper",
            "com_thigh",
            "com_shank",
            "com_foot",
        }
        self._require_positions(positions, required)
        self._validate_barbell_mass(barbell_mass_kg)

        weighted_x = (
            barbell_mass_kg * positions["barbell"].x
            + masses.upper_body.mass_kg * positions["com_upper"].x
            + 2.0 * masses.thigh.mass_kg * positions["com_thigh"].x
            + 2.0 * masses.shank.mass_kg * positions["com_shank"].x
            + 2.0 * masses.foot.mass_kg * positions["com_foot"].x
        )

        total_mass_kg = (
            barbell_mass_kg
            + masses.total_modeled_mass_kg
        )

        if total_mass_kg <= 0:
            raise ValueError(
                "La masse totale doit être strictement positive."
            )

        return weighted_x / total_mass_kg

    def compute_cop(
        self,
        positions: Mapping[str, Point2D],
        masses: SegmentMassDistribution,
        barbell_mass_kg: float,
    ) -> float:
        """Approximation quasi statique du centre de pression global.

        En équilibre strictement statique, sa coordonnée horizontale
        coïncide avec la projection du centre de masse total.
        """

        return self.compute_system_com_x(
            positions=positions,
            masses=masses,
            barbell_mass_kg=barbell_mass_kg,
        )

    def is_balanced(
        self,
        cop_x: float,
        positions: Mapping[str, Point2D],
        safety_margin_m: float = 0.0,
    ) -> bool:
        """Vérifie si le point calculé reste dans la base d'appui."""

        self._require_positions(positions, {"heel", "toe"})

        if safety_margin_m < 0:
            raise ValueError(
                "safety_margin_m ne peut pas être négatif."
            )

        foot_min_x = min(
            positions["heel"].x,
            positions["toe"].x,
        )
        foot_max_x = max(
            positions["heel"].x,
            positions["toe"].x,
        )

        lower_bound = foot_min_x + safety_margin_m
        upper_bound = foot_max_x - safety_margin_m

        if lower_bound > upper_bound:
            raise ValueError(
                "La marge de sécurité dépasse la moitié "
                "de la longueur du pied."
            )

        return lower_bound <= cop_x <= upper_bound

    def compute_joint_torques(
        self,
        positions: Mapping[str, Point2D],
        masses: SegmentMassDistribution,
        barbell_mass_kg: float,
    ) -> JointTorques:
        """Calcule les demandes d'extension bilatérales quasi statiques."""

        required = {
            "knee",
            "hip",
            "barbell",
            "com_upper",
            "com_thigh",
        }
        self._require_positions(positions, required)
        self._validate_barbell_mass(barbell_mass_kg)

        g = self.gravity_m_s2

        x_knee = positions["knee"].x
        x_hip = positions["hip"].x
        x_bar = positions["barbell"].x
        x_upper = positions["com_upper"].x
        x_thigh = positions["com_thigh"].x

        hip_nm = g * (
            barbell_mass_kg * (x_bar - x_hip)
            + masses.upper_body.mass_kg * (x_upper - x_hip)
        )

        knee_nm = g * (
            barbell_mass_kg * (x_knee - x_bar)
            + masses.upper_body.mass_kg * (x_knee - x_upper)
            + 2.0
            * masses.thigh.mass_kg
            * (x_knee - x_thigh)
        )

        return JointTorques(
            knee_nm=knee_nm,
            hip_nm=hip_nm,
        )

    def compute_utilization(
        self,
        torques: JointTorques,
        capacities: JointCapacities,
    ) -> UtilizationRatios:
        """Compare les demandes absolues aux capacités supposées."""

        knee_ratio = (
            abs(torques.knee_nm)
            / capacities.knee_max_nm
        )
        hip_ratio = (
            abs(torques.hip_nm)
            / capacities.hip_max_nm
        )

        return UtilizationRatios(
            knee=knee_ratio,
            hip=hip_ratio,
            bottleneck=max(knee_ratio, hip_ratio),
        )
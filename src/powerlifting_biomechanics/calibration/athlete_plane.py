"""Calibration spatiale du plan sagittal de l'athlète et fusion 2-plans avec la barre."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.metadata import Anthropometry


@dataclass(frozen=True)
class AthletePlaneCalibration:
    """Transformation repère image (u, v en px) <-> repère monde athlète (X, Y en m).

    Contrairement à ``BarbellPlaneCalibration`` (calibrée sur le disque 450 mm
    dans le plan de la barre), cette calibration travaille dans le **plan
    sagittal du membre inférieur** grâce aux longueurs réelles mesurées
    ``L_tibia`` et ``L_femur`` sur la frame debout immobile.

    Conventions :
        - Origine monde ``(0, 0)`` : position du talon au sol (``heel_px``).
        - Axe ``X`` : horizontal vers l'avant de l'athlète (``facing_sign``).
        - Axe ``Y`` : vertical vers le haut.
    """

    scale_m_per_px: float
    origin_px: Point2D
    facing_sign: int = -1
    camera_roll_rad: float = 0.0
    scale_tibia_m_per_px: float = 0.0
    scale_femur_m_per_px: float = 0.0
    scale_discrepancy_ratio: float = 0.0

    def __post_init__(self) -> None:
        if self.scale_m_per_px <= 0.0 or not math.isfinite(self.scale_m_per_px):
            raise ValueError("scale_m_per_px doit être strictement positif et fini.")
        if self.facing_sign not in (-1, 1):
            raise ValueError("facing_sign doit valoir +1 (droite) ou -1 (gauche).")

    @classmethod
    def from_standing_landmarks(
        cls,
        heel_px: Point2D,
        ankle_px: Point2D,
        knee_px: Point2D,
        hip_px: Point2D,
        anthropometry: Anthropometry,
        facing_sign: int = -1,
        camera_roll_rad: float = 0.0,
    ) -> AthletePlaneCalibration:
        """Calibre le plan athlète depuis les repères visibles sur la frame debout.

        Formules :
            - ``s_tibia = L_tibia / ||knee_px - ankle_px||``
            - ``s_femur = L_femur / ||hip_px - knee_px||``
            - ``s_leg = 0.5 * (s_tibia + s_femur)``
            - ``discrepancy = |s_tibia - s_femur| / s_leg``
        """
        tibia_px = ankle_px.distance_to(knee_px)
        femur_px = knee_px.distance_to(hip_px)
        if tibia_px <= 1e-6 or femur_px <= 1e-6:
            raise ValueError("Les longueurs tibia/fémur en pixels doivent être non nulles.")

        scale_tibia = anthropometry.tibia_length_m / tibia_px
        scale_femur = anthropometry.femur_length_m / femur_px
        scale_avg = 0.5 * (scale_tibia + scale_femur)
        discrepancy = abs(scale_tibia - scale_femur) / scale_avg

        return cls(
            scale_m_per_px=scale_avg,
            origin_px=heel_px,
            facing_sign=facing_sign,
            camera_roll_rad=camera_roll_rad,
            scale_tibia_m_per_px=scale_tibia,
            scale_femur_m_per_px=scale_femur,
            scale_discrepancy_ratio=discrepancy,
        )

    @classmethod
    def calibrate_with_effective_anthropometry(
        cls,
        heel_px: Point2D,
        ankle_px: Point2D,
        knee_px: Point2D,
        hip_px: Point2D,
        anthropometry: Anthropometry,
        facing_sign: int = -1,
        shoulder_px: Point2D | None = None,
        camera_roll_rad: float = 0.0,
    ) -> tuple[AthletePlaneCalibration, Anthropometry]:
        """Calibre le plan athlète en conservant la longueur de jambe totale ``L_tibia + L_femur``
        et en adaptant les longueurs effectives entre centres articulaires COCO/image.

        Évite que le décalage anatomique entre longueurs externes (ex. 0.40 / 0.47 m)
        et centres articulaires détectés (ratio ~1.00) ne place le genou trop bas dès
        la frame 0 et l'épaule trop haut au bottom.
        """
        tibia_px = ankle_px.distance_to(knee_px)
        femur_px = knee_px.distance_to(hip_px)
        if tibia_px <= 1e-6 or femur_px <= 1e-6:
            raise ValueError("Les longueurs tibia/fémur en pixels doivent être non nulles.")

        total_leg_m = anthropometry.tibia_length_m + anthropometry.femur_length_m
        scale_leg = total_leg_m / (tibia_px + femur_px)

        scale_tibia_nom = anthropometry.tibia_length_m / tibia_px
        scale_femur_nom = anthropometry.femur_length_m / femur_px
        discrepancy = abs(scale_tibia_nom - scale_femur_nom) / (0.5 * (scale_tibia_nom + scale_femur_nom))

        # Longueurs effectives entre centres articulaires (bornées pour éviter toute aberration)
        tibia_eff = min(
            1.25 * anthropometry.tibia_length_m,
            max(0.80 * anthropometry.tibia_length_m, tibia_px * scale_leg),
        )
        femur_eff = total_leg_m - tibia_eff
        femur_eff = min(
            1.25 * anthropometry.femur_length_m,
            max(0.80 * anthropometry.femur_length_m, femur_eff),
        )

        torso_eff = anthropometry.torso_length_m
        if shoulder_px is not None:
            torso_px = hip_px.distance_to(shoulder_px)
            if torso_px > 20.0:
                torso_eff = min(
                    1.15 * anthropometry.torso_length_m,
                    max(0.80 * anthropometry.torso_length_m, torso_px * scale_leg),
                )

        eff_anthro = Anthropometry(
            femur_length_m=femur_eff,
            tibia_length_m=tibia_eff,
            torso_length_m=torso_eff,
            foot_length_m=anthropometry.foot_length_m,
        )
        calib = cls(
            scale_m_per_px=scale_leg,
            origin_px=heel_px,
            facing_sign=facing_sign,
            camera_roll_rad=camera_roll_rad,
            scale_tibia_m_per_px=tibia_eff / tibia_px,
            scale_femur_m_per_px=femur_eff / femur_px,
            scale_discrepancy_ratio=discrepancy,
        )
        return calib, eff_anthro

    def pixel_to_world(self, point_px: Point2D) -> Point2D:
        """Convertit un point image ``(u, v)`` (px) en repère monde athlète ``(X, Y)`` (m)."""
        s = self.scale_m_per_px
        dx = self.facing_sign * s * (point_px.x - self.origin_px.x)
        dy = -s * (point_px.y - self.origin_px.y)
        c = math.cos(self.camera_roll_rad)
        sn = math.sin(self.camera_roll_rad)
        return Point2D(
            x=c * dx - sn * dy,
            y=sn * dx + c * dy,
        )

    def world_to_pixel(self, point_world: Point2D) -> Point2D:
        """Projection inverse monde athlète ``(X, Y)`` (m) -> image ``(u, v)`` (px)."""
        s = self.scale_m_per_px
        c = math.cos(self.camera_roll_rad)
        sn = math.sin(self.camera_roll_rad)
        # Rotation inverse (-alpha)
        dx = c * point_world.x + sn * point_world.y
        dy = -sn * point_world.x + c * point_world.y
        u = self.origin_px.x + self.facing_sign * (dx / s)
        v = self.origin_px.y - (dy / s)
        return Point2D(x=u, y=v)


def anchor_barbell_in_athlete_frame(
    barbell_displacements_m: Sequence[Point2D],
    hip_start_world: Point2D,
    torso_length_m: float,
    relative_bar_position: float,
    standing_trunk_angle_deg: float = 87.0,
    anchor_index: int = 0,
) -> list[Point2D]:
    """Fusionne la trajectoire métrique de barre (Jalon 2A) dans le repère athlète.

    Les déplacements ``Δp_b(t)`` proviennent de ``BarbellPlaneCalibration``
    (en mètres dans le plan du disque) afin d'éviter toute erreur de parallaxe.
    Ils sont ancrés sur la frame ``anchor_index`` (idéalement ``DESCENT_START``,
    une fois le brace verrouillé et la barre plaquée sur le dos) :

        p_b(t_a) = p_hip(t_a) + (λ * L_torso) * (cos φ_ta, sin φ_ta)
        p_b(t_k) = p_b(t_a) + (Δp_b(t_k) - Δp_b(t_a))
    """
    if not barbell_displacements_m:
        raise ValueError("barbell_displacements_m ne peut pas être vide.")
    if not (0 <= anchor_index < len(barbell_displacements_m)):
        raise IndexError(f"anchor_index hors bornes : {anchor_index}")
    if torso_length_m <= 0.0:
        raise ValueError("torso_length_m doit être strictement positif.")
    if not (0.0 < relative_bar_position <= 1.0):
        raise ValueError("relative_bar_position doit être dans ]0, 1].")

    bar_offset_m = relative_bar_position * torso_length_m
    theta_rad = math.radians(standing_trunk_angle_deg)
    bar_anchor_world = Point2D(
        x=hip_start_world.x + bar_offset_m * math.cos(theta_rad),
        y=hip_start_world.y + bar_offset_m * math.sin(theta_rad),
    )

    ref_disp = barbell_displacements_m[anchor_index]
    return [
        Point2D(
            x=bar_anchor_world.x + (disp.x - ref_disp.x),
            y=bar_anchor_world.y + (disp.y - ref_disp.y),
        )
        for disp in barbell_displacements_m
    ]

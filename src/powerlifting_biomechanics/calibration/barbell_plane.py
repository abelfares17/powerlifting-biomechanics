"""Calibration spatiale du plan de la barre (pixels -> mètres sagittaux)."""

from __future__ import annotations

from dataclasses import dataclass

from powerlifting_biomechanics.domain.geometry import Point2D

import math


STANDARD_OLYMPIC_PLATE_DIAMETER_M: float = 0.450


@dataclass(frozen=True)
class BarbellPlaneCalibration:
    """Transformation repère image (u, v en px) -> repère monde barre (X, Y en m).

    Conventions :
        - Repère image : ``u`` vers la droite, ``v`` vers le bas (en pixels).
        - Repère monde : ``X`` horizontal vers l'avant de l'athlète (sens du
          regard), ``Y`` vertical vers le haut (en mètres).
        - ``origin_px`` : point image ``(u_0, v_0)`` correspondant à ``(0, 0)``
          dans le repère monde (par défaut la position initiale de la barre
          ou un repère au sol).
        - ``facing_sign`` : ``+1`` si l'athlète regarde vers la droite de
          l'image, ``-1`` s'il regarde vers la gauche (cas de ``squat_far.mov``).
        - ``camera_roll_rad`` : inclinaison résiduelle de la caméra par rapport
          à l'horizontale, en radians (0.0 si caméra droite).
        - ``plate_diameter_m`` : diamètre physique du disque étalon (0.450 m).
        - ``plate_diameter_px`` : diamètre mesuré en pixels sur l'image.
        - ``diameter_uncertainty_px`` : incertitude type de mesure du diamètre
          du disque en pixels (ex: 3.0 px).
        - ``detection_uncertainty_px`` : incertitude type du suivi du centre
          de barre en pixels (ex: 2.0 px).
    """

    plate_diameter_px: float
    origin_px: Point2D
    facing_sign: int = -1
    camera_roll_rad: float = 0.0
    plate_diameter_m: float = STANDARD_OLYMPIC_PLATE_DIAMETER_M
    diameter_uncertainty_px: float = 3.0
    detection_uncertainty_px: float = 2.0

    def __post_init__(self) -> None:
        if self.plate_diameter_px <= 0:
            raise ValueError("plate_diameter_px doit être strictement positif.")
        if self.plate_diameter_m <= 0:
            raise ValueError("plate_diameter_m doit être strictement positif.")
        if self.facing_sign not in (-1, 1):
            raise ValueError("facing_sign doit valoir +1 (droite) ou -1 (gauche).")
        if self.diameter_uncertainty_px < 0 or self.detection_uncertainty_px < 0:
            raise ValueError("Les incertitudes ne peuvent pas être négatives.")

    @property
    def scale_m_per_px(self) -> float:
        """Facteur d'échelle métrique ``s = D_plate_m / D_plate_px`` (m/px)."""
        return self.plate_diameter_m / self.plate_diameter_px

    @property
    def scale_uncertainty_m_per_px(self) -> float:
        """Incertitude type sur l'échelle ``u(s) = s * (u(D_px) / D_px)``."""
        return self.scale_m_per_px * (self.diameter_uncertainty_px/self.plate_diameter_px)

    def pixel_to_world(self, point_px: Point2D) -> Point2D:
        """Convertit un point image ``(u, v)`` en coordonnées monde ``(X, Y)`` (m)."""
        # Décalage relatif (m)
        dx = self.facing_sign * self.scale_m_per_px * (point_px.x - self.origin_px.x)
        dy = -1.0 * self.scale_m_per_px * (point_px.y - self.origin_px.y)
        # Rotation camera
        X = math.cos(self.camera_roll_rad) * dx - math.sin(self.camera_roll_rad) * dy
        Y = math.sin(self.camera_roll_rad) * dx + math.cos(self.camera_roll_rad) * dy
        return Point2D(X,Y)
 
    def position_uncertainty_m(self, point_px: Point2D) -> tuple[float, float]:
        """Calcule l'incertitude type ``(u_X, u_Y)`` en mètres par propagation.

        Formule attendue (cf. ``docs/model_specification.md`` §7.1) :
            ``u_X = sqrt(((u - u_0) * u_s)**2 + (s * u_px)**2)``
            ``u_Y = sqrt(((v - v_0) * u_s)**2 + (s * u_px)**2)``
        """
        u_X = math.sqrt(((point_px.x - self.origin_px.x)*self.scale_uncertainty_m_per_px)**2 + (self.scale_m_per_px * self.detection_uncertainty_px)**2)
        u_Y = math.sqrt(((point_px.y - self.origin_px.y)*self.scale_uncertainty_m_per_px)**2 + (self.scale_m_per_px * self.detection_uncertainty_px)**2)
        return (u_X, u_Y)
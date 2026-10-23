"""Structures géométriques et primitives spatiales 2D."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict

from powerlifting_biomechanics.domain.types import AnatomicalLandmark


@dataclass(frozen=True)
class Point2D:
    """Point ou coordonnée cartésienne 2D (en pixels ou en mètres)."""
    x: float
    y: float

    def distance_to(self, other: Point2D) -> float:
        """Distance euclidienne vers un autre point."""
        return math.hypot(self.x - other.x, self.y - other.y)

    def vector_to(self, other: Point2D) -> Vector2D:
        """Vecteur orienté de self vers other."""
        return Vector2D(dx=other.x - self.x, dy=other.y - self.y)

    def to_dict(self) -> Dict[str, float]:
        return {"x": self.x, "y": self.y}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Point2D:
        return cls(x=float(data["x"]), y=float(data["y"]))

        # 1. Addition : Point + Point ou Point + Vector
    def __add__(self, other: Point2D) -> Point2D:
        return Point2D(self.x + other.x, self.y + other.y)

    # 2. Soustraction : Point - Point
    def __sub__(self, other: Point2D) -> Point2D:
        return Point2D(self.x - other.x, self.y - other.y)

    # 3. Multiplication par un scalaire à droite : Point * 2.5
    def __mul__(self, scalar: float) -> Point2D:
        return Point2D(self.x * scalar, self.y * scalar)

    # 4. Multiplication par un scalaire à gauche : 2.5 * Point (votre cas !)
    def __rmul__(self, scalar: float) -> Point2D:
        return self.__mul__(scalar)



@dataclass(frozen=True)
class Vector2D:
    """Vecteur 2D dans le plan sagittal ou image."""
    dx: float
    dy: float

    @property
    def norm(self) -> float:
        """Norme euclidienne du vecteur."""
        return math.hypot(self.dx, self.dy)

    def normalized(self) -> Vector2D:
        """Vecteur unitaire associé (ou vecteur nul si norme nulle)."""
        n = self.norm
        if n < 1e-9:
            return Vector2D(0.0, 0.0)
        return Vector2D(self.dx / n, self.dy / n)

    def dot(self, other: Vector2D) -> float:
        """Produit scalaire usuel."""
        return self.dx * other.dx + self.dy * other.dy

    def cross(self, other: Vector2D) -> float:
        """Composante z du produit vectoriel 2D (déterminant)."""
        return self.dx * other.dy - self.dy * other.dx

    def angle_with(self, other: Vector2D) -> float:
        """Angle non orienté entre deux vecteurs en degrés, dans [0, 180]."""
        n1 = self.norm
        n2 = other.norm
        if n1 < 1e-9 or n2 < 1e-9:
            return 0.0
        cos_theta = self.dot(other) / (n1 * n2)
        # Clamping pour éviter les erreurs d'arrondi numérique hors [-1, 1]
        cos_theta = max(-1.0, min(1.0, cos_theta))
        return math.degrees(math.acos(cos_theta))

    def angle_to_horizontal_deg(self) -> float:
        """Angle signé par rapport à l'axe horizontal +X en degrés [-180, 180]."""
        return math.degrees(math.atan2(self.dy, self.dx))

    def to_dict(self) -> Dict[str, float]:
        return {"dx": self.dx, "dy": self.dy}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Vector2D:
        return cls(dx=float(data["dx"]), dy=float(data["dy"]))


@dataclass(frozen=True)
class BoundingBox2D:
    """Boîte englobante 2D (ex: en coordonnées pixels [umin, vmin, umax, vmax])."""
    umin: float
    vmin: float
    umax: float
    vmax: float

    def __post_init__(self) -> None:
        if self.umax < self.umin or self.vmax < self.vmin:
            raise ValueError(
                f"Coordonnées invalides pour BoundingBox2D: "
                f"[{self.umin}, {self.vmin}, {self.umax}, {self.vmax}]"
            )

    @property
    def width(self) -> float:
        return self.umax - self.umin

    @property
    def height(self) -> float:
        return self.vmax - self.vmin

    @property
    def center(self) -> Point2D:
        return Point2D(x=(self.umin + self.umax) / 2.0, y=(self.vmin + self.vmax) / 2.0)

    def to_dict(self) -> Dict[str, float]:
        return {
            "umin": self.umin,
            "vmin": self.vmin,
            "umax": self.umax,
            "vmax": self.vmax,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> BoundingBox2D:
        return cls(
            umin=float(data["umin"]),
            vmin=float(data["vmin"]),
            umax=float(data["umax"]),
            vmax=float(data["vmax"]),
        )


@dataclass(frozen=True)
class Keypoint2D:
    """Observation d'un point clé anatomique ou matériel."""
    landmark: AnatomicalLandmark
    point: Point2D
    confidence: float
    is_visible: bool = True

    def __post_init__(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(f"La confiance doit être comprise entre 0 et 1 : {self.confidence}")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "landmark": self.landmark.value,
            "point": self.point.to_dict(),
            "confidence": self.confidence,
            "is_visible": self.is_visible,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Keypoint2D:
        return cls(
            landmark=AnatomicalLandmark(data["landmark"]),
            point=Point2D.from_dict(data["point"]),
            confidence=float(data["confidence"]),
            is_visible=bool(data.get("is_visible", True)),
        )

import numpy as np
from dataclasses import dataclass
from powerlifting_biomechanics.domain import Anthropometry


# Fractions de masse corporelle totale (la somme 2*foot + 2*shank + 2*thigh + upper_body = 1.0)
DEMPSTER_MASS_FRACTIONS = {
    "foot": 0.0145,         # Un pied (1.45 %)
    "shank": 0.0465,        # Une jambe / tibia (4.65 %)
    "thigh": 0.1000,        # Une cuisse / fémur (10.00 %)
    "upper_body": 0.6780,   # Tronc + tête + bras combinés (67.80 %)
}

# Positions relatives du centre de masse depuis l'articulation proximale
DEMPSTER_COM_FRACTIONS = {
    "foot": 0.500,          # Depuis le talon vers les orteils
    "shank": 0.433,         # Depuis le genou vers la cheville
    "thigh": 0.433,         # Depuis la hanche vers le genou
    "upper_body": 0.600,    # Depuis la hanche vers les épaules
}

@dataclass(frozen=True)
class SegmentParameters:
    mass_kg: float
    length_m: float
    com_fraction_from_proximal: float

class SegmentMassDistribution:
    def __init__(self, athlete_mass_kg: float, anthropometry: Anthropometry):
        """Method that returns the mass distribution of the athlete
        
        Args:
            athlete_mass_kg (float): Mass of the athlete in kilograms
            anthropometry (Anthropometry): Anthropometric data of the athlete
        """

        self._athlete_mass_kg = athlete_mass_kg
        self._anthropometry = anthropometry

        self._shank = SegmentParameters(
            mass_kg = athlete_mass_kg * DEMPSTER_MASS_FRACTIONS["shank"],
            length_m = anthropometry.tibia_length_m,
            com_fraction_from_proximal = DEMPSTER_COM_FRACTIONS["shank"]
        )
        self._foot = SegmentParameters(
            mass_kg = athlete_mass_kg * DEMPSTER_MASS_FRACTIONS["foot"],
            length_m = anthropometry.foot_length_m,
            com_fraction_from_proximal = DEMPSTER_COM_FRACTIONS["foot"]
        )
        self._thigh = SegmentParameters(
            mass_kg = athlete_mass_kg * DEMPSTER_MASS_FRACTIONS["thigh"],
            length_m = anthropometry.femur_length_m,
            com_fraction_from_proximal = DEMPSTER_COM_FRACTIONS["thigh"]
        )
        self._upper_body = SegmentParameters(
            mass_kg = athlete_mass_kg * DEMPSTER_MASS_FRACTIONS["upper_body"],
            length_m = anthropometry.torso_length_m,
            com_fraction_from_proximal = DEMPSTER_COM_FRACTIONS["upper_body"]
        )
    
    @property
    def shank(self) -> SegmentParameters:
        """Get the mass distribution of the shank segment"""
        return self._shank

    @property
    def thigh(self) -> SegmentParameters:
        """Get the mass distribution of the thigh segment"""
        return self._thigh

    @property
    def foot(self) -> SegmentParameters:
        """Get the mass distribution of the foot segment"""
        return self._foot

    @property
    def upper_body(self) -> SegmentParameters:
        """Get the mass distribution of the upper body segment"""
        return self._upper_body
    
    @property
    def athlete_mass_kg(self) -> float:
        """Get the mass of the athlete in kilograms"""
        return self._athlete_mass_kg
    
    @property
    def anthropometry(self) -> Anthropometry:
        """Get the anthropometric data of the athlete"""
        return self._anthropometry
        
    @property
    def total_modeled_mass_kg(self) -> float:
        """Somme des masses modélisées (2 pieds + 2 tibias + 2 cuisses + tronc)."""
        return (
            2 * self._foot.mass_kg
            + 2 * self._shank.mass_kg
            + 2 * self._thigh.mass_kg
            + self._upper_body.mass_kg
        )
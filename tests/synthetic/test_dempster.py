import unittest
from powerlifting_biomechanics.domain import Anthropometry
from powerlifting_biomechanics.biomechanics.dempster import SegmentMassDistribution


class TestDempster(unittest.TestCase):
    def test_segment_masses_and_fractions(self):
        anthro = Anthropometry(
            femur_length_m=0.45,
            tibia_length_m=0.42,
            torso_length_m=0.50,
            foot_length_m=0.26,
        )
        dist = SegmentMassDistribution(athlete_mass_kg=100.0, anthropometry=anthro)

        # Vérification des masses individuelles
        self.assertAlmostEqual(dist.thigh.mass_kg, 10.0)      # 10 %
        self.assertAlmostEqual(dist.shank.mass_kg, 4.65)      # 4.65 %
        self.assertAlmostEqual(dist.upper_body.mass_kg, 67.8) # 67.8 %

        # Conservation de la masse totale
        self.assertAlmostEqual(dist.total_modeled_mass_kg, 100.0)
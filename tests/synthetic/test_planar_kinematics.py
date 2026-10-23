from powerlifting_biomechanics.domain import Point2D
from powerlifting_biomechanics.biomechanics.planar_kinematics import PlanarSquatModel
import unittest
from powerlifting_biomechanics.domain import Anthropometry
from powerlifting_biomechanics.biomechanics.dempster import SegmentMassDistribution

class TestPlanarKinematics(unittest.TestCase):
    def test_starting_position(self):
        anthro = Anthropometry(
            femur_length_m=0.45,
            tibia_length_m=0.42,
            torso_length_m=0.50,
            foot_length_m=0.26,
        )
        dist = SegmentMassDistribution(athlete_mass_kg=70.0, anthropometry=anthro)
        heel_position = Point2D(0,0)
        bar_pos = 0.85
        squat = PlanarSquatModel(anthro, dist, heel_position, bar_pos)
        #Starting position
        angles_upright = (90,90,90)
        kinematics_upright = squat.forward_kinematics(angles_upright)
        self.assertAlmostEqual(kinematics_upright["knee"].x,kinematics_upright["ankle"].x)
        self.assertAlmostEqual(kinematics_upright["knee"].x,kinematics_upright["hip"].x)
        self.assertAlmostEqual(kinematics_upright["hip"].x,kinematics_upright["shoulder"].x)

    def test_deep_position(self):
        anthro = Anthropometry(
            femur_length_m=0.45,
            tibia_length_m=0.42,
            torso_length_m=0.50,
            foot_length_m=0.26,
        )
        dist = SegmentMassDistribution(athlete_mass_kg=100.0, anthropometry=anthro)
        heel_position = Point2D(0,0)
        bar_pos = 0.85
        squat = PlanarSquatModel(anthro, dist, heel_position, bar_pos)  
        angles_deep = (50,180,50)
        kinematics_deep = squat.forward_kinematics(angles_deep)
        self.assertAlmostEqual(kinematics_deep["knee"].y,kinematics_deep["hip"].y)
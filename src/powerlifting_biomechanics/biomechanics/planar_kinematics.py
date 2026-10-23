from powerlifting_biomechanics.domain import Anthropometry
from powerlifting_biomechanics.biomechanics import SegmentMassDistribution
from powerlifting_biomechanics.domain import Point2D
import math


class PlanarSquatModel:
    def __init__(self, anthropometry: Anthropometry, segment_mass_distribution: SegmentMassDistribution, heel_position: Point2D,relative_bar_position: float):
        """Initialize the planar squat model
        
        Args:
            anthropometry (Anthropometry): Anthropometric data of the athlete
            segment_mass_distribution (SegmentMassDistribution): Mass distribution of the athlete
            heel_position (Point2D): Position of the heel in the global frame
            relative_bar_position (float): Relative position of the bar on the back
        """
        self._anthropometry = anthropometry
        self._segment_mass_distribution = segment_mass_distribution
        self._heel_position = heel_position
        self._relative_bar_position = relative_bar_position
        self.shank = segment_mass_distribution.shank
        self.thigh = segment_mass_distribution.thigh
        self.upper_body = segment_mass_distribution.upper_body
        self.foot = segment_mass_distribution.foot
        


    def forward_kinematics(self, angles: tuple[float, float, float]) -> dict[str, Point2D]:
        """Compute the forward kinematics of the squat
        
        Args:
            angles (tuple[float, float, float]): Tuple of segment angles from the horizontal (shank, thigh, torso) in degrees
        
        Returns:
            dict: Dictionary of joint positions
        """
        x_toe = self._heel_position.x + self.foot.length_m
        y_toe = self._heel_position.y
        P_toe = Point2D(x_toe, y_toe)
        x_ankle = self._heel_position.x + 0.2 * self.foot.length_m
        y_ankle = self._heel_position.y + 0.08
        P_ankle = Point2D(x_ankle, y_ankle)
        x_knee = x_ankle + self.shank.length_m * math.cos(math.radians(angles[0]))
        y_knee = y_ankle + self.shank.length_m * math.sin(math.radians(angles[0]))
        P_knee = Point2D(x_knee, y_knee)
        x_hip = x_knee + self.thigh.length_m * math.cos(math.radians(angles[1]))
        y_hip = y_knee + self.thigh.length_m * math.sin(math.radians(angles[1]))
        P_hip = Point2D(x_hip, y_hip)
        x_shoulder = x_hip + self.upper_body.length_m * math.cos(math.radians(angles[2]))
        y_shoulder = y_hip + self.upper_body.length_m * math.sin(math.radians(angles[2]))
        P_shoulder = Point2D(x_shoulder, y_shoulder)
        x_bar = x_hip + (self._relative_bar_position * self.upper_body.length_m) * math.cos(math.radians(angles[2]))
        y_bar = y_hip + (self._relative_bar_position * self.upper_body.length_m) * math.sin(math.radians(angles[2]))
        com_foot = self._heel_position + self.foot.com_fraction_from_proximal * (P_toe - self._heel_position)
        com_shank = P_knee + self.shank.com_fraction_from_proximal * (P_ankle - P_knee)
        com_thigh = P_hip + self.thigh.com_fraction_from_proximal * (P_knee - P_hip)
        com_upper = P_hip + self.upper_body.com_fraction_from_proximal * (P_shoulder - P_hip)
        return {
            "heel": self._heel_position,
            "toe": P_toe,
            "ankle": P_ankle,
            "knee": P_knee,
            "hip": P_hip,
            "shoulder": P_shoulder,
            "barbell": Point2D(x_bar, y_bar),
            "com_shank": com_shank,
            "com_thigh": com_thigh,
            "com_foot": com_foot,
            "com_upper": com_upper
        }
        
    def ipf_depth_margin(self, positions: dict[str, Point2D]) -> float:
        """Returns depth in meters (Y_knee - Y_hip).
        Positive if the squat is valid (hip crease is lower than the knee).
        """
        return positions["knee"].y - positions["hip"].y
    
    def is_physically_valid(self, positions: dict[str, Point2D]) -> bool:
        """Checks if the joints do not cross the ground."""
        return positions["hip"].y > 0.0 and positions["knee"].y > 0.0

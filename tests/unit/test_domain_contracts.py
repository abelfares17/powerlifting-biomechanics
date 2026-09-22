"""Tests unitaires pour les contrats de données et structures du domaine."""

import json
import unittest

from powerlifting_biomechanics.domain import (
    AnalysisInput,
    AnalysisReport,
    AnatomicalLandmark,
    Anthropometry,
    BarbellObservation,
    BoundingBox2D,
    CameraMetadata,
    CameraView,
    FilteredFrameState,
    FrameObservation,
    JointAngleState,
    JointType,
    Keypoint2D,
    KinematicPoint2D,
    KinematicState1D,
    MetricValue,
    PhaseEvent,
    PhaseInterval,
    Point2D,
    ProofStatus,
    RawTimeSeries,
    SquatKinematicMetrics,
    SquatPhase,
    SquatPhaseSegmentation,
    TrackingStatus,
    Vector2D,
)


class TestGeometryPrimitives(unittest.TestCase):
    """Vérification des primitives spatiales 2D."""

    def test_point2d_distance_and_vector(self) -> None:
        p1 = Point2D(0.0, 0.0)
        p2 = Point2D(3.0, 4.0)
        self.assertAlmostEqual(p1.distance_to(p2), 5.0)

        vec = p1.vector_to(p2)
        self.assertAlmostEqual(vec.dx, 3.0)
        self.assertAlmostEqual(vec.dy, 4.0)
        self.assertAlmostEqual(vec.norm, 5.0)

    def test_vector2d_angles(self) -> None:
        v_x = Vector2D(1.0, 0.0)
        v_y = Vector2D(0.0, 1.0)
        self.assertAlmostEqual(v_x.angle_with(v_y), 90.0)
        self.assertAlmostEqual(v_x.angle_to_horizontal_deg(), 0.0)
        self.assertAlmostEqual(v_y.angle_to_horizontal_deg(), 90.0)

        # Vecteur opposé
        v_neg_x = Vector2D(-1.0, 0.0)
        self.assertAlmostEqual(v_x.angle_with(v_neg_x), 180.0)

    def test_bounding_box(self) -> None:
        bbox = BoundingBox2D(umin=10.0, vmin=20.0, umax=60.0, vmax=100.0)
        self.assertEqual(bbox.width, 50.0)
        self.assertEqual(bbox.height, 80.0)
        self.assertEqual(bbox.center, Point2D(35.0, 60.0))

        with self.assertRaises(ValueError):
            BoundingBox2D(umin=100.0, vmin=20.0, umax=50.0, vmax=100.0)

    def test_keypoint2d_validation(self) -> None:
        kp = Keypoint2D(
            landmark=AnatomicalLandmark.LATERAL_EPICONDYLE,
            point=Point2D(150.0, 300.0),
            confidence=0.95,
        )
        self.assertEqual(kp.landmark, AnatomicalLandmark.LATERAL_EPICONDYLE)
        self.assertTrue(kp.is_visible)

        # Test invalid confidence
        with self.assertRaises(ValueError):
            Keypoint2D(
                landmark=AnatomicalLandmark.KNEE,
                point=Point2D(0.0, 0.0),
                confidence=1.5,
            )


class TestMetadataAndInputContracts(unittest.TestCase):
    """Validation des entrées et métadonnées d'analyse."""

    def test_analysis_input_roundtrip(self) -> None:
        anthro = Anthropometry(
            femur_length_m=0.45,
            tibia_length_m=0.42,
            torso_length_m=0.50,
            foot_length_m=0.28,
            measurement_tolerance_m=0.01,
        )
        cam = CameraMetadata(
            nominal_framerate_fps=60.0,
            resolution_width=1920,
            resolution_height=1080,
            view_type=CameraView.SAGITTAL_LEFT,
        )
        inp = AnalysisInput(
            athlete_id="ath_test_01",
            lift_id="lift_squat_001",
            video_path="/data/test.mp4",
            barbell_mass_kg=140.0,
            athlete_mass_kg=80.0,
            athlete_height_m=1.75,
            anthropometry=anthro,
            camera_metadata=cam,
        )

        d = inp.to_dict()
        reconstructed = AnalysisInput.from_dict(d)
        self.assertEqual(reconstructed.athlete_id, "ath_test_01")
        self.assertEqual(reconstructed.barbell_mass_kg, 140.0)
        self.assertEqual(reconstructed.anthropometry.femur_length_m, 0.45)
        self.assertEqual(reconstructed.camera_metadata.view_type, CameraView.SAGITTAL_LEFT)

    def test_invalid_anthropometry(self) -> None:
        with self.assertRaises(ValueError):
            Anthropometry(
                femur_length_m=-0.10,
                tibia_length_m=0.40,
                torso_length_m=0.50,
                foot_length_m=0.25,
            )


class TestObservationsAndTimeSeries(unittest.TestCase):
    """Validation des observations et séries temporelles."""

    def test_raw_timeseries_monotonicity(self) -> None:
        f1 = FrameObservation(frame_index=0, timestamp_s=0.0)
        f2 = FrameObservation(frame_index=1, timestamp_s=0.0167)
        f3 = FrameObservation(frame_index=2, timestamp_s=0.0333)

        ts = RawTimeSeries(frames=[f1, f2, f3])
        self.assertTrue(ts.validate_monotonicity())
        self.assertEqual(len(ts), 3)
        self.assertAlmostEqual(ts.duration_s, 0.0333)

        # Inversion de timestamp (0.0100 < 0.0167)
        f_bad = FrameObservation(frame_index=3, timestamp_s=0.0100)
        ts_bad = RawTimeSeries(frames=[f1, f2, f_bad])
        self.assertFalse(ts_bad.validate_monotonicity())


class TestKinematicsAndPhaseSegmentation(unittest.TestCase):
    """Validation des états cinématiques et de la segmentation."""

    def test_filtered_frame_state_roundtrip(self) -> None:
        bar_x = KinematicState1D(
            position=0.05,
            velocity=0.01,
            acceleration=0.02,
            proof_status=ProofStatus.ESTIMATED,
        )
        bar_y = KinematicState1D(
            position=1.20,
            velocity=-0.35,
            acceleration=0.15,
            proof_status=ProofStatus.ESTIMATED,
        )
        knee_joint = JointAngleState(
            joint_type=JointType.KNEE,
            angle_deg=85.0,
            angular_velocity_deg_s=-40.0,
            angular_acceleration_deg_s2=12.0,
            proof_status=ProofStatus.ESTIMATED,
        )

        state = FilteredFrameState(
            frame_index=50,
            timestamp_s=0.833,
            scale_m_per_px=0.0025,
            barbell=KinematicPoint2D(x=bar_x, y=bar_y),
            joints={JointType.KNEE: knee_joint},
        )

        d = state.to_dict()
        reconstructed = FilteredFrameState.from_dict(d)
        self.assertEqual(reconstructed.frame_index, 50)
        self.assertAlmostEqual(reconstructed.barbell.y.velocity, -0.35)
        self.assertAlmostEqual(reconstructed.joints[JointType.KNEE].angle_deg, 85.0)

    def test_phase_segmentation(self) -> None:
        ev1 = PhaseEvent(
            phase=SquatPhase.DESCENT_START,
            timestamp_s=1.0,
            frame_index=60,
        )
        ev2 = PhaseEvent(
            phase=SquatPhase.BOTTOM_INFLECTION,
            timestamp_s=2.2,
            frame_index=132,
        )
        interval = PhaseInterval(
            phase=SquatPhase.ECCENTRIC,
            start_timestamp_s=1.0,
            end_timestamp_s=2.2,
            start_frame_index=60,
            end_frame_index=132,
        )
        self.assertAlmostEqual(interval.duration_s, 1.2)

        seg = SquatPhaseSegmentation(
            lift_id="lift_001",
            events=[ev1, ev2],
            intervals=[interval],
        )
        self.assertEqual(seg.get_event(SquatPhase.BOTTOM_INFLECTION), ev2)
        self.assertIsNone(seg.get_event(SquatPhase.LOCKOUT))


class TestAnalysisReportContract(unittest.TestCase):
    """Validation du rapport d'analyse final et de sa sérialisation JSON."""

    def test_analysis_report_json_serialization(self) -> None:
        metrics = SquatKinematicMetrics(
            bar_horizontal_drift_mm=MetricValue(
                name="bar_horizontal_drift_mm",
                value=32.5,
                unit="mm",
                uncertainty=3.0,
                proof_status=ProofStatus.ESTIMATED,
            ),
            mean_propulsive_velocity_mps=MetricValue(
                name="mean_propulsive_velocity_mps",
                value=0.45,
                unit="m/s",
                uncertainty=0.02,
                proof_status=ProofStatus.ESTIMATED,
            ),
            peak_concentric_velocity_mps=MetricValue(
                name="peak_concentric_velocity_mps",
                value=0.68,
                unit="m/s",
                uncertainty=0.03,
                proof_status=ProofStatus.ESTIMATED,
            ),
            depth_margin_mm=MetricValue(
                name="depth_margin_mm",
                value=22.0,
                unit="mm",
                uncertainty=4.0,
                proof_status=ProofStatus.ESTIMATED,
            ),
            is_depth_valid=True,
            eccentric_duration_s=MetricValue(
                name="eccentric_duration_s",
                value=1.35,
                unit="s",
                proof_status=ProofStatus.ESTIMATED,
            ),
            concentric_duration_s=MetricValue(
                name="concentric_duration_s",
                value=1.10,
                unit="s",
                proof_status=ProofStatus.ESTIMATED,
            ),
            total_rep_duration_s=MetricValue(
                name="total_rep_duration_s",
                value=2.45,
                unit="s",
                proof_status=ProofStatus.ESTIMATED,
            ),
        )

        segmentation = SquatPhaseSegmentation(
            lift_id="lift_demo",
            events=[
                PhaseEvent(
                    phase=SquatPhase.BOTTOM_INFLECTION,
                    timestamp_s=2.0,
                    frame_index=120,
                )
            ],
        )

        report = AnalysisReport(
            report_id="rep_test_123",
            lift_id="lift_demo",
            created_at_iso="2026-09-20T18:30:00Z",
            input_summary={"athlete": "John Doe", "load_kg": 180.0},
            metrics=metrics,
            segmentation=segmentation,
            warnings=[],
            artifacts={"annotated_video": "/tmp/out.mp4"},
        )

        # Test export JSON
        json_output = report.to_json()
        self.assertIn("rep_test_123", json_output)
        self.assertIn("bar_horizontal_drift_mm", json_output)

        # Test import JSON
        imported = AnalysisReport.from_json(json_output)
        self.assertEqual(imported.report_id, report.report_id)
        self.assertEqual(imported.lift_id, report.lift_id)
        self.assertTrue(imported.metrics.is_depth_valid)
        self.assertEqual(imported.metrics.bar_horizontal_drift_mm.value, 32.5)
        self.assertEqual(
            imported.metrics.bar_horizontal_drift_mm.proof_status,
            ProofStatus.ESTIMATED,
        )


if __name__ == "__main__":
    unittest.main()

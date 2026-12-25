"""Tests synthétiques du Jalon 2A : calibration, filtrage cinématique et phases."""

from __future__ import annotations

import math
import unittest

import numpy as np

from powerlifting_biomechanics.biomechanics.barbell_phases import (
    BarbellPhaseSegmenter,
    PhaseDetectionConfig,
)
from powerlifting_biomechanics.calibration.barbell_plane import BarbellPlaneCalibration
from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.observations import (
    BarbellObservation,
    FrameObservation,
    RawTimeSeries,
)
from powerlifting_biomechanics.domain.types import SquatPhase, TrackingStatus
from powerlifting_biomechanics.state_estimation.barbell_kinematics import (
    BarbellFilterConfig,
    BarbellKinematicsEstimator,
    summarize_sampling_rate,
)


def _build_synthetic_squat_series(
    fps: float = 30.0,
    with_sticking: bool = False,
    missing_indices: tuple[int, ...] = (),
    noise_px: float = 0.0,
) -> tuple[RawTimeSeries, BarbellPlaneCalibration]:
    """Construit une trajectoire synthétique de squat en pixels calibrés."""
    rng = np.random.default_rng(42)
    plate_px = 340.0
    origin_px = Point2D(500.0, 450.0)
    calib = BarbellPlaneCalibration(
        plate_diameter_px=plate_px,
        origin_px=origin_px,
        facing_sign=-1,
    )
    scale = calib.scale_m_per_px

    # Durée totale 4.5 s : setup [0, 0.8], descente [0.8, 2.3], montée [2.3, 3.7], lockout [3.7, 4.5]
    n_frames = int(round(4.5 * fps))
    t = np.arange(n_frames, dtype=float) / fps
    rom_m = 0.65

    y_m = np.zeros_like(t)
    x_m = np.zeros_like(t)
    for i, ti in enumerate(t):
        if ti < 0.8:
            y_m[i] = 0.0
            x_m[i] = 0.0
        elif ti < 2.3:
            # Descente lisse en cosinus de 0 à -rom_m
            u = (ti - 0.8) / 1.5
            y_m[i] = -0.5 * rom_m * (1.0 - math.cos(math.pi * u))
            x_m[i] = 0.04 * math.sin(math.pi * u)
        elif ti < 3.7:
            # Remontée de -rom_m à 0, avec ou sans creux de sticking region
            u = (ti - 2.3) / 1.4
            base = -0.5 * rom_m * (1.0 + math.cos(math.pi * u))
            if with_sticking:
                # Modulation dont la dérivée est négative à u=0.5 : crée 2 pics de vitesse et un creux central
                base += 0.06 * math.sin(2.0 * math.pi * u) * math.sin(math.pi * u)
            y_m[i] = base
            x_m[i] = 0.04 * math.sin(math.pi * u)
        else:
            y_m[i] = 0.0
            x_m[i] = 0.0

    frames: list[FrameObservation] = []
    for i in range(n_frames):
        if i in missing_indices:
            frames.append(
                FrameObservation(
                    frame_index=i,
                    timestamp_s=float(t[i]),
                    barbell=None,
                    quality_flags=["barbell_lost"],
                )
            )
            continue

        u_px = origin_px.x + calib.facing_sign * (x_m[i] / scale)
        v_px = origin_px.y - (y_m[i] / scale)
        if noise_px > 0.0:
            u_px += float(rng.normal(0.0, noise_px))
            v_px += float(rng.normal(0.0, noise_px))

        frames.append(
            FrameObservation(
                frame_index=i,
                timestamp_s=float(t[i]),
                barbell=BarbellObservation(
                    center_px=Point2D(u_px, v_px),
                    plate_diameter_px=plate_px,
                    confidence=1.0,
                    tracking_status=TrackingStatus.TRACKED,
                ),
            )
        )

    return RawTimeSeries(frames=frames), calib


class TestBarbellCalibration(unittest.TestCase):
    def test_pixel_to_world_and_uncertainty(self) -> None:
        calib = BarbellPlaneCalibration(
            plate_diameter_px=450.0,
            origin_px=Point2D(500.0, 400.0),
            facing_sign=-1,
            diameter_uncertainty_px=4.5,
            detection_uncertainty_px=2.0,
        )
        self.assertAlmostEqual(calib.scale_m_per_px, 0.001, places=6)
        self.assertAlmostEqual(calib.scale_uncertainty_m_per_px, 0.00001, places=8)

        # Déplacement de 100 px vers la gauche (-u => +X car facing_sign=-1)
        # et 600 px vers le bas (+v => -Y)
        world = calib.pixel_to_world(Point2D(400.0, 1000.0))
        self.assertAlmostEqual(world.x, 0.100, places=6)
        self.assertAlmostEqual(world.y, -0.600, places=6)

        ux, uy = calib.position_uncertainty_m(Point2D(400.0, 1000.0))
        self.assertGreater(uy, ux)
        self.assertAlmostEqual(ux, math.hypot(100.0 * 1e-5, 0.001 * 2.0), places=8)


class TestBarbellKinematicsAndPhases(unittest.TestCase):
    def test_summarize_sampling_rate(self) -> None:
        t = [i / 30.0 for i in range(60)]
        fs, jitter = summarize_sampling_rate(t)
        self.assertAlmostEqual(fs, 30.0, places=6)
        self.assertAlmostEqual(jitter, 0.0, places=9)

    def test_clean_rep_with_imputation_and_no_sticking(self) -> None:
        raw_series, calib = _build_synthetic_squat_series(
            fps=30.0,
            with_sticking=False,
            missing_indices=(40, 41, 80),
            noise_px=0.5,
        )
        estimator = BarbellKinematicsEstimator(BarbellFilterConfig(cutoff_hz=4.0))
        states = estimator.estimate(raw_series, calib)
        self.assertEqual(len(states), len(raw_series))

        segmenter = BarbellPhaseSegmenter(PhaseDetectionConfig())
        seg = segmenter.segment("synthetic_clean", states)
        metrics = segmenter.compute_metrics(states, seg)

        # Bottom attendu autour de t = 2.3 s
        ev_bottom = seg.get_event(SquatPhase.BOTTOM_INFLECTION)
        self.assertIsNotNone(ev_bottom)
        assert ev_bottom is not None
        self.assertAlmostEqual(ev_bottom.timestamp_s, 2.3, delta=0.1)

        # ROM attendu ~ 0.65 m, durée totale ~ 2.9 s, pas de sticking region
        self.assertAlmostEqual(metrics.bar_vertical_rom_m.value, 0.65, delta=0.03)
        self.assertAlmostEqual(metrics.total_rep_duration_s.value, 2.9, delta=0.25)
        self.assertIsNone(metrics.sticking_min_velocity_mps)
        self.assertIsNone(metrics.sticking_duration_s)

        # Sérialisation JSON complète
        serialized = metrics.to_dict()
        self.assertIn("bar_vertical_rom_m", serialized)
        self.assertIsNone(serialized["sticking_min_velocity_mps"])

    def test_heavy_rep_detects_sticking_region(self) -> None:
        raw_series, calib = _build_synthetic_squat_series(
            fps=30.0,
            with_sticking=True,
            noise_px=0.0,
        )
        estimator = BarbellKinematicsEstimator(BarbellFilterConfig(cutoff_hz=5.0))
        states = estimator.estimate(raw_series, calib)

        segmenter = BarbellPhaseSegmenter(PhaseDetectionConfig())
        seg = segmenter.segment("synthetic_sticking", states)
        metrics = segmenter.compute_metrics(states, seg)

        self.assertIsNotNone(seg.get_event(SquatPhase.STICKING_REGION))
        self.assertIsNotNone(seg.get_interval(SquatPhase.STICKING_REGION))
        self.assertIsNotNone(metrics.sticking_min_velocity_mps)
        self.assertIsNotNone(metrics.sticking_duration_s)
        assert metrics.sticking_min_velocity_mps is not None
        self.assertLess(
            metrics.sticking_min_velocity_mps.value,
            metrics.peak_concentric_velocity_mps.value,
        )


if __name__ == "__main__":
    unittest.main()

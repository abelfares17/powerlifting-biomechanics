"""Segmentation des phases du squat et métriques cinématiques de la barre."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Dict, Optional, Sequence

import numpy as np
from scipy.signal import find_peaks

from powerlifting_biomechanics.domain.kinematics import FilteredFrameState
from powerlifting_biomechanics.domain.metrics import MetricValue
from powerlifting_biomechanics.domain.phases import (
    PhaseEvent,
    PhaseInterval,
    SquatPhaseSegmentation,
)
from powerlifting_biomechanics.domain.types import ProofStatus, SquatPhase


@dataclass(frozen=True)
class PhaseDetectionConfig:
    """Seuils déterministes pour segmenter une répétition depuis la barre seule.

    Attributes:
        descent_velocity_threshold_mps: Seuil de vitesse verticale (négative)
            déclenchant l'amorce de descente (ex: -0.05 m/s).
        stillness_velocity_threshold_mps: Seuil ``|V_Y|`` définissant une barre
            immobile au setup et au lockout (ex: 0.03 m/s).
        min_descent_consecutive_frames: Nombre minimal de frames consécutives
            sous ``descent_velocity_threshold_mps`` pour confirmer la descente.
        min_lockout_consecutive_frames: Nombre minimal de frames consécutives
            quasi immobiles après la remontée pour confirmer le lockout.
        min_bar_displacement_m: Amplitude verticale minimale (m) pour valider
            qu'une vraie répétition a bien eu lieu (ex: 0.25 m).
        propulsive_accel_threshold_mps2: Seuil d'accélération verticale
            définissant la phase propulsive pour la MPV (par défaut ``-9.81``
            m/s², ou ``0.0`` pour la convention strictement accélératrice).
        sticking_peak_prominence_mps: Proéminence minimale (m/s) pour
            distinguer deux pics de vitesse concentrique lors de la détection
            d'une sticking region.
    """

    descent_velocity_threshold_mps: float = -0.05
    stillness_velocity_threshold_mps: float = 0.03
    min_descent_consecutive_frames: int = 3
    min_lockout_consecutive_frames: int = 3
    min_bar_displacement_m: float = 0.25
    propulsive_accel_threshold_mps2: float = -9.81
    sticking_peak_prominence_mps: float = 0.02


@dataclass(frozen=True)
class BarbellRepMetrics:
    """Métriques cinématiques du Jalon 2A (barre seule, sans squelette).

    Contrairement à ``SquatKinematicMetrics`` (qui exige aussi les angles et
    la profondeur), cette structure ne porte que les grandeurs réellement
    identifiables depuis la trajectoire de la barre.
    """

    bar_vertical_rom_m: MetricValue
    bar_horizontal_drift_mm: MetricValue
    mean_concentric_velocity_mps: MetricValue
    mean_propulsive_velocity_mps: MetricValue
    peak_concentric_velocity_mps: MetricValue
    eccentric_duration_s: MetricValue
    concentric_duration_s: MetricValue
    total_rep_duration_s: MetricValue
    sticking_min_velocity_mps: Optional[MetricValue] = None
    sticking_duration_s: Optional[MetricValue] = None

    def to_dict(self) -> Dict[str, Any]:
        """Sérialise les métriques en dictionnaire compatible JSON."""
        return {
            "bar_vertical_rom_m": self.bar_vertical_rom_m.to_dict(),
            "bar_horizontal_drift_mm": self.bar_horizontal_drift_mm.to_dict(),
            "mean_concentric_velocity_mps": self.mean_concentric_velocity_mps.to_dict(),
            "mean_propulsive_velocity_mps": self.mean_propulsive_velocity_mps.to_dict(),
            "peak_concentric_velocity_mps": self.peak_concentric_velocity_mps.to_dict(),
            "eccentric_duration_s": self.eccentric_duration_s.to_dict(),
            "concentric_duration_s": self.concentric_duration_s.to_dict(),
            "total_rep_duration_s": self.total_rep_duration_s.to_dict(),
            "sticking_min_velocity_mps": (
                self.sticking_min_velocity_mps.to_dict()
                if self.sticking_min_velocity_mps is not None
                else None
            ),
            "sticking_duration_s": (
                self.sticking_duration_s.to_dict()
                if self.sticking_duration_s is not None
                else None
            ),
        }


class BarbellPhaseSegmenter:
    """Segmente une répétition en phases et calcule les métriques de barre."""

    def __init__(self, config: PhaseDetectionConfig | None = None) -> None:
        self.config = config or PhaseDetectionConfig()

    @staticmethod
    def _extract_arrays(
        states: Sequence[FilteredFrameState],
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        if len(states) < 3:
            raise ValueError("Il faut au moins 3 états filtrés pour segmenter une répétition.")
        t = np.array([s.timestamp_s for s in states], dtype=float)
        x = np.array([s.barbell.x.position for s in states], dtype=float)
        y = np.array([s.barbell.y.position for s in states], dtype=float)
        vy = np.array([s.barbell.y.velocity for s in states], dtype=float)
        ay = np.array([s.barbell.y.acceleration for s in states], dtype=float)
        return t, x, y, vy, ay

    def segment(
        self,
        lift_id: str,
        states: Sequence[FilteredFrameState],
    ) -> SquatPhaseSegmentation:
        """Détecte les événements et intervalles de phase depuis ``states``."""
        _, _, y, vy, _ = self._extract_arrays(states)
        n = len(states)

        # 1. Point bas (bottom)
        i_bottom = int(np.argmin(y))
        if i_bottom == 0 or i_bottom == n - 1:
            raise ValueError("Le point bas ne peut pas se situer sur la première ou la dernière frame.")
        if float(np.max(y) - y[i_bottom]) < self.config.min_bar_displacement_m:
            raise ValueError(
                f"Amplitude verticale insuffisante ({float(np.max(y) - y[i_bottom]):.3f} m "
                f"< {self.config.min_bar_displacement_m:.3f} m)."
            )

        # 2. Amorce de descente en reculant depuis i_bottom
        k = i_bottom - 1
        while k > 0 and vy[k] >= self.config.descent_velocity_threshold_mps:
            k -= 1
        while k > 0 and vy[k] < self.config.descent_velocity_threshold_mps:
            k -= 1
        i_descent = k + 1 if vy[k] >= self.config.descent_velocity_threshold_mps else k
        if (i_bottom - i_descent) < self.config.min_descent_consecutive_frames:
            raise ValueError("Impossible de détecter une phase de descente continue avant le bottom.")

        # 3. Verrouillage (lockout) après i_bottom
        rom_descent = float(y[i_descent] - y[i_bottom])
        y_target = float(y[i_bottom]) + 0.90 * rom_descent
        i_lockout: Optional[int] = None
        for idx in range(i_bottom + 1, n):
            if y[idx] >= y_target and vy[idx] <= self.config.stillness_velocity_threshold_mps:
                i_lockout = idx
                break
        if i_lockout is None:
            i_lockout = i_bottom + int(np.argmax(y[i_bottom:]))
        if i_lockout <= i_bottom:
            raise ValueError("Impossible de détecter le lockout après le bottom.")

        def make_event(phase: SquatPhase, idx: int, description: str = "") -> PhaseEvent:
            return PhaseEvent(
                phase=phase,
                timestamp_s=states[idx].timestamp_s,
                frame_index=states[idx].frame_index,
                description=description,
            )

        def make_interval(phase: SquatPhase, i0: int, i1: int) -> PhaseInterval:
            return PhaseInterval(
                phase=phase,
                start_timestamp_s=states[i0].timestamp_s,
                end_timestamp_s=states[i1].timestamp_s,
                start_frame_index=states[i0].frame_index,
                end_frame_index=states[i1].frame_index,
            )

        events: list[PhaseEvent] = [
            make_event(SquatPhase.DESCENT_START, i_descent, "Amorce de la descente"),
            make_event(SquatPhase.BOTTOM_INFLECTION, i_bottom, "Point bas de la barre"),
        ]
        intervals: list[PhaseInterval] = []
        if i_descent > 0:
            intervals.append(make_interval(SquatPhase.SETUP, 0, i_descent))
        intervals.append(make_interval(SquatPhase.ECCENTRIC, i_descent, i_bottom))

        # 4. Sticking region éventuelle sur [i_bottom, i_lockout]
        vy_conc = vy[i_bottom : i_lockout + 1]
        peaks, _ = find_peaks(vy_conc, prominence=self.config.sticking_peak_prominence_mps)
        if len(peaks) >= 2:
            p1, p2 = int(peaks[0]), int(peaks[1])
            p_min = p1 + int(np.argmin(vy_conc[p1 : p2 + 1]))
            if vy_conc[p_min] < vy_conc[p1] and vy_conc[p_min] < vy_conc[p2]:
                i_vmax1 = i_bottom + p1
                i_vmin = i_bottom + p_min
                events.append(
                    make_event(
                        SquatPhase.STICKING_REGION,
                        i_vmin,
                        "Minimum local de vitesse concentrique (sticking point)",
                    )
                )
                intervals.append(make_interval(SquatPhase.CONCENTRIC_INITIAL, i_bottom, i_vmax1))
                intervals.append(make_interval(SquatPhase.STICKING_REGION, i_vmax1, i_vmin))
                intervals.append(make_interval(SquatPhase.CONCENTRIC_FINAL, i_vmin, i_lockout))
            else:
                intervals.append(make_interval(SquatPhase.CONCENTRIC_INITIAL, i_bottom, i_lockout))
        else:
            intervals.append(make_interval(SquatPhase.CONCENTRIC_INITIAL, i_bottom, i_lockout))

        events.append(make_event(SquatPhase.LOCKOUT, i_lockout, "Verrouillage final"))
        if i_lockout < n - 1:
            intervals.append(make_interval(SquatPhase.LOCKOUT, i_lockout, n - 1))

        return SquatPhaseSegmentation(
            lift_id=lift_id,
            events=events,
            intervals=intervals,
        )

    def compute_metrics(
        self,
        states: Sequence[FilteredFrameState],
        segmentation: SquatPhaseSegmentation,
    ) -> BarbellRepMetrics:
        """Calcule les métriques cinématiques de la barre sur la répétition."""
        t, x, y, vy, ay = self._extract_arrays(states)
        idx_by_frame = {s.frame_index: i for i, s in enumerate(states)}

        ev_descent = segmentation.get_event(SquatPhase.DESCENT_START)
        ev_bottom = segmentation.get_event(SquatPhase.BOTTOM_INFLECTION)
        ev_lockout = segmentation.get_event(SquatPhase.LOCKOUT)
        if ev_descent is None or ev_bottom is None or ev_lockout is None:
            raise ValueError(
                "Segmentation incomplète : DESCENT_START, BOTTOM_INFLECTION et LOCKOUT sont requis."
            )

        i_descent = idx_by_frame[ev_descent.frame_index]
        i_bottom = idx_by_frame[ev_bottom.frame_index]
        i_lockout = idx_by_frame[ev_lockout.frame_index]

        dt = float(np.median(np.diff(t)))

        # Amplitude verticale
        rom_y = float(y[i_descent] - y[i_bottom])
        u_rom_y = math.hypot(
            states[i_descent].barbell.y.uncertainty_position,
            states[i_bottom].barbell.y.uncertainty_position,
        )

        # Dérive horizontale sur la fenêtre active [i_descent, i_lockout]
        x_rep = x[i_descent : i_lockout + 1]
        i_xmin = i_descent + int(np.argmin(x_rep))
        i_xmax = i_descent + int(np.argmax(x_rep))
        drift_x_mm = 1000.0 * float(x[i_xmax] - x[i_xmin])
        u_drift_x_mm = 1000.0 * math.hypot(
            states[i_xmax].barbell.x.uncertainty_position,
            states[i_xmin].barbell.x.uncertainty_position,
        )

        # Vitesses concentriques sur [i_bottom, i_lockout]
        vy_conc = vy[i_bottom : i_lockout + 1]
        ay_conc = ay[i_bottom : i_lockout + 1]
        uv_conc = np.array(
            [states[k].barbell.y.uncertainty_velocity for k in range(i_bottom, i_lockout + 1)],
            dtype=float,
        )

        mcv = float(np.mean(vy_conc))
        u_mcv = float(np.mean(uv_conc))

        prop_mask = (vy_conc > 0.0) & (ay_conc >= self.config.propulsive_accel_threshold_mps2)
        if np.any(prop_mask):
            mpv = float(np.mean(vy_conc[prop_mask]))
            u_mpv = float(np.mean(uv_conc[prop_mask]))
        else:
            mpv = mcv
            u_mpv = u_mcv

        i_peak_local = int(np.argmax(vy_conc))
        v_peak = float(vy_conc[i_peak_local])
        u_v_peak = float(uv_conc[i_peak_local])

        # Durées
        t_ecc = float(t[i_bottom] - t[i_descent])
        t_conc = float(t[i_lockout] - t[i_bottom])
        t_tot = t_ecc + t_conc

        # Sticking region éventuelle
        sticking_min_metric: Optional[MetricValue] = None
        sticking_dur_metric: Optional[MetricValue] = None
        sticking_it = segmentation.get_interval(SquatPhase.STICKING_REGION)
        if sticking_it is not None:
            i_s0 = idx_by_frame[sticking_it.start_frame_index]
            i_s1 = idx_by_frame[sticking_it.end_frame_index]
            vy_stick = vy[i_s0 : i_s1 + 1]
            i_smin = i_s0 + int(np.argmin(vy_stick))
            sticking_min_metric = MetricValue(
                name="sticking_min_velocity_mps",
                value=float(vy[i_smin]),
                unit="m/s",
                uncertainty=float(states[i_smin].barbell.y.uncertainty_velocity),
                proof_status=ProofStatus.ESTIMATED,
                description="Vitesse verticale minimale dans la sticking region",
            )
            sticking_dur_metric = MetricValue(
                name="sticking_duration_s",
                value=float(sticking_it.duration_s),
                unit="s",
                uncertainty=dt,
                proof_status=ProofStatus.ESTIMATED,
                description="Durée de la zone de ralentissement (sticking region)",
            )

        return BarbellRepMetrics(
            bar_vertical_rom_m=MetricValue(
                name="bar_vertical_rom_m",
                value=rom_y,
                unit="m",
                uncertainty=u_rom_y,
                proof_status=ProofStatus.ESTIMATED,
                description="Amplitude verticale de la barre (début descente -> bottom)",
            ),
            bar_horizontal_drift_mm=MetricValue(
                name="bar_horizontal_drift_mm",
                value=drift_x_mm,
                unit="mm",
                uncertainty=u_drift_x_mm,
                proof_status=ProofStatus.ESTIMATED,
                description="Amplitude horizontale projetée de la barre sur la répétition",
            ),
            mean_concentric_velocity_mps=MetricValue(
                name="mean_concentric_velocity_mps",
                value=mcv,
                unit="m/s",
                uncertainty=u_mcv,
                proof_status=ProofStatus.ESTIMATED,
                description="Vitesse verticale moyenne sur la phase concentrique",
            ),
            mean_propulsive_velocity_mps=MetricValue(
                name="mean_propulsive_velocity_mps",
                value=mpv,
                unit="m/s",
                uncertainty=u_mpv,
                proof_status=ProofStatus.ESTIMATED,
                description="Vitesse verticale moyenne sur la phase propulsive",
            ),
            peak_concentric_velocity_mps=MetricValue(
                name="peak_concentric_velocity_mps",
                value=v_peak,
                unit="m/s",
                uncertainty=u_v_peak,
                proof_status=ProofStatus.ESTIMATED,
                description="Pic de vitesse verticale pendant la remontée",
            ),
            eccentric_duration_s=MetricValue(
                name="eccentric_duration_s",
                value=t_ecc,
                unit="s",
                uncertainty=dt,
                proof_status=ProofStatus.ESTIMATED,
                description="Durée de la phase excentrique",
            ),
            concentric_duration_s=MetricValue(
                name="concentric_duration_s",
                value=t_conc,
                unit="s",
                uncertainty=dt,
                proof_status=ProofStatus.ESTIMATED,
                description="Durée de la phase concentrique",
            ),
            total_rep_duration_s=MetricValue(
                name="total_rep_duration_s",
                value=t_tot,
                unit="s",
                uncertainty=math.sqrt(2.0) * dt,
                proof_status=ProofStatus.ESTIMATED,
                description="Durée totale de la répétition (descente + montée)",
            ),
            sticking_min_velocity_mps=sticking_min_metric,
            sticking_duration_s=sticking_dur_metric,
        )

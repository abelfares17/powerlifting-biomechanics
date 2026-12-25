"""Filtrage temporel et estimation cinématique (position, vitesse, accélération) de la barre."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
import math
from scipy.interpolate import CubicSpline
from scipy.signal import butter, filtfilt

from powerlifting_biomechanics.calibration.barbell_plane import BarbellPlaneCalibration
from powerlifting_biomechanics.domain.kinematics import (
    FilteredFrameState,
    KinematicPoint2D,
    KinematicState1D
)
from powerlifting_biomechanics.domain.types import ProofStatus, TrackingStatus
from powerlifting_biomechanics.domain.observations import RawTimeSeries

@dataclass(frozen=True)
class BarbellFilterConfig:
    """Paramètres du filtrage passe-bas de la trajectoire de barre.

    Attributes:
        cutoff_hz: Fréquence de coupure du filtre passe-bas de Butterworth (Hz).
            À 30 ips, une valeur entre 3.0 et 5.0 Hz est recommandée (le spectre
            du mouvement volontaire est essentiellement sous 3 Hz).
        filter_order: Ordre du filtre de Butterworth (ordre 4 standard ;
            ``filtfilt`` applique un passage aller-retour à phase nulle).
        min_confidence: Seuil sous lequel une observation est considérée
            invalide et imputée par interpolation.
        max_consecutive_missing_frames: Nombre maximal de frames perdues
            consécutives autorisées pour l'interpolation. Au-delà, lever une
            ``ValueError`` (vidéo rejetée / non fiable).
    """

    cutoff_hz: float = 4.0
    filter_order: int = 4
    min_confidence: float = 0.4
    max_consecutive_missing_frames: int = 5

    def __post_init__(self) -> None:
        if self.cutoff_hz <= 0:
            raise ValueError("cutoff_hz doit être strictement positif.")
        if self.filter_order < 1:
            raise ValueError("filter_order doit être >= 1.")
        if not (0.0 <= self.min_confidence <= 1.0):
            raise ValueError("min_confidence doit être dans [0, 1].")
        if self.max_consecutive_missing_frames < 0:
            raise ValueError("max_consecutive_missing_frames ne peut pas être négatif.")


class BarbellKinematicsEstimator:
    """Transforme une ``RawTimeSeries`` brute en série ``FilteredFrameState``."""

    def __init__(self, config: BarbellFilterConfig | None = None) -> None:
        self.config = config or BarbellFilterConfig()

    def interpolate_missing(
        self,
        timestamps_s: np.ndarray,
        values: np.ndarray,
        valid_mask: np.ndarray,
    ) -> np.ndarray:
        """Impute les échantillons invalides par spline cubique sans extrapolation aux bords.

        Les lacunes internes (entre la première et la dernière observation valide)
        sont interpolées par ``CubicSpline`` si leur longueur ne dépasse pas
        ``max_consecutive_missing_frames``. Les frames manquantes aux extrémités
        (ex. fin de vidéo après rerack) sont maintenues constantes à la dernière
        observation valide afin d'éviter toute divergence cubique.
        """
        valid_mask = np.asarray(valid_mask, dtype=bool)
        if np.all(valid_mask):
            return values.astype(float, copy=True)

        valid_indices = np.flatnonzero(valid_mask)
        if len(valid_indices) < 2:
            raise ValueError("Pas assez de frames valides pour interpoler la trajectoire.")

        first_valid = int(valid_indices[0])
        last_valid = int(valid_indices[-1])

        # Vérifie le plus long bloc consécutif de False strictement interne
        longest_chain = 0
        current_chain = 0
        for b in valid_mask[first_valid : last_valid + 1]:
            if not b:
                current_chain += 1
                if current_chain > longest_chain:
                    longest_chain = current_chain
            else:
                current_chain = 0
        if longest_chain > self.config.max_consecutive_missing_frames:
            raise ValueError(
                f"Trop de frames consécutives manquantes ({longest_chain} > "
                f"{self.config.max_consecutive_missing_frames})."
            )

        result = np.empty(len(values), dtype=float)
        spline = CubicSpline(timestamps_s[valid_indices], values[valid_indices])
        result[first_valid : last_valid + 1] = spline(timestamps_s[first_valid : last_valid + 1])
        if first_valid > 0:
            result[:first_valid] = float(values[first_valid])
        if last_valid < len(values) - 1:
            result[last_valid + 1 :] = float(values[last_valid])
        return result

    def lowpass_filter(
        self,
        values: np.ndarray,
        sampling_rate_hz: float,
    ) -> np.ndarray:
        """Applique un filtre de Butterworth passe-bas à phase nulle (``filtfilt``).

        Formule attendue :
            - Fréquence de Nyquist : ``f_nyq = 0.5 * sampling_rate_hz``
            - Vérifier ``0 < cutoff_hz < f_nyq``
            - ``b, a = scipy.signal.butter(filter_order, cutoff_hz / f_nyq, btype="low")``
            - ``filtered = scipy.signal.filtfilt(b, a, values)``
        """
        f_nyq = 0.5 * sampling_rate_hz
        if not (0 < self.config.cutoff_hz < f_nyq):
            raise ValueError("Sampling rate invalide")
        b, a = butter(self.config.filter_order, self.config.cutoff_hz / f_nyq, btype="low")
        return np.asarray(filtfilt(b, a, values), dtype=float)

    def differentiate(
        self,
        timestamps_s: np.ndarray,
        positions_m: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Calcule vitesse (m/s) et accélération (m/s²) à partir des positions filtrées.

        Utiliser ``np.gradient(positions_m, timestamps_s, edge_order=2)`` pour
        gérer nativement les intervalles de temps non strictement uniformes.
        """
        vel = np.gradient(positions_m, timestamps_s, edge_order=2)
        acc = np.gradient(vel, timestamps_s, edge_order=2)
        return (vel, acc)

    def estimate(
        self,
        raw_series: RawTimeSeries,
        calibration: BarbellPlaneCalibration,
    ) -> list[FilteredFrameState]:
        """Exécute la chaîne complète : calibration -> imputation -> filtrage -> dérivation.

        Returns:
            Liste ordonnée de ``FilteredFrameState`` (un par frame), contenant
            pour chaque frame ``barbell: KinematicPoint2D`` avec positions,
            vitesses, accélérations et incertitudes propagées.
        """
        if not raw_series.validate_monotonicity():
            raise ValueError("Raw serie invalide")
        timestamps_list = []
        raw_x_list = []
        raw_y_list = []
        ux_list = []
        uy_list = []
        valid_list = []
        fallback_u = calibration.scale_m_per_px * calibration.detection_uncertainty_px
        for f in raw_series.frames:
            timestamps_list.append(f.timestamp_s)
            # Validation de la frame
            is_valid = (
                f.barbell is not None
                and f.barbell.tracking_status == TrackingStatus.TRACKED
                and f.barbell.confidence >= self.config.min_confidence
            )
            valid_list.append(is_valid)
            if is_valid:
                pt = calibration.pixel_to_world(f.barbell.center_px)
                ux, uy = calibration.position_uncertainty_m(f.barbell.center_px)
                ux_list.append(ux)
                uy_list.append(uy)
                raw_x_list.append(pt.x)
                raw_y_list.append(pt.y)
            else:
                ux_list.append(fallback_u)
                uy_list.append(fallback_u)
                raw_x_list.append(np.nan)
                raw_y_list.append(np.nan)

        timestamps_s = np.asarray(timestamps_list, dtype=float)
        raw_x = np.asarray(raw_x_list, dtype=float)
        raw_y = np.asarray(raw_y_list, dtype=float)
        ux_pos = np.asarray(ux_list, dtype=float)
        uy_pos = np.asarray(uy_list, dtype=float)
        valid_mask = np.asarray(valid_list, dtype=bool)        
            
        fs_hz, _ = summarize_sampling_rate(timestamps_s)
        dt = 1.0 / fs_hz
        x_imp = self.interpolate_missing(timestamps_s, raw_x, valid_mask)
        y_imp = self.interpolate_missing(timestamps_s, raw_y, valid_mask)
        x_filt = self.lowpass_filter(x_imp, fs_hz)
        y_filt = self.lowpass_filter(y_imp, fs_hz)
        vx, ax = self.differentiate(timestamps_s, x_filt)
        vy, ay = self.differentiate(timestamps_s, y_filt)

        states = []
        inv_sqrt2_dt = 1.0 / (math.sqrt(2.0) * dt)
        sqrt6_dt2 = math.sqrt(6.0) / (dt ** 2)

        for k,frame in enumerate(raw_series.frames):
            state_x = KinematicState1D(
                position=x_filt[k],
                velocity=vx[k],
                acceleration=ax[k],
                uncertainty_position=float(ux_pos[k]),
                uncertainty_velocity=float(ux_pos[k]*inv_sqrt2_dt),
                uncertainty_acceleration=float(ux_pos[k]*sqrt6_dt2),
                proof_status=ProofStatus.ESTIMATED
            )
            state_y = KinematicState1D(
                position=y_filt[k],
                velocity=vy[k],
                acceleration=ay[k],
                uncertainty_position=float(uy_pos[k]),
                uncertainty_velocity=float(uy_pos[k]*inv_sqrt2_dt),
                uncertainty_acceleration=float(uy_pos[k]*sqrt6_dt2),
                proof_status=ProofStatus.ESTIMATED
            )
            states.append(
                FilteredFrameState(
                    frame_index=frame.frame_index,
                    timestamp_s=frame.timestamp_s,
                    scale_m_per_px=calibration.scale_m_per_px,
                    barbell=KinematicPoint2D(state_x,state_y),
                )
            )

        return states

def summarize_sampling_rate(timestamps_s: Sequence[float]) -> tuple[float, float]:
    """Retourne ``(fs_median_hz, max_dt_jitter_s)`` pour diagnostiquer le VFR."""
    t = np.asarray(timestamps_s, dtype = float)
    if len(t) < 2:
        raise ValueError(f"Taille de timestamp_s trop faible : {len(timestamps_s)}")
    dts = np.diff(t)
    median_dt = float(np.median(dts))
    fs_median_hz = 1.0 / median_dt
    max_dt_jitter_s = float(np.max(np.abs(dts - median_dt)))
    return (fs_median_hz, max_dt_jitter_s)

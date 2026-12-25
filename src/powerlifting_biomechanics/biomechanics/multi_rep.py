"""Segmentation automatique multi-répétitions d'une série complète de squat."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Sequence

import numpy as np
from scipy.signal import find_peaks

from powerlifting_biomechanics.biomechanics.barbell_phases import (
    BarbellPhaseSegmenter,
    BarbellRepMetrics,
    PhaseDetectionConfig,
)
from powerlifting_biomechanics.domain.kinematics import FilteredFrameState
from powerlifting_biomechanics.domain.phases import SquatPhaseSegmentation
from powerlifting_biomechanics.state_estimation.barbell_kinematics import (
    summarize_sampling_rate,
)


@dataclass(frozen=True)
class MultiRepConfig:
    """Paramètres de détection des répétitions dans une série complète.

    Attributes:
        min_rep_rom_m: Proéminence verticale minimale (m) d'une vallée pour
            être reconnue comme une répétition de squat.
        min_rep_separation_s: Durée minimale (s) entre deux points bas
            consécutifs.
        phase_config: Configuration transmise au ``BarbellPhaseSegmenter``
            sur chaque fenêtre de répétition.
    """

    min_rep_rom_m: float = 0.30
    min_rep_separation_s: float = 1.4
    phase_config: PhaseDetectionConfig = PhaseDetectionConfig()


@dataclass(frozen=True)
class DetectedRepWindow:
    """Résultat de segmentation d'une répétition isolée dans une série."""

    rep_number: int
    window_start_idx: int
    window_end_idx: int
    segmentation: SquatPhaseSegmentation
    barbell_metrics: BarbellRepMetrics

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rep_number": self.rep_number,
            "window_start_idx": self.window_start_idx,
            "window_end_idx": self.window_end_idx,
            "segmentation": self.segmentation.to_dict(),
            "barbell_metrics": self.barbell_metrics.to_dict(),
        }


@dataclass(frozen=True)
class SetBarbellSummary:
    """Synthèse intra-série (fatigue / perte de vitesse Rep 1 -> Rep N)."""

    set_id: str
    rep_count: int
    reps: tuple[DetectedRepWindow, ...]
    velocity_loss_pct: float
    mean_rom_m: float
    rom_std_m: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "set_id": self.set_id,
            "rep_count": self.rep_count,
            "velocity_loss_pct": self.velocity_loss_pct,
            "mean_rom_m": self.mean_rom_m,
            "rom_std_m": self.rom_std_m,
            "reps": [r.to_dict() for r in self.reps],
        }


class BarbellMultiRepSegmenter:
    """Découpe automatiquement une série complète (1 à N reps) depuis ``Y_bar(t)``."""

    def __init__(self, config: MultiRepConfig | None = None) -> None:
        self.config = config or MultiRepConfig()

    def segment_set(
        self,
        set_id: str,
        states: Sequence[FilteredFrameState],
    ) -> SetBarbellSummary:
        """Détecte toutes les vallées de squat et segmente chaque répétition."""
        if len(states) < 10:
            raise ValueError("Série trop courte pour détecter des répétitions.")

        t = np.array([s.timestamp_s for s in states], dtype=float)
        y = np.array([s.barbell.y.position for s in states], dtype=float)
        vy = np.array([s.barbell.y.velocity for s in states], dtype=float)
        fs_hz, _ = summarize_sampling_rate(t)
        min_dist_frames = max(5, int(round(self.config.min_rep_separation_s * fs_hz)))

        # Les points bas du squat sont des maxima de -y
        bottoms, _ = find_peaks(
            -y,
            prominence=self.config.min_rep_rom_m,
            distance=min_dist_frames,
        )
        if len(bottoms) == 0:
            raise ValueError("Aucune répétition détectée sur la trajectoire verticale de la barre.")

        # Délimite les frontières entre répétitions par le sommet maximal entre 2 bottoms
        boundaries: list[int] = [0]
        for b_prev, b_next in zip(bottoms[:-1], bottoms[1:]):
            peak_between = int(b_prev) + int(np.argmax(y[int(b_prev) : int(b_next) + 1]))
            boundaries.append(peak_between)

        # Pour la dernière répétition, tronque juste après le lockout afin d'exclure le rerack / la marche
        last_bottom = int(bottoms[-1])
        last_start = boundaries[-1]
        pre_last_peak = float(np.max(y[last_start : last_bottom + 1]))
        expected_rom = max(self.config.min_rep_rom_m, pre_last_peak - float(y[last_bottom]))
        recovery_y = float(y[last_bottom]) + 0.85 * expected_rom
        still_v = self.config.phase_config.stillness_velocity_threshold_mps

        lockout_idx = len(states) - 1
        reached_top = False
        top_peak_y = float(y[last_bottom])
        for k in range(last_bottom + 1, len(states)):
            if y[k] >= recovery_y:
                reached_top = True
            if reached_top:
                if y[k] > top_peak_y:
                    top_peak_y = float(y[k])
                # Arrêt dès stabilisation au lockout ou début de redescente (rerack)
                if vy[k] <= still_v or (top_peak_y - float(y[k])) >= 0.06:
                    lockout_idx = k
                    break

        # Petite marge post-lockout (~0.35 s) sans dépasser un éventuel rerack
        pad_frames = max(3, int(round(0.35 * fs_hz)))
        last_end = min(len(states) - 1, lockout_idx + pad_frames)
        for k in range(lockout_idx + 1, last_end + 1):
            if (top_peak_y - float(y[k])) >= 0.08:
                last_end = max(lockout_idx, k - 1)
                break
        if last_end <= last_bottom + 1:
            last_end = min(len(states) - 1, last_bottom + 2)
        boundaries.append(last_end)

        single_segmenter = BarbellPhaseSegmenter(config=self.config.phase_config)
        detected_reps: list[DetectedRepWindow] = []

        for rep_idx in range(len(bottoms)):
            b_idx = int(bottoms[rep_idx])
            w_start = boundaries[rep_idx]
            w_end = boundaries[rep_idx + 1]
            # Garantit que le point bas détecté reste bien le minimum intérieur de la fenêtre
            while w_start < b_idx - 1 and y[w_start] <= y[b_idx]:
                w_start += 1
            while w_end > b_idx + 1 and y[w_end] <= y[b_idx]:
                w_end -= 1
            sub_states = states[w_start : w_end + 1]
            rep_lift_id = f"{set_id}_rep{rep_idx + 1}"
            seg = single_segmenter.segment(rep_lift_id, sub_states)
            metrics = single_segmenter.compute_metrics(sub_states, seg)
            detected_reps.append(
                DetectedRepWindow(
                    rep_number=rep_idx + 1,
                    window_start_idx=w_start,
                    window_end_idx=w_end,
                    segmentation=seg,
                    barbell_metrics=metrics,
                )
            )

        mcvs = [r.barbell_metrics.mean_concentric_velocity_mps.value for r in detected_reps]
        roms = [r.barbell_metrics.bar_vertical_rom_m.value for r in detected_reps]
        vel_loss_pct = (
            100.0 * (mcvs[0] - mcvs[-1]) / mcvs[0]
            if len(mcvs) >= 2 and mcvs[0] > 1e-6
            else 0.0
        )

        return SetBarbellSummary(
            set_id=set_id,
            rep_count=len(detected_reps),
            reps=tuple(detected_reps),
            velocity_loss_pct=float(vel_loss_pct),
            mean_rom_m=float(np.mean(roms)),
            rom_std_m=float(np.std(roms)),
        )

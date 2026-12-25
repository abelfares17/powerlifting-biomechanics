"""Détection automatique du membre inférieur (ankle, knee, hip) par YOLO-Pose."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Optional, Sequence

import numpy as np
from scipy.signal import butter, filtfilt, medfilt

from powerlifting_biomechanics.domain.geometry import Point2D
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.observations import RawTimeSeries
from powerlifting_biomechanics.pose.lower_body import LowerBodyFrameObservation
from powerlifting_biomechanics.state_estimation.barbell_kinematics import (
    summarize_sampling_rate,
)
from powerlifting_biomechanics.video.reader import VideoFrame


# Indices COCO-17 keypoints utilisés par YOLO-Pose
COCO_LEFT_SHOULDER = 5
COCO_RIGHT_SHOULDER = 6
COCO_LEFT_HIP = 11
COCO_RIGHT_HIP = 12
COCO_LEFT_KNEE = 13
COCO_RIGHT_KNEE = 14
COCO_LEFT_ANKLE = 15
COCO_RIGHT_ANKLE = 16


@dataclass(frozen=True)
class YoloPoseConfig:
    """Paramètres du détecteur YOLO-Pose pour le membre inférieur et l'épaule visible.

    Attributes:
        model_name: Poids Ultralytics à utiliser (``yolo11n-pose.pt`` rapide,
            ``yolo11s-pose.pt`` ou ``yolo11m-pose.pt`` plus précis).
        facing_sign: ``-1`` si l'athlète regarde vers la gauche (côté gauche
            face caméra), ``+1`` s'il regarde vers la droite (côté droit).
        person_conf: Seuil minimal de confiance pour la détection de personne.
        min_keypoint_conf: Seuil minimal pour qu'un keypoint jambe soit jugé fiable.
        min_shoulder_conf: Seuil minimal pour accepter l'observation directe
            de l'épaule (en dessous, l'IK bascule sur le repli barre).
        max_jump_px_per_frame: Saut maximal toléré entre deux frames valides
            (rejette les artefacts lors du passage d'un passant).
        max_horizontal_bar_distance_px: Distance horizontale maximale entre le
            centre de la boîte personne et ``bar_center`` pour verrouiller le
            bon athlète et ignorer les personnes en arrière-plan.
        device: Périphérique PyTorch (``None`` = auto, ``"cpu"`` ou ``"mps"``).
    """

    model_name: str = "data/reference/models/yolo11s-pose.pt"
    facing_sign: int = -1
    person_conf: float = 0.25
    min_keypoint_conf: float = 0.35
    min_shoulder_conf: float = 0.50
    max_jump_px_per_frame: float = 85.0
    max_horizontal_bar_distance_px: float = 340.0
    max_floor_y_deviation_px: float = 150.0
    smooth_keypoints: bool = True
    median_window_frames: int = 5
    hampel_threshold_px: float = 12.0
    keypoint_cutoff_hz: float = 3.0
    device: Optional[str] = None


class YoloLowerBodyDetector:
    """Extrait ``(heel, toe, ankle, knee, hip)`` sans clic via YOLO-Pose.

    Conception :
        - Ignore volontairement ``shoulder`` (occulté par les disques).
        - Verrouille la personne la plus proche de la barre pour filtrer les
          personnes en arrière-plan et ré-accrocher après un passant.
        - Calcule ``ankle`` médian (pied fixe au sol), puis en déduit ``heel``
          et ``toe`` cohérents avec ``Anthropometry`` si aucun clic pied n'est
          fourni.
    """

    def __init__(self, config: YoloPoseConfig | None = None) -> None:
        self.config = config or YoloPoseConfig()
        self._model: object | None = None

    def _get_model(self) -> object:
        if self._model is None:
            from ultralytics import YOLO

            self._model = YOLO(self.config.model_name)
        return self._model

    def _side_indices(self) -> tuple[int, int, int]:
        # Regard vers la gauche (-1) => côté gauche face caméra ; vers la droite (+1) => côté droit
        if self.config.facing_sign == -1:
            return COCO_LEFT_HIP, COCO_LEFT_KNEE, COCO_LEFT_ANKLE
        return COCO_RIGHT_HIP, COCO_RIGHT_KNEE, COCO_RIGHT_ANKLE

    def _shoulder_index(self) -> int:
        return COCO_LEFT_SHOULDER if self.config.facing_sign == -1 else COCO_RIGHT_SHOULDER

    def _select_lifter_person_index(
        self,
        boxes_xyxy: np.ndarray,
        keypoints_xy: np.ndarray,
        keypoints_conf: np.ndarray,
        bar_u_px: Optional[float],
        prev_person_center: Optional[Point2D],
        ref_floor_y: Optional[float] = None,
    ) -> Optional[int]:
        """Choisit l'indice de la personne correspondant au lifter principal.

        Élimine les personnes en arrière-plan à l'initialisation par taille de
        boîte, puis en cours de série par la ligne de sol ``ref_floor_y`` (le
        bas des pieds ne quitte jamais le sol même quand le lifter s'accroupit
        derrière le disque et que la hauteur de boîte ``box_h`` diminue).
        """
        n_persons = len(boxes_xyxy)
        if n_persons == 0:
            return None

        hip_i, knee_i, ankle_i = self._side_indices()
        candidates: list[dict[str, float | int]] = []

        for idx in range(n_persons):
            x0, y0, x1, y1 = (float(v) for v in boxes_xyxy[idx])
            box_cx = 0.5 * (x0 + x1)
            box_cy = 0.5 * (y0 + y1)
            box_h = max(1.0, y1 - y0)

            lb_conf = float(
                np.mean(
                    [
                        keypoints_conf[idx, hip_i],
                        keypoints_conf[idx, knee_i],
                        keypoints_conf[idx, ankle_i],
                    ]
                )
            )
            if lb_conf < 0.15:
                continue

            horiz_dist = abs(box_cx - bar_u_px) if bar_u_px is not None else 0.0
            if bar_u_px is not None and horiz_dist > self.config.max_horizontal_bar_distance_px:
                continue

            # Rejette les sujets d'arrière-plan dont les pieds sont nettement plus hauts que la ligne de sol du lifter
            if ref_floor_y is not None and abs(y1 - ref_floor_y) > self.config.max_floor_y_deviation_px:
                continue

            candidates.append(
                {
                    "idx": idx,
                    "box_cx": box_cx,
                    "box_cy": box_cy,
                    "box_h": box_h,
                    "y1": y1,
                    "lb_conf": lb_conf,
                    "horiz_dist": horiz_dist,
                }
            )

        if not candidates:
            return None

        max_box_h = max(float(c["box_h"]) for c in candidates)
        # À l'accrochage initial, conserve uniquement les sujets au premier plan
        if prev_person_center is None:
            fg_candidates = [c for c in candidates if float(c["box_h"]) >= 0.65 * max_box_h]
            if fg_candidates:
                candidates = fg_candidates

        best_idx: Optional[int] = None
        best_score = float("inf")
        for c in candidates:
            score = float(c["horiz_dist"])
            if prev_person_center is not None:
                dist_prev = math.hypot(
                    float(c["box_cx"]) - prev_person_center.x,
                    float(c["box_cy"]) - prev_person_center.y,
                )
                score = 0.5 * score + 0.9 * dist_prev - 0.15 * float(c["box_h"]) - 40.0 * float(c["lb_conf"])
            else:
                score = score - 0.50 * float(c["box_h"]) - 0.25 * float(c["y1"]) - 40.0 * float(c["lb_conf"])

            if score < best_score:
                best_score = score
                best_idx = int(c["idx"])

        return best_idx

    @staticmethod
    def _smooth_keypoint_series(
        points: Sequence[Optional[Point2D]],
        confs: Sequence[float],
        timestamps_s: np.ndarray,
        median_window: int = 5,
        hampel_threshold_px: float = 12.0,
        cutoff_hz: float = 3.0,
    ) -> list[Optional[Point2D]]:
        """Supprime le scintillement de boîte YOLO (Hampel + Butterworth phase nulle).

        1. Interpole linéairement les lacunes internes pour éviter les marches.
        2. Applique un filtre de Hampel (médiane glissante) qui élimine les pics
           alternés ±25–40 px sans raboter le vrai point bas du squat.
        3. Applique un passe-bas Butterworth d'ordre 2 à phase nulle (``filtfilt``)
           à ``cutoff_hz`` (3 Hz : >99 % du spectre du squat humain est sous 2.5 Hz).
        """
        n = len(points)
        valid_idx = [i for i in range(n) if points[i] is not None and confs[i] > 0.0]
        if len(valid_idx) < 5:
            return list(points)

        xs = np.interp(
            np.arange(n, dtype=float),
            np.asarray(valid_idx, dtype=float),
            np.asarray([points[i].x for i in valid_idx], dtype=float),  # type: ignore[union-attr]
        )
        ys = np.interp(
            np.arange(n, dtype=float),
            np.asarray(valid_idx, dtype=float),
            np.asarray([points[i].y for i in valid_idx], dtype=float),  # type: ignore[union-attr]
        )

        # Despiking Hampel : ne remplace que les sauts aberrants par rapport à la médiane locale
        win = max(3, int(median_window) | 1)  # impair >= 3
        if n >= win:
            med_x = medfilt(xs, kernel_size=win)
            med_y = medfilt(ys, kernel_size=win)
            dev = np.hypot(xs - med_x, ys - med_y)
            outliers = dev > hampel_threshold_px
            xs = np.where(outliers, med_x, xs)
            ys = np.where(outliers, med_y, ys)

        # Filtrage passe-bas Butterworth ordre 2 à phase nulle
        if n > 12 and len(timestamps_s) == n:
            fs_hz, _ = summarize_sampling_rate(timestamps_s)
            f_nyq = 0.5 * fs_hz
            if 0.0 < cutoff_hz < f_nyq:
                b, a = butter(2, cutoff_hz / f_nyq, btype="low")
                xs = filtfilt(b, a, xs)
                ys = filtfilt(b, a, ys)

        return [Point2D(float(xs[i]), float(ys[i])) for i in range(n)]

    @staticmethod
    def _estimate_foot_points_from_ankle(
        ankle_px: Point2D,
        knee_px: Point2D,
        hip_px: Point2D,
        anthropometry: Anthropometry,
        facing_sign: int,
    ) -> tuple[Point2D, Point2D]:
        """Estime ``(heel_px, toe_px)`` depuis ``ankle_px`` et les longueurs connues."""
        tibia_px = max(1.0, ankle_px.distance_to(knee_px))
        femur_px = max(1.0, knee_px.distance_to(hip_px))
        s_leg = 0.5 * (
            anthropometry.tibia_length_m / tibia_px
            + anthropometry.femur_length_m / femur_px
        )
        foot_px = anthropometry.foot_length_m / s_leg
        ankle_height_px = 0.08 / s_leg

        # Cohérent avec PlanarSquatModel : x_ankle = x_heel + 0.2 * L_foot, y_ankle = y_heel + 0.08 m
        heel_px = Point2D(
            x=ankle_px.x - facing_sign * 0.20 * foot_px,
            y=ankle_px.y + ankle_height_px,
        )
        toe_px = Point2D(
            x=heel_px.x + facing_sign * foot_px,
            y=heel_px.y,
        )
        return heel_px, toe_px

    def detect_sequence(
        self,
        frames: Iterable[VideoFrame],
        anthropometry: Anthropometry,
        barbell_series: Optional[RawTimeSeries] = None,
        heel_override_px: Optional[Point2D] = None,
        toe_override_px: Optional[Point2D] = None,
        active_end_frame_index: Optional[int] = None,
    ) -> list[LowerBodyFrameObservation]:
        """Exécute YOLO-Pose sur toute la séquence et retourne des ``LowerBodyFrameObservation``."""
        model = self._get_model()
        hip_i, knee_i, ankle_i = self._side_indices()
        shoulder_i = self._shoulder_index()

        bar_u_by_frame: dict[int, float] = {}
        if barbell_series is not None:
            for f in barbell_series.frames:
                if f.barbell is not None:
                    bar_u_by_frame[f.frame_index] = f.barbell.center_px.x

        raw_records: list[dict[str, object]] = []
        prev_person_center: Optional[Point2D] = None
        ref_floor_y: Optional[float] = None
        last_valid_knee: Optional[Point2D] = None
        last_valid_hip: Optional[Point2D] = None
        last_valid_shoulder: Optional[Point2D] = None
        valid_ankles: list[Point2D] = []

        for frame in frames:
            kwargs: dict[str, object] = {
                "conf": self.config.person_conf,
                "verbose": False,
            }
            if self.config.device is not None:
                kwargs["device"] = self.config.device

            results = model.predict(frame.image_bgr, **kwargs)  # type: ignore[attr-defined]
            res = results[0]

            bar_u = bar_u_by_frame.get(frame.frame_index)
            chosen_idx: Optional[int] = None
            boxes_xyxy = np.empty((0, 4), dtype=float)
            kps_xy = np.empty((0, 17, 2), dtype=float)
            kps_conf = np.empty((0, 17), dtype=float)

            if res.boxes is not None and res.keypoints is not None and len(res.boxes) > 0:
                boxes_xyxy = res.boxes.xyxy.cpu().numpy()
                kps_xy = res.keypoints.xy.cpu().numpy()
                kps_conf = (
                    res.keypoints.conf.cpu().numpy()
                    if res.keypoints.conf is not None
                    else np.ones((len(boxes_xyxy), 17), dtype=float)
                )
                chosen_idx = self._select_lifter_person_index(
                    boxes_xyxy,
                    kps_xy,
                    kps_conf,
                    bar_u_px=bar_u,
                    prev_person_center=prev_person_center,
                    ref_floor_y=ref_floor_y,
                )

            knee_pt = last_valid_knee
            hip_pt = last_valid_hip
            shoulder_pt = last_valid_shoulder
            knee_conf = 0.0
            hip_conf = 0.0
            shoulder_conf = 0.0

            if chosen_idx is not None:
                x0, y0, x1, y1 = (float(v) for v in boxes_xyxy[chosen_idx])
                prev_person_center = Point2D(0.5 * (x0 + x1), 0.5 * (y0 + y1))
                if ref_floor_y is None:
                    ref_floor_y = y1
                else:
                    # Lissage lent de la ligne de sol (les pieds restent fixes au sol pendant le squat)
                    ref_floor_y = 0.95 * ref_floor_y + 0.05 * y1

                # Ankle (pied fixe au sol -> accumulé uniquement dans la fenêtre active avant rerack)
                a_conf = float(kps_conf[chosen_idx, ankle_i])
                in_active_window = (
                    active_end_frame_index is None
                    or frame.frame_index <= active_end_frame_index
                )
                if a_conf >= self.config.min_keypoint_conf and in_active_window:
                    valid_ankles.append(
                        Point2D(float(kps_xy[chosen_idx, ankle_i, 0]), float(kps_xy[chosen_idx, ankle_i, 1]))
                    )

                # Knee avec garde-fou anti-saut (passant)
                k_conf_raw = float(kps_conf[chosen_idx, knee_i])
                k_cand = Point2D(float(kps_xy[chosen_idx, knee_i, 0]), float(kps_xy[chosen_idx, knee_i, 1]))
                if k_conf_raw >= self.config.min_keypoint_conf:
                    if last_valid_knee is None or k_cand.distance_to(last_valid_knee) <= self.config.max_jump_px_per_frame:
                        knee_pt = k_cand
                        knee_conf = k_conf_raw
                        last_valid_knee = k_cand

                # Hip avec garde-fou anti-saut (passant ou occlusion disque)
                h_conf_raw = float(kps_conf[chosen_idx, hip_i])
                h_cand = Point2D(float(kps_xy[chosen_idx, hip_i, 0]), float(kps_xy[chosen_idx, hip_i, 1]))
                if h_conf_raw >= self.config.min_keypoint_conf:
                    if last_valid_hip is None or h_cand.distance_to(last_valid_hip) <= self.config.max_jump_px_per_frame:
                        hip_pt = h_cand
                        hip_conf = h_conf_raw
                        last_valid_hip = h_cand

                # Shoulder (utilisé si confiant et anatomiquement cohérent avec la hanche)
                s_conf_raw = float(kps_conf[chosen_idx, shoulder_i])
                s_cand = Point2D(float(kps_xy[chosen_idx, shoulder_i, 0]), float(kps_xy[chosen_idx, shoulder_i, 1]))
                if s_conf_raw >= self.config.min_shoulder_conf:
                    jump_ok = (
                        last_valid_shoulder is None
                        or s_cand.distance_to(last_valid_shoulder) <= 1.25 * self.config.max_jump_px_per_frame
                    )
                    geom_ok = True
                    if hip_pt is not None:
                        dx_s = self.config.facing_sign * (s_cand.x - hip_pt.x)
                        dy_s = hip_pt.y - s_cand.y  # vers le haut > 0
                        ang_deg = math.degrees(math.atan2(dy_s, dx_s))
                        torso_px = math.hypot(dx_s, dy_s)
                        if not (15.0 <= ang_deg <= 95.0) or torso_px < 40.0:
                            geom_ok = False
                        elif knee_pt is not None:
                            fem_px = max(20.0, hip_pt.distance_to(knee_pt))
                            if not (0.55 <= torso_px / fem_px <= 1.95):
                                geom_ok = False
                    if jump_ok and geom_ok:
                        shoulder_pt = s_cand
                        shoulder_conf = s_conf_raw
                        last_valid_shoulder = s_cand

            raw_records.append(
                {
                    "frame_index": frame.frame_index,
                    "timestamp_s": frame.timestamp_s,
                    "knee_px": knee_pt,
                    "hip_px": hip_pt,
                    "shoulder_px": shoulder_pt,
                    "knee_conf": knee_conf,
                    "hip_conf": hip_conf,
                    "shoulder_conf": shoulder_conf,
                }
            )

        if not raw_records or not valid_ankles:
            raise RuntimeError("YOLO-Pose n'a pas réussi à détecter la cheville du lifter sur la vidéo.")

        # Cheville fixe = médiane robuste sur toute la série (précision sub-pixel)
        fixed_ankle = Point2D(
            x=float(np.median([p.x for p in valid_ankles])),
            y=float(np.median([p.y for p in valid_ankles])),
        )

        # Premier knee et hip valides (pour initialiser les éventuelles frames 0 manquantes + pied)
        first_knee = next((r["knee_px"] for r in raw_records if r["knee_px"] is not None), None)
        first_hip = next((r["hip_px"] for r in raw_records if r["hip_px"] is not None), None)
        if first_knee is None or first_hip is None:
            raise RuntimeError("YOLO-Pose n'a pas détecté genou et hanche sur la vidéo.")

        assert isinstance(first_knee, Point2D) and isinstance(first_hip, Point2D)
        if heel_override_px is not None and toe_override_px is not None:
            fixed_heel, fixed_toe = heel_override_px, toe_override_px
        else:
            fixed_heel, fixed_toe = self._estimate_foot_points_from_ankle(
                ankle_px=fixed_ankle,
                knee_px=first_knee,
                hip_px=first_hip,
                anthropometry=anthropometry,
                facing_sign=self.config.facing_sign,
            )

        # Despiking Hampel + passe-bas 3 Hz phase nulle avant IK (supprime le scintillement de boîte YOLO)
        raw_knees: list[Optional[Point2D]] = [rec["knee_px"] for rec in raw_records]  # type: ignore[misc]
        raw_hips: list[Optional[Point2D]] = [rec["hip_px"] for rec in raw_records]  # type: ignore[misc]
        raw_shoulders: list[Optional[Point2D]] = [rec["shoulder_px"] for rec in raw_records]  # type: ignore[misc]
        k_confs = [float(rec["knee_conf"]) for rec in raw_records]  # type: ignore[arg-type]
        h_confs = [float(rec["hip_conf"]) for rec in raw_records]  # type: ignore[arg-type]
        s_confs = [float(rec["shoulder_conf"]) for rec in raw_records]  # type: ignore[arg-type]

        if self.config.smooth_keypoints and len(raw_records) >= 5:
            ts_arr = np.asarray([float(rec["timestamp_s"]) for rec in raw_records], dtype=float)  # type: ignore[arg-type]
            smooth_knees = self._smooth_keypoint_series(
                raw_knees,
                k_confs,
                ts_arr,
                median_window=self.config.median_window_frames,
                hampel_threshold_px=self.config.hampel_threshold_px,
                cutoff_hz=self.config.keypoint_cutoff_hz,
            )
            smooth_hips = self._smooth_keypoint_series(
                raw_hips,
                h_confs,
                ts_arr,
                median_window=self.config.median_window_frames,
                hampel_threshold_px=self.config.hampel_threshold_px,
                cutoff_hz=self.config.keypoint_cutoff_hz,
            )
            smooth_shoulders = self._smooth_keypoint_series(
                raw_shoulders,
                s_confs,
                ts_arr,
                median_window=self.config.median_window_frames,
                hampel_threshold_px=self.config.hampel_threshold_px,
                cutoff_hz=self.config.keypoint_cutoff_hz,
            )
        else:
            smooth_knees = raw_knees
            smooth_hips = raw_hips
            smooth_shoulders = raw_shoulders

        observations: list[LowerBodyFrameObservation] = []
        for idx_r, rec in enumerate(raw_records):
            k_pt = smooth_knees[idx_r] if smooth_knees[idx_r] is not None else first_knee
            h_pt = smooth_hips[idx_r] if smooth_hips[idx_r] is not None else first_hip
            s_pt = smooth_shoulders[idx_r]
            observations.append(
                LowerBodyFrameObservation(
                    frame_index=int(rec["frame_index"]),  # type: ignore[arg-type]
                    timestamp_s=float(rec["timestamp_s"]),  # type: ignore[arg-type]
                    heel_px=fixed_heel,
                    toe_px=fixed_toe,
                    ankle_px=fixed_ankle,
                    knee_px=k_pt,  # type: ignore[arg-type]
                    hip_px=h_pt,  # type: ignore[arg-type]
                    knee_confidence=k_confs[idx_r],
                    hip_confidence=h_confs[idx_r],
                    shoulder_px=s_pt if isinstance(s_pt, Point2D) else None,
                    shoulder_confidence=s_confs[idx_r],
                )
            )
        return observations

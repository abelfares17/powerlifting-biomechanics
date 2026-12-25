"""Détection initiale interactive et suivi optique du membre inférieur (sans épaule)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, Sequence

import numpy as np

from powerlifting_biomechanics.domain.geometry import BoundingBox2D, Keypoint2D, Point2D
from powerlifting_biomechanics.domain.metadata import Anthropometry
from powerlifting_biomechanics.domain.types import AnatomicalLandmark
from powerlifting_biomechanics.video.reader import VideoFrame


LOWER_BODY_LANDMARK_ORDER: tuple[str, ...] = ("heel", "toe", "ankle", "knee", "hip")


@dataclass(frozen=True)
class InitialLowerBodySelection:
    """Repères du membre inférieur sélectionnés sur la frame 0 (en pixels).

    ``heel``, ``toe`` et ``ankle`` sont supposés fixes au sol pendant la
    répétition ; ``knee`` et ``hip`` sont suivis sur toute la séquence.
    """

    heel_px: Point2D
    toe_px: Point2D
    ankle_px: Point2D
    knee_px: Point2D
    hip_px: Point2D
    knee_box_half_px: float = 42.0
    hip_box_half_px: float = 48.0
    frame_index: int = 0

    def __post_init__(self) -> None:
        if self.knee_box_half_px <= 0.0 or self.hip_box_half_px <= 0.0:
            raise ValueError("Les demi-tailles de boîtes doivent être strictement positives.")
        if self.frame_index < 0:
            raise ValueError("frame_index ne peut pas être négatif.")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "heel_px": self.heel_px.to_dict(),
            "toe_px": self.toe_px.to_dict(),
            "ankle_px": self.ankle_px.to_dict(),
            "knee_px": self.knee_px.to_dict(),
            "hip_px": self.hip_px.to_dict(),
            "knee_box_half_px": self.knee_box_half_px,
            "hip_box_half_px": self.hip_box_half_px,
            "frame_index": self.frame_index,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> InitialLowerBodySelection:
        return cls(
            heel_px=Point2D.from_dict(data["heel_px"]),
            toe_px=Point2D.from_dict(data["toe_px"]),
            ankle_px=Point2D.from_dict(data["ankle_px"]),
            knee_px=Point2D.from_dict(data["knee_px"]),
            hip_px=Point2D.from_dict(data["hip_px"]),
            knee_box_half_px=float(data.get("knee_box_half_px", 42.0)),
            hip_box_half_px=float(data.get("hip_box_half_px", 48.0)),
            frame_index=int(data.get("frame_index", 0)),
        )


@dataclass(frozen=True)
class LowerBodyTrackerConfig:
    """Paramètres du suivi optique du genou et de la hanche."""

    tracker_backend: str = "CSRT"
    max_jump_px_per_frame: float = 70.0


@dataclass(frozen=True)
class LowerBodyFrameObservation:
    """Observations 2D (pixels) du membre inférieur (+ épaule optionnelle si visible) sur une frame."""

    frame_index: int
    timestamp_s: float
    heel_px: Point2D
    toe_px: Point2D
    ankle_px: Point2D
    knee_px: Point2D
    hip_px: Point2D
    knee_confidence: float = 1.0
    hip_confidence: float = 1.0
    shoulder_px: Point2D | None = None
    shoulder_confidence: float = 0.0

    def to_keypoints(self) -> Dict[AnatomicalLandmark, Keypoint2D]:
        """Convertit vers le dictionnaire domaine ``AnatomicalLandmark -> Keypoint2D``."""
        kps = {
            AnatomicalLandmark.HEEL: Keypoint2D(AnatomicalLandmark.HEEL, self.heel_px, 1.0, True),
            AnatomicalLandmark.TOE: Keypoint2D(AnatomicalLandmark.TOE, self.toe_px, 1.0, True),
            AnatomicalLandmark.ANKLE: Keypoint2D(AnatomicalLandmark.ANKLE, self.ankle_px, 1.0, True),
            AnatomicalLandmark.KNEE: Keypoint2D(
                AnatomicalLandmark.KNEE,
                self.knee_px,
                self.knee_confidence,
                self.knee_confidence > 0.0,
            ),
            AnatomicalLandmark.HIP: Keypoint2D(
                AnatomicalLandmark.HIP,
                self.hip_px,
                self.hip_confidence,
                self.hip_confidence > 0.0,
            ),
        }
        if self.shoulder_px is not None:
            kps[AnatomicalLandmark.SHOULDER] = Keypoint2D(
                AnatomicalLandmark.SHOULDER,
                self.shoulder_px,
                self.shoulder_confidence,
                self.shoulder_confidence > 0.0,
            )
        return kps

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "frame_index": self.frame_index,
            "timestamp_s": self.timestamp_s,
            "heel_px": self.heel_px.to_dict(),
            "toe_px": self.toe_px.to_dict(),
            "ankle_px": self.ankle_px.to_dict(),
            "knee_px": self.knee_px.to_dict(),
            "hip_px": self.hip_px.to_dict(),
            "knee_confidence": self.knee_confidence,
            "hip_confidence": self.hip_confidence,
            "shoulder_confidence": self.shoulder_confidence,
        }
        if self.shoulder_px is not None:
            payload["shoulder_px"] = self.shoulder_px.to_dict()
        return payload

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> LowerBodyFrameObservation:
        sh_raw = data.get("shoulder_px")
        return cls(
            frame_index=int(data["frame_index"]),
            timestamp_s=float(data["timestamp_s"]),
            heel_px=Point2D.from_dict(data["heel_px"]),
            toe_px=Point2D.from_dict(data["toe_px"]),
            ankle_px=Point2D.from_dict(data["ankle_px"]),
            knee_px=Point2D.from_dict(data["knee_px"]),
            hip_px=Point2D.from_dict(data["hip_px"]),
            knee_confidence=float(data.get("knee_confidence", 1.0)),
            hip_confidence=float(data.get("hip_confidence", 1.0)),
            shoulder_px=Point2D.from_dict(sh_raw) if sh_raw is not None else None,
            shoulder_confidence=float(data.get("shoulder_confidence", 0.0)),
        )


def select_lower_body_interactive(
    first_frame_bgr: np.ndarray,
    frame_index: int = 0,
    knee_box_half_px: float = 42.0,
    hip_box_half_px: float = 48.0,
    anthropometry: Anthropometry | None = None,
) -> InitialLowerBodySelection:
    """Interface OpenCV avec loupe ×2.5 et contrôle live du ratio fémur/tibia.

    Ordre guidé : ``1: heel`` -> ``2: toe`` -> ``3: ankle`` -> ``4: knee`` -> ``5: hip``.
    Commandes :
        - Clic gauche : place/déplace le repère actif ;
        - ``wasd / WASD`` : ajuste le repère actif de ±1 px (±5 px) ;
        - ``Tab`` : passe au repère suivant pour retouche ;
        - ``Entrée`` / ``Espace`` : valide une fois les 5 points placés ;
        - ``Échap`` / ``q`` : annule.
    """
    import cv2

    img_h, img_w = first_frame_bgr.shape[:2]
    labels_fr = {
        "heel": "1/5 TALON (arriere semelle au sol)",
        "toe": "2/5 ORTEILS (avant semelle au sol)",
        "ankle": "3/5 CHEVILLE (malleole laterale)",
        "knee": "4/5 GENOU (centre genou / milieu genouillere)",
        "hip": "5/5 HANCHE (grand trochanter, juste sous la ceinture)",
    }
    colors = {
        "heel": (255, 180, 0),
        "toe": (255, 180, 0),
        "ankle": (0, 220, 255),
        "knee": (0, 255, 120),
        "hip": (255, 80, 220),
    }

    points: dict[str, Point2D | None] = {name: None for name in LOWER_BODY_LANDMARK_ORDER}
    state: dict[str, object] = {
        "active_idx": 0,
        "cursor": (img_w // 2, img_h // 2),
    }

    def on_mouse(event: int, x: int, y: int, flags: int, param: object) -> None:
        state["cursor"] = (int(x), int(y))
        if event == cv2.EVENT_LBUTTONDOWN:
            name = LOWER_BODY_LANDMARK_ORDER[int(state["active_idx"])]
            points[name] = Point2D(float(x), float(y))
            for next_idx, next_name in enumerate(LOWER_BODY_LANDMARK_ORDER):
                if points[next_name] is None:
                    state["active_idx"] = next_idx
                    break

    winname = "Calibration membre inferieur (5 points + loupe)"
    cv2.namedWindow(winname, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(winname, 540, 960)
    cv2.setMouseCallback(winname, on_mouse)

    try:
        while True:
            canvas = first_frame_bgr.copy()
            active_name = LOWER_BODY_LANDMARK_ORDER[int(state["active_idx"])]

            # Segments reliant les points déjà posés
            links = (("heel", "toe"), ("ankle", "knee"), ("knee", "hip"))
            for p0_name, p1_name in links:
                p0, p1 = points[p0_name], points[p1_name]
                if p0 is not None and p1 is not None:
                    cv2.line(
                        canvas,
                        (int(round(p0.x)), int(round(p0.y))),
                        (int(round(p1.x)), int(round(p1.y))),
                        (220, 220, 220),
                        2,
                        cv2.LINE_AA,
                    )

            # Points + boîtes de suivi pour knee et hip
            for name in LOWER_BODY_LANDMARK_ORDER:
                pt = points[name]
                if pt is None:
                    continue
                center = (int(round(pt.x)), int(round(pt.y)))
                is_active = name == active_name
                color = colors[name]
                cv2.circle(canvas, center, 8 if is_active else 6, color, -1)
                if is_active:
                    cv2.circle(canvas, center, 15, (255, 255, 255), 2)
                cv2.putText(
                    canvas,
                    name,
                    (center[0] + 12, center[1] - 8),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    color,
                    2,
                    cv2.LINE_AA,
                )
                if name == "knee":
                    h = knee_box_half_px
                    cv2.rectangle(canvas, (int(pt.x - h), int(pt.y - h)), (int(pt.x + h), int(pt.y + h)), color, 1)
                elif name == "hip":
                    h = hip_box_half_px
                    cv2.rectangle(canvas, (int(pt.x - h), int(pt.y - h)), (int(pt.x + h), int(pt.y + h)), color, 1)

            # Loupe ×2.5 dans le coin supérieur droit autour du curseur (ou du point actif)
            focus_pt = points[active_name]
            cx_l, cy_l = (
                (int(round(focus_pt.x)), int(round(focus_pt.y)))
                if focus_pt is not None
                else state["cursor"]  # type: ignore[misc]
            )
            crop_half = 60
            x0 = max(0, min(img_w - 2 * crop_half, cx_l - crop_half))
            y0 = max(0, min(img_h - 2 * crop_half, cy_l - crop_half))
            patch = canvas[y0 : y0 + 2 * crop_half, x0 : x0 + 2 * crop_half]
            loupe_size = 300
            if patch.size > 0 and img_w > loupe_size + 20 and img_h > loupe_size + 140:
                loupe = cv2.resize(patch, (loupe_size, loupe_size), interpolation=cv2.INTER_NEAREST)
                # Réticule au centre de la loupe
                rel_x = int(round((cx_l - x0) * (loupe_size / (2.0 * crop_half))))
                rel_y = int(round((cy_l - y0) * (loupe_size / (2.0 * crop_half))))
                cv2.drawMarker(loupe, (rel_x, rel_y), (0, 255, 255), cv2.MARKER_CROSS, 24, 1)
                lx0 = img_w - loupe_size - 16
                ly0 = 122
                canvas[ly0 : ly0 + loupe_size, lx0 : lx0 + loupe_size] = loupe
                cv2.rectangle(canvas, (lx0, ly0), (lx0 + loupe_size, ly0 + loupe_size), (255, 255, 255), 2)
                cv2.putText(canvas, "LOUPE x2.5", (lx0 + 8, ly0 + 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)

            # Contrôle live du ratio fémur / tibia dès que ankle, knee et hip sont placés
            ratio_info = ""
            ratio_color = (120, 255, 120)
            p_ank, p_kn, p_hp = points["ankle"], points["knee"], points["hip"]
            if p_ank is not None and p_kn is not None and p_hp is not None:
                tibia_px = p_ank.distance_to(p_kn)
                femur_px = p_kn.distance_to(p_hp)
                if tibia_px > 1.0 and femur_px > 1.0:
                    obs_ratio = femur_px / tibia_px
                    if anthropometry is not None:
                        exp_ratio = anthropometry.femur_length_m / anthropometry.tibia_length_m
                        s_t = anthropometry.tibia_length_m / tibia_px
                        s_f = anthropometry.femur_length_m / femur_px
                        disc_pct = 100.0 * abs(s_t - s_f) / (0.5 * (s_t + s_f))
                        ratio_info = f" | Femur/Tibia={obs_ratio:.2f} (attendu {exp_ratio:.2f}, ecart {disc_pct:.1f}%)"
                        ratio_color = (120, 255, 120) if disc_pct <= 10.0 else (80, 180, 255)
                    else:
                        ratio_info = f" | Femur/Tibia={obs_ratio:.2f}"

            # Bandeau d'instructions
            all_ready = all(points[n] is not None for n in LOWER_BODY_LANDMARK_ORDER)
            cv2.rectangle(canvas, (0, 0), (img_w, 110), (20, 20, 20), thickness=-1)
            cv2.putText(
                canvas,
                f"Actif: {labels_fr[active_name]}",
                (15, 34),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                canvas,
                "Clic: placer | Tab: changer de point | wasd/WASD: ajuster +/-1 ou 5 px | Esc: annuler",
                (15, 66),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (200, 200, 200),
                1,
                cv2.LINE_AA,
            )
            status = (
                f"Entree: VALIDER{ratio_info}"
                if all_ready
                else f"Placez les 5 points{ratio_info}"
            )
            cv2.putText(
                canvas,
                status,
                (15, 98),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.60,
                ratio_color if all_ready else (120, 220, 255),
                2,
                cv2.LINE_AA,
            )

            cv2.imshow(winname, canvas)
            key = cv2.waitKey(20) & 0xFF

            if key in (27, ord("q")):
                raise ValueError("Sélection du membre inférieur annulée.")
            elif key == 9:  # Tab
                state["active_idx"] = (int(state["active_idx"]) + 1) % len(LOWER_BODY_LANDMARK_ORDER)
            elif key in (13, 32) and all_ready:
                break
            elif points[active_name] is not None:
                cur = points[active_name]
                assert cur is not None
                dx, dy = 0.0, 0.0
                if key == ord("w"):
                    dy = -1.0
                elif key == ord("s"):
                    dy = 1.0
                elif key == ord("a"):
                    dx = -1.0
                elif key == ord("d"):
                    dx = 1.0
                elif key == ord("W"):
                    dy = -5.0
                elif key == ord("S"):
                    dy = 5.0
                elif key == ord("A"):
                    dx = -5.0
                elif key == ord("D"):
                    dx = 5.0
                if dx != 0.0 or dy != 0.0:
                    points[active_name] = Point2D(
                        x=min(float(img_w - 1), max(0.0, cur.x + dx)),
                        y=min(float(img_h - 1), max(0.0, cur.y + dy)),
                    )
    finally:
        cv2.destroyWindow(winname)
        cv2.waitKey(1)

    return InitialLowerBodySelection(
        heel_px=points["heel"],  # type: ignore[arg-type]
        toe_px=points["toe"],    # type: ignore[arg-type]
        ankle_px=points["ankle"],  # type: ignore[arg-type]
        knee_px=points["knee"],  # type: ignore[arg-type]
        hip_px=points["hip"],    # type: ignore[arg-type]
        knee_box_half_px=knee_box_half_px,
        hip_box_half_px=hip_box_half_px,
        frame_index=frame_index,
    )


class LowerBodyTracker:
    """Suit ``knee`` et ``hip`` par CSRT ; conserve ``heel/toe/ankle`` fixes au sol."""

    def __init__(self, config: LowerBodyTrackerConfig | None = None) -> None:
        self.config = config or LowerBodyTrackerConfig()

    def _create_opencv_tracker(self) -> Any:
        import cv2

        backend = self.config.tracker_backend.upper()
        if backend == "CSRT":
            return cv2.TrackerCSRT_create() if hasattr(cv2, "TrackerCSRT_create") else cv2.legacy.TrackerCSRT_create()
        if backend == "KCF":
            return cv2.TrackerKCF_create() if hasattr(cv2, "TrackerKCF_create") else cv2.legacy.TrackerKCF_create()
        raise ValueError(f"Backend tracker inconnu : {self.config.tracker_backend}")

    @staticmethod
    def _centered_box(center: Point2D, half_px: float, img_w: int, img_h: int) -> tuple[int, int, int, int]:
        x0 = max(0, int(round(center.x - half_px)))
        y0 = max(0, int(round(center.y - half_px)))
        x1 = min(img_w - 1, int(round(center.x + half_px)))
        y1 = min(img_h - 1, int(round(center.y + half_px)))
        return (x0, y0, max(4, x1 - x0), max(4, y1 - y0))

    def _update_point(
        self,
        tracker: Any,
        image_bgr: np.ndarray,
        last_valid: Point2D,
    ) -> tuple[Point2D, float, Point2D]:
        ok, raw_box = tracker.update(image_bgr)
        x, y, w, h = (float(v) for v in raw_box)
        if ok and w > 0.0 and h > 0.0:
            bbox = BoundingBox2D(x, y, x + w, y + h)
            center = bbox.center
            if center.distance_to(last_valid) <= self.config.max_jump_px_per_frame:
                return center, 1.0, center
        return last_valid, 0.0, last_valid

    def track_sequence(
        self,
        frames: Iterable[VideoFrame],
        initial: InitialLowerBodySelection,
    ) -> list[LowerBodyFrameObservation]:
        """Suit ``knee`` et ``hip`` sur toute la séquence vidéo."""
        frame_iter = iter(frames)
        try:
            first_frame = next(frame_iter)
        except StopIteration as exc:
            raise ValueError("La séquence de frames est vide.") from exc

        img_h, img_w = first_frame.image_bgr.shape[:2]
        knee_tracker = self._create_opencv_tracker()
        hip_tracker = self._create_opencv_tracker()

        knee_tracker.init(
            first_frame.image_bgr,
            self._centered_box(initial.knee_px, initial.knee_box_half_px, img_w, img_h),
        )
        hip_tracker.init(
            first_frame.image_bgr,
            self._centered_box(initial.hip_px, initial.hip_box_half_px, img_w, img_h),
        )

        last_knee = initial.knee_px
        last_hip = initial.hip_px

        observations: list[LowerBodyFrameObservation] = [
            LowerBodyFrameObservation(
                frame_index=first_frame.frame_index,
                timestamp_s=first_frame.timestamp_s,
                heel_px=initial.heel_px,
                toe_px=initial.toe_px,
                ankle_px=initial.ankle_px,
                knee_px=initial.knee_px,
                hip_px=initial.hip_px,
                knee_confidence=1.0,
                hip_confidence=1.0,
            )
        ]

        for frame in frame_iter:
            knee_pt, knee_conf, last_knee = self._update_point(knee_tracker, frame.image_bgr, last_knee)
            hip_pt, hip_conf, last_hip = self._update_point(hip_tracker, frame.image_bgr, last_hip)
            observations.append(
                LowerBodyFrameObservation(
                    frame_index=frame.frame_index,
                    timestamp_s=frame.timestamp_s,
                    heel_px=initial.heel_px,
                    toe_px=initial.toe_px,
                    ankle_px=initial.ankle_px,
                    knee_px=knee_pt,
                    hip_px=hip_pt,
                    knee_confidence=knee_conf,
                    hip_confidence=hip_conf,
                )
            )

        return observations


def save_lower_body_observations(observations: Sequence[LowerBodyFrameObservation]) -> list[Dict[str, Any]]:
    """Convertit une séquence d'observations en liste JSON-sérialisable."""
    return [obs.to_dict() for obs in observations]

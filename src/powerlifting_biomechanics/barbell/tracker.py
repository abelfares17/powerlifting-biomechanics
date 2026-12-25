"""Suivi optique du centre de la barre et mesure du diamètre du disque."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np
import cv2
import math

from powerlifting_biomechanics.domain.types import TrackingStatus
from powerlifting_biomechanics.domain.geometry import BoundingBox2D, Point2D
from powerlifting_biomechanics.domain.observations import (
    BarbellObservation,
    FrameObservation,
    RawTimeSeries,
)
from powerlifting_biomechanics.video.reader import VideoFrame


@dataclass(frozen=True)
class InitialBarbellSelection:
    """Sélection initiale effectuée par l'utilisateur sur la première frame.

    Attributes:
        sleeve_bbox_px: Boîte englobante (pixels) autour du manchon/centre
            de la barre utilisée pour initialiser le tracker.
        plate_diameter_px: Diamètre mesuré en pixels du disque de référence
        frame_index: Index de la frame sur laquelle la sélection a été faite.
    """

    sleeve_bbox_px: BoundingBox2D
    plate_diameter_px: float
    frame_index: int = 0

    def __post_init__(self) -> None:
        if self.plate_diameter_px <= 0:
            raise ValueError("plate_diameter_px doit être strictement positif.")
        if self.frame_index < 0:
            raise ValueError("frame_index ne peut pas être négatif.")


@dataclass(frozen=True)
class BarbellTrackerConfig:
    """Paramètres du tracker de barre.

    Attributes:
        tracker_backend: Type de tracker OpenCV
        max_jump_px_per_frame: Saut maximal plausible du centre de barre
            entre deux frames consécutives (en pixels). Au-delà, l'observation
            est marquée ``LOST`` (outlier).
        min_confidence: Seuil minimal de confiance pour considérer la barre
            comme ``TRACKED``.
    """

    tracker_backend: str = "CSRT"
    max_jump_px_per_frame: float = 80.0
    min_confidence: float = 0.4
    enable_template_reacquire: bool = True
    reacquire_search_radius_px: int = 180
    reacquire_min_score: float = 0.70


def select_initial_barbell_interactive(
    first_frame_bgr: np.ndarray,
    frame_index: int = 0,
) -> InitialBarbellSelection:
    """Ouvre une fenêtre OpenCV interactive en 2 étapes indépendantes (disque puis manchon).

    Les centres du disque (450 mm) et du bout de manchon sont indépendants afin
    de tenir compte du décalage de perspective/contre-plongée entre l'extrémité
    du manchon et la face du disque.

    Commandes :
    - Étape 1 (``plate`` — cercle vert) : clic+glisser pour le disque,
      ``wasd/WASD`` pour déplacer, ``+/-`` pour le rayon, ``Entrée`` pour passer au manchon.
    - Étape 2 (``sleeve`` — carré jaune) : clic+glisser (ou clic) sur le manchon,
      ``wasd/WASD`` pour déplacer, ``+/-`` (ou ``[/]``) pour la taille,
      ``Entrée`` pour valider.
    - ``Tab`` : basculer librement entre ``plate`` et ``sleeve`` ;
    - ``Échap`` / ``q`` : annuler.
    """
    img_h, img_w = first_frame_bgr.shape[:2]
    state: dict[str, object] = {
        "mode": "plate",       # "plate" (étape 1) ou "sleeve" (étape 2)
        "plate_cx": None,      # float | None
        "plate_cy": None,      # float | None
        "plate_radius": 0.0,   # float (px)
        "sleeve_cx": None,     # float | None
        "sleeve_cy": None,     # float | None
        "half_sleeve": 30.0,   # float (px)
        "dragging": False,
    }

    def on_mouse(event: int, x: int, y: int, flags: int, param: object) -> None:
        mode = state["mode"]
        if event == cv2.EVENT_LBUTTONDOWN:
            state["dragging"] = True
            if mode == "plate":
                state["plate_cx"] = float(x)
                state["plate_cy"] = float(y)
                state["plate_radius"] = 0.0
            else:
                state["sleeve_cx"] = float(x)
                state["sleeve_cy"] = float(y)
        elif event == cv2.EVENT_MOUSEMOVE and state["dragging"]:
            if mode == "plate" and state["plate_cx"] is not None:
                cx = float(state["plate_cx"])
                cy = float(state["plate_cy"])
                state["plate_radius"] = math.hypot(x - cx, y - cy)
            elif mode == "sleeve" and state["sleeve_cx"] is not None:
                cx = float(state["sleeve_cx"])
                cy = float(state["sleeve_cy"])
                dist = max(abs(x - cx), abs(y - cy))
                if dist >= 8.0:
                    state["half_sleeve"] = float(dist)
        elif event == cv2.EVENT_LBUTTONUP:
            state["dragging"] = False

    winname = "Calibration barre (1: Disque vert | 2: Manchon jaune)"
    cv2.namedWindow(winname, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(winname, 450, 800)
    cv2.setMouseCallback(winname, on_mouse)

    try:
        while True:
            canvas = first_frame_bgr.copy()
            mode = str(state["mode"])

            plate_cx = state["plate_cx"]
            plate_cy = state["plate_cy"]
            plate_radius = float(state["plate_radius"])
            sleeve_cx = state["sleeve_cx"]
            sleeve_cy = state["sleeve_cy"]
            half_sleeve = float(state["half_sleeve"])

            # Dessin du disque (vert vif si actif, vert atténué sinon)
            if plate_cx is not None and plate_cy is not None and plate_radius > 0.0:
                p_center = (int(round(float(plate_cx))), int(round(float(plate_cy))))
                p_color = (0, 255, 0) if mode == "plate" else (0, 140, 0)
                p_thick = 2 if mode == "plate" else 1
                cv2.circle(canvas, p_center, int(round(plate_radius)), p_color, p_thick)
                cv2.drawMarker(canvas, p_center, p_color, cv2.MARKER_CROSS, 14, 1)

            # Dessin du manchon (jaune vif si actif, jaune atténué sinon)
            if sleeve_cx is not None and sleeve_cy is not None:
                sx_f = float(sleeve_cx)
                sy_f = float(sleeve_cy)
                s_center = (int(round(sx_f)), int(round(sy_f)))
                s_color = (0, 255, 255) if mode == "sleeve" else (0, 140, 140)
                s_thick = 2 if mode == "sleeve" else 1
                u0 = max(0, int(round(sx_f - half_sleeve)))
                v0 = max(0, int(round(sy_f - half_sleeve)))
                u1 = min(img_w - 1, int(round(sx_f + half_sleeve)))
                v1 = min(img_h - 1, int(round(sy_f + half_sleeve)))
                cv2.rectangle(canvas, (u0, v0), (u1, v1), s_color, s_thick)
                cv2.drawMarker(canvas, s_center, (0, 0, 255), cv2.MARKER_CROSS, 18, 2)

            # Bandeau d'instructions contextuel placé en BAS de l'image (sur le sol) pour ne jamais masquer le haut du disque
            banner_top = max(0, img_h - 98)
            cv2.rectangle(canvas, (0, banner_top), (img_w, img_h), (20, 20, 20), thickness=-1)
            if mode == "plate":
                header = "[ETAPE 1/2 - DISQUE 450mm] Clic+glisser | wasd/WASD: bouger | +/-: rayon | Entree: suivant"
                if plate_cx is not None and plate_radius > 0.0:
                    status = f"Disque D={2.0 * plate_radius:.1f} px | Entree -> Etape 2 (Manchon) | Tab: basculer"
                else:
                    status = "Cliquez au centre du disque et glissez jusqu'au bord (Esc: annuler)"
                status_color = (120, 255, 120)
            else:
                header = "[ETAPE 2/2 - MANCHON] Clic(+glisser) | wasd/WASD: bouger | +/-: taille | Tab: disque | Entree: OK"
                if sleeve_cx is not None:
                    status = (
                        f"Manchon=({float(sleeve_cx):.1f}, {float(sleeve_cy):.1f}) "
                        f"taille={2.0 * half_sleeve:.0f} px | Disque D={2.0 * plate_radius:.1f} px | Entree: VALIDER"
                    )
                else:
                    status = "Cliquez au centre du manchon (bout de barre) pour placer la boite jaune"
                status_color = (120, 255, 255)

            cv2.putText(canvas, header, (15, banner_top + 35), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(canvas, status, (15, banner_top + 75), cv2.FONT_HERSHEY_SIMPLEX, 0.65, status_color, 2, cv2.LINE_AA)

            cv2.imshow(winname, canvas)
            key = cv2.waitKey(20) & 0xFF

            if key in (27, ord("q")):  # Échap ou q
                raise ValueError("Sélection annulée par l'utilisateur.")
            elif key == 9:  # Tab : bascule libre entre disque et manchon
                if mode == "plate" and plate_cx is not None and plate_radius > 0.0:
                    state["mode"] = "sleeve"
                elif mode == "sleeve":
                    state["mode"] = "plate"
            elif key in (13, 32):  # Entrée ou Espace
                if mode == "plate":
                    if plate_cx is not None and plate_radius > 0.0:
                        state["mode"] = "sleeve"
                else:
                    if (
                        plate_cx is not None
                        and plate_radius > 0.0
                        and sleeve_cx is not None
                        and sleeve_cy is not None
                    ):
                        break
            else:
                # Ajustements clavier appliqués uniquement à l'objet actif (mode)
                cx_key = "plate_cx" if mode == "plate" else "sleeve_cx"
                cy_key = "plate_cy" if mode == "plate" else "sleeve_cy"
                size_key = "plate_radius" if mode == "plate" else "half_sleeve"
                if state[cx_key] is not None and state[cy_key] is not None:
                    cx_f = float(state[cx_key])
                    cy_f = float(state[cy_key])
                    size_f = float(state[size_key])
                    if key == ord("w"):
                        state[cy_key] = max(0.0, cy_f - 1.0)
                    elif key == ord("s"):
                        state[cy_key] = min(float(img_h - 1), cy_f + 1.0)
                    elif key == ord("a"):
                        state[cx_key] = max(0.0, cx_f - 1.0)
                    elif key == ord("d"):
                        state[cx_key] = min(float(img_w - 1), cx_f + 1.0)
                    elif key == ord("W"):
                        state[cy_key] = max(0.0, cy_f - 5.0)
                    elif key == ord("S"):
                        state[cy_key] = min(float(img_h - 1), cy_f + 5.0)
                    elif key == ord("A"):
                        state[cx_key] = max(0.0, cx_f - 5.0)
                    elif key == ord("D"):
                        state[cx_key] = min(float(img_w - 1), cx_f + 5.0)
                    elif key in (ord("+"), ord("="), ord("]")):
                        state[size_key] = size_f + 1.0
                    elif key in (ord("-"), ord("[")):
                        state[size_key] = max(5.0, size_f - 1.0)
    finally:
        cv2.destroyWindow(winname)
        cv2.waitKey(1)

    sx_final = float(state["sleeve_cx"])
    sy_final = float(state["sleeve_cy"])
    half_final = float(state["half_sleeve"])
    radius_final = float(state["plate_radius"])

    sleeve_bbox = BoundingBox2D(
        umin=max(0.0, sx_final - half_final),
        vmin=max(0.0, sy_final - half_final),
        umax=min(float(img_w - 1), sx_final + half_final),
        vmax=min(float(img_h - 1), sy_final + half_final),
    )
    return InitialBarbellSelection(
        sleeve_bbox_px=sleeve_bbox,
        plate_diameter_px=2.0 * radius_final,
        frame_index=frame_index,
    )

class BarbellTracker:
    """Suivi temporel du centre de la barre produisant une ``RawTimeSeries``."""

    def __init__(self, config: BarbellTrackerConfig | None = None) -> None:
        self.config = config or BarbellTrackerConfig()

    def _create_opencv_tracker(self) -> object:
        """Instancie le tracker OpenCV (``cv2.TrackerCSRT_create`` ou ``cv2.legacy``)."""
        match self.config.tracker_backend.upper():
            case "CSRT":
                return cv2.TrackerCSRT.create()
            case "KCF":
                return cv2.TrackerKCF.create()
            case _:
                raise ValueError(f"Backend tracker inconnu : {self.config.tracker_backend}")
            

    def track_sequence(
        self,
        frames: Iterable[VideoFrame],
        initial_selection: InitialBarbellSelection,
    ) -> RawTimeSeries:
        """Suit la barre sur toute la séquence de frames.

        À implémenter :
            1. Sur la première frame, initialiser le tracker OpenCV avec
               ``(umin, vmin, width, height)`` issu de ``initial_selection.sleeve_bbox_px``.
            2. Enregistrer la première ``FrameObservation`` avec
               ``TrackingStatus.TRACKED`` et ``plate_diameter_px``.
            3. Pour chaque frame suivante :
               - appeler ``ok, bbox = tracker.update(frame.image_bgr)`` ;
               - calculer ``center_px = Point2D(x + w / 2, y + h / 2)`` ;
               - vérifier le saut ``distance_to(previous_center) <= max_jump_px_per_frame`` ;
               - si échec ou saut excessif, marquer ``TrackingStatus.LOST`` et
                 ``confidence=0.0`` (en ajoutant un flag dans ``quality_flags``) ;
               - sinon construire ``BarbellObservation`` avec
                 ``TrackingStatus.TRACKED``, ``confidence=1.0`` et ``bbox_px``.
            4. Retourner un ``RawTimeSeries`` validé (``validate_monotonicity()``).
        """
        # Initialisation du tracker
        frame_iter = iter(frames)
        try:
            first_frame = next(frame_iter)
        except StopIteration as exc:
            raise ValueError("La séquence de frames est vide.") from exc
        box = initial_selection.sleeve_bbox_px
        tracker = self._create_opencv_tracker()
        init_bbox = (
            int(round(box.umin)),
            int(round(box.vmin)),
            int(round(box.width)),
            int(round(box.height)),
        )
        center = initial_selection.sleeve_bbox_px.center
        tracker.init(first_frame.image_bgr, init_bbox)

        # Capture du patch initial du manchon pour ré-accrochage automatique après occlusion (ex: passant)
        img_h, img_w = first_frame.image_bgr.shape[:2]
        tx0, ty0, tw, th = init_bbox
        tx0 = max(0, min(img_w - 2, tx0))
        ty0 = max(0, min(img_h - 2, ty0))
        tw = max(2, min(img_w - tx0, tw))
        th = max(2, min(img_h - ty0, th))
        template_bgr = first_frame.image_bgr[ty0 : ty0 + th, tx0 : tx0 + tw].copy()

        barbell_obs = BarbellObservation(center, initial_selection.plate_diameter_px, 1.0, TrackingStatus.TRACKED, initial_selection.sleeve_bbox_px)
        observations = [FrameObservation(first_frame.frame_index, first_frame.timestamp_s, barbell_obs)]
        last_valid_center = center
        lost_streak = 0

        for frame in frame_iter:
            ok, raw_box = tracker.update(frame.image_bgr)
            x, y, w, h = (float(v) for v in raw_box)
            barbell_obs = None
            quality_flags: list[str] = []

            # Validation de la BB CSRT
            if ok and w > 0 and h > 0:
                bbox = BoundingBox2D(x, y, x + w, y + h)
                cand_center = bbox.center
                jump_px = cand_center.distance_to(last_valid_center)
                if jump_px <= self.config.max_jump_px_per_frame:
                    barbell_obs = BarbellObservation(
                        cand_center,
                        initial_selection.plate_diameter_px,
                        1.0,
                        TrackingStatus.TRACKED,
                        bbox,
                    )
                    last_valid_center = cand_center
                    lost_streak = 0

            # Tentative de ré-accrochage automatique par template matching si perdu (ex: passant)
            if barbell_obs is None and self.config.enable_template_reacquire and template_bgr.size > 0:
                rad = self.config.reacquire_search_radius_px + min(200, lost_streak * 15)
                sx0 = max(0, int(round(last_valid_center.x - rad)))
                sy0 = max(0, int(round(last_valid_center.y - rad)))
                sx1 = min(img_w, int(round(last_valid_center.x + rad)))
                sy1 = min(img_h, int(round(last_valid_center.y + rad)))
                roi = frame.image_bgr[sy0:sy1, sx0:sx1]
                if roi.shape[0] >= th and roi.shape[1] >= tw:
                    match_map = cv2.matchTemplate(roi, template_bgr, cv2.TM_CCOEFF_NORMED)
                    _, max_val, _, max_loc = cv2.minMaxLoc(match_map)
                    if float(max_val) >= self.config.reacquire_min_score:
                        rx = float(sx0 + max_loc[0])
                        ry = float(sy0 + max_loc[1])
                        reacq_bbox = BoundingBox2D(rx, ry, rx + float(tw), ry + float(th))
                        reacq_center = reacq_bbox.center
                        tracker = self._create_opencv_tracker()
                        tracker.init(frame.image_bgr, (int(round(rx)), int(round(ry)), tw, th))
                        barbell_obs = BarbellObservation(
                            reacq_center,
                            initial_selection.plate_diameter_px,
                            float(max_val),
                            TrackingStatus.TRACKED,
                            reacq_bbox,
                        )
                        last_valid_center = reacq_center
                        lost_streak = 0
                        quality_flags.append("barbell_reacquired")

            if barbell_obs is None:
                lost_streak += 1
                quality_flags.append("barbell_lost")

            observations.append(
                FrameObservation(
                    frame_index=frame.frame_index,
                    timestamp_s=frame.timestamp_s,
                    barbell=barbell_obs,
                    quality_flags=quality_flags,
                )
            )
        series = RawTimeSeries(frames=observations)
        if not series.validate_monotonicity():
            raise ValueError("La série générée n'est pas monotone")
        return series
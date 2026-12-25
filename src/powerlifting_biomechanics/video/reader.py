"""Lecture vidéo et extraction des timestamps réels via ffprobe/OpenCV."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator
import json
import subprocess
from fractions import Fraction

import numpy as np

from powerlifting_biomechanics.domain.metadata import CameraMetadata
from powerlifting_biomechanics.domain.types import CameraView


@dataclass(frozen=True)
class VideoMetadata:
    """Métadonnées techniques extraites du fichier vidéo par ffprobe.

    Attributes:
        video_path: Chemin vers le fichier vidéo analysé.
        codec_name: Codec vidéo (ex: "h264", "hevc").
        width_px: Largeur affichée en pixels (après rotation éventuelle).
        height_px: Hauteur affichée en pixels (après rotation éventuelle).
        nominal_fps: Cadence nominale (r_frame_rate), en images/seconde.
        avg_fps: Cadence moyenne réelle (avg_frame_rate), en images/seconde.
        frame_count: Nombre total de frames décodables.
        duration_s: Durée totale du flux vidéo en secondes.
        rotation_deg: Rotation issue des métadonnées (ex: 0, -90, 90).
    """

    video_path: Path
    codec_name: str
    width_px: int
    height_px: int
    nominal_fps: float
    avg_fps: float
    frame_count: int
    duration_s: float
    rotation_deg: int = 0

    def to_camera_metadata(
        self,
        view_type: CameraView = CameraView.SAGITTAL_LEFT,
    ) -> CameraMetadata:
        """Convertit vers le contrat domaine ``CameraMetadata``."""
        return CameraMetadata(
            nominal_framerate_fps=self.avg_fps,
            resolution_width=self.width_px,
            resolution_height=self.height_px,
            view_type=view_type,
        )


@dataclass(frozen=True)
class VideoFrame:
    """Frame décodée associée à son index et à son timestamp réel.

    Attributes:
        frame_index: Index 0-based dans le clip vidéo.
        timestamp_s: Instant réel en secondes (issu de ffprobe, recalé à 0.0
            sur la première frame du clip).
        image_bgr: Image NumPy de forme ``(H, W, 3)`` au format BGR (OpenCV).
    """

    frame_index: int
    timestamp_s: float
    image_bgr: np.ndarray


def probe_video_metadata(video_path: Path) -> VideoMetadata:
    """Extrait les métadonnées vidéo en appelant ``ffprobe`` en JSON.

    À implémenter :
        1. Vérifier que ``video_path`` existe (lever ``FileNotFoundError`` sinon).
        2. Appeler ``ffprobe`` via ``subprocess.run`` avec ``-of json`` pour
           récupérer ``codec_name``, ``width``, ``height``, ``r_frame_rate``,
           ``avg_frame_rate``, ``nb_frames``, ``duration`` et ``rotation``.
        3. Parser les fractions (ex: ``"30/1"``, ``"289440/9647"``) avec
           ``fractions.Fraction``.
        4. Si ``abs(rotation_deg) in (90, 270)``, inverser ``width`` et
           ``height`` pour refléter les dimensions affichées.
    """
    file = Path(video_path)
    if not file.exists():
        raise FileNotFoundError("Le fichier n'a pas été trouvé")

    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries",
        "stream=codec_name,width,height,r_frame_rate,avg_frame_rate,nb_frames,duration"
        ":stream_side_data=rotation"
        ":format=duration",
        "-of", "json",
        str(video_path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, check=True)

    payload = json.loads(result.stdout)

    if not payload.get("streams"):
        raise ValueError("Pas de metadonnées trouvées")
    
    # Extraction des metadata du payload
    stream = payload["streams"][0]
    codec_name = str(stream["codec_name"])
    width = int(stream["width"])
    height = int(stream["height"])
    nominal_fps = float(Fraction(stream["r_frame_rate"]))
    avg_fps = float(Fraction(stream["avg_frame_rate"]))
    duration_s = float(stream.get("duration") or payload["format"]["duration"])
    nb_frames_raw = stream.get("nb_frames")
    if nb_frames_raw not in (None, "", "N/A"):
        nb_frames = int(nb_frames_raw)
    else:
        nb_frames = round(duration_s * avg_fps)
    rotation_deg = 0
    for item in stream.get("side_data_list", []):
        if "rotation" in item:
            rotation_deg = int(item["rotation"])
    # Correction portrait
    if abs(rotation_deg) % 180 == 90:
        width, height = height, width

    return VideoMetadata(file, codec_name, width, height, nominal_fps, avg_fps, nb_frames, duration_s, rotation_deg)

  

def extract_frame_timestamps(
    video_path: Path,
    normalize_to_zero: bool = True,
) -> list[float]:
    """Extrait le timestamp réel (en secondes) de chaque frame via ``ffprobe``.

    Args:
        video_path: Chemin vers le fichier vidéo.
        normalize_to_zero: Si True, soustrait ``t[0]`` pour que la première
            frame soit à ``0.0 s``.

    Returns:
        Liste strictement croissante de timestamps en secondes.

    À implémenter :
        1. Appeler ``ffprobe -v error -select_streams v:0 -show_frames``
           ``-show_entries frame=best_effort_timestamp_time -of csv=p=0``.
        2. Convertir chaque ligne non vide en ``float``.
        3. Soustraire ``timestamps[0]`` si ``normalize_to_zero`` est True.
        4. Vérifier que la liste est non vide et strictement croissante.
    """
    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_frames",
        "-show_entries", "frame=best_effort_timestamp_time",
        "-of", "csv=p=0",
        str(video_path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    timestamps_raw = []
    for line in result.stdout.splitlines():
        cleaned = line.strip().split(",", maxsplit=1)[0].strip()
        if not cleaned or cleaned == "N/A":
            continue
        timestamps_raw.append(float(cleaned))
    if not timestamps_raw:
        raise ValueError("Aucun timestamp extrait par ffprobe")
    t0 = 0
    if normalize_to_zero:
        t0 = timestamps_raw[0]

    timestamps = [t - t0 for t in timestamps_raw]
    if len(timestamps) > 0 and all(b > a for a, b in zip(timestamps, timestamps[1:])):
        return timestamps
    else:
        raise ValueError("Erreur d'extraction des timestamps")


class VideoReader:
    """Lecteur séquentiel de frames associées aux timestamps réels."""

    def __init__(
        self,
        video_path: Path,
        timestamps_s: list[float] | None = None,
    ) -> None:
        self.video_path = Path(video_path)
        self._timestamps_s = timestamps_s

    def iter_frames(self) -> Iterator[VideoFrame]:
        """Itère sur les frames BGR décodées par ``cv2.VideoCapture``.

        À implémenter :
            1. Charger ``timestamps_s`` via ``extract_frame_timestamps`` si
               non fourni.
            2. Ouvrir ``cv2.VideoCapture(str(self.video_path))`` et vérifier
               ``cap.isOpened()``.
            3. Lire les frames jusqu'à la fin et produire des ``VideoFrame``
               avec ``frame_index`` et ``timestamps_s[frame_index]``.
            4. Libérer ``cap.release()`` dans un bloc ``finally``.
            5. Vérifier la cohérence du nombre de frames décodées vs timestamps.
        """
        import cv2
        if self._timestamps_s is None:
            self._timestamps_s = extract_frame_timestamps(self.video_path)
        cap = cv2.VideoCapture(str(self.video_path))
        if not cap.isOpened():
            raise RuntimeError("Echec d'ouverture de la vidéo")
        frame_index = 0
        try:
            while True:
                ok, image_bgr = cap.read()
                if not ok:
                    break
                if frame_index < len(self._timestamps_s):
                    yield VideoFrame(frame_index=frame_index, timestamp_s=self._timestamps_s[frame_index], image_bgr=image_bgr)
                else:
                    raise ValueError("Erreur de frame index")
                frame_index += 1

            # Vérifier que la vidéo est lue enitèrement
            if not(frame_index == len(self._timestamps_s)):
                raise ValueError("Lecture vidéo inachevée")

        finally:
            cap.release()

    def read_frame(self, frame_index: int) -> VideoFrame:
        """Lit une frame spécifique (utile pour l'initialisation sur la frame 0)."""
        if frame_index < 0:
            raise IndexError(f"frame_index négatif : {frame_index}")
        for frame in self.iter_frames():
            if frame.frame_index == frame_index:
                return frame
        raise IndexError(f"frame_index hors bornes : {frame_index}")

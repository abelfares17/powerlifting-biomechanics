"""Types et énumérations fondamentaux du domaine biomécanique."""

from enum import Enum


class ProofStatus(str, Enum):
    """Statut épistémologique d'une grandeur produite par le système.

    - MEASURED: Grandeur directement observée et calibrée (ex: position pixel
      convertie en mètres via référence étalon).
    - ESTIMATED: Grandeur obtenue par filtrage, lissage ou fusion avec
      intervalle de confiance (ex: vitesse filtrée, angles).
    - INFERRED: Grandeur calculée via un modèle théorique reposant sur des
      hypothèses non directement mesurables (ex: CoP sans plateforme, moments).
    - SIMULATED: Grandeur issue d'une trajectoire contrefactuelle optimisée.
    """
    MEASURED = "MEASURED"
    ESTIMATED = "ESTIMATED"
    INFERRED = "INFERRED"
    SIMULATED = "SIMULATED"


class CameraView(str, Enum):
    """Angle de vue de la caméra par rapport au sujet."""
    SAGITTAL_LEFT = "SAGITTAL_LEFT"
    SAGITTAL_RIGHT = "SAGITTAL_RIGHT"
    FRONTAL = "FRONTAL"
    UNKNOWN = "UNKNOWN"


class SquatPhase(str, Enum):
    """Phases temporelles du mouvement de squat."""
    UNRACK = "UNRACK"
    SETUP = "SETUP"
    DESCENT_START = "DESCENT_START"
    ECCENTRIC = "ECCENTRIC"
    BOTTOM_INFLECTION = "BOTTOM_INFLECTION"
    CONCENTRIC_INITIAL = "CONCENTRIC_INITIAL"
    STICKING_REGION = "STICKING_REGION"
    CONCENTRIC_FINAL = "CONCENTRIC_FINAL"
    LOCKOUT = "LOCKOUT"
    RERACK = "RERACK"


class JointType(str, Enum):
    """Articulations principales du membre inférieur et du tronc."""
    ANKLE = "ANKLE"
    KNEE = "KNEE"
    HIP = "HIP"
    TRUNK = "TRUNK"
    SHOULDER = "SHOULDER"


class AnatomicalLandmark(str, Enum):
    """Points de repère anatomiques et matériels dans le plan sagittal."""
    HEEL = "HEEL"
    TOE = "TOE"
    ANKLE = "ANKLE"
    LATERAL_MALLEOLUS = "LATERAL_MALLEOLUS"
    KNEE = "KNEE"
    LATERAL_EPICONDYLE = "LATERAL_EPICONDYLE"
    HIP = "HIP"
    GREATER_TROCHANTER = "GREATER_TROCHANTER"
    SHOULDER = "SHOULDER"
    ACROMION = "ACROMION"
    C7 = "C7"
    BARBELL_CENTER = "BARBELL_CENTER"
    BARBELL_SLEEVE = "BARBELL_SLEEVE"


class TrackingStatus(str, Enum):
    """État du suivi optique de la barre ou d'un keypoint."""
    TRACKED = "TRACKED"
    OCCLUDED = "OCCLUDED"
    INTERPOLATED = "INTERPOLATED"
    LOST = "LOST"

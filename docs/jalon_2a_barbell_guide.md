# Guide d'implémentation — Jalon 2A : Cinématique de la barre seule

Ce guide détaille étape par étape l'implémentation du premier jalon vidéo sur
`data/raw/squat_far.mov` (répétition 1 entre `00:42,51` et `00:45,51`).

**Objectif du jalon :** partir d'un clip vidéo réel et produire automatiquement :
1. la trajectoire calibrée de la barre $(X(t), Y(t))$ en mètres ;
2. sa vitesse $(V_X(t), V_Y(t))$ et son accélération exploratoire $(a_X(t), a_Y(t))$ après filtrage passe-bas ;
3. la segmentation des phases (descente, bottom, sticking region, lockout) ;
4. les métriques clés (amplitude verticale, dérive horizontale, MPV, pic de vitesse, vitesse minimale au sticking point, durées) avec leurs incertitudes.

---

## Architecture et fichiers créés

Les squelettes de code (contrats, dataclasses, signatures et docstrings) sont déjà
en place dans le dépôt :

| Étape | Module | Rôle |
| --- | --- | --- |
| 0 | `data/interim/squat_far_rep1.mp4` | Découpe + conversion `.mov` (HEVC) → `.mp4` (H.264) |
| 1 | `src/powerlifting_biomechanics/video/reader.py` | Métadonnées `ffprobe`, timestamps réels, lecture OpenCV |
| 2 | `src/powerlifting_biomechanics/barbell/tracker.py` | Sélection 1-clic (manchon + disque) et suivi CSRT |
| 3 | `src/powerlifting_biomechanics/calibration/barbell_plane.py` | Conversion pixels → mètres (plan de la barre) + incertitude |
| 4 | `src/powerlifting_biomechanics/state_estimation/barbell_kinematics.py` | Imputation spline, Butterworth phase nulle, dérivation |
| 5 | `src/powerlifting_biomechanics/biomechanics/barbell_phases.py` | Segmentation des phases et calcul des métriques barre |
| 6 | `src/powerlifting_biomechanics/pipelines/barbell_pipeline.py` | Orchestration bout-en-bout et export JSON |

Tous ces modules réutilisent directement les structures existantes de
`src/powerlifting_biomechanics/domain/` (`Point2D`, `BoundingBox2D`,
`BarbellObservation`, `FrameObservation`, `RawTimeSeries`, `KinematicState1D`,
`KinematicPoint2D`, `FilteredFrameState`, `PhaseEvent`, `PhaseInterval`,
`SquatPhaseSegmentation`, `MetricValue`).

---

## Étape 0 — Préparer la vidéo et l'environnement

### 0.1 Diagnostic de `data/raw/squat_far.mov`
L'inspection `ffprobe` donne :
- **Codec :** `hevc` (H.265)
- **Dimensions codées :** `1852 × 1042` avec métadonnée **`rotation: -90`** (affiché en portrait `1042 × 1852`)
- **Cadence :** `30.00 fps` (`r_frame_rate = 30/1`, `avg_frame_rate = 289440/9647 ≈ 30.003 fps`)
- **Durée totale :** `80.39 s` (`2412` frames)

### 0.2 Pourquoi convertir et découper en `.mp4` (H.264) ?
1. OpenCV lit plus fiablement le H.264 en `.mp4` que le HEVC `.mov` iPhone.
2. En réencodant sans `-c copy`, `ffmpeg` applique automatiquement la rotation `-90°` dans les pixels : le fichier de travail sera directement en portrait `1042 × 1852` avec `rotation = 0`.
3. Découper autour de la répétition 1 avec **1 seconde de marge** avant et après (`00:41.50` → `00:46.50`, soit 5 s ≈ 150 frames) rend le tracking et le débogage quasi instantanés.

**Ne jamais modifier `data/raw/squat_far.mov`.** Générer la copie de travail dans `data/interim/` :

```bash
mkdir -p data/interim

ffmpeg -ss 41.50 -to 46.50 -i data/raw/squat_far.mov \
  -map 0:v:0 -c:v libx264 -crf 18 -preset fast -pix_fmt yuv420p \
  -fps_mode passthrough -an \
  data/interim/squat_far_rep1.mp4
```

Vérifier ensuite que le clip est bien en portrait (`1042 × 1852`) et sans rotation résiduelle :

```bash
ffprobe -v error -select_streams v:0 \
  -show_entries stream=codec_name,width,height,r_frame_rate,avg_frame_rate,nb_frames,duration \
  -of json data/interim/squat_far_rep1.mp4
```

### 0.3 Dépendance Python à installer
Pour disposer du tracker **CSRT** (`cv2.TrackerCSRT_create` / `cv2.legacy.TrackerCSRT_create`), installer **`opencv-contrib-python`** (et non `opencv-python` seul) dans ton environnement virtuel :

```bash
pip install opencv-contrib-python
```

---

## Étape 1 — Ingestion vidéo et timestamps réels (`video/reader.py`)

### Signatures à implémenter
- `probe_video_metadata(video_path: Path) -> VideoMetadata`
- `extract_frame_timestamps(video_path: Path, normalize_to_zero: bool = True) -> list[float]`
- `VideoReader.iter_frames(self) -> Iterator[VideoFrame]`
- `VideoReader.read_frame(self, frame_index: int) -> VideoFrame`

### Variables importantes
- `frame_index` (`int`) : index 0-based de la frame dans le clip.
- `timestamp_s` (`float`) : instant réel de la frame en secondes, issu de `best_effort_timestamp_time` via `ffprobe`, recalé à `0.0` sur la frame 0 :
  $$t_k = t_k^{\text{raw}} - t_0^{\text{raw}}$$
  Ne jamais utiliser `frame_index / 30.0`, car les vidéos iPhone peuvent avoir une cadence légèrement variable (VFR).
- `nominal_fps` vs `avg_fps` : parsés depuis des chaînes fractionnaires (`"30/1"`, `"289440/9647"`) avec `float(Fraction(s))`.
- `rotation_deg` : lu dans `stream["side_data_list"]` (clé `"rotation"`). Si `abs(rotation_deg) in (90, 270)`, permuter `width_px` et `height_px`.

### Points d'attention
- Toujours appeler `cap.release()` dans un bloc `finally`.
- Importer `cv2` à l'intérieur des méthodes (`import cv2`) afin que le package reste importable dans les environnements de test sans OpenCV.
- Vérifier que `len(timestamps_s) > 0` et que `timestamps_s[k] > timestamps_s[k - 1]` pour tout $k \ge 1$.

---

## Étape 2 — Suivi optique de la barre (`barbell/tracker.py`)

### Signatures à implémenter
- `select_initial_barbell_interactive(first_frame_bgr: np.ndarray, frame_index: int = 0) -> InitialBarbellSelection`
- `BarbellTracker._create_opencv_tracker(self) -> object`
- `BarbellTracker.track_sequence(self, frames: Iterable[VideoFrame], initial_selection: InitialBarbellSelection) -> RawTimeSeries`

### Variables importantes
- `sleeve_bbox_px` (`BoundingBox2D`) : boîte englobante `(umin, vmin, umax, vmax)` autour du **manchon/centre de la barre** sur la frame 0.
  - Conseil pratique sur `squat_far_rep1.mp4` : encadrer la bague noire + l'embout rouge/gris au centre du disque (une boîte d'environ 60–90 px de côté), bien centrée sur l'axe. C'est la zone la plus contrastée et la plus stable.
- `plate_diameter_px` (`float`) : diamètre en pixels du disque extérieur (450 mm) sur la frame 0. En sélectionnant le disque avec `cv2.selectROI`, on obtient `(x, y, w, h)` et on prend :
  $$D_{\text{plate,px}} = \frac{w + h}{2}$$
- `center_px` (`Point2D`) : centre de la boîte suivie à chaque frame :
  $$u_k = x_k + \frac{w_k}{2}, \qquad v_k = y_k + \frac{h_k}{2}$$

### Logique de détection d'outliers (sauts aberrants)
À chaque frame $k \ge 1$ :
1. Appeler `ok, (x, y, w, h) = tracker.update(frame.image_bgr)`.
2. Calculer le saut euclidien par rapport à la dernière position valide :
   $$\Delta d_k = \sqrt{(u_k - u_{\text{prev}})^2 + (v_k - v_{\text{prev}})^2}$$
3. Si `not ok` ou $\Delta d_k > \text{max\_jump\_px\_per\_frame}$ :
   - créer une `BarbellObservation` avec `tracking_status=TrackingStatus.LOST` et `confidence=0.0` (ou `barbell=None` dans `FrameObservation`, avec `quality_flags=["barbell_lost"]`).
4. Sinon :
   - créer `BarbellObservation(center_px=center, plate_diameter_px=initial_selection.plate_diameter_px, confidence=1.0, tracking_status=TrackingStatus.TRACKED, bbox_px=bbox)`.

> **Astuce compatibilité OpenCV :** selon la version d'`opencv-contrib-python`, CSRT se trouve dans `cv2.TrackerCSRT_create()` ou `cv2.legacy.TrackerCSRT_create()`. Gérer les deux dans `_create_opencv_tracker`.

---

## Étape 3 — Calibration du plan de la barre (`calibration/barbell_plane.py`)

### Signatures à implémenter
- `BarbellPlaneCalibration.scale_m_per_px` (`@property -> float`)
- `BarbellPlaneCalibration.scale_uncertainty_m_per_px` (`@property -> float`)
- `BarbellPlaneCalibration.pixel_to_world(self, point_px: Point2D) -> Point2D`
- `BarbellPlaneCalibration.position_uncertainty_m(self, point_px: Point2D) -> tuple[float, float]`

### Formules exactes

1. **Facteur d'échelle métrique** (mètres par pixel) :
   $$s = \frac{D_{\text{plate,m}}}{D_{\text{plate,px}}} \qquad \text{avec } D_{\text{plate,m}} = 0{,}450\text{ m}$$

2. **Incertitude type sur l'échelle** (propagation au premier ordre sur $s = D / D_{\text{px}}$) :
   $$u(s) = \left|\frac{\partial s}{\partial D_{\text{px}}}\right| u(D_{\text{px}}) = s \cdot \frac{u(D_{\text{px}})}{D_{\text{plate,px}}}$$

3. **Conversion pixels $(u, v)$ → monde sagittal $(X, Y)$ en mètres :**
   - Dans l'image : $u$ va vers la droite, $v$ va vers le bas.
   - Dans le monde sagittal : $X$ va vers l'avant de l'athlète (sens du regard), $Y$ va vers le haut.
   - Dans `squat_far.mov`, tu regardes vers la **gauche** de l'image ⇒ `facing_sign = -1`.

   $$\Delta x = \text{facing\_sign} \cdot s \cdot (u - u_0)$$
   $$\Delta y = -s \cdot (v - v_0)$$

   Avec une éventuelle correction d'inclinaison caméra $\alpha = \text{camera\_roll\_rad}$ :
   $$\begin{pmatrix} X \\ Y \end{pmatrix} = \begin{pmatrix} \cos\alpha & -\sin\alpha \\ \sin\alpha & \cos\alpha \end{pmatrix} \begin{pmatrix} \Delta x \\ \Delta y \end{pmatrix}$$

4. **Propagation d'incertitude sur $(X, Y)$** (cf. `docs/model_specification.md` §7.1) :
   $$u_c(X) = \sqrt{\big((u - u_0)\, u(s)\big)^2 + \big(s \cdot u_{\text{px}}\big)^2}$$
   $$u_c(Y) = \sqrt{\big((v - v_0)\, u(s)\big)^2 + \big(s \cdot u_{\text{px}}\big)^2}$$

> **Rappel scientifique :** cette échelle $s$ n'est valide que dans le **plan du disque** (donc pour `bar_center`). Elle ne devra **pas** être réutilisée telle quelle pour les segments jambe/hanche au Jalon 2B à cause de la parallaxe.

---

## Étape 4 — Filtrage et estimation cinématique (`state_estimation/barbell_kinematics.py`)

### Signatures à implémenter
- `summarize_sampling_rate(timestamps_s: Sequence[float]) -> tuple[float, float]`
- `BarbellKinematicsEstimator.interpolate_missing(self, timestamps_s: np.ndarray, values: np.ndarray, valid_mask: np.ndarray) -> np.ndarray`
- `BarbellKinematicsEstimator.lowpass_filter(self, values: np.ndarray, sampling_rate_hz: float) -> np.ndarray`
- `BarbellKinematicsEstimator.differentiate(self, timestamps_s: np.ndarray, positions_m: np.ndarray) -> tuple[np.ndarray, np.ndarray]`
- `BarbellKinematicsEstimator.estimate(self, raw_series: RawTimeSeries, calibration: BarbellPlaneCalibration) -> list[FilteredFrameState]`

### Formules et étapes de calcul

1. **Diagnostic de la fréquence d'échantillonnage :**
   $$\Delta t_k = t_{k+1} - t_k, \qquad f_s = \frac{1}{\operatorname{median}(\Delta t_k)}, \qquad \text{jitter}_{\max} = \max_k \left|\Delta t_k - \operatorname{median}(\Delta t)\right|$$

2. **Imputation des frames perdues :**
   - Construire `valid_mask[k]` = True si `frame.barbell is not None`, `tracking_status == TRACKED` et `confidence >= min_confidence`.
   - Vérifier que le plus grand nombre de `False` consécutifs $\le$ `max_consecutive_missing_frames` (sinon lever `ValueError`).
   - Imputer $X(t)$ et $Y(t)$ indépendamment par `scipy.interpolate.CubicSpline(t[valid_mask], val[valid_mask])(t)`.

3. **Filtre passe-bas de Butterworth ordre 4 à phase nulle :**
   - Fréquence de Nyquist : $f_{\text{nyq}} = f_s / 2$ (à 30 ips, $f_{\text{nyq}} = 15\text{ Hz}$).
   - Fréquence normalisée : $W_n = f_c / f_{\text{nyq}}$ (avec $f_c = 4{,}0\text{ Hz}$ par défaut ⇒ $W_n \approx 0{,}267$).
   - `b, a = scipy.signal.butter(order, Wn, btype="low")`
   - `x_filt = scipy.signal.filtfilt(b, a, x_imputed)` (idem pour `y_filt`).
   - Le passage aller-retour `filtfilt` annule tout déphasage temporel ($\phi(\omega) \equiv 0$).

4. **Dérivation numérique (jamais sur données brutes !) :**
   $$V_X(t) = \frac{d\hat{X}}{dt}, \quad a_X(t) = \frac{dV_X}{dt}, \qquad V_Y(t) = \frac{d\hat{Y}}{dt}, \quad a_Y(t) = \frac{dV_Y}{dt}$$
   Implémentation recommandée avec `numpy.gradient` (supporte les $\Delta t$ non uniformes) :
   ```python
   v = np.gradient(positions_m, timestamps_s, edge_order=2)
   a = np.gradient(v, timestamps_s, edge_order=2)
   ```

5. **Incertitude sur vitesse et accélération (approximation différences finies centrées) :**
   Avec $\Delta t = 1 / f_s$ et l'incertitude de position $u_c(Y)$ :
   $$u(V_Y) \approx \frac{u_c(Y)}{\sqrt{2}\,\Delta t}, \qquad u(a_Y) \approx \frac{\sqrt{6}\,u_c(Y)}{\Delta t^2}$$
   *(À 30 ips, $\Delta t \approx 0{,}0333\text{ s}$ : l'incertitude sur $a_Y$ est élevée ; conformément à `docs/video_annotation_protocol.md` §3, l'accélération reste donc de statut exploratoire.)*

6. **Construction des `FilteredFrameState` :**
   Pour chaque frame $k$, remplir `KinematicState1D` pour `x` et `y` avec `proof_status=ProofStatus.ESTIMATED` et retourner la liste complète.

---

## Étape 5 — Segmentation des phases et métriques (`biomechanics/barbell_phases.py`)

### Signatures à implémenter
- `BarbellPhaseSegmenter.segment(self, lift_id: str, states: Sequence[FilteredFrameState]) -> SquatPhaseSegmentation`
- `BarbellPhaseSegmenter.compute_metrics(self, states: Sequence[FilteredFrameState], segmentation: SquatPhaseSegmentation) -> BarbellRepMetrics`

### Algorithme déterministe de segmentation

Soient les tableaux extraits de `states` : `t[k]`, `x[k]`, `y[k]`, `vy[k]`, `ay[k]`.

1. **Point bas (`BOTTOM_INFLECTION`) :**
   $$i_{\text{bottom}} = \arg\min_k y[k]$$
   Vérifier que l'amplitude verticale $\max(y) - y[i_{\text{bottom}}] \ge \text{min\_bar\_displacement\_m}$ (sinon lever `ValueError` : pas de répétition détectée).

2. **Amorce de descente (`DESCENT_START`) :**
   - Chercher avant $i_{\text{bottom}}$ le premier bloc d'au moins `min_descent_consecutive_frames` frames consécutives où $V_Y[k] < -0{,}05\text{ m/s}$ qui descend continûment jusqu'au bottom.
   - Alternative robuste (en remontant depuis $i_{\text{bottom}}$) : reculer tant que $V_Y[k] < -0{,}05\text{ m/s}$ (en tolérant éventuellement un petit plateau), le premier index trouvé est $i_{\text{descent}}$.
   - La phase `SETUP` correspond à $[0, i_{\text{descent}}]$, et `ECCENTRIC` à $[i_{\text{descent}}, i_{\text{bottom}}]$.

3. **Verrouillage (`LOCKOUT`) :**
   - Après $i_{\text{bottom}}$, chercher le premier index $i_{\text{lockout}}$ tel que :
     - la barre soit revenue près de la hauteur initiale (ex: $y[k] \ge y[i_{\text{descent}}] - 0{,}05\text{ m}$, ou au moins 90 % de l'amplitude verticale) ;
     - ET $|V_Y[k]| < 0{,}03\text{ m/s}$ pendant au moins `min_lockout_consecutive_frames` frames consécutives (ou à défaut le maximum local de $y$ après $i_{\text{bottom}}$).

4. **Sticking Region (`CONCENTRIC_INITIAL`, `STICKING_REGION`, `CONCENTRIC_FINAL`) :**
   Sur la fenêtre concentrique $[i_{\text{bottom}}, i_{\text{lockout}}]$ où $V_Y > 0$ :
   - Détecter les maxima locaux de $V_Y$ (ex. `scipy.signal.find_peaks(vy_conc)`).
   - Si on observe un premier pic $V_{\max,1}$ à $i_{v\max1}$, suivi d'un minimum local $V_{\min}$ à $i_{v\min}$ (avec $V_{\min} < V_{\max,1}$), puis d'une ré-accélération vers un second pic $V_{\max,2} > V_{\min}$ :
     - `CONCENTRIC_INITIAL` = $[i_{\text{bottom}}, i_{v\max1}]$
     - `STICKING_REGION` = $[i_{v\max1}, i_{v\min}]$ (zone de ralentissement $a_Y \le 0$)
     - `CONCENTRIC_FINAL` = $[i_{v\min}, i_{\text{lockout}}]$
   - Si la remontée ne présente qu'un seul pic (répétition rapide/submaximale sans sticking region marquée) : ne pas inventer de `STICKING_REGION`, laisser `sticking_min_velocity_mps = None`.

### Formules des métriques (`compute_metrics`)

Sur la fenêtre active $[i_{\text{descent}}, i_{\text{lockout}}]$ et la fenêtre concentrique $[i_{\text{bottom}}, i_{\text{lockout}}]$ :

- **Amplitude verticale (ROM) :**
  $$\text{ROM}_Y = y[i_{\text{descent}}] - y[i_{\text{bottom}}] \quad (\text{m})$$
- **Dérive horizontale de la barre :**
  $$\Delta X_{\text{bar}} = 1000 \cdot \left(\max_{k \in [i_{\text{descent}}, i_{\text{lockout}}]} x[k] - \min_{k \in [i_{\text{descent}}, i_{\text{lockout}}]} x[k]\right) \quad (\text{mm})$$
- **Vitesse moyenne concentrique (MCV) :**
  $$\text{MCV} = \frac{1}{N_{\text{conc}}} \sum_{k=i_{\text{bottom}}}^{i_{\text{lockout}}} V_Y[k] \quad (\text{m/s})$$
- **Vitesse moyenne propulsive (MPV) :**
  Moyenne de $V_Y[k]$ sur les frames concentriques où $V_Y[k] > 0$ et $a_Y[k] \ge a_{\text{seuil}}$ (par défaut $-9{,}81\text{ m/s}^2$, convention Sanchez-Medina).
- **Pic de vitesse concentrique :**
  $$V_{\text{peak}} = \max_{k \in [i_{\text{bottom}}, i_{\text{lockout}}]} V_Y[k] \quad (\text{m/s})$$
- **Durées :**
  $$T_{\text{ecc}} = t[i_{\text{bottom}}] - t[i_{\text{descent}}], \qquad T_{\text{conc}} = t[i_{\text{lockout}}] - t[i_{\text{bottom}}], \qquad T_{\text{tot}} = T_{\text{ecc}} + T_{\text{conc}}$$

---

## Étape 6 — Pipeline bout-en-bout (`pipelines/barbell_pipeline.py`)

Implémenter `run_barbell_pipeline(config, initial_selection=None)` pour enchaîner les 5 briques et écrire les artefacts JSON dans `data/processed/squat_far_rep1/`.

Tu pourras ensuite l'appeler depuis un petit script mince `scripts/run_barbell_rep.py` :

```python
from pathlib import Path
from powerlifting_biomechanics.pipelines.barbell_pipeline import (
    BarbellPipelineConfig,
    run_barbell_pipeline,
)

config = BarbellPipelineConfig(
    lift_id="squat_far_rep1",
    video_path=Path("data/interim/squat_far_rep1.mp4"),
    output_dir=Path("data/processed/squat_far_rep1"),
    facing_sign=-1,  # athlète tourné vers la gauche dans squat_far.mov
)
result = run_barbell_pipeline(config)
print(result.metrics)
```

---

## Critères de validation du Jalon 2A (sur `squat_far_rep1.mp4`)

Une fois ton implémentation terminée, vérifie ces ordres de grandeur physiques :

1. **Tracking :** 0 frame `LOST` (ou $\le 2$ frames imputées) sur les ~150 frames du clip ; aucune dérive de la boîte CSRT hors du manchon à la fin de la rep.
2. **Calibration :** sur `squat_far_rep1.mp4` (`1042 × 1852`), le disque de 450 mm fait environ 260–340 px de diamètre ⇒ $s \approx 0{,}0013\text{ à }0{,}0018\text{ m/px}$.
3. **Amplitude verticale :** $\text{ROM}_Y \in [0{,}50\text{ m},\ 0{,}75\text{ m}]$ (ordre de grandeur réaliste d'un squat complet).
4. **Durée totale :** $T_{\text{tot}} \approx 2{,}5\text{ à }3{,}5\text{ s}$ (cohérent avec ton repère `00:42,51` → `00:45,51`).
5. **Vitesses :** $V_Y < 0$ pendant toute la descente, $V_Y \approx 0$ au bottom, $V_Y > 0$ pendant la remontée, avec $\text{MCV} \in [0{,}25,\ 0{,}80]\text{ m/s}$ selon la charge/RPE.
6. **Test de non-régression synthétique :** créer un test dans `tests/synthetic/` avec une sinusoïde connue $Y(t) = A\cos(\omega t)$ + bruit gaussien $\sigma = 2\text{ mm}$ pour vérifier que `BarbellKinematicsEstimator` retrouve position, vitesse et `i_bottom` à mieux que $1\text{ frame}$ près.

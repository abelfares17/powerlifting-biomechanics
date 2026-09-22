# Contrats de Données & Schémas d'Échange (Version 1.0)

Ce document définit les formats concrets des structures échangées entre les modules applicatifs de `src/powerlifting_biomechanics/`. L'objectif est d'assurer un découplage total : aucun module ne doit dépendre des formats internes d'un autre module.

Toutes les grandeurs physiques sont exprimées dans les **unités du Système International (SI)** :
- Longueurs / Positions : mètres ($\text{m}$)
- Temps : secondes ($\text{s}$)
- Vitesses : mètres par seconde ($\text{m/s}$)
- Accélérations : mètres par seconde carrée ($\text{m/s}^2$)
- Masses : kilogrammes ($\text{kg}$)
- Angles : degrés ($\text{deg}$) ou radians ($\text{rad}$) avec mention explicite.

---

## 1. Vocabulaire de Preuve (`ProofStatus`)

Chaque grandeur mesurée ou calculée possède un statut épistémologique explicite :
- `MEASURED` : Grandeur issue directement d'une observation optique calibrée (ex: position pixel convertie en mètres via disque 450 mm).
- `ESTIMATED` : Grandeur obtenue par lissage/fusion/filtrage avec intervalle de confiance quantifié (ex: vitesse filtrée, angle articulaire lissé).
- `INFERRED` : Grandeur calculée via un modèle théorique reposant sur des hypothèses non directement mesurables (ex: moment de force estimé, CoP sans plateforme).
- `SIMULATED` : Grandeur issue d'une trajectoire contrefactuelle optimisée.

---

## 2. Entrées d'Analyse (`AnalysisInput`)

Représente l'ensemble des données fournies au système avant traitement vidéo.

```json
{
  "athlete_id": "ath_01928a",
  "lift_id": "lift_squat_20260920_001",
  "video_path": "data/raw/squat_180kg_lateral.mp4",
  "barbell_mass_kg": 180.0,
  "athlete_mass_kg": 85.2,
  "athlete_height_m": 1.78,
  "anthropometry": {
    "femur_length_m": 0.44,
    "tibia_length_m": 0.41,
    "torso_length_m": 0.52,
    "foot_length_m": 0.27,
    "measurement_tolerance_m": 0.01
  },
  "camera_metadata": {
    "nominal_framerate_fps": 60.0,
    "resolution_width": 1920,
    "resolution_height": 1080,
    "view_type": "SAGITTAL_LEFT"
  },
  "config_version": "1.0.0"
}
```

---

## 3. Observations Temporelles Brutes (`RawObservations`)

Produites par les couches `video`, `pose` et `barbell`.

### 3.1 Point ou Keypoint 2D (`Keypoint2D`)
```json
{
  "name": "left_knee",
  "u_px": 942.5,
  "v_px": 612.3,
  "confidence": 0.94,
  "is_visible": true
}
```

### 3.2 Observation de la Barre (`BarbellObservation`)
```json
{
  "center_u_px": 912.0,
  "center_v_px": 340.5,
  "plate_diameter_px": 184.2,
  "confidence": 0.98,
  "tracking_status": "TRACKED"
}
```

### 3.3 Observation d'une Frame (`FrameObservation`)
```json
{
  "frame_index": 142,
  "timestamp_s": 2.3667,
  "barbell": { ... },
  "keypoints": {
    "ankle": { ... },
    "knee": { ... },
    "hip": { ... },
    "shoulder": { ... },
    "heel": { ... },
    "toe": { ... }
  },
  "quality_flags": ["NO_OCCLUSION"]
}
```

---

## 4. État Reconstruit Filtré (`FilteredKinematicState`)

Produit par la couche `state_estimation` après filtrage temporel et projection métrique dans $\mathcal{R}_{world}$.

```json
{
  "timestamp_s": 2.3667,
  "frame_index": 142,
  "scale_m_per_px": 0.002443,
  "barbell": {
    "position_x_m": 0.124,
    "position_y_m": 0.982,
    "velocity_x_mps": 0.012,
    "velocity_y_mps": -0.245,
    "acceleration_x_mps2": 0.05,
    "acceleration_y_mps2": 0.82,
    "uncertainty_y_m": 0.004,
    "proof_status": "ESTIMATED"
  },
  "joints": {
    "knee": {
      "angle_deg": 84.5,
      "angular_velocity_deg_s": -42.1,
      "angular_acceleration_deg_s2": 110.2,
      "uncertainty_deg": 2.1,
      "proof_status": "ESTIMATED"
    },
    "hip": {
      "angle_deg": 68.2,
      "angular_velocity_deg_s": -50.4,
      "angular_acceleration_deg_s2": 95.0,
      "uncertainty_deg": 2.5,
      "proof_status": "ESTIMATED"
    },
    "trunk": {
      "inclination_deg": 52.0,
      "angular_velocity_deg_s": -8.3,
      "uncertainty_deg": 1.8,
      "proof_status": "ESTIMATED"
    }
  },
  "constraint_violations": []
}
```

---

## 5. Segmentation des Phases (`SquatPhaseSegmentation`)

Produit par la couche `biomechanics`.

```json
{
  "lift_id": "lift_squat_20260920_001",
  "events": [
    { "phase": "SETUP_COMPLETED", "timestamp_s": 1.20, "frame_index": 72, "confidence": 0.95 },
    { "phase": "DESCENT_START", "timestamp_s": 1.45, "frame_index": 87, "confidence": 0.98 },
    { "phase": "BOTTOM_INFLECTION", "timestamp_s": 2.65, "frame_index": 159, "confidence": 0.99 },
    { "phase": "STICKING_START", "timestamp_s": 2.85, "frame_index": 171, "confidence": 0.90 },
    { "phase": "STICKING_LOWEST_VELOCITY", "timestamp_s": 3.05, "frame_index": 183, "confidence": 0.92 },
    { "phase": "STICKING_EXIT", "timestamp_s": 3.25, "frame_index": 195, "confidence": 0.88 },
    { "phase": "LOCKOUT", "timestamp_s": 3.80, "frame_index": 228, "confidence": 0.97 }
  ]
}
```

---

## 6. Rapport Final d'Analyse (`AnalysisReport`)

Produit par la couche `reporting`.

```json
{
  "report_id": "rep_20260920_001",
  "lift_id": "lift_squat_20260920_001",
  "created_at": "2026-09-20T18:30:00Z",
  "metrics": {
    "bar_horizontal_drift_mm": {
      "value": 34.2,
      "unit": "mm",
      "uncertainty": 4.1,
      "proof_status": "ESTIMATED"
    },
    "mean_propulsive_velocity_mps": {
      "value": 0.42,
      "unit": "m/s",
      "uncertainty": 0.03,
      "proof_status": "ESTIMATED"
    },
    "sticking_min_velocity_mps": {
      "value": 0.18,
      "unit": "m/s",
      "uncertainty": 0.02,
      "proof_status": "ESTIMATED"
    },
    "ipf_depth_margin_mm": {
      "value": 18.5,
      "unit": "mm",
      "uncertainty": 5.0,
      "proof_status": "ESTIMATED"
    }
  },
  "ipf_verdict": {
    "is_depth_valid": true,
    "confidence": 0.95
  },
  "warnings": [],
  "artifacts": {
    "annotated_video": "data/processed/squat_annotated.mp4",
    "kinematic_curves_json": "data/processed/curves.json"
  }
}
```

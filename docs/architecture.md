# Architecture

## Principe

Le pipeline est organisé en couches afin de ne pas confondre observation,
estimation et inférence mécanique :

```text
vidéo + anthropométrie + protocole de capture
                    |
                    v
       video -> pose + barbell + calibration
                    |
                    v
             state_estimation
                    |
                    v
               biomechanics
                    |
                    v
               optimization
                    |
                    v
       visualization + reporting
```

`pipelines` orchestre ces composants, mais ne porte pas leur logique métier.
`domain` contient les schémas échangés entre composants. Une couche ne doit
pas lire directement les fichiers internes d'une autre couche.

## Modules

| Module | Responsabilité | Hors périmètre |
| --- | --- | --- |
| `video` | Décodage, métadonnées, normalisation et sélection du lift | Pose et mesures biomécaniques |
| `pose` | Keypoints 2D et confiance du modèle | Filtrage physique et coaching |
| `barbell` | Détection et suivi de la barre | Détection des articulations |
| `calibration` | Repères, échelle et contrôles de vue | Optimisation du mouvement |
| `state_estimation` | Fusion, lissage, contraintes segmentaires et incertitude | Interprétation technique |
| `biomechanics` | Angles, phases et métriques mécaniques documentées | Mesures non identifiables depuis les entrées |
| `optimization` | Contre-factuels locaux sous contraintes | Conseils non traçables vers une fonction objectif |
| `visualization` | Courbes, overlays et vues comparatives | Calcul des métriques |
| `reporting` | Sérialisation et restitution avec incertitude | Production de mesures |

## Sens des dépendances

- Tous les modules peuvent dépendre de `domain`.
- `state_estimation` consomme les sorties de perception et de calibration.
- `biomechanics` consomme un état reconstruit, jamais des keypoints bruts.
- `optimization` consomme un modèle biomécanique et une trajectoire observée.
- `reporting` ne modifie aucun résultat scientifique.
- Les notebooks importent `src`; aucun code requis par le pipeline ne vit
  uniquement dans un notebook.

## Artefacts par exécution

Chaque analyse devrait produire un identifiant d'exécution et conserver :

1. les métadonnées d'entrée et la configuration ;
2. les observations brutes avec scores de confiance ;
3. l'état reconstruit avec incertitudes ;
4. les métriques calculées et leur version ;
5. les visualisations et le rapport final ;
6. les versions de code et de modèles utilisées.


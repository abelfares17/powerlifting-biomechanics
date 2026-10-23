# Powerlifting Biomechanics

Outils d'analyse cinématique et, à terme, biomécanique de mouvements de
powerlifting. Le premier périmètre est volontairement limité au squat filmé
de profil avec une caméra fixe.

La proposition scientifique complète est disponible dans
[`powerlifting_biomechanics_project.md`](powerlifting_biomechanics_project.md).

## Périmètre du premier MVP

Entrées : vidéo, charge, masse et taille de l'athlète, longueurs du fémur,
du tibia et du torse.

Sorties : vidéo annotée, cinématique de la barre, angles hanche/genou/torse,
phases du squat et incertitudes associées.

Le MVP est cinématique : il ne prétend pas encore estimer des forces internes
ou prescrire une technique optimale.

## Organisation

- `docs/` : périmètre, hypothèses, contrats de données et validation ;
- `configs/` : configurations reproductibles des pipelines ;
- `data/` : données locales non versionnées et petits jeux de référence ;
- `src/powerlifting_biomechanics/` : package applicatif ;
- `tests/` : tests unitaires, synthétiques, de validation et de non-régression ;
- `experiments/` et `notebooks/` : exploration, hors logique de production ;
- `scripts/` : points d'entrée minces appelant le package.

Voir [`docs/architecture.md`](docs/architecture.md) pour les responsabilités
et le sens des dépendances.

## Protocoles et évolution du modèle

- [`docs/video_annotation_protocol.md`](docs/video_annotation_protocol.md) :
  sélection, préparation et annotation des vidéos de squat ;
- [`docs/model_evolution.md`](docs/model_evolution.md) : modèle actuel,
  améliorations possibles, faisabilité et données requises.


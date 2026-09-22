# Hypothèses et limites

Chaque hypothèse doit être reliée à un test, un indicateur de validité ou une
incertitude propagée.

## MVP sagittal 2D

- La caméra est fixe, approximativement perpendiculaire au plan du mouvement.
- Le lifter et la barre restent suffisamment proches du plan sagittal observé.
- Le sol est visible et le protocole fournit une référence d'échelle fiable.
- Les longueurs segmentaires sont constantes pendant une analyse.
- Une keypoint 2D est une observation bruitée, pas l'état articulaire vrai.
- Les dérivées temporelles sont calculées après lissage et avec leur
  sensibilité aux paramètres de filtre.
- Sans mesure de forces externes, les charges internes restent dépendantes du
  modèle et ne sont pas des mesures directes.

## Vocabulaire de preuve

- **Mesuré** : directement relié à une observation calibrée.
- **Estimé** : obtenu par fusion ou filtrage, avec une incertitude quantifiée.
- **Inféré** : dépend d'un modèle et de ses hypothèses.
- **Simulé** : produit par une trajectoire contrefactuelle.


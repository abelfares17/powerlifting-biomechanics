# Visualiser un squat optimisé

Le module `squat.py` affiche une répétition déjà calculée. La chaîne complète
est donc : mensurations → modèle cinématique → optimisation → répétition →
visualisation.

Par défaut, le bottom est calculé avec un proxy sagittal du critère IPF : le
point de hanche est placé 1 cm sous le point de genou.

## Démarrage rapide avec mensurations

Depuis la racine du projet :

```bash
.venv/bin/python experiments/visualize_optimized_squat.py \
  --femur 0.47 \
  --tibia 0.40 \
  --torso 0.54 \
  --foot 0.26 \
  --athlete-mass 70 \
  --barbell-mass 140
```

Ces valeurs sont aussi les valeurs par défaut du script. La commande courte
équivalente est donc :

```bash
.venv/bin/python experiments/visualize_optimized_squat.py
```

Les longueurs sont exprimées en mètres : genou–hanche pour le fémur,
cheville–genou pour le tibia, hanche–épaule pour le tronc et talon–orteils
pour le pied. Le script ouvre une vue statique de la trajectoire et une
animation de la répétition.

Les paramètres disponibles sont affichés avec :

```bash
.venv/bin/python experiments/visualize_optimized_squat.py --help
```

## Utilisation depuis Python

```python
from matplotlib import pyplot as plt

from experiments.visualize_optimized_squat import build_example_repetition
from powerlifting_biomechanics.biomechanics.trajectory_diagnostics import (
    analyze_repetition,
)
from powerlifting_biomechanics.visualization import (
    animate_squat_repetition,
    plot_squat_trajectory,
)

repetition = build_example_repetition(
    femur_length_m=0.47,
    tibia_length_m=0.40,
    torso_length_m=0.54,
    foot_length_m=0.26,
    athlete_mass_kg=70.0,
    barbell_mass_kg=140.0,
)

print(analyze_repetition(repetition).to_text())
plot_squat_trajectory(repetition)
_, animation = animate_squat_repetition(repetition)
plt.show()
```

Il faut conserver la variable `animation` jusqu'à `plt.show()`. Pour exporter
la répétition :

```python
animation.save("squat.gif", writer="pillow", fps=15)
```

## Paramètres importants

- `bottom_bar_height_m` ou `--bottom-height` fixe la hauteur minimale de la
  barre. Sans valeur, l'exemple calcule automatiquement une hauteur compatible
  avec la profondeur cible.
- `ipf_depth_margin_m` ou `--depth-margin` règle la marge verticale du proxy
  de profondeur. Sa valeur par défaut est `0.01`, soit 1 cm.
- `knee_capacity_nm` et `hip_capacity_nm` influencent le compromis optimisé
  entre genou et hanche. Leurs valeurs par défaut sont illustratives.
- `relative_bar_position` ou `--bar-position` place la barre le long du tronc :
  `0` à la hanche et `1` à l'épaule.
- `half_steps` contrôle le nombre d'images de la descente ; la répétition
  complète contient `2 × half_steps + 1` images.

## Cohérence de la trajectoire

Le script ne résout plus chaque frame indépendamment. Il :

1. optimise un lockout avec genou et hanche étendus ;
2. construit une première descente par continuation ;
3. optimise conjointement toute la demi-trajectoire avec des pénalités sur les
   variations d'angles, leur accélération discrète et les déplacements du CoP ;
4. reflète cette demi-trajectoire pour produire une remontée parfaitement
   continue dans ce modèle quasi statique.

Le centrage du CoP est exprimé relativement à la longueur du pied, avec une
bande préférée configurable autour du midfoot. Les diagnostics affichés avant
l'ouverture des figures quantifient notamment l'excursion du CoP, son écart au
midfoot, les plus grands sauts entre frames et la fermeture du cycle.

La règle IPF porte sur la surface supérieure de la cuisse à la hanche et le
sommet du genou. Le modèle ne disposant que de points articulaires, son test
`y_genou - y_hanche > 0` est une approximation et non une certification
réglementaire. La vue 2D ne représente ni l'écartement des pieds, ni les
asymétries, ni les mouvements hors du plan.

Le triangle rouge mobile est le **centre de pression au sol (CoP)** du système
athlète + barre. Ce n'est pas le centre de masse : sa coordonnée horizontale
indique le point d'application de la résultante du sol dans l'analyse quasi
statique.

Les artefacts actuellement identifiés et les améliorations prévues sont suivis
dans le [journal d'observations du modèle](../../../docs/model_observations.md).

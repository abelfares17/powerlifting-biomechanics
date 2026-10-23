# Journal d'observations du modèle biomécanique

Ce document consigne les comportements inattendus ou discutables du modèle,
les mesures permettant de les reproduire et les améliorations envisagées. Une
observation ne constitue pas nécessairement un bug : elle peut révéler une
limite volontaire du modèle ou une hypothèse restant à valider.

## Convention de statut

- **Ouverte** : phénomène reproduit, correction non implémentée.
- **À valider** : hypothèse nécessitant des données ou une comparaison externe.
- **Résolue** : correction implémentée et couverte par un test de non-régression.

## Configuration historique de référence

Mesures réalisées le 18 octobre 2026 avec :

- fémur : `0.45 m` ;
- tibia : `0.42 m` ;
- tronc : `0.50 m` ;
- pied : `0.26 m` ;
- masse de l'athlète : `100 kg` ;
- masse de la barre : `200 kg` ;
- capacité du genou : `700 N.m` ;
- capacité de la hanche : `900 N.m` ;
- `half_steps = 20` ;
- marge du proxy de profondeur IPF : `0.01 m`.

La profondeur IPF est approximée par `y_genou - y_hanche > 0`. La règle
officielle compare la surface supérieure de la cuisse à la hanche avec le
sommet du genou. Le proxy utilisant les centres articulaires ne constitue donc
pas une certification réglementaire. Voir le
[règlement technique IPF 2026](https://www.powerlifting.sport/fileadmin/ipf/data/rules/technical-rules/english/2026_IPF_Technical_Rulebook__effective_01_March_2026__v3.pdf).

La configuration active du visualiseur utilise désormais les mensurations du
README : fémur `0.47 m`, tibia `0.40 m`, tronc `0.54 m`, pied `0.26 m`, athlète
`70 kg` et barre `140 kg`.

---

## OBS-001 — Excursion excessive du CoP et discontinuité au lockout

**Statut : résolue sur le cas synthétique, à valider expérimentalement**  
**Priorité : haute**  
**Composants concernés :** posture initiale, fonction objectif, analyse quasi
statique, simulation de répétition.

### Observation

Le centre de pression au sol (`CoP`) se déplace fortement au cours de la
répétition, alors qu'une trajectoire disposant d'une marge de stabilité plus
homogène devrait rester davantage centrée sous le pied.

| Mesure | Valeur |
|---|---:|
| CoP minimal | `5.28 cm` depuis le talon |
| CoP maximal | `14.74 cm` depuis le talon |
| Excursion totale | `9.47 cm` |
| Excursion en excluant les frames debout imposées | `5.15 cm` |
| Midfoot | `13.00 cm` depuis le talon |
| Écart maximal au midfoot | `-7.72 cm` |
| Écart au midfoot au bottom | `-3.41 cm` |
| Déplacement juste avant le bottom → bottom | `-2.06 cm` |

La configuration personnalisée utilisée dans le guide de visualisation
produit une excursion comparable de `9.86 cm`.

### Causes probables

1. La posture debout `(90°, 90°, 90°)` est évaluée directement et n'est pas
   optimisée. La chaîne est verticale au-dessus de la cheville, placée à 20 %
   de la longueur du pied, et non au-dessus du midfoot.
2. La dernière frame réutilise directement cette posture initiale. Cela crée
   une discontinuité supplémentaire au retour au lockout.
3. Le CoP est une préférence quadratique, pas une contrainte de centrage. Au
   bottom, les contributions approximatives à l'objectif sont :
   - centrage du CoP : `0.116` ;
   - utilisation articulaire : `0.806` ;
   - écart du tronc à sa référence : `1.277`.
   Le centrage du CoP contribue donc peu au compromis malgré son poids brut de
   `100`, car la distance en mètres est élevée au carré.
4. En quasi-statique, la coordonnée horizontale du CoP est assimilée à la
   projection du centre de masse total. Le modèle ne représente pas les
   accélérations ni la distribution réelle des pressions sous le pied.

### Améliorations proposées

1. Optimiser la posture initiale et finale sous une contrainte de lockout au
   lieu d'imposer directement les trois angles à `90°`.
2. Normaliser l'erreur de CoP par la longueur du pied :

   ```text
   erreur_CoP = (x_CoP - x_midfoot) / longueur_pied
   ```

3. Définir une bande de préférence autour du midfoot, configurable en fraction
   de la longueur du pied, plutôt qu'un poids dépendant des unités.
4. Ajouter un coût temporel sur le déplacement du CoP entre deux frames.
5. À plus long terme, séparer le centre de masse et le centre de pression avec
   un modèle dynamique utilisant accélérations et forces de réaction au sol.

### Critères de validation proposés

- absence de saut artificiel entre la posture debout et la première ou la
  dernière frame optimisée ;
- rapport systématique de l'excursion du CoP en centimètres et en pourcentage
  de la longueur du pied ;
- trajectoire du CoP continue lorsque la hauteur cible varie continûment ;
- comparaison avec des mesures de plateforme de force avant de fixer un seuil
  physiologique définitif.

### Résolution implémentée — 18 octobre 2026

- lockout étendu optimisé au lieu de la posture verticale imposée ;
- erreur du CoP normalisée par la longueur du pied ;
- bande centrale préférée de ±5 % de la longueur du pied ;
- pénalisation des déplacements du CoP entre frames ;
- diagnostics automatiques et fermeture identique du cycle.

Avec les mensurations actives du README, l'excursion du CoP est maintenant de
`3.31 cm`, l'écart maximal au midfoot de `1.95 cm` (`7.5 %` du pied) et le pas
maximal du CoP de `1.02 cm`. Le lockout commence et se termine à environ
`86.96°` pour les trois segments, sans erreur de fermeture numérique.

---

## OBS-002 — Changement de branche cinématique au bottom IPF

**Statut : résolue sur le cas synthétique, à valider expérimentalement**  
**Priorité : haute**  
**Composants concernés :** contrainte de profondeur, continuation temporelle,
bounds articulaires, optimisation frame par frame.

### Observation

Le tibia change brusquement d'orientation sur la seule frame du bottom, puis
revient immédiatement à sa solution précédente pendant la remontée.

| Frame | Angle du tibia | Marge de profondeur | CoP |
|---|---:|---:|---:|
| Juste avant le bottom | `48.50°` | `-1.18 cm` | `11.65 cm` |
| Bottom | `51.27°` | `+1.00 cm` | `9.59 cm` |
| Juste après le bottom | `48.50°` | `-1.18 cm` | `11.65 cm` |

Le saut du tibia est donc de `+2.77°`, puis `-2.77°`. L'angle anatomique du
genou atteint simultanément sa borne minimale de `50°`.

Une analyse de sensibilité montre que la marge choisie n'est pas la cause
principale :

| Marge de profondeur | Saut du tibia | Saut du CoP |
|---|---:|---:|
| `1 mm` | `2.68°` | `1.98 cm` |
| `5 mm` | `2.72°` | `2.01 cm` |
| `10 mm` | `2.77°` | `2.06 cm` |
| `20 mm` | `2.88°` | `2.16 cm` |

### Causes probables

1. La contrainte de profondeur est activée uniquement au bottom puis retirée à
   la frame suivante. Le problème d'optimisation change donc brutalement.
2. Chaque posture est optimisée séparément. Le warm-start favorise la
   continuité, mais ne l'impose pas mathématiquement.
3. Au bottom, la profondeur, la hauteur de barre et la borne minimale du genou
   sont simultanément actives. Le solveur peut basculer vers une autre branche
   cinématique pour satisfaire leur intersection.
4. Le modèle ne contient ni bassin ni épaisseur de cuisse. Faire passer le
   centre de la hanche sous le centre du genou oblige le segment de cuisse à
   franchir `180°`, ce qui amplifie la discontinuité géométrique.

### Améliorations proposées

1. Optimiser la trajectoire complète plutôt que chaque frame indépendamment.
2. Ajouter au minimum une régularisation temporelle des angles :

   ```text
   coût_lissage = λq × ||q[t] - q[t-1]||²
   ```

3. Ajouter ensuite une pénalisation de la variation de vitesse angulaire afin
   de limiter les changements de direction non physiques :

   ```text
   coût_accélération = λa × ||q[t] - 2q[t-1] + q[t-2]||²
   ```

4. Remplacer l'activation sur une seule frame par une formulation continue de
   l'approche du bottom, ou imposer la continuité de part et d'autre de la
   frame de profondeur maximale.
5. Calibrer le proxy de profondeur à partir de points anatomiques observables
   sur vidéo : pli de hanche, surface supérieure de la cuisse et sommet du
   genou.
6. Examiner si la borne de genou à `50°` est physiologiquement justifiée ou si
   elle sert actuellement de compensation à une limite géométrique.

### Critères de validation proposés

- profondeur cible respectée au bottom sans inversion isolée de la trajectoire
  du tibia ;
- variation maximale entre frames définie à partir de données réelles et non
  d'un seuil arbitraire ;
- résultat stable lorsque la marge de profondeur varie de quelques
  millimètres ;
- absence de changement significatif lorsque le nombre de frames est doublé ;
- comparaison des angles et de leur vitesse avec une répétition réelle
  segmentée autour du bottom.

### Résolution implémentée — 18 octobre 2026

- optimisation conjointe de toute la demi-trajectoire ;
- coût sur les pas angulaires et l'accélération angulaire discrète ;
- contrainte de profondeur intégrée à l'optimisation globale ;
- remontée construite par symétrie de la descente dans le modèle quasi
  statique ;
- diagnostics des transitions maximales et tests de non-régression.

Avec les mensurations actives du README, le changement de tibia entre la frame
précédant le bottom et le bottom est ramené à environ `0.90°`, et le déplacement
du CoP sur cette transition à environ `0.39 cm`. L'accélération angulaire
discrète maximale sur la répétition est de `1.80°/frame²`.

---

## Plan d'amélioration priorisé

### Priorité 1 — Diagnostics et tests de non-régression

- [x] exposer les séries `CoP - midfoot`, profondeur et angles segmentaires ;
- [x] calculer automatiquement excursion, vitesse et accélération maximales ;
- [x] ajouter des tests détectant les sauts au lockout et au bottom ;
- [x] conserver les configurations synthétiques ci-dessus comme cas de référence.

### Priorité 2 — Continuité de la trajectoire

- [x] optimiser la posture de lockout ;
- [x] ajouter un coût de continuité entre frames ;
- [x] intégrer la profondeur à l'optimisation conjointe de la trajectoire ;
- [ ] vérifier systématiquement la robustesse au nombre de frames et au point
  initial du solveur.

### Priorité 3 — Recalibrage de la fonction objectif

- [x] rendre le terme de centrage du CoP adimensionnel ;
- [x] ajouter une bande préférée configurable autour du midfoot ;
- [ ] documenter l'influence de chaque poids ;
- [ ] réaliser une analyse de sensibilité des poids et des bornes ;
- [ ] distinguer préférence technique, contrainte de sécurité et capacité
  articulaire.

### Priorité 4 — Validation expérimentale

- comparer la cinématique optimisée à des squats réels filmés de profil ;
- estimer l'incertitude des points de hanche et de genou ;
- comparer le CoP simulé à une plateforme de force lorsque ces données seront
  disponibles ;
- décider ensuite quels mouvements observés sont physiologiques et lesquels
  restent des artefacts du modèle.

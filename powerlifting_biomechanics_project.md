# Projet --- Analyse biomécanique personnalisée des mouvements de powerlifting

## 1. Vision du projet

L'objectif est de construire un système capable d'analyser une vidéo de
powerlifting (squat, deadlift puis bench press), de reconstruire le
mouvement du lifter au cours du temps et de le comparer à des
trajectoires mécaniquement plus efficaces et personnalisées.

Le projet ne doit pas se limiter à un LLM qui « regarde » une vidéo et
formule une critique. L'architecture cible sépare plusieurs problèmes :

1.  **Estimation de l'état** --- déterminer ce qui s'est réellement
    passé dans la vidéo.
2.  **Modélisation biomécanique personnalisée** --- représenter le
    lifter, sa morphologie et progressivement ses capacités.
3.  **Optimisation / simulation** --- explorer les mouvements
    physiquement réalisables et rechercher des techniques voisines plus
    favorables.
4.  **Interprétation** --- utiliser un LLM pour transformer les
    résultats quantitatifs en explications et pistes techniques
    compréhensibles.

Principe directeur :

> **La vision mesure, la physique contraint et optimise, le LLM
> explique.**

------------------------------------------------------------------------

## 2. Objectifs principaux

### 2.1 Reconstruction temporelle du mouvement

À partir d'une vidéo, reconstruire les grandeurs pertinentes sur toute
la durée du lift :

-   position des articulations ;
-   angles articulaires ;
-   position et orientation du tronc ;
-   trajectoire de la barre ;
-   vitesse et accélération de la barre ;
-   vitesses et accélérations articulaires ;
-   phases du mouvement ;
-   événements importants : bottom, sticking point, lockout, décollage
    de la barre, etc.

L'analyse doit être **temporelle** : deux frames ayant une posture
similaire peuvent correspondre à des situations biomécaniques très
différentes selon la vitesse, l'accélération et la phase du mouvement.

### 2.2 Personnalisation par l'anthropométrie

Le modèle doit pouvoir recevoir des informations sur le lifter :

-   taille ;
-   masse corporelle ;
-   longueur du fémur ;
-   longueur du tibia ;
-   longueur du torse ;
-   longueur humérus / avant-bras ;
-   dimensions du pied ;
-   largeur d'épaules / bassin si utile ;
-   éventuellement d'autres mesures pertinentes.

Ces informations doivent servir à la fois :

-   à contraindre la reconstruction visuelle ;
-   à améliorer la reconstruction lors des occlusions ;
-   à calibrer les dimensions réelles ;
-   à personnaliser le modèle biomécanique.

Les longueurs des segments deviennent donc des **contraintes physiques
permanentes** plutôt que de simples informations annexes.

### 2.3 Modélisation des capacités du lifter

À terme, la morphologie seule ne suffira pas. Le modèle personnalisé
pourra également intégrer ou estimer :

-   amplitudes articulaires disponibles ;
-   distribution des masses ;
-   inerties segmentaires ;
-   capacités relatives des extenseurs de hanche, genou, dos, etc. ;
-   dépendance de la force au joint angle ;
-   dépendance force--vitesse ;
-   limitations individuelles.

Une piste importante consiste à faire du **system identification** à
partir de nombreuses séances du lifter : utiliser les lifts réussis, les
lifts proches de l'échec et les échecs pour ajuster progressivement les
paramètres du modèle individuel.

------------------------------------------------------------------------

## 3. Recherche d'une technique mécaniquement favorable

Le but n'est pas de définir une technique universellement « parfaite ».

Le système doit rechercher une technique adaptée :

-   à la morphologie du lifter ;
-   à ses capacités ;
-   à la charge ;
-   aux contraintes réglementaires ;
-   au mouvement analysé.

Deux problèmes pourront être distingués.

### Optimum théorique

Explorer largement l'espace des mouvements réalisables afin de
rechercher les stratégies optimisant un objectif donné.

### Optimum voisin

Partir du mouvement réellement observé et rechercher une modification
relativement petite produisant une amélioration mécanique.

Cette deuxième approche est probablement plus pertinente au début : elle
limite les extrapolations du modèle et produit des recommandations plus
réalistes.

------------------------------------------------------------------------

## 4. Traduction mécanique des principes de powerlifting

Les principes techniques connus doivent autant que possible être
traduits en **contraintes, métriques ou fonctions de coût**, et non
simplement donnés au LLM sous forme de règles textuelles.

### Squat

Exemples :

-   maintenir l'équilibre dans une région favorable du pied ;
-   limiter les déplacements horizontaux inutiles de la barre ;
-   respecter la profondeur ;
-   limiter les positions nécessitant une utilisation excessive d'une
    articulation ;
-   analyser la coordination extension genou / extension hanche ;
-   limiter les charges ou déformations spinales excessives ;
-   identifier les mécanismes du sticking point.

### Deadlift conventionnel

Exemples :

-   maintenir la barre proche du corps ;
-   minimiser les moment arms inutiles ;
-   respecter l'équilibre du système lifter + barre ;
-   rechercher une hauteur de hanche adaptée à l'anthropométrie et aux
    capacités du lifter ;
-   représenter le hip hinge ;
-   limiter les déformations spinales excessives sous forte charge ;
-   modéliser la phase de wedge / preload avant le décollage ;
-   étudier le transfert de charge entre genou, hanche et dos.

Certaines règles ne doivent pas être imposées directement. Par exemple,
« bonne hauteur de hanche au deadlift » devrait idéalement **émerger de
l'optimisation** plutôt qu'être codée comme une valeur cible arbitraire.

### Bench press

À traiter plus tard, car le problème est plus complexe :

-   nombreuses occlusions ;
-   mouvement fortement 3D ;
-   contact pieds--sol ;
-   contact bassin--banc ;
-   contact dos--banc ;
-   forces horizontales ;
-   leg drive ;
-   trajectoire non verticale de la barre ;
-   mouvements scapulaires difficiles à observer.

------------------------------------------------------------------------

## 5. Formulation possible de l'optimisation

Une grandeur importante pourra être le taux d'utilisation d'une
articulation :

$$
U_j(t) = \frac{|\tau_j(t)|}{\tau^{\max}_j(q_j, \dot{q}_j)}
$$

où :

-   $\tau_j(t)$ est le moment demandé à l'articulation ;
-   $\tau^{\max}_j$ représente la capacité estimée du lifter
    dans cette configuration et à cette vitesse.

Une définition possible de l'efficacité pour la performance serait alors
de réduire le **bottleneck mécanique maximal** :

$$
\min \max_{j,t} U_j(t)
$$

ou, dans une formulation différente, de maximiser la charge déplaçable
sans dépasser les capacités du lifter.

Une fonction de coût plus complète pourrait combiner :

$$
J = w_1 J_{\text{capacity}} + w_2 J_{\text{balance}} + w_3 J_{\text{spine}} + w_4 J_{\text{barpath}} + w_5 J_{\text{stability}} + w_6 J_{\text{deviation}}
$$

avec :

-   `J_capacity` : utilisation des capacités articulaires ;
-   `J_balance` : équilibre / centre de pression ;
-   `J_spine` : contraintes et déformations spinales ;
-   `J_barpath` : déplacements mécaniquement inutiles ;
-   `J_stability` : stabilité et respect des contacts ;
-   `J_deviation` : distance par rapport au mouvement réel.

Le poids de `J_deviation` permet de passer progressivement d'un
**optimum théorique** à un **optimum voisin**.

Une extension intéressante consistera à produire non pas une technique
unique, mais un **ensemble de solutions / front de Pareto** :
performance maximale, réduction des contraintes spinales, meilleure
répartition hip/knee, technique d'entraînement moins coûteuse, etc.

------------------------------------------------------------------------

## 6. Architecture cible

``` text
Vidéo + anthropométrie + charge
              │
              ▼
      Détection / tracking
       humain + barbell
              │
              ▼
    Reconstruction temporelle
              │
              ▼
     Filtrage / estimation
      physiquement contrainte
              │
              ▼
       q(t), q̇(t), q̈(t)
        + bar kinematics
              │
              ▼
   Modèle biomécanique personnalisé
              │
       ┌──────┴──────┐
       ▼             ▼
Analyse du lift   Identification
   observé         du lifter
       │             │
       └──────┬──────┘
              ▼
      Optimisation physique
              │
              ▼
   Techniques alternatives
              │
              ▼
 Comparaison réel / simulations
              │
              ▼
             LLM
              │
              ▼
 Rapport + visualisations + feedback
```

------------------------------------------------------------------------

## 7. Outils potentiels

### Traitement vidéo

-   **FFmpeg** --- extraction, conversion, normalisation des vidéos.
-   **OpenCV** --- traitement image/vidéo, overlays, géométrie et
    calibration.
-   **PyAV** --- alternative pour certains pipelines vidéo Python.

### Pose estimation

-   **MMPose / RTMPose** --- candidat principal pour la pose 2D.
-   **WHAM** --- candidat pour la reconstruction temporelle 3D.
-   **MotionBERT** --- alternative / expérimentation pour la
    représentation temporelle du mouvement.
-   **Sports2D** --- référence et prototype utile pour la biomécanique
    2D à partir de vidéo.

Éviter dans un premier temps d'entraîner un modèle de pose humaine from
scratch.

### Tracking de la barre

Développer probablement un composant spécifique :

-   détecteur léger type YOLO / RT-DETR ;
-   segmentation éventuelle ;
-   tracking temporel ;
-   détection des disques, manchons ou shaft.

La barre doit être traitée comme un objet biomécanique central et non
comme un détail du pose estimator.

Les dimensions connues des disques/barres peuvent également fournir une
référence d'échelle.

### Filtrage / estimation d'état

À tester :

-   Savitzky--Golay ;
-   Butterworth ;
-   smoothing splines ;
-   filtre de Kalman ;
-   optimisation différentiable avec contraintes physiques.

Ne pas calculer directement vitesse et accélération à partir de
keypoints bruts : la dérivation amplifie fortement le bruit.

### Biomécanique

-   **OpenSim** --- candidat principal.
-   **OpenSim Moco** --- particulièrement intéressant pour l'optimal
    control, le tracking et la prédiction de mouvements.
-   **MuJoCo** --- intéressant ultérieurement pour la simulation
    dynamique, le contrôle et certains modèles forward.
-   modèle sagittal 2D custom --- probablement préférable pour les
    premiers prototypes afin de comprendre et contrôler entièrement les
    hypothèses.

### Ground truth / validation

-   **FreeMoCap** --- reconstruction multi-caméra accessible.
-   **OpenCap** --- comparaison avec un pipeline biomécanique existant.
-   vidéo haute fréquence calibrée ;
-   éventuellement capteur de vitesse / linear position transducer pour
    valider la vitesse de barre.

### Software / ML

-   **Python**
-   **PyTorch**
-   **NumPy / SciPy**
-   **FastAPI** pour une API éventuelle
-   **Plotly** pour les visualisations interactives
-   **Three.js** si une visualisation 3D web devient utile

### LLM

Le LLM doit recevoir principalement :

-   métriques structurées ;
-   courbes ;
-   événements détectés ;
-   incertitudes ;
-   comparaison réel / simulations ;
-   éventuellement vidéo et frames annotées.

Il ne doit pas être la source principale des mesures biomécaniques.

------------------------------------------------------------------------

## 8. Étapes de développement proposées

### Phase 0 --- Recherche et formalisation

Objectif : définir précisément ce qui est mesurable et ce qui ne l'est
pas.

-   revue de littérature sur la biomécanique squat/deadlift ;
-   étude d'OpenSim et Moco ;
-   étude de Sports2D, WHAM, OpenCap et FreeMoCap ;
-   définition d'un modèle anthropométrique minimal ;
-   définition des métriques ;
-   définition des hypothèses physiques ;
-   distinction entre contraintes physiques, préférences biomécaniques
    et heuristiques de coaching.

**Livrable :** document de spécification du modèle.

------------------------------------------------------------------------

### Phase 1 --- Prototype mécanique 2D sans vision

Commencer par le squat ou le deadlift dans le plan sagittal.

Entrées :

-   longueurs segmentaires ;
-   masse du lifter ;
-   masse de la barre ;
-   positions articulaires ;
-   capacités simplifiées hip/knee/ankle.

Construire un modèle mécanique contrôlable et tester :

-   inverse kinematics ;
-   moments articulaires simplifiés ;
-   équilibre ;
-   influence de l'anthropométrie ;
-   influence de la position de la barre ;
-   influence des capacités relatives hip/knee ;
-   recherche de trajectoires.

**Question clé :** l'optimiseur retrouve-t-il spontanément des
stratégies mécaniquement cohérentes ?

Tester artificiellement :

-   fémur +10 cm ;
-   bras +10 cm ;
-   torso -5 cm ;
-   hip strength +20 % ;
-   knee strength -20 %.

Les solutions devraient évoluer de manière biomécaniquement explicable.

------------------------------------------------------------------------

### Phase 2 --- Analyse vidéo 2D du squat

Limiter fortement le scope :

> **Squat, vue latérale standardisée, une caméra fixe.**

Implémenter :

-   détection du lifter ;
-   pose 2D ;
-   détection/tracking de la barre ;
-   calibration de l'échelle ;
-   utilisation des proportions connues ;
-   filtrage temporel ;
-   calcul des angles ;
-   trajectoire/vitesse/accélération de la barre ;
-   détection automatique des phases.

**Livrable :** vidéo annotée + fichier de métriques + graphiques.

------------------------------------------------------------------------

### Phase 3 --- Validation de la mesure

Avant toute recommandation technique, quantifier les erreurs.

Mesurer notamment :

-   erreur de position de la barre ;
-   erreur de vitesse ;
-   erreur des angles articulaires ;
-   robustesse aux occlusions ;
-   sensibilité à l'angle de caméra ;
-   sensibilité à la distance caméra/lifter ;
-   sensibilité au framerate ;
-   effet de l'utilisation ou non des proportions connues.

Comparer avec :

-   annotations manuelles ;
-   vidéo calibrée haute fréquence ;
-   capteur de vitesse ;
-   FreeMoCap / multi-caméra ;
-   OpenCap si pertinent.

**Objectif important :** chaque métrique devrait idéalement posséder une
estimation d'incertitude.

------------------------------------------------------------------------

### Phase 4 --- Reconstruction physiquement contrainte

Fusionner vision et connaissances anthropométriques.

Contraintes possibles :

-   longueurs segmentaires constantes ;
-   limites articulaires ;
-   continuité temporelle ;
-   pieds en contact avec le sol ;
-   géométrie rigide de la barre ;
-   absence d'interpénétration ;
-   cohérence entre frames.

Le problème devient :

> Trouver la trajectoire physique la plus plausible expliquant les
> observations visuelles bruitées.

Comparer quantitativement avec la pose brute.

------------------------------------------------------------------------

### Phase 5 --- Analyse biomécanique du lift observé

À partir de la trajectoire reconstruite :

-   calculer les moment arms ;
-   estimer les demandes articulaires ;
-   caractériser le sticking point ;
-   analyser la coordination hip/knee ;
-   analyser le bar path ;
-   produire des métriques de balance ;
-   produire des métriques de spinal deformation/load lorsque le modèle
    le permet.

Toujours distinguer :

-   **mesuré directement** ;
-   **estimé** ;
-   **inféré par le modèle**.

------------------------------------------------------------------------

### Phase 6 --- Optimisation locale

C'est probablement le premier objectif réellement différenciant.

À partir de :

$$
q_{\text{observed}}(t)
$$

rechercher :

$$
q_{\text{alternative}}(t)
$$

qui reste proche du mouvement observé mais améliore certains critères
mécaniques.

Tester des modifications telles que :

-   trajectoire légèrement différente du genou ;
-   modification du timing hip/knee ;
-   variation modérée du torso angle ;
-   position initiale légèrement différente ;
-   modification du bar path.

Le résultat doit être une **contre-factuelle mécanique** :

> « Si le lifter avait effectué une trajectoire proche de celle-ci, le
> modèle estime que la demande limitante aurait été redistribuée de
> cette manière. »

------------------------------------------------------------------------

### Phase 7 --- Personnalisation des capacités

Construire progressivement un modèle individuel à partir de
l'historique.

Utiliser :

-   séries submaximales ;
-   singles lourds ;
-   RPE/RIR si disponibles ;
-   vitesse de barre ;
-   lifts réussis ;
-   échecs ;
-   sticking points récurrents.

Chercher les paramètres de capacité expliquant au mieux les
observations.

Cela transforme progressivement le modèle générique en **digital twin
biomécanique du lifter**.

------------------------------------------------------------------------

### Phase 8 --- LLM et interface

Une fois les mesures et simulations fiables :

-   sérialiser les résultats en JSON ;
-   générer plots et overlays ;
-   donner au LLM les métriques et leurs incertitudes ;
-   lui faire comparer lift observé et alternatives ;
-   générer une explication accessible.

Exemple de sortie attendue :

> Le modèle détecte une augmentation rapide de l'inclinaison du torse au
> début de la remontée. Dans la simulation voisine, conserver davantage
> de contribution du genou pendant environ 150 ms réduit la demande
> maximale estimée à la hanche sans augmenter fortement la contrainte
> lombaire. Cette conclusion est cependant sensible à l'estimation de la
> position de hanche.

Le LLM doit explicitement communiquer l'incertitude plutôt que
transformer les simulations en vérités absolues.

------------------------------------------------------------------------

### Phase 9 --- Deadlift puis bench

Une fois le squat maîtrisé :

1.  deadlift conventionnel ;
2.  éventuellement sumo ;
3.  bench press.

Le deadlift permettra d'explorer :

-   start position ;
-   wedge ;
-   preload ;
-   bar-body distance ;
-   hip hinge ;
-   spinal deformation ;
-   floor-to-knee / knee-to-lockout.

Le bench devra être considéré comme un problème distinct en raison des
contacts multiples et de la difficulté à estimer le leg drive.

------------------------------------------------------------------------

## 9. Stratégie de tests

Le projet doit être développé avec des tests à plusieurs niveaux.

### Tests unitaires

Tester les briques mathématiques :

-   calcul des angles ;
-   transformations de coordonnées ;
-   vitesses / accélérations ;
-   filtres ;
-   moment arms ;
-   contraintes géométriques ;
-   fonctions de coût.

### Tests synthétiques

Créer des mouvements dont la solution est connue afin de vérifier le
pipeline indépendamment de la vision.

Exemple : squelette 2D synthétique + trajectoire connue → génération de
keypoints bruités → reconstruction → comparaison à la vérité terrain.

### Tests de sensibilité

Modifier un seul paramètre :

-   longueur du fémur ;
-   force de hanche ;
-   charge ;
-   position initiale ;
-   bruit visuel.

Vérifier que le résultat évolue dans une direction physiquement
cohérente.

### Tests de validation expérimentale

Comparer les mesures vidéo aux instruments ou systèmes de référence.

### Tests de robustesse

Tester :

-   vêtements différents ;
-   luminosité ;
-   disques cachant la hanche ;
-   caméra légèrement décentrée ;
-   différents téléphones ;
-   différents framerates ;
-   différentes morphologies.

### Tests de non-régression

Conserver un petit dataset de vidéos de référence et suivre les erreurs
à chaque modification du pipeline.

------------------------------------------------------------------------

## 10. Principes de conception importants

1.  **Commencer en 2D et sur un seul mouvement.**
2.  **Séparer mesure, estimation, simulation et interprétation.**
3.  **Ne jamais cacher l'incertitude du modèle.**
4.  **Ne pas hard-coder inutilement les cues de coaching.**
5.  **Faire émerger les principes techniques de la mécanique lorsque
    c'est possible.**
6.  **Utiliser les cues comme priors ou fonctions de coût lorsque
    nécessaire.**
7.  **Valider les métriques avant de produire des recommandations.**
8.  **Préférer d'abord les contre-factuels locaux aux optima globaux.**
9.  **Construire le modèle de manière modulaire pour pouvoir remplacer
    pose estimator, filtre ou moteur physique indépendamment.**
10. **Conserver les données intermédiaires afin de pouvoir diagnostiquer
    les erreurs.**

------------------------------------------------------------------------

## 11. MVP recommandé

Le premier MVP devrait volontairement être très limité :

> **Analyse cinématique personnalisée d'un squat filmé de profil.**

### Entrées

-   vidéo ;
-   poids sur la barre ;
-   masse corporelle ;
-   taille ;
-   longueurs fémur/tibia/torse.

### Sorties

-   vidéo avec squelette + tracking de barre ;
-   trajectoire de barre ;
-   vitesse de barre ;
-   accélération ;
-   angles hanche/genou/torse ;
-   phases du squat ;
-   sticking region ;
-   comparaison de plusieurs reps ;
-   score de confiance / incertitude pour chaque mesure.

**Pas de LLM nécessaire pour ce MVP.**

Le milestone suivant consiste à ajouter un modèle mécanique sagittal et
à comparer le mouvement réel à quelques trajectoires voisines
optimisées.

------------------------------------------------------------------------

## 12. Questions de recherche à garder ouvertes

-   Quelle précision 2D est réellement nécessaire pour produire des
    métriques utiles ?
-   Dans quelle mesure les proportions connues améliorent-elles la
    reconstruction ?
-   Jusqu'où peut-on reconstruire une information 3D fiable depuis une
    seule caméra ?
-   Comment estimer correctement le centre de pression sans force plate
    ?
-   Quelles grandeurs de force/torque sont identifiables depuis une
    vidéo seule ?
-   Peut-on estimer les capacités articulaires individuelles à partir
    d'un historique de lifts ?
-   Les échecs permettent-ils d'identifier les contraintes limitantes du
    lifter ?
-   Quelle fonction objectif reproduit le mieux les stratégies observées
    chez les powerlifters expérimentés ?
-   Les principes classiques de coaching émergent-ils spontanément de
    l'optimisation ?
-   Comment représenter la spinal deformation sans simplifier
    excessivement la colonne ?
-   Comment modéliser le wedge du deadlift et les forces avant le
    décollage ?
-   Peut-on exploiter la flexion visible de la barre pour estimer
    indirectement la preload ?
-   Comment modéliser les contacts multiples et le leg drive au bench ?
-   Faut-il rechercher un optimum unique ou un front de Pareto ?
-   Comment convertir une amélioration mécanique simulée en
    recommandation réellement réalisable par le lifter ?
-   Comment calibrer et communiquer l'incertitude de bout en bout ?

------------------------------------------------------------------------

## 13. Structure de repository possible

``` text
powerlifting-biomechanics/
├── README.md
├── docs/
│   ├── project_scope.md
│   ├── biomechanics.md
│   ├── assumptions.md
│   └── validation_protocol.md
├── configs/
├── data/
│   ├── raw/
│   ├── annotations/
│   └── processed/
├── src/
│   ├── video/
│   ├── pose/
│   ├── barbell/
│   ├── calibration/
│   ├── state_estimation/
│   ├── biomechanics/
│   ├── optimization/
│   ├── visualization/
│   └── reporting/
├── experiments/
├── notebooks/
├── tests/
│   ├── unit/
│   ├── synthetic/
│   ├── validation/
│   └── regression/
└── scripts/
```

L'objectif de cette structure est de conserver une séparation nette
entre la **perception**, la **reconstruction**, la **biomécanique**,
l'**optimisation** et l'**interprétation** afin que Codex puisse
travailler sur chaque composant avec des interfaces et des tests
clairement définis.

------------------------------------------------------------------------

## 14. Recommandations complémentaires et points de vigilance

Cette section complète la proposition initiale. Elle précise les choix qui
semblent les plus importants pour rendre le projet scientifiquement robuste,
progressif et exploitable.

### 14.1 Traiter l'identifiabilité comme une contrainte centrale

Une vidéo monoculaire permet d'observer ou d'estimer certaines grandeurs
cinématiques, mais elle ne permet pas de mesurer directement toutes les
grandeurs cinétiques utiles. En particulier, sans instrumentation
supplémentaire, les éléments suivants restent fortement dépendants du modèle :

-   centre de pression réel ;
-   forces de réaction au sol ;
-   répartition des moments articulaires ;
-   charges et contraintes lombaires ;
-   capacités maximales propres au lifter.

Chaque sortie devrait donc porter un statut explicite : **mesurée**,
**estimée**, **inférée par le modèle** ou **simulée**. Une valeur inférée ne
doit jamais être présentée comme une mesure directe.

### 14.2 Faire du protocole de capture une entrée du système

La qualité de l'analyse dépendra autant de la capture que des modèles. Le MVP
devrait imposer ou contrôler :

-   une caméra fixe et approximativement perpendiculaire au plan sagittal ;
-   une hauteur, une distance et un cadrage documentés ;
-   la visibilité des pieds, de la barre et des principales articulations ;
-   un framerate minimal et l'absence de ralenti artificiel non signalé ;
-   une référence d'échelle fiable ;
-   un contrôle automatique des captures hors protocole.

Le système devrait refuser une analyse ou dégrader explicitement sa confiance
lorsque ces conditions ne sont pas remplies.

### 14.3 Définir un protocole anthropométrique reproductible

Les longueurs segmentaires ne sont utiles comme contraintes que si leur méthode
de mesure est connue. Pour chaque mesure, il faut définir :

-   les landmarks anatomiques utilisés ;
-   la position du sujet pendant la mesure ;
-   l'unité et l'instrument ;
-   l'incertitude ou la tolérance attendue ;
-   la distinction entre longueur externe mesurée et longueur du modèle
    articulaire.

Il faudra tester la sensibilité des résultats aux erreurs anthropométriques au
même titre que la sensibilité au bruit vidéo.

### 14.4 Construire d'abord une baseline semi-automatique

Avant d'entraîner un détecteur de barre spécifique, une baseline avec
initialisation ou correction manuelle peut accélérer la validation. Elle
permettrait de tester rapidement :

-   la calibration ;
-   le filtrage temporel ;
-   la détection des phases ;
-   le calcul des angles et de la cinématique de barre ;
-   les formats de sortie et les visualisations.

Cette baseline servira ensuite de référence et aidera à constituer des
annotations pour automatiser progressivement le pipeline.

### 14.5 Fixer des critères de passage entre les phases

Le passage à l'analyse mécanique puis à l'optimisation ne devrait pas reposer
uniquement sur l'existence d'une démonstration visuelle. Avant toute
recommandation, il faudrait au minimum :

-   mesurer les erreurs de position et de vitesse de barre ;
-   mesurer les erreurs angulaires et temporelles sur les événements ;
-   vérifier la calibration des intervalles d'incertitude ;
-   quantifier la robustesse aux conditions de capture ;
-   identifier automatiquement les cas hors domaine ;
-   fixer les seuils d'acceptation avant l'évaluation finale.

Les jeux d'entraînement, de développement et de test doivent être séparés par
athlète, et non seulement par vidéo, afin d'éviter une fuite d'identité ou de
morphologie entre les ensembles.

### 14.6 Optimiser des variables techniques interprétables

Pour les premières contre-factuelles, il est préférable de ne pas optimiser
librement toute la trajectoire `q(t)`. Un espace de recherche de faible
dimension pourrait agir sur quelques variables explicables :

-   timing relatif de l'extension du genou et de la hanche ;
-   inclinaison du torse à des phases définies ;
-   déplacement horizontal de la barre ;
-   trajectoire du genou ;
-   durée relative des phases du mouvement.

Cela réduit les solutions irréalistes, facilite la validation et permet de
traduire plus directement une simulation en consigne réalisable.

### 14.7 Optimiser sous incertitude

Une amélioration ne devrait pas être considérée comme robuste si elle n'apparaît
que pour une unique reconstruction du mouvement. L'optimiseur devrait évaluer
les alternatives sur plusieurs trajectoires compatibles avec l'incertitude de
mesure et sur plusieurs valeurs plausibles des paramètres individuels.

Une recommandation peut alors être accompagnée de trois informations :

-   l'amélioration centrale estimée ;
-   la plage d'amélioration plausible ;
-   la probabilité ou la robustesse du sens de l'effet.

### 14.8 Retarder l'estimation ponctuelle des capacités individuelles

Le system identification constitue une piste forte, mais plusieurs jeux de
paramètres peuvent expliquer les mêmes observations. Il est recommandé de
commencer par :

1.  des plages de capacité issues de la littérature ou de priors de population ;
2.  des analyses de sensibilité ;
3.  une mise à jour progressive avec l'historique du lifter ;
4.  une estimation de distributions de paramètres plutôt qu'un unique
    « profil de force » présenté comme certain.

Les RPE/RIR et les échecs peuvent enrichir le modèle, mais ne constituent pas
à eux seuls une vérité terrain sur les capacités articulaires.

### 14.9 Versionner les contrats et assurer la traçabilité

Les interfaces entre modules devraient être indépendantes des outils choisis.
Chaque observation temporelle devrait notamment contenir un timestamp, un
repère nommé, des unités, une confiance, un masque de visibilité et sa
provenance.

Chaque exécution devrait conserver :

-   la configuration complète ;
-   les versions du code et des modèles ;
-   les observations brutes ;
-   l'état reconstruit ;
-   les hypothèses actives ;
-   les métriques et leurs incertitudes ;
-   les visualisations et rapports produits.

### 14.10 Intégrer la gouvernance des données dès le MVP

Les vidéos constituent des données personnelles, voire biométriques selon
l'usage. Le projet doit documenter le consentement, les licences, la durée de
conservation, l'anonymisation, les droits d'accès et la suppression des
données. Les fichiers vidéo bruts ne doivent pas être versionnés directement
dans le repository.

### 14.11 Ordre de livraison recommandé

Un enchaînement pragmatique serait :

1.  protocole de capture, schémas de données et annotations manuelles ;
2.  pipeline synthétique testant géométrie, filtrage et dérivées ;
3.  baseline vidéo semi-automatique du squat ;
4.  automatisation de la pose et du suivi de barre ;
5.  validation cinématique et calibration des incertitudes ;
6.  reconstruction sous contraintes anthropométriques ;
7.  modèle mécanique sagittal avec hypothèses explicites ;
8.  contre-factuels locaux robustes à l'incertitude ;
9.  personnalisation longitudinale ;
10. interprétation par LLM et extension à d'autres mouvements.

Le premier objectif produit devrait rester modeste et vérifiable : fournir une
analyse cinématique fiable d'un squat correctement filmé, savoir signaler
quand elle ne l'est pas, et conserver assez d'information pour expliquer
chaque résultat.

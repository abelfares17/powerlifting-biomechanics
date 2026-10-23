# Modèle actuel du squat et évolutions possibles

**Version :** 1.0 — 22 octobre 2026  
**Objet :** aider à choisir la prochaine complexité du modèle en fonction de la
question scientifique et des données réellement disponibles.

Ce document est volontairement synthétique. La description mathématique,
l'incertitude et les limites scientifiques sont dans
[`MODELE_BIOMECANIQUE.md`](../MODELE_BIOMECANIQUE.md). Les équations ne sont pas
reproduites ici.

## 1. Modèle actuellement utilisé

Le prototype représente le squat par une chaîne sagittale 2D composée du pied,
du tibia, de la cuisse et d'un tronc rigide. Les deux jambes sont fusionnées en
une chaîne projetée, le pied est fixé au sol et la barre est supposée solidaire
du tronc. Les masses segmentaires permettent une estimation quasi statique des
moments gravitaires. L'optimiseur génère des postures et des trajectoires
continues sous contraintes de géométrie, de stabilité approximative et de
profondeur projetée.

Les décisions fondatrices sont consignées dans
[`decisions/0001-phase0-foundational-architecture.md`](decisions/0001-phase0-foundational-architecture.md),
les hypothèses dans [`assumptions.md`](assumptions.md) et les anomalies déjà
observées dans [`model_observations.md`](model_observations.md).

### Ce que cette représentation peut étudier

- géométrie projetée cheville–genou–hanche–épaule ;
- trajectoire et hauteur projetées de la barre ;
- compromis global entre avance du genou et inclinaison du tronc ;
- effet des longueurs segmentaires et de la position high-bar/low-bar ;
- comparaison de trajectoires quasi statiques proches.

### Ce qu'elle ne peut pas établir

- centre de pression réel ou partage gauche/droite des forces ;
- moments articulaires dynamiques fiables ;
- rotation du bassin, mobilité lombaire ou thoracique ;
- niveau de bracing, pression intra-abdominale ou co-contraction ;
- cinématique hors du plan sagittal ;
- charge d'un tissu précis, risque de blessure ou « technique optimale »
  universelle.

Le vocabulaire `mesuré / estimé / inféré / simulé` reste celui de
[`data_contracts.md`](data_contracts.md).

## 2. Un modèle de mesure peut être plus riche que l'optimiseur

Il n'est pas nécessaire que la représentation utilisée pour observer la vidéo
et celle utilisée pour optimiser une posture aient exactement les mêmes degrés
de liberté.

- Le **modèle de mesure** peut suivre séparément le bassin, le thorax et la
  barre afin de détecter quand l'hypothèse rigide est violée.
- Le **modèle mécanique minimal** peut continuer à utiliser un tronc effectif
  tant que cette simplification ne modifie pas la conclusion étudiée.
- Une variable non observable ne doit pas être ajoutée au solveur uniquement
  parce qu'elle existe anatomiquement.

Toute extension doit améliorer une métrique sur des données non utilisées pour
la régler, au-delà de la variabilité d'annotation. Sinon elle augmente surtout
l'indétermination.

## 3. Niveaux proposés pour le tronc et le bracing

### T0 — Tronc effectif rigide

**Statut :** implémenté ; faisabilité élevée avec les vidéos existantes.

Le segment hanche–épaule décrit l'orientation globale du haut du corps. Il reste
une baseline utile pour la trajectoire de barre et les bras de levier globaux,
mais ne doit pas être interprété comme une colonne vertébrale anatomiquement
rigide.

### T1 — Bassin et thorax séparés

**Statut :** extension recommandée à titre expérimental ; faisabilité moyenne.

Le bassin et le thorax deviennent deux solides. Leur orientation relative
fournit un proxy de mouvement lombo-pelvien. Cette extension permet de tester
l'hypothèse du tronc rigide plutôt que de l'abandonner a priori.

**Données minimales :** repères bassin et thorax visibles et reproductibles,
annotés selon
[`video_annotation_protocol.md`](video_annotation_protocol.md). Sur les vidéos
sans marqueurs, les vêtements et la ceinture risquent de rendre le bassin non
identifiable.

**Validation :** comparer l'amplitude du mouvement relatif bassin–thorax à la
variabilité intra/inter-annotateur. Si elles sont du même ordre, l'extension ne
produit pas encore une mesure défendable.

### T2 — Bassin, région lombaire et thorax

**Statut :** faisabilité faible avec une seule vidéo non instrumentée ; moyenne
avec capteurs inertiels.

Un troisième segment peut distinguer orientation pelvienne, mouvement lombaire
et orientation thoracique. Deux ou trois IMU synchronisées sur le bassin et le
thorax sont plus pertinentes que des points vidéo incertains. Une seconde vue
ou une capture 3D devient souhaitable, car les ajustements du rachis ne sont pas
strictement sagittaux. Les références scientifiques sur cette limite sont
regroupées dans [`MODELE_BIOMECANIQUE.md`](../MODELE_BIOMECANIQUE.md).

### T3 — Bracing et stabilité active

**Statut :** non identifiable depuis la vidéo seule.

Le bracing n'est pas un angle. Il dépend notamment de la co-contraction, de la
pression intra-abdominale, de la respiration et de la commande neuromusculaire.
Un rachis qui bouge peu ne prouve pas un bracing élevé.

Une première approche raisonnable consiste à représenter la rigidité du tronc
comme un **paramètre latent incertain** et à effectuer une analyse de
sensibilité, sans prétendre l'avoir mesuré. Une validation plus ambitieuse
demanderait des signaux synchronisés supplémentaires — par exemple IMU,
respiration/expansion abdominale et EMG — dont l'interprétation nécessiterait un
protocole spécifique. Ces capteurs ne donnent pas automatiquement une mesure
directe de la pression intra-abdominale ni des forces musculaires.

## 4. Matrice des améliorations

| Amélioration | Ce qu'elle apporte | Faisabilité | Données indispensables | Décision recommandée |
| --- | --- | --- | --- | --- |
| **Pipeline vidéo réel et horodatage par frame** | Remplace les trajectoires uniquement simulées par des observations | Élevée | Vidéo latérale et annotations | À faire maintenant |
| **Repères réglementaires de profondeur** | Sépare centres articulaires et critère visuel de compétition | Élevée si visibles | `hip_crease`, `knee_top`, visibilité | À faire maintenant |
| **Lissage, vitesse et accélération avec incertitude** | Décrit phases et sticking region | Élevée pour position/vitesse ; moyenne pour accélération à 30 ips | Timestamps réels, annotation dense, validation du filtre | À faire maintenant, accélération exploratoire |
| **Validation indépendante de la vitesse de barre** | Quantifie l'erreur temporelle et métrique | Moyenne | Transducteur linéaire ou autre référence synchronisée | Prochaine étape expérimentale |
| **Bassin–thorax à deux segments** | Teste la rigidité effective du tronc | Moyenne avec marqueurs ; faible sur anciennes vidéos masquées | Marqueurs ou IMU, double annotation | Prototype après le pipeline vidéo |
| **Barre suivie indépendamment du tronc** | Autorise déplacement relatif et flexion apparente | Élevée pour le centre ; moyenne pour la flexion | Centre de barre ; deux extrémités si étude de flexion | Centre à faire maintenant |
| **Dynamique verticale de la barre** | Estime la force nette nécessaire à son accélération | Moyenne | Masse de barre, accélération validée, absence de contact rack/spotters | Après validation de l'accélération |
| **Dynamique inverse sagittale** | Estime les moments articulaires nets | Faible depuis vidéo seule ; moyenne avec laboratoire léger | Cinématique, inerties segmentaires, force et CoP externes | Différer jusqu'aux plateformes de force |
| **Deux jambes séparées** | Étudie asymétrie et partage de charge | Faible avec une vue latérale | Au moins vue frontale/arrière et forces sous chaque pied | Différer |
| **Modèle 3D** | Stance, rotation des pieds, valgus et rotations du bassin | Faible avec le corpus actuel | Vues synchronisées calibrées ou motion capture | Projet expérimental distinct |
| **Capacités articulaires individuelles** | Compare demande et capacité selon angle/vitesse | Faible à moyenne | Plusieurs charges, efforts maximaux contrôlés, forces externes | Ne pas inférer d'une seule vidéo |
| **Modèle musculo-squelettique détaillé** | Explore forces musculaires et charges rachidiennes | Faible, coût élevé | Cinématique 3D, forces externes, paramètres individuels, validation | Long terme seulement |

## 5. Dynamique : progression défendable

### D1 — Cinématique temporelle

Reconstruire position, vitesse et accélération après lissage, avec timestamps
réels et analyse de sensibilité. Les sorties et leurs statuts sont déjà prévus
dans [`data_contracts.md`](data_contracts.md). À 30 ips, la vitesse lissée est
prioritaire ; les pics d'accélération doivent rester exploratoires.

### D2 — Dynamique de la barre

Une fois l'accélération de la barre validée, sa masse et son accélération
permettent d'estimer la force verticale nette qui lui est appliquée hors contact
avec le rack ou les spotters. Ce sous-modèle est plus identifiable que la
dynamique de tout le corps et constitue une bonne étape intermédiaire.

### D3 — Dynamique globale du corps

L'accélération du centre de masse du système contraint la résultante des forces
externes, mais une vidéo seule ne fournit pas directement le centre de pression
ni la répartition entre les pieds. Les limites et équations correspondantes sont
détaillées dans [`MODELE_BIOMECANIQUE.md`](../MODELE_BIOMECANIQUE.md).

### D4 — Dynamique inverse segmentaire

Pour produire des moments nets crédibles, ajouter des plateformes de force
synchronisées, idéalement une sous chaque pied, puis valider les paramètres
inertiels. Ce niveau doit rester séparé des estimations quasi statiques afin que
leur statut scientifique ne soit jamais confondu.

## 6. Critères d'adoption d'une extension

Une amélioration entre dans le modèle principal seulement si :

1. ses entrées sont observables avec le protocole retenu ;
2. sa variabilité d'annotation est quantifiée ;
3. ses paramètres peuvent être identifiés sans dépendre excessivement d'un
   choix arbitraire ;
4. elle améliore un résultat sur un ensemble tenu à l'écart ;
5. le résultat reste stable sous perturbation plausible des points, masses,
   longueurs et paramètres de filtre ;
6. elle sait produire `indéterminé` lorsque les données sont insuffisantes ;
7. sa sortie conserve le statut de preuve défini dans
   [`data_contracts.md`](data_contracts.md).

Les métriques de position, angle, vitesse, événements et rejet des captures sont
celles de [`validation_protocol.md`](validation_protocol.md).

## 7. Ordre de développement recommandé

1. **Données réelles :** importer une répétition gold selon
   [`video_annotation_protocol.md`](video_annotation_protocol.md).
2. **État cinématique :** calibration, contraintes segmentaires, lissage,
   dérivées, phases et incertitude.
3. **Validation du modèle actuel :** comparer observation et optimum quasi
   statique à hauteur de barre équivalente ; ne pas traiter la simulation comme
   vérité terrain.
4. **Expérience T1 :** annoter bassin et thorax sur quelques répétitions et
   tester si leur mouvement relatif dépasse l'erreur de mesure.
5. **Dynamique de barre D2 :** utiliser de nouvelles captures 60 ips et une
   référence indépendante de vitesse.
6. **Forces externes :** n'engager la dynamique inverse qu'avec une acquisition
   adaptée.

Cet ordre conserve le modèle rigide comme baseline falsifiable, tout en ouvrant
la voie à une représentation du tronc plus riche lorsque les données permettent
réellement de l'identifier.


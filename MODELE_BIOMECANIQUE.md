# Modèle biomécanique du projet Powerlifting Biomechanics

**Document de discussion — 18 octobre 2026**

**Mouvement étudié en premier :** squat avec barre sur le dos

**Statut :** description du modèle actuel, des extensions envisagées et des hypothèses à tester. Ce document est autonome : il peut être partagé sans les autres fichiers du dépôt.

## 1. La question que cherche à résoudre le projet

Le projet veut décrire ce qui se passe pendant un squat, puis déterminer si une technique légèrement différente pourrait être plus favorable **pour un athlète donné, avec une charge donnée et selon un objectif explicite**. Il sépare quatre opérations : observer la vidéo, reconstruire le mouvement, calculer ce qu'un modèle mécanique permet d'inférer, puis comparer des mouvements alternatifs. Un éventuel modèle de langage servirait à expliquer les résultats ; il ne fournirait ni les mesures ni les lois mécaniques.

La question « quelle est la meilleure technique ? » n'a pas de réponse indépendante de l'objectif. Maximiser la charge soulevée, respecter une profondeur de compétition, réduire un indicateur de charge tissulaire ou produire une consigne simple peuvent mener à des choix différents. Le premier résultat recherché est donc une **mesure fiable du squat**, puis une comparaison de solutions proches du mouvement observé. Une simulation favorable ne démontrera pas, à elle seule, qu'un athlète peut apprendre cette technique ou qu'elle prévient une blessure.

## 2. Réponse courte : la vue 2D de profil est-elle le meilleur modèle ?

**C'est un choix raisonnable pour le premier outil de mesure, pas une représentation complète du squat.** Une caméra fixe de profil peut documenter la trajectoire projetée de la barre, l'inclinaison apparente du tronc, les angles projetés de la jambe et de la cuisse, ainsi que le rythme des phases. Elle rend les données accessibles et les erreurs plus faciles à analyser. Elle ne voit cependant ni l'écartement et l'orientation des pieds, ni les mouvements latéraux, ni les rotations du bassin et des membres. Même les angles sagittaux apparents peuvent diverger des angles anatomiques 3D. Une étude comparant 2D et 3D chez des powerlifters a trouvé des écarts particulièrement importants de bras de levier avec les positions de pieds larges ; une autre étude de squat profond a relevé un biais marqué pour l'angle de hanche mesuré en 2D. Ces études éclairent la décision, sans fournir directement la précision de notre futur pipeline vidéo. [Escamilla et al., 2001](https://pubmed.ncbi.nlm.nih.gov/11404665/) ; [Krause et al., 2015](https://pmc.ncbi.nlm.nih.gov/articles/PMC4325286/).

| Question à laquelle répondre | Dispositif initial le plus pertinent | Ce qui manque encore |
| --- | --- | --- |
| Trajectoire et vitesse **projetées** de la barre, phases, comparaison répétée dans les mêmes conditions | Une caméra latérale fixe et calibrée | Mouvement hors du plan et précision de la calibration |
| Inclinaison du tronc et angles **projetés** jambe–cuisse–tronc | Une caméra latérale, avec repères visibles | Rotations, mouvements du bassin, profondeur des points dans l'image |
| Écartement des pieds, asymétries, déplacement latéral des genoux | Vue frontale ou arrière en plus de la vue latérale | Deux vues non synchronisées ne donnent pas automatiquement une reconstruction 3D |
| Cinématique 3D et effets des pieds larges ou tournés vers l'extérieur | Au moins deux vues synchronisées et calibrées, ou capture 3D | Occlusions, précision des repères anatomiques, validation |
| Forces de réaction, centre de pression et moments articulaires crédibles | Cinématique validée **avec** mesures de forces externes, idéalement sous chaque pied | Distribution des forces entre les pieds, inerties et hypothèses du modèle |

**Décision proposée :** garder la vue latérale 2D pour le MVP cinématique et comme *baseline* scientifique ; prévoir une seconde vue et des mesures de force pour répondre aux questions de technique 3D et de cinétique. Tester explicitement l'erreur du modèle 2D selon la largeur de stance, l'angle des pieds et la vue de caméra. Les effets de la largeur de stance et de l'orientation des pieds sur les moments dans plusieurs plans sont documentés par des mesures 3D avec plateformes de force. [Lorenzetti et al., 2018](https://pubmed.ncbi.nlm.nih.gov/30026952/) ; [Larsen et al., 2021](https://pubmed.ncbi.nlm.nih.gov/34541522/).

## 3. Périmètre et état réel du modèle

La **cible à court terme** est la cinématique d'un squat de profil : position et vitesse de la barre, angles projetés, phases du mouvement et incertitudes. La **phase mécanique exploratoire** utilise une représentation sagittale 2D sans vidéo pour tester les effets de la morphologie et de la position de la barre. La **cible de recherche** inclut les moments articulaires, les capacités individuelles et l'optimisation de techniques voisines.

À la date de ce document, le dépôt contient des structures de données, une répartition de masses segmentaires provisoire et une fonction de cinématique directe 2D qui calcule les positions de la cheville, du genou, de la hanche, de l'épaule, de la barre et de centres de masse à partir d'angles imposés. Il n'existe pas encore de pipeline vidéo validé, de reconstruction temporelle validée, de dynamique inverse expérimentale, de modèle de capacités individuelles ou d'optimiseur abouti. Les équations ci-dessous décrivent donc **le modèle retenu ou envisagé**, et chaque section précise si elle relève de la mesure, d'une approximation ou d'une hypothèse future.

## 4. Entrées, repères et observations

Les entrées envisagées sont une vidéo horodatée, la masse totale de la barre et des disques, la masse corporelle, les dimensions de l'athlète et les conditions de capture. Il faut aussi consigner le type de squat (position haute ou basse de la barre), la largeur de stance, l'orientation des pieds et les équipements pertinents, même si une seule caméra de profil ne permet pas de les déduire de façon fiable.

Dans l'image, $u$ augmente vers la droite et $v$ vers le bas, en pixels. Dans le modèle sagittal, $x$ augmente vers l'avant de l'athlète et $y$ vers le haut, en mètres. Chaque point doit porter le nom de son repère, son unité et son instant $t$ en secondes. La conversion des pixels en mètres suppose que la caméra reste fixe, que l'on corrige si nécessaire la distorsion optique et que la référence d'échelle se situe dans le **même plan de profondeur** que la grandeur mesurée. Utiliser le diamètre d'un disque connu est utile pour la barre, mais une échelle unique appliquée sans vérification à la barre, à la hanche et au pied peut produire des erreurs de perspective.

La pose humaine fournit des observations bruitées des repères visibles ; le suivi de barre est un composant distinct. Une keypoint « hanche » issue d'un détecteur, le grand trochanter anatomique et le pli visible de la hanche sont trois objets différents. Leur confusion fausserait les angles, la longueur des segments et la profondeur réglementaire.

## 5. Squelette sagittal minimal et anthropométrie

Le prototype représente les deux membres inférieurs par **une seule chaîne projetée** cheville → genou → hanche, puis le tronc par hanche → épaule. Le pied fournit une base d'appui talon–avant-pied. La barre est placée à une fraction $\lambda$ de la longueur du tronc à partir de la hanche. Les longueurs tibia $L_s$, cuisse $L_f$ et tronc $L_t$ restent constantes dans le modèle. Les trois angles absolus $\phi_s,\phi_f,\phi_t$ sont mesurés depuis l'horizontale dirigée vers l'avant de l'athlète.

En posant $\mathbf e(\phi)=(\cos\phi,\sin\phi)$ et la cheville $\mathbf p_a$, la cinématique directe est :

$$
\begin{aligned}
\mathbf p_k &= \mathbf p_a + L_s\mathbf e(\phi_s),\\
\mathbf p_h &= \mathbf p_k + L_f\mathbf e(\phi_f),\\
\mathbf p_{sh} &= \mathbf p_h + L_t\mathbf e(\phi_t),\\
\mathbf p_b &= \mathbf p_h + \lambda L_t\mathbf e(\phi_t).
\end{aligned}
$$

Les indices $a,k,h,sh,b$ désignent respectivement cheville, genou, hanche, épaule et barre. Cette formule reproduit l'implémentation actuelle. Les angles anatomiques « inclus » du genou et de la hanche peuvent ensuite être calculés à partir des vecteurs reliant les points, avec $180^\circ$ proche de l'extension. Ces angles restent des **angles de segments projetés**. En particulier, le vrai angle de flexion de hanche exige un repère pelvien : l'angle cuisse–tronc n'en est qu'un proxy. [Krause et al., 2015](https://pmc.ncbi.nlm.nih.gov/articles/PMC4325286/).

Le modèle actuel attribue à **chaque** pied, jambe et cuisse respectivement $1{,}45\,\%$, $4{,}65\,\%$ et $10\,\%$ de la masse corporelle, puis $67{,}8\,\%$ au bloc tronc–tête–bras. Ces fractions totalisent $100\,\%$ en comptant les deux jambes. Les centres de masse sont placés à des fractions fixes des segments. Ce sont des **paramètres de départ du dépôt**, pas des mesures de cet athlète ; leur provenance exacte, leur convention proximal/distal et leur validité pour différents gabarits restent à documenter et à tester. Le centre de masse du haut du corps dans le code actuel n'emploie pas la même origine de fraction que celle décrite dans le guide de phase 1 : cette incohérence doit être résolue avant un calcul de moments.

Le pied est fixé au sol et la barre est supposée solidaire du tronc. Le modèle ne représente pas séparément le bassin, la colonne, la scapula, les bras, la flexion de la barre ni les deux jambes. Ces simplifications sont utiles pour explorer des relations géométriques ; elles deviennent problématiques si l'on veut attribuer une charge à un tissu ou interpréter une asymétrie.

## 6. De la vidéo aux métriques cinématiques

Le pipeline envisagé suit ces étapes : détection des points et de la barre → calibration → contrôle de la capture → lissage temporel sous contraintes de longueurs segmentaires → calcul des positions et angles → dérivation temporelle → segmentation des répétitions. Les dérivées numériques amplifient le bruit ; les vitesses et accélérations ne doivent donc pas venir directement des coordonnées brutes. Le choix du filtre et de sa fréquence de coupure est un **paramètre expérimental**, à sélectionner selon la fréquence réelle de la vidéo, le bruit et la fidélité aux événements rapides. Une valeur fixe de 4–6 Hz ou l'exigence de 60 images/s inscrites dans des documents de travail ne sont pas encore des seuils validés pour ce projet.

Pour la barre, on souhaite estimer $x_b(t),y_b(t)$, puis $\dot x_b(t),\dot y_b(t)$ et $\ddot x_b(t),\ddot y_b(t)$. Les métriques utiles sont notamment le déplacement horizontal projeté, la vitesse verticale pendant la remontée, le point bas, la durée des phases et les variations d'angles. La « sticking region » peut être définie **opérationnellement** comme le ralentissement situé entre un premier maximum local et un minimum local de vitesse verticale pendant la montée, si ces événements existent et sont détectables. Ce minimum de vitesse ne révèle pas à lui seul la cause musculaire ou articulaire du ralentissement. [van den Tillaar et al., 2020](https://pubmed.ncbi.nlm.nih.gov/33345183/).

Il faut distinguer le point le plus bas de la **barre** de celui du **bassin** ou de la **cuisse** : leurs instants peuvent différer. De même, une amplitude horizontale de barre n'est pas à elle seule une mesure de « travail perdu » : le travail de la gravité sur la barre dépend de sa variation verticale ; les déplacements horizontaux doivent être interprétés avec les forces, l'équilibre et l'objectif du mouvement. Le projet ne dispose pas d'un seuil validé, en millimètres, séparant une bonne d'une mauvaise trajectoire.

## 7. Profondeur, équilibre et contraintes de compétition

La règle IPF en vigueur demande que la **surface supérieure des jambes au niveau de l'articulation de la hanche** descende plus bas que le **sommet des genoux**. Une mesure de hauteur du centre articulaire de hanche moins celle du centre de genou n'est donc pas le critère réglementaire. La fonction actuellement appelée `ipf_depth_margin` calcule seulement $y_{genou}-y_{hanche}$ : son nom et son interprétation sont trop forts pour ce qu'elle mesure. En pratique, le tissu, les vêtements, les disques et la vue de profil peuvent aussi masquer les surfaces nécessaires. Le résultat devrait être nommé « proxy de profondeur projetée » et accompagné d'un statut *indéterminé* si les repères utiles ne sont pas visibles. [Règlement technique IPF, applicable depuis le 1er mars 2026](https://www.powerlifting.sport/fileadmin/ipf/data/rules/technical-rules/english/2026_IPF_Technical_Rulebook__effective_01_March_2026__v3.pdf).

Le centre de masse combiné serait, avec un modèle segmentaire correct, $\mathbf r_{COM}=\big(\sum_i m_i\mathbf r_i+m_b\mathbf r_b\big)/(M_{ath}+m_b)$. En **équilibre statique idéal**, sa projection horizontale se rapproche du centre de pression global au sol. Pendant un mouvement accéléré, ces deux positions ne sont généralement pas identiques : la différence dépend notamment des accélérations et du moment cinétique. Une simple vidéo et les masses supposées ne mesurent donc pas le centre de pression réel. La condition « centre de masse au-dessus du pied » peut servir de contrainte géométrique approximative, jamais de lecture directe de la pression sous chaque pied.

## 8. Extension mécanique envisagée : moments et capacités

À titre exploratoire, un modèle **quasi statique** pourrait approximer l'effet gravitaire des masses sur une articulation $j$ :

$$
\tau^{grav}_j \approx \sum_{i\,\text{au-dessus de }j} m_i g\,(x_i-x_j),
$$

avec une convention de signe documentée. Le résultat dépend des centres de masse choisis, de la position de la barre et de l'hypothèse de deux jambes symétriques. Un moment pour la **paire** de hanches ou de genoux n'est pas un moment **par articulation** : diviser par deux suppose un partage égal de la charge, non vérifiable depuis une seule vue latérale. Quand le mouvement accélère, les termes d'inertie et les forces externes deviennent nécessaires. Une dynamique inverse fiable requiert que les charges externes soient mesurées ou modélisées correctement ; OpenSim rappelle explicitement cette condition pour estimer les moments et forces articulaires. [Documentation OpenSim, dynamique inverse](https://opensimconfluence.atlassian.net/wiki/spaces/OpenSim24/pages/54001875/Getting%2BStarted%2Bwith%2BInverse%2BDynamics).

Le rapport proposé dans le projet,

$$U_j(t)=\frac{|\tau_j(t)|}{\tau^{max}_j(q_j(t),\dot q_j(t))},$$

compare une demande articulaire à une capacité maximale dépendant de l'angle et de la vitesse. C'est une **hypothèse d'optimisation**, pas une grandeur déjà mesurée. Les capacités individuelles ne sont pas identifiables à partir d'un seul squat filmé. Même avec un historique de lifts, plusieurs profils de capacité peuvent expliquer les mêmes mouvements et résultats ; on devra estimer des plages plausibles et tester la sensibilité du résultat aux hypothèses.

On peut ensuite chercher une trajectoire voisine $q_{alt}(t)$ qui respecte la géométrie, la profondeur, la continuité, les contacts et les possibilités de l'athlète, tout en minimisant une fonction du type

$$J = w_U J_U + w_E J_{equilibre} + w_D J_{deviation} + w_C J_{contraintes}.$$

Les poids $w$ reflètent un objectif choisi et documenté. L'optimisation doit comparer plusieurs trajectoires plausibles issues de l'incertitude des mesures et plusieurs jeux plausibles de paramètres. Si le classement des solutions change facilement, il ne faut pas annoncer une « meilleure technique ». Les premiers degrés de liberté seraient peu nombreux et interprétables : position de barre sur le dos, inclinaison du tronc, timing hanche/genou et déplacement horizontal de barre. Une étude expérimentale montre qu'empêcher l'avancée des genoux modifie le compromis entre moments au genou et à la hanche ; cela justifie de modéliser les compromis plutôt qu'un cue unique. [Fry et al., 2003](https://pubmed.ncbi.nlm.nih.gov/14636100/).

## 9. Ce qui est observé, estimé et inféré

| Sortie | Statut visé | Condition de validité |
| --- | --- | --- |
| Centre apparent de la barre dans l'image | Observé | Barre visible et suivie correctement |
| Trajectoire métrique **projetée** de la barre | Estimée | Calibration et plan de profondeur contrôlés |
| Vitesse et accélération projetées | Estimées | Horodatage correct, lissage et validation par capteur de référence |
| Angles sagittaux **projetés** | Estimés | Repères anatomiques suffisamment visibles ; erreur 2D/3D mesurée |
| Phases et ralentissement de la remontée | Estimés | Définition algorithmique et incertitude temporelle explicites |
| Profondeur de compétition | Indicateur seulement | Surfaces cuisse/genou visibles ; arbitrage officiel non automatisé par le modèle actuel |
| Centre de pression, forces au sol, moments nets | Inférés ou mesurés avec capteurs | Forces externes, répartition entre pieds et dynamique documentées |
| Capacités articulaires, charges tissulaires et risque de blessure | Non établis | Modèles et données spécifiques supplémentaires indispensables |
| Technique alternative | Simulée | Fonction objectif, contraintes et robustesse à l'incertitude publiées |

## 10. Incertitude et protocole de validation

L'incertitude doit suivre toute la chaîne : erreur de repérage des points, occlusion, échelle, perspective, dimensions corporelles, filtre, événements temporels, masses segmentaires et hypothèses mécaniques. Un « score de confiance » du détecteur n'est pas automatiquement un intervalle d'erreur métrique. Les valeurs chiffrées d'incertitude figurant dans les anciens documents sont des hypothèses tant qu'elles n'ont pas été calibrées sur des données du projet.

Le protocole minimal comporte :

1. Des trajectoires synthétiques dont les positions et vitesses sont connues, pour tester géométrie et filtrage.
2. Des vidéos annotées manuellement, avec plusieurs annotateurs pour estimer l'ambiguïté des repères.
3. Une mesure de référence indépendante pour la barre et sa vitesse ; une capture 3D pour quantifier l'erreur de projection, notamment en stance large.
4. Si l'on évalue des moments, des plateformes de force sous les pieds et un modèle de dynamique inverse documenté.
5. Des ensembles séparés **par athlète**, plus des essais variant caméra, charge, vêtements, équipement, type de squat et morphologie.
6. Des métriques fixées à l'avance : erreur de position et de vitesse, erreur angulaire, erreur temporelle des phases, couverture des intervalles d'incertitude et taux de rejet des vidéos hors protocole.

Le système doit pouvoir répondre « mesure non fiable » ou « information non identifiable » quand les données ne permettent pas une conclusion. Une comparaison 2D/3D sur un autre type de squat ou une autre population ne remplace pas cette validation spécifique.

## 11. Décisions à discuter avec les experts

1. **Usage prioritaire :** suivi cinématique de l'entraînement, aide au coaching, étude des contraintes, ou optimisation de la performance en compétition ? Chaque usage exige d'autres critères de réussite.
2. **Fidélité nécessaire :** quelles métriques restent stables en 2D pour les squats de powerlifting à stance large, avec barre basse et fortes charges ?
3. **Acquisition :** une deuxième caméra synchronisée apporte-t-elle assez de valeur pour être intégrée tôt, avant la simulation mécanique ?
4. **Contacts et forces :** quel instrument minimal permet de distinguer pression gauche/droite et de valider les moments articulaires ?
5. **Anthropométrie :** quels repères et quelles distributions de masse sont défendables pour des athlètes de morphologies variées ?
6. **Objectif d'optimisation :** quelle amélioration mesurable et réalisable vaut la peine d'être recherchée, et comment distinguer ce résultat d'un artefact du modèle ?
7. **Profondeur :** veut-on fournir un simple indicateur visuel avec zone d'incertitude, ou viser un système d'aide à l'arbitrage nécessitant une validation dédiée ?

**Position actuelle :** le squat sagittal 2D est la bonne expérience de départ pour apprendre à mesurer et à réfuter les hypothèses. La réponse à une question de biomécanique complète ou de « technique optimale » exigera probablement une représentation 3D, des forces externes connues et des données propres à l'athlète. Le passage à ces modèles doit dépendre des erreurs effectivement observées et de la question scientifique posée.

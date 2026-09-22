# Fondations Biomécaniques du Squat en Powerlifting

Ce document synthétise les bases biomécaniques, anatomiques et réglementaires du squat en powerlifting dans le plan sagittal 2D. Il constitue le socle théorique pour le développement des algorithmes de mesure, de filtrage et d'analyse cinématique du projet.

---

## 1. Revue de Littérature & État de l'Art

Le squat est l'un des mouvements fondamentaux en force athlétique et en préparation physique. De nombreuses études ont caractérisé sa cinématique et sa cinétique :

1. **McLaughlin, Dillman & Lardner (1977)** : *A kinematic model of performance in the parallel squat by champion powerlifters*.  
   Travail pionnier montrant que les lifters d'élite maintiennent la barre plus proche du centre de gravité du système et minimisent les accélérations horizontales parasites par rapport aux novices.
2. **Escamilla et al. (2001)** : *A three-dimensional biomechanical analysis of the squat during varying stance widths*.  
   Analyse des moments articulaires aux genoux et aux hanches selon l'écartement des pieds et la trajectoire du genou.
3. **Fry, Smith & Schilling (2003)** : *Effect of knee position on hip and knee torques during the barbell squat*.  
   Démontre le compromis direct entre avancement du genou et inclinaison du tronc : restreindre artificiellement l'avancement antérieur du genou augmente considérablement le bras de levier et le moment net à la hanche et aux lombaires.
4. **Schoenfeld (2010)** : *Squatting kinematics and kinetics and its application to exercise performance*.  
   Revue complète de la coordination musculaire et des contraintes articulaires tibio-fémorales, patello-fémorales et lombaires.
5. **van den Tillaar, Andersen & Saeterbakken (2014)** : *The existence of a sticking region in large and light loads in the back squat*.  
   Caractérise la zone de ralentissement (sticking region) comme une période de transition biomécanique défavorable plutôt qu'un point singulier instantané.
6. **Kompf & Arandjelović (2016)** : *Understanding and overcoming the sticking point in resistance exercise*.  
   Analyse exhaustive des facteurs mécaniques, musculaires et nerveux à l'origine du sticking point.

---

## 2. Cinématique Sagittale et Trajectoire de Barre (*Bar Path*)

### 2.1 Le système mécanique planaire

Dans le plan sagittal, le système athlète + barre peut être modélisé comme une chaîne cinématique fermée lors du contact avec le sol :
- **Base d'appui** : Le pied au sol, définissant le polygone de sustentation entre le talon et les métatarses ($\approx 20\text{ à }30\text{ cm}$).
- **Chaîne articulaire** : Cheville $\rightarrow$ Tibia $\rightarrow$ Genou $\rightarrow$ Fémur $\rightarrow$ Hanche $\rightarrow$ Tronc $\rightarrow$ Épaules/Barre.
- **Centre de pression (CoP)** : Le point d'application de la force de réaction au sol (GRF). Pour maintenir l'équilibre sans perte de stabilité, la projection verticale du centre de masse combiné (athlète + barre chargée) doit impérativement rester à l'intérieur de la base d'appui, idéalement centrée au-dessus du médio-pied (*midfoot*).

### 2.2 Trajectoire de la barre (*Bar Path*)

Pour une charge lourde (> 80% du 1RM), la masse de la barre représente souvent 60% à 75% de la masse totale du système. Par conséquent, la trajectoire du centre de masse global est largement dominée par la trajectoire de la barre :
- **Trajectoire idéale** : Théoriquement, une ligne verticale pure au-dessus du milieu du pied minimise le travail mécanique contre les forces non verticales et annule les moments de renversement induits par la gravité de la charge.
- **Déviation horizontale réelle ($\Delta X$)** :
  - Lors de la descente (*eccentric phase*), une légère dérive antérieure ou postérieure peut se produire lors de la flexion de la hanche.
  - Au bottom et à l'amorce de la remontée, un déplacement antérieur transitoire est fréquemment observé (bascule du tronc ou recul des genoux).
  - La métrique $\Delta X_{max} = \max(X) - \min(X)$ quantifie l'efficacité du bar path. Une valeur supérieure à $50\text{ mm}$ chez un lifter de bon niveau signale généralement une inefficience ou une instabilité de balance.

---

## 3. Mécanique de la « Sticking Region »

Le *sticking point* est l'événement critique qui conditionne la réussite ou l'échec d'une barre maximale :

### 3.1 Définition dynamique

Contrairement à l'intuition commune, le sticking point n'est pas le point le plus bas (*bottom*), mais survient durant la phase concentrique (remontée) :
1. **Accélération initiale** : À la sortie du bottom, l'énergie élastique stockée (cycle étirement-détente, réflexe myotatique) et le rebond permettent une accélération positive immédiate. La barre atteint un premier pic de vitesse locale ($V_{max,1}$).
2. **Entrée dans la sticking region** : Lorsque l'effet de rebond s'estompe, la vitesse verticale de la barre diminue sous l'effet de la charge. L'accélération verticale devient négative ($a_y < 0$).
3. **Point de vitesse minimale ($V_{min}$)** : La barre atteint sa vitesse verticale la plus faible (ou quasi nulle). C'est le point d'échec potentiel.
4. **Sortie de la sticking region** : Si le lifter franchit cette zone, les leviers s'améliorent, l'accélération redevient positive jusqu'au second pic de vitesse et au verrouillage (*lockout*).

### 3.2 Causes biomécaniques sous-jacentes

- **Désavantage du bras de levier** : À cet angle précis ($\approx 60^\circ - 70^\circ$ de flexion du genou), le bras de levier horizontal entre la barre et l'articulation de la hanche est souvent maximal ou très important, tandis que l'angle de pennation et la relation tension-longueur des quadriceps se situent dans une zone de force réduite.
- **Décalage de timing hanche/genou (« Good morning squat »)** : Si les quadriceps manquent de force relative par rapport à la charge, les genoux reculent prématurément, ouvrant l'angle du genou au détriment de l'angle de hanche. Le tronc s'incline alors davantage vers l'avant, reportant la quasi-totalité de la demande sur les extenseurs de hanche (fessiers, ischio-jambiers) et les érecteurs du rachis.

---

## 4. Règles Réglementaires et Profondeur IPF

La Fédération Internationale de Powerlifting (IPF) définit rigoureusement les critères de validité d'un squat en compétition :

### 4.1 Règle de profondeur

> *« Le lifter doit plier les genoux et abaisser le corps jusqu'à ce que la surface supérieure des cuisses au niveau de l'articulation de la hanche soit plus basse que le sommet des genoux. »* (Règlement technique IPF).

En termes biomécaniques 2D :
- **Point de référence antérieur** : Sommet supérieur de la rotule ou de l'articulation du genou ($Y_{knee\_top}$).
- **Point de référence postérieur** : Le pli de l'aine / sommet de la cuisse à la hanche ($Y_{hip\_crease}$).
- **Critère de profondeur valide** :
  $$Y_{hip\_crease} < Y_{knee\_top} \quad \text{au point le plus bas (bottom)}$$
- **Marge de profondeur** :
  $$\delta_{depth} = Y_{knee\_top} - Y_{hip\_crease}$$
  - $\delta_{depth} > 0$ : Squat réglementairement valide (« good lift »).
  - $\delta_{depth} \le 0$ : Squat trop haut (« red light »).

### 4.2 Verrouillage et immobilité

- Au départ et à la fin du mouvement : Genoux verrouillés en extension complète, tronc redressé.
- Immobilité totale exigée avant les ordres de l'arbitre (*Squat* et *Rack*).

---

## 5. Variantes Techniques : High-Bar vs Low-Bar

Le positionnement de la barre sur le dos modifie drastiquement la cinématique sagittale :

| Paramètre | High-Bar Squat | Low-Bar Squat |
| --- | --- | --- |
| **Position barre** | Sur le faisceau supérieur des trapèzes | Sur les deltoïdes postérieurs / épine de la scapula ($\approx 5-8\text{ cm}$ plus bas) |
| **Inclinaison du tronc** | Tronc plus vertical ($60^\circ - 75^\circ$ par rapport à l'horizontale) | Tronc plus penché en avant ($45^\circ - 60^\circ$ par rapport à l'horizontale) |
| **Avancement des genoux** | Plus prononcé (flexion dorsale de cheville importante requise) | Modéré (tibias plus verticaux) |
| **Bras de levier genou** | Plus grand $\rightarrow$ demande quadriceps plus élevée | Plus court $\rightarrow$ demande quadriceps modérée |
| **Bras de levier hanche** | Plus court | Plus grand $\rightarrow$ demande chaîne postérieure dominante |

Le modèle cinématique doit être paramétré pour accepter ces deux variantes sans présupposer une inclinaison standard unique du tronc.

---

## 6. Ce qui est Identifiable en 2D vs Limites Physiques

Pour respecter l'honnêteté épistémologique du projet, voici la matrice de délimitation des grandeurs observables depuis une vue latérale monoculaire :

| Grandeur | Statut 2D | Commentaire |
| --- | --- | --- |
| **Trajectoire de barre ($X(t), Y(t)$)** | **Mesurable** | Calibrée directement via le disque de 450 mm. |
| **Vitesse et accélération de barre** | **Estimable** | Filtrée par algorithme avec intervalle de confiance. |
| **Angles articulaires sagittaux (genou, hanche, tronc)** | **Estimé** | Dépend de la détection des repères anatomiques et de l'alignement caméra. |
| **Détection des phases et de la sticking region** | **Estimé** | Dérivé algorithmiquement de la courbe $V_y(t)$ et de la position. |
| **Profondeur relative (hanche vs genou)** | **Estimé** | Projeté dans le plan de l'image (attention à l'occlusion par les disques). |
| **Centre de pression exact (CoP)** | **Inféré** | Nécessite des hypothèses dynamiques ou une plateforme de force. |
| **Forces de réaction au sol (GRF)** | **Inféré** | Déductible au niveau global par $F = m(g + a)$, mais répartition pieds inconnue. |
| **Moments articulaires nets** | **Inféré** | Dépend de la distribution des masses segmentaires (tables de Dempster) et du CoP supposé. |
| **Valgus du genou / Écartement des pieds (stance)** | **Non mesurable** | Nécessite une vue frontale ou une reconstruction 3D multi-vues. |

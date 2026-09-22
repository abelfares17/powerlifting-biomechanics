# Spécification du Modèle Cinématique Sagittal 2D

**Document de spécification technique --- Phase 0**  
*Projet : Powerlifting Biomechanics*  
*Version : 1.0.0*

---

## 1. Repères et Systèmes de Coordonnées

Afin de garantir l'interopérabilité entre la vision par ordinateur et la modélisation physique, deux repères fondamentaux sont formalisés :

### 1.1 Repère Image Caméra ($\mathcal{R}_{cam}$)
- **Origine** : Coin supérieur gauche de l'image $(0, 0)$.
- **Axe $u$** : Horizontal, orienté vers la droite (en pixels).
- **Axe $v$** : Vertical, orienté vers le bas (en pixels).

### 1.2 Repère Monde Sagittal ($\mathcal{R}_{world}$)
- **Origine $O$** : Située au sol, à la projection verticale du talon ou du point médian du pied au setup initial.
- **Axe $X$** : Horizontal, dans le plan sagittal, orienté positivement vers l'avant de l'athlète (direction du regard).
- **Axe $Y$** : Vertical, orienté positivement vers le haut (opposé à la gravité).

### 1.3 Transformation et Échelle Métrique
La conversion d'un point $(u, v)$ en coordonnées physiques $(X, Y)$ dans le plan sagittal requiert :
1. Une correction préalable de la distorsion optique (intrinsèques caméra) si disponible.
2. Un facteur d'échelle métrique $s$ ($\text{m/pixel}$) calculé via une référence de taille connue dans le plan du mouvement (disque olympique standard de diamètre $D_{calib} = 0.450\text{ m}$) :
   $$s = \frac{D_{calib}}{D_{plate\_px}}$$
3. Une rotation éventuelle $\alpha$ pour compenser l'inclinaison de la caméra par rapport à l'horizontale (alignement du sol avec l'axe $X$) :
   $$\begin{pmatrix} X \\ Y \end{pmatrix} = \begin{pmatrix} \cos\alpha & -\sin\alpha \\ \sin\alpha & \cos\alpha \end{pmatrix} \begin{pmatrix} s \cdot (u - u_0) \\ -s \cdot (v - v_0) \end{pmatrix}$$

---

## 2. Modèle Anthropométrique Minimal à 4 Segments

Dans le plan sagittal, le corps humain est modélisé par une chaîne cinématique planaire ouverte de segments rigides reliés par des articulations de type pivot (1 DDL chacune) :

```text
               (Barbell)
                   o
                   |  (Segment 4 : Tronc + Tête)
              (Shoulder)
                   o
                  /
                 /    (Segment 3 : Fémur / Cuisse)
                o (Hip / Grand Trochanter)
               /
              /       (Segment 2 : Tibia / Jambe)
             o (Knee / Épicondyle latéral)
            /
           o (Ankle / Malléole latérale)
          / \
         o---o (Heel / Talon  ---  Toe / Métatarse)
         (Segment 1 : Pied / Base d'appui)
```

### 2.1 Segments et Longueurs Constantes

Chaque segment $k$ est défini par deux repères anatomiques extrêmes et possède une longueur invariante au cours du mouvement :
1. **Segment 1 : Pied ($L_{foot}$)** --- Du talon ($Heel$) à la tête du 5e métatarsien / orteil ($Toe$). Repose à plat au sol.
2. **Segment 2 : Tibia / Jambe ($L_{tibia}$)** --- De la malléole latérale ($Ankle$) à l'épicondyle latéral du fémur ($Knee$).
3. **Segment 3 : Fémur / Cuisse ($L_{femur}$)** --- De l'épicondyle latéral ($Knee$) au grand trochanter ($Hip$).
4. **Segment 4 : Tronc ($L_{torso}$)** --- Du grand trochanter ($Hip$) à l'acromion / articulation gléno-humérale ($Shoulder$).
5. **Position de la barre ($L_{bar\_offset}$)** --- Distance solidaire le long du tronc entre le grand trochanter et le point de contact de la barre sur les trapèzes ou deltoïdes.

### 2.2 Protocole de Mesure Anthropométrique Externe

Pour utiliser ces longueurs comme contraintes physiques permanentes :
- **Instrument** : Ruban anthropométrique inextensible ou toise médicale.
- **Tibia ($L_{tibia}$)** : Mesuré du plateau tibial latéral à la pointe de la malléole latérale, sujet assis jambe à $90^\circ$ (tolérance : $\pm 5\text{ mm}$).
- **Fémur ($L_{femur}$)** : Mesuré du grand trochanter à l'interligne articulaire fémoro-tibial latéral, sujet debout ou couché (tolérance : $\pm 10\text{ mm}$).
- **Tronc ($L_{torso}$)** : Mesuré du grand trochanter à l'acromion (tolérance : $\pm 15\text{ mm}$).
- **Masse corporelle ($M_{athlete}$)** : Mesurée à la pesée le jour du lift ($\pm 0.1\text{ kg}$).
- **Masse de la barre ($M_{bar}$)** : Charge cumulée déclarée (barre + disques + bagues) ($\pm 0.25\text{ kg}$).

---

## 3. Conventions Mathématiques des Angles Articulaires

Afin d'éviter toute ambiguïté de signe ou de convention, tous les angles sont formalisés par rapport à des vecteurs orientés dans $\mathcal{R}_{world}$ :

Soient les vecteurs unitaires des segments :
- $\mathbf{u}_{foot} = \frac{\mathbf{P}_{toe} - \mathbf{P}_{heel}}{\|\mathbf{P}_{toe} - \mathbf{P}_{heel}\|}$
- $\mathbf{u}_{tibia} = \frac{\mathbf{P}_{knee} - \mathbf{P}_{ankle}}{\|\mathbf{P}_{knee} - \mathbf{P}_{ankle}\|}$
- $\mathbf{u}_{femur} = \frac{\mathbf{P}_{hip} - \mathbf{P}_{knee}}{\|\mathbf{P}_{hip} - \mathbf{P}_{knee}\|}$
- $\mathbf{u}_{trunk} = \frac{\mathbf{P}_{shoulder} - \mathbf{P}_{hip}}{\|\mathbf{P}_{shoulder} - \mathbf{P}_{hip}\|}$

### 3.1 Angle du Genou ($\theta_{knee}$)
- **Définition** : Angle articulaire inclus entre le tibia et le fémur.
- **Formule** :
  $$\theta_{knee} = \arccos\left( \frac{(\mathbf{P}_{ankle} - \mathbf{P}_{knee}) \cdot (\mathbf{P}_{hip} - \mathbf{P}_{knee})}{\|\mathbf{P}_{ankle} - \mathbf{P}_{knee}\| \cdot \|\mathbf{P}_{hip} - \mathbf{P}_{knee}\|} \right)$$
- **Valeurs de référence** :
  - Extension complète (debout) : $\theta_{knee} \approx 180^\circ$.
  - Parallèle / Bottom : $\theta_{knee} \in [50^\circ, 75^\circ]$.
- *Remarque* : L'angle de flexion du genou est défini par $\theta_{knee\_flex} = 180^\circ - \theta_{knee}$.

### 3.2 Angle de Hanche ($\theta_{hip}$)
- **Définition** : Angle articulaire inclus entre la cuisse (fémur) et le tronc.
- **Formule** :
  $$\theta_{hip} = \arccos\left( \frac{(\mathbf{P}_{knee} - \mathbf{P}_{hip}) \cdot (\mathbf{P}_{shoulder} - \mathbf{P}_{hip})}{\|\mathbf{P}_{knee} - \mathbf{P}_{hip}\| \cdot \|\mathbf{P}_{shoulder} - \mathbf{P}_{hip}\|} \right)$$
- **Valeurs de référence** :
  - Extension complète (debout) : $\theta_{hip} \approx 170^\circ - 180^\circ$.
  - Bottom du squat : $\theta_{hip} \in [45^\circ, 70^\circ]$.

### 3.3 Inclinaison du Tronc ($\theta_{trunk}$)
- **Définition** : Angle du vecteur tronc par rapport à l'horizontale orientée vers l'avant ($\mathbf{e}_X$).
- **Formule** :
  $$\theta_{trunk} = \operatorname{atan2}(Y_{shoulder} - Y_{hip}, X_{shoulder} - X_{hip})$$
- **Valeurs de référence** :
  - Tronc parfaitement vertical : $\theta_{trunk} = 90^\circ$.
  - Tronc penché en avant : $\theta_{trunk} < 90^\circ$ (typiquement $40^\circ$ à $65^\circ$ au bottom selon la morphologie et le style high-bar/low-bar).

### 3.4 Angle de Cheville / Dorsiflexion ($\theta_{ankle}$)
- **Définition** : Angle inclus entre le pied au sol et le tibia.
- **Formule** :
  $$\theta_{ankle} = \arccos\left( \mathbf{u}_{foot} \cdot \mathbf{u}_{tibia} \right)$$
- **Valeurs de référence** :
  - Position neutre orthogonale : $90^\circ$.
  - Dorsiflexion maximale au bottom : $\theta_{ankle} \in [60^\circ, 80^\circ]$.

---

## 4. Cinématique de la Barre & Stratégie de Filtrage

### 4.1 Problématique de la Dérivation Numérique
Soit la trajectoire brute de la barre $Y(t_k)$ échantillonnée à la fréquence $f_s = 1/\Delta t$.  
Chaque mesure est affectée d'un bruit d'observation $\epsilon_k \sim \mathcal{N}(0, \sigma^2)$ :
$$\tilde{Y}(t_k) = Y(t_k) + \epsilon_k$$

Une différentiation directe par différences finies centrées :
$$\tilde{V}(t_k) = \frac{\tilde{Y}(t_{k+1}) - \tilde{Y}(t_{k-1})}{2\Delta t} = V(t_k) + \frac{\epsilon_{k+1} - \epsilon_{k-1}}{2\Delta t}$$
induit une variance d'erreur sur la vitesse de :
$$\operatorname{Var}(\tilde{V}) = \frac{2\sigma^2}{4\Delta t^2} = \frac{\sigma^2}{2\Delta t^2}$$
Pour $f_s = 60\text{ fps}$ ($\Delta t \approx 0.0167\text{ s}$), le bruit de position est amplifié d'un facteur $\approx 1800$ sur l'accélération. **Le calcul direct sur données brutes est strictement proscrit.**

### 4.2 Chaîne de Filtrage Recommandée

Le pipeline applique une chaîne à deux étages :
1. **Détection et imputation des outliers** : Remplacement des détections à faible confiance ($c < 0.4$) par interpolation spline cubique locale.
2. **Filtre Passe-Bas de Butterworth d'ordre 4 à Phase Nulle (`filtfilt`)** :
   - Fréquence d'échantillonnage : $f_s \ge 60\text{ Hz}$.
   - Fréquence de coupure optimale : $f_c = 4.0\text{ à }6.0\text{ Hz}$ (le spectre énergétique du mouvement volontaire en force se situe quasi exclusivement sous $3\text{ Hz}$).
   - Le passage aller-retour annule le déphasage temporel ($\phi(\omega) \equiv 0$).
3. **Calcul analytique des dérivées** :
   $$V_X(t) = \frac{d\hat{X}(t)}{dt}, \quad V_Y(t) = \frac{d\hat{Y}(t)}{dt}$$
   $$a_X(t) = \frac{dV_X(t)}{dt}, \quad a_Y(t) = \frac{dV_Y(t)}{dt}$$

---

## 5. Algorithme de Segmentation des Phases du Squat

Le mouvement d'une répétition est découpé de façon déterministe en 7 phases distinctes sur la base des grandeurs cinématiques :

```text
  Y (Barre)
   ^
   |        (1) Unrack & Setup
   |      -------------\
   |                    \ (2) Eccentric Descent
   |                     \
   |                      \     (4) Sticking Region
   |                       \       /---/
   |                        \     /     \ (5) Concentric Lockout
   |                         \   /       \---------- (6) Rerack
   |                          \_/
   |                      (3) Bottom
   +------------------------------------------------------------> Temps (s)
```

### 5.1 Critères Algorithmiques de Transition

| Phase / Événement | Condition Mathématique de Déclenchement | Description |
| --- | --- | --- |
| **$t_0$ : Fin du Setup** | $|V_Y(t)| < 0.03\text{ m/s}$ et $\theta_{knee} > 165^\circ$ pendant $T \ge 0.5\text{ s}$ | Athlète immobile, barre stabilisée avant descente. |
| **$t_1$ : Amorce de Descente** | $V_Y(t) < -0.05\text{ m/s}$ de manière continue | Rupture simultanée ou séquentielle genoux/hanches. |
| **$t_1 \rightarrow t_2$ : Phase Excentrique** | $V_Y(t) < 0$ et $Y_{bar}(t)$ décroissant | Descente contrôlée vers la profondeur maximale. |
| **$t_2$ : Bottom / Point d'Inflexion** | $Y_{bar}(t_2) = \min_t Y_{bar}(t)$ et $V_Y(t_2) = 0$ ($V_Y$ passe de négatif à positif) | Inversion du mouvement, profondeur maximale atteinte. |
| **$t_2 \rightarrow t_3$ : Accélération Initiale** | $V_Y(t) > 0$ et $a_Y(t) > 0$ jusqu'au premier pic local $V_{max,1}$ | Rebond élastique et sortie du trou. |
| **$t_3 \rightarrow t_4$ : Sticking Region** | $a_Y(t) \le 0$ entre $V_{max,1}$ et le minimum local $V_{min}$ | Zone de ralentissement mécanique ou de vitesse minimale. |
| **$t_4 \rightarrow t_5$ : Remontée Finale** | $a_Y(t) > 0$ après $V_{min}$ jusqu'à la décélération terminale | Récupération d'un avantage mécanique jusqu'au verrouillage. |
| **$t_5$ : Lockout / Verrouillage** | $\theta_{knee} \ge 170^\circ$, $\theta_{hip} \ge 170^\circ$, $|V_Y| < 0.03\text{ m/s}$ | Répétition complétée, extension totale des articulations. |

---

## 6. Métriques Techniques Clés & Formulation

Pour chaque répétition valide, le système produit un ensemble de métriques cinématiques formalisées :

1. **Dérive horizontale de barre ($\Delta X_{bar}$)** :
   $$\Delta X_{bar} = \max_{t \in [t_1, t_5]} X_{bar}(t) - \min_{t \in [t_1, t_5]} X_{bar}(t)$$
2. **Vitesse moyenne propulsive (MPV - *Mean Propulsive Velocity*)** :
   Vitesse verticale moyenne calculée sur la phase où $a_Y(t) \ge -g_{threshold}$ jusqu'à la fin de la phase propulsive.
3. **Vitesse minimale dans le sticking point ($V_{min}$)** :
   $$V_{min} = \min_{t \in [t_3, t_4]} V_Y(t)$$
4. **Indicateur de profondeur relative IPF ($\delta_{depth}$)** :
   $$\delta_{depth} = Y_{knee}(t_2) - Y_{hip\_crease}(t_2)$$
   - Exprimé en millimètres ($\text{mm}$). Positif si réglementaire, négatif si non valide.
5. **Rapport de timing hanche/genou ($\Delta t_{lead}$)** :
   Décalage temporel entre l'initiation de l'extension du genou et celle de la hanche. Permet de détecter le « hip shoot » ou « good morning squat ».

---

## 7. Cadre de Quantification de l'Incertitude

Toute grandeur estimée est accompagnée de son incertitude type composée $u_c$ ($k=2$, intervalle de confiance à 95%) :

### 7.1 Incertitude sur la Position de Barre
Soit $X = s \cdot (u - u_0)$. L'incertitude sur $X$ découle de l'incertitude de calibration sur l'échelle $s$ et de l'incertitude de détection pixel $u$ :
$$u_c^2(X) = \left(\frac{\partial X}{\partial s}\right)^2 u^2(s) + \left(\frac{\partial X}{\partial u}\right)^2 u^2(u) = (u - u_0)^2 u^2(s) + s^2 u^2(u)$$

### 7.2 Incertitude sur les Angles Articulaires
Pour deux segments $\mathbf{a}$ et $\mathbf{b}$ d'angle $\theta = \arccos\left(\frac{\mathbf{a} \cdot \mathbf{b}}{\|\mathbf{a}\|\|\mathbf{b}\|}\right)$, l'incertitude angulaire $u(\theta)$ est calculée par propagation du gradient matriciel des positions des keypoints $(x_i, y_i)$ :
$$u^2(\theta) = \sum_{i} \left( \frac{\partial \theta}{\partial x_i} \right)^2 u^2(x_i) + \left( \frac{\partial \theta}{\partial y_i} \right)^2 u^2(y_i)$$
Dans les conditions nominales ($\sigma_{pixel} \approx 2-3\text{ px}$ à 1080p), l'incertitude angulaire type est comprise entre $\pm 1.5^\circ$ et $\pm 3.0^\circ$.

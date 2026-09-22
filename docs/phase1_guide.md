# Guide d'Implémentation Pas à Pas --- Phase 1 : Prototype Mécanique 2D sans Vision

**Projet :** Powerlifting Biomechanics  
**Phase :** 1 --- Modélisation mécanique et simulation sagittale 2D  
**Auteur du guide :** Antigravity  
**Public cible :** Développeur / Chercheur implémentant la logique mécanique  

---

## 1. Objectifs & Philosophie de la Phase 1

### 1.1 Pourquoi modéliser la physique avant la vision ?
Dans un projet d'analyse du mouvement, l'erreur classique consiste à coupler immédiatement la détection vidéo bruitée aux calculs de forces ou d'optimisation. Cela rend le débogage impossible : face à une anomalie, on ignore si l'erreur provient du détecteur optique, du filtre ou du modèle mécanique.

La **Phase 1** isole entièrement la mécanique :
1. **Zéro vidéo, zéro pixel** : Le système est alimenté par des coordonnées articulaires pures et des dimensions anthropométriques en mètres.
2. **Environnement contrôlé** : Nous construisons une chaîne cinématique 2D analytique parfaite.
3. **Vérité terrain synthétique** : Ce modèle servira de générateur de données de test (*ground truth*) pour valider plus tard (en Phase 3 et 4) la précision des algorithmes de vision et de filtrage.

### 1.2 La question scientifique centrale de la Phase 1
> **« L'optimiseur retrouve-t-il spontanément des stratégies de squat biomécaniquement cohérentes à partir des seules lois physiques de l'équilibre et de l'anatomie ? »**

Si l'on modifie artificiellement les paramètres d'entrée :
- **Fémur allongé (+10 cm)** $\rightarrow$ Le modèle doit spontanément incliner davantage le tronc vers l'avant et reporter la demande sur la hanche.
- **Torse raccourci (-5 cm)** $\rightarrow$ Davantage d'inclinaison nécessaire pour garder la barre au-dessus du médio-pied.
- **Capacité de genou réduite (-20%) ou hanche renforcée (+20%)** $\rightarrow$ Émergence d'une stratégie de type « hip-dominant / good-morning ».
- **High-bar vs Low-bar** $\rightarrow$ Redistribution mesurable des bras de levier hanche/genou.

Si le modèle reproduit fidèlement ces comportements connus en powerlifting, le socle mécanique est validé.

---

## 2. Outils & Stack Technologique Recommandée

| Outil / Bibliothèque | Version / Rôle | Justification |
| --- | --- | --- |
| **Python** | $\ge 3.11$ | Langage socle du projet. |
| **NumPy** | $\ge 1.26$ | Calculs vectoriels, trigonométrie et algèbre linéaire. |
| **SciPy** | `scipy.optimize` | Résolution sous contraintes non linéaires (`minimize(method='SLSQP')`, `least_squares`). |
| **Matplotlib** ou **Plotly** | Visualisation | Tracé 2D du squelette articulé (stick-figure), courbes des bras de levier et moments. |
| **unittest** ou **pytest** | Tests | Validation synthétique automatisée et non-régression dans `tests/synthetic/`. |

---

## 3. Modélisation Mathématique & Équations Déroulées

### 3.1 Définition de la Chaîne Cinématique (Plan Sagittal)

On modélise le membre inférieur et le tronc dans le repère cartésien sagittal $\mathcal{R}_{world}$ :
- Axe $X$ horizontal orienté vers l'avant du lifter.
- Axe $Y$ vertical ascendant.
- L'origine $(0, 0)$ est fixée au sol, à la verticale de la malléole latérale (cheville) ou du talon.

```text
               (Barbell) [X_bar, Y_bar]
                   o
                   |  Tronc (L_torso)
                   |  Masse: m_torso, CoM: r_torso
              (Shoulder)
                   o
                  /
                 /    Cuisse / Fémur (L_femur)
                /     Masse: m_thigh, CoM: r_thigh
               o (Hip) [X_hip, Y_hip]
              /
             /        Jambe / Tibia (L_tibia)
            /         Masse: m_shank, CoM: r_shank
           o (Knee) [X_knee, Y_knee]
          /
         o (Ankle) [X_ankle, Y_ankle] = (0, y_ankle)
        / \
       o---o (Pied fixé au sol : Heel [X_heel, 0] à Toe [X_toe, 0])
```

#### Coordonnées Généralisées et Angles
On peut paramétrer la posture par les **angles absolus des segments par rapport à l'horizontale $+X$** :
- $\phi_{tibia} \in [45^\circ, 90^\circ]$ : inclinaison du tibia vers l'avant.
- $\phi_{femur} \in [90^\circ, 180^\circ]$ : orientation de la cuisse vers l'arrière lors de la descente.
- $\phi_{torso} \in [30^\circ, 90^\circ]$ : inclinaison du tronc vers l'avant.

Ou par les **angles articulaires anatomiques inclus** (conventions de `docs/model_specification.md`) :
- $\theta_{ankle}$ : angle pied-tibia ($\approx 90^\circ$ debout, décroît en dorsiflexion jusqu'à $65^\circ-75^\circ$).
- $\theta_{knee}$ : angle tibia-fémur ($\approx 180^\circ$ debout, décroît jusqu'à $50^\circ-70^\circ$ au bottom).
- $\theta_{hip}$ : angle fémur-tronc ($\approx 170^\circ-180^\circ$ debout, décroît jusqu'à $45^\circ-65^\circ$ au bottom).

### 3.2 Cinématique Directe (Forward Kinematics)

En partant de la cheville fixe en $(X_{ankle}, Y_{ankle})$ :

1. **Position du Genou** :
   $$X_{knee} = X_{ankle} + L_{tibia} \cos(\phi_{tibia})$$
   $$Y_{knee} = Y_{ankle} + L_{tibia} \sin(\phi_{tibia})$$

2. **Position de la Hanche** :
   $$X_{hip} = X_{knee} - L_{femur} \cos(\pi - \phi_{femur}) = X_{knee} + L_{femur} \cos(\phi_{femur})$$
   $$Y_{hip} = Y_{knee} + L_{femur} \sin(\phi_{femur})$$
   *(avec $\phi_{femur}$ mesuré dans le 2e cadran, $\cos(\phi_{femur}) < 0$)*

3. **Position des Épaules** :
   $$X_{shoulder} = X_{hip} + L_{torso} \cos(\phi_{torso})$$
   $$Y_{shoulder} = Y_{hip} + L_{torso} \sin(\phi_{torso})$$

4. **Position de la Barre** (solidaire du dos) :
   Soit $\lambda_{bar} \in [0.75, 0.95]$ la fraction de longueur du tronc où repose la barre (High-bar : $\approx 0.90-0.95$, Low-bar : $\approx 0.80-0.85$) :
   $$X_{bar} = X_{hip} + (\lambda_{bar} \cdot L_{torso}) \cos(\phi_{torso})$$
   $$Y_{bar} = Y_{hip} + (\lambda_{bar} \cdot L_{torso}) \sin(\phi_{torso})$$

---

### 3.3 Modèle Anthropométrique Segmentaire (Tables de Dempster)

Pour estimer la masse et le centre de masse (CoM) de chaque segment corporel à partir de la masse totale de l'athlète $M_{ath}$ :

| Segment | Fraction de Masse ($f_m$) | Position relative du CoM ($r_{com}$) | Origine du CoM |
| --- | --- | --- | --- |
| **Pied** | $0.0145 \times M_{ath}$ | $0.50$ | Talon $\rightarrow$ Métatarse |
| **Tibia (Shank)** | $0.0465 \times M_{ath}$ | $0.433$ | Genou $\rightarrow$ Cheville |
| **Cuisse (Thigh)** | $0.1000 \times M_{ath}$ | $0.433$ | Hanche $\rightarrow$ Genou |
| **Tronc + Tête + Bras** | $0.6780 \times M_{ath}$ | $0.600$ | Hanche $\rightarrow$ Épaules |

Les positions horizontales des centres de masse segmentaires sont :
$$X_{com, shank} = X_{knee} + r_{shank} (X_{ankle} - X_{knee})$$
$$X_{com, thigh} = X_{hip} + r_{thigh} (X_{knee} - X_{hip})$$
$$X_{com, upper} = X_{hip} + r_{torso} (X_{shoulder} - X_{hip})$$

---

### 3.4 Calcul de l'Équilibre et du Centre de Pression (CoP)

En régime quasi-statique, la projection horizontale du centre de masse global du système (barre + corps) coïncide avec le Centre de Pression ($X_{CoP}$) :

$$X_{CoP} = \frac{M_{bar} X_{bar} + m_{upper} X_{com, upper} + 2 m_{thigh} X_{com, thigh} + 2 m_{shank} X_{com, shank}}{M_{bar} + M_{ath}}$$
*(Le facteur 2 tient compte des deux jambes réunies dans la vue 2D).*

#### Contraintes d'Équilibre
Pour que le lifter ne bascule ni en avant ni en arrière :
1. **Contrainte stricte (admissibilité physique)** :
   $$X_{heel} \le X_{CoP} \le X_{toe}$$
2. **Objectif de stabilité optimale (médio-pied)** :
   $$X_{midfoot} = \frac{X_{heel} + X_{toe}}{2}$$
   L'écart $|X_{CoP} - X_{midfoot}|$ doit être minimisé.

---

### 3.5 Bras de Levier et Moments Articulaires Quasi-Statiques

Sous forte charge, les accélérations dynamiques de la barre au squat sont modérées ($< 1.5\text{ m/s}^2$). L'analyse quasi-statique fournit une excellente approximation des demandes articulaires :

1. **Bras de levier par rapport à la barre** :
   - Bras de levier au genou : $d_{knee} = X_{bar} - X_{knee}$
   - Bras de levier à la hanche : $d_{hip} = X_{hip} - X_{bar}$

2. **Moments articulaires nets simplifiés** (en négligeant le poids propre des jambes devant la charge) :
   $$\tau_{knee} \approx (M_{bar} + m_{upper}) \cdot g \cdot (X_{bar} - X_{knee})$$
   $$\tau_{hip} \approx (M_{bar} + m_{upper}) \cdot g \cdot (X_{hip} - X_{bar})$$

*Observation fondamentale :*  
Si l'athlète avance le genou ($X_{knee}$ augmente), $d_{knee}$ s'élargit et le moment d'extension du genou requis augmente.  
Si l'athlète recule les hanches ($X_{hip}$ diminue vers l'arrière), $d_{hip}$ s'élargit et le moment d'extension de hanche explose.  
Puisque $X_{bar}$ est contraint de rester au-dessus du pied pour préserver l'équilibre, **le compromis genou/hanche est un jeu à somme quasi-nulle dicté par la géométrie segmentaire.**

---

### 3.6 Capacités Articulaires et Ratio d'Utilisation ($U_j$)

Pour chaque articulation $j \in \{\text{knee}, \text{hip}\}$ :
$$U_j = \frac{|\tau_j|}{\tau_j^{max}(\theta_j)}$$

Où $\tau_j^{max}(\theta_j)$ peut être :
- **Niveau 1 (simple)** : Une constante maximale $\tau_{knee, 0}^{max}$ et $\tau_{hip, 0}^{max}$ (ex: $350\text{ Nm}$ au genou, $450\text{ Nm}$ à la hanche).
- **Niveau 2 (angle-dépendant)** : Une fonction reproduisant la relation couple-angle musculaire :
  $$\tau_{knee}^{max}(\theta_{knee}) = \tau_{knee, 0}^{max} \cdot \sin\left(\frac{\theta_{knee}}{2}\right)$$
  *(le couple d'extension maximal des quadriceps diminue quand le genou est fortement fléchi au bottom).*

Le **facteur limitant (bottleneck)** de la posture est :
$$U_{bottleneck} = \max(U_{knee}, U_{hip})$$

---

## 4. Organisation des Fichiers dans le Dépôt

Voici l'arborescence recommandée pour structurer le code de la Phase 1 :

```text
Power_biomechanics/
├── src/
│   └── powerlifting_biomechanics/
│       ├── domain/                     # (Déjà en place depuis Phase 0)
│       └── biomechanics/
│           ├── __init__.py
│           ├── dempster.py             # Coefficients et distribution des masses
│           ├── planar_kinematics.py    # Modèle direct et calculs géométriques
│           ├── quasi_static.py         # Calcul CoP, moments nets et ratios U_j
│           └── squat_optimizer.py      # Solveur de posture et simulation complète
├── experiments/
│   └── phase1_exploration.py           # Script pour générer les figures et graphiques
└── tests/
    └── synthetic/
        ├── __init__.py
        ├── test_planar_kinematics.py   # Tests unitaires de la chaîne cinématique
        ├── test_quasi_static.py        # Tests d'équilibre et de moments
        └── test_sensitivity.py         # Tests des variations anthropométriques
```

---

## 5. Guide Pas à Pas pour l'Implémentation

### Étape 1 : Constantes Anthropométriques et Masses (`dempster.py`)

#### 1. D'où vient l'objet `Anthropometry` ?
L'objet `Anthropometry` a été modélisé lors de la **Phase 0** dans le module de domaine :
```python
from powerlifting_biomechanics.domain import Anthropometry
```
Il contient les longueurs physiques mesurées sur l'athlète (en mètres) :
- `anthropometry.femur_length_m` (longueur du fémur / cuisse)
- `anthropometry.tibia_length_m` (longueur du tibia / jambe)
- `anthropometry.torso_length_m` (longueur du tronc / bassin aux épaules)
- `anthropometry.foot_length_m` (longueur du pied / talon aux métatarses)

#### 2. Rôle de `SegmentParameters`
C'est une structure immuable (`dataclass(frozen=True)`) qui encapsule les propriétés physiques calculées pour **un segment donné** de l'athlète :
- `mass_kg` : masse absolue du segment en kilogrammes ($M_{ath} \times f_{mass}$).
- `length_m` : longueur géométrique du segment en mètres (issue de `anthropometry`).
- `com_fraction_from_proximal` : position relative du centre de masse (ratio $\in [0, 1]$) mesurée depuis l'articulation proximale (la plus proche du tronc : ex. depuis le genou pour le tibia, depuis la hanche pour la cuisse).

#### 3. Constantes de Dempster / Winter
Dans le fichier `dempster.py`, vous pouvez définir les coefficients de référence sous forme de dictionnaire ou constantes :
```python
# Fractions de masse corporelle totale (la somme 2*foot + 2*shank + 2*thigh + upper_body = 1.0)
DEMPSTER_MASS_FRACTIONS = {
    "foot": 0.0145,         # Un pied (1.45 %)
    "shank": 0.0465,        # Une jambe / tibia (4.65 %)
    "thigh": 0.1000,        # Une cuisse / fémur (10.00 %)
    "upper_body": 0.6780,   # Tronc + tête + bras combinés (67.80 %)
}

# Positions relatives du centre de masse depuis l'articulation proximale
DEMPSTER_COM_FRACTIONS = {
    "foot": 0.500,          # Depuis le talon vers les orteils
    "shank": 0.433,         # Depuis le genou vers la cheville
    "thigh": 0.433,         # Depuis la hanche vers le genou
    "upper_body": 0.600,    # Depuis la hanche vers les épaules
}
```

#### 4. Fonctionnement de `SegmentMassDistribution`
La classe principale agit comme une fabrique calculée :
- Son `__init__(self, athlete_mass_kg: float, anthropometry: Anthropometry)` prend la masse totale de l'athlète et ses mensurations, et précalcule les instances de `SegmentParameters`.
- Les méthodes ou attributs `@property` servent de **getters typés** (`foot`, `shank`, `thigh`, `upper_body`).

```python
# Structure recommandée pour dempster.py :
from dataclasses import dataclass
from powerlifting_biomechanics.domain import Anthropometry


@dataclass(frozen=True)
class SegmentParameters:
    mass_kg: float
    length_m: float
    com_fraction_from_proximal: float


class SegmentMassDistribution:
    """Distribue la masse de l'athlète sur les segments selon les tables de Dempster."""

    def __init__(self, athlete_mass_kg: float, anthropometry: Anthropometry):
        if athlete_mass_kg <= 0:
            raise ValueError("La masse de l'athlète doit être positive.")
        self._athlete_mass_kg = athlete_mass_kg
        self._anthropometry = anthropometry

        # Calcul et instanciation des paramètres pour chaque segment
        self._foot = SegmentParameters(
            mass_kg=athlete_mass_kg * DEMPSTER_MASS_FRACTIONS["foot"],
            length_m=anthropometry.foot_length_m,
            com_fraction_from_proximal=DEMPSTER_COM_FRACTIONS["foot"],
        )
        self._shank = SegmentParameters(
            mass_kg=athlete_mass_kg * DEMPSTER_MASS_FRACTIONS["shank"],
            length_m=anthropometry.tibia_length_m,
            com_fraction_from_proximal=DEMPSTER_COM_FRACTIONS["shank"],
        )
        self._thigh = SegmentParameters(
            mass_kg=athlete_mass_kg * DEMPSTER_MASS_FRACTIONS["thigh"],
            length_m=anthropometry.femur_length_m,
            com_fraction_from_proximal=DEMPSTER_COM_FRACTIONS["thigh"],
        )
        self._upper_body = SegmentParameters(
            mass_kg=athlete_mass_kg * DEMPSTER_MASS_FRACTIONS["upper_body"],
            length_m=anthropometry.torso_length_m,
            com_fraction_from_proximal=DEMPSTER_COM_FRACTIONS["upper_body"],
        )

    @property
    def athlete_mass_kg(self) -> float:
        return self._athlete_mass_kg

    @property
    def foot(self) -> SegmentParameters:
        return self._foot

    @property
    def shank(self) -> SegmentParameters:
        return self._shank

    @property
    def thigh(self) -> SegmentParameters:
        return self._thigh

    @property
    def upper_body(self) -> SegmentParameters:
        return self._upper_body

    @property
    def total_modeled_mass_kg(self) -> float:
        """Somme des masses modélisées (2 pieds + 2 tibias + 2 cuisses + tronc)."""
        return (
            2 * self._foot.mass_kg
            + 2 * self._shank.mass_kg
            + 2 * self._thigh.mass_kg
            + self._upper_body.mass_kg
        )
```

#### Test Unitaire Recommandé (`tests/synthetic/test_dempster.py`)
Pour valider immédiatement votre classe :
```python
import unittest
from powerlifting_biomechanics.domain import Anthropometry
from powerlifting_biomechanics.biomechanics.dempster import SegmentMassDistribution


class TestDempster(unittest.TestCase):
    def test_segment_masses_and_fractions(self):
        anthro = Anthropometry(
            femur_length_m=0.45,
            tibia_length_m=0.42,
            torso_length_m=0.50,
            foot_length_m=0.26,
        )
        dist = SegmentMassDistribution(athlete_mass_kg=100.0, anthropometry=anthro)

        # Vérification des masses individuelles
        self.assertAlmostEqual(dist.thigh.mass_kg, 10.0)      # 10 %
        self.assertAlmostEqual(dist.shank.mass_kg, 4.65)      # 4.65 %
        self.assertAlmostEqual(dist.upper_body.mass_kg, 67.8) # 67.8 %

        # Conservation de la masse totale
        self.assertAlmostEqual(dist.total_modeled_mass_kg, 100.0)
```

---

### Étape 2 : Cinématique Directe Sagittale (`planar_kinematics.py`)

**Ce qu'il faut faire :**
Implémenter la classe `PlanarSquatModel` :
1. Initialisation avec les longueurs $L_{foot}, L_{tibia}, L_{femur}, L_{torso}$, la position du talon $X_{heel}, Y_{heel}$ et la position relative de la barre $\lambda_{bar}$.
2. Méthode `forward_kinematics(angles: Tuple[float, float, float]) -> Dict[str, Point2D]` :
   - Entrée : les 3 angles $(\phi_{tibia}, \phi_{femur}, \phi_{torso})$ ou $(\theta_{ankle}, \theta_{knee}, \theta_{hip})$.
   - Sortie : Dictionnaire des points cartésiens : `ankle`, `knee`, `hip`, `shoulder`, `barbell`.
3. Méthode de validation géométrique :
   - Vérifier que $Y_{hip} > 0$ et $Y_{knee} > 0$ (pas de pénétration du sol par les articulations).
   - Calculer la marge de profondeur IPF : $\delta_{depth} = Y_{knee} - Y_{hip}$.

**Test unitaire à écrire (`test_planar_kinematics.py`) :**
- En position debout verticale ($\phi_{tibia} = 90^\circ, \phi_{femur} = 90^\circ, \phi_{torso} = 90^\circ$) :
  - $X_{knee} = X_{hip} = X_{shoulder} = X_{bar} = X_{ankle}$.
  - $Y_{bar} \approx Y_{ankle} + L_{tibia} + L_{femur} + \lambda_{bar} L_{torso}$.

---

### Étape 3 : Équilibre et Moments Quasi-Statiques (`quasi_static.py`)

**Ce qu'il faut faire :**
Créer une classe `QuasiStaticAnalyzer` :
1. Calcul du Centre de Pression :
   `compute_cop(posture_points, masses, barbell_mass_kg) -> float`
2. Vérification de l'équilibre :
   `is_balanced(cop_x, foot_x_range) -> bool`
3. Calcul des moments articulaires nets :
   `compute_joint_torques(posture_points, barbell_mass_kg, athlete_mass_kg) -> Tuple[float, float]` ($\tau_{knee}, \tau_{hip}$).
4. Calcul des ratios d'utilisation :
   `compute_utilization(torques, capacities) -> Tuple[float, float, float]` ($U_{knee}, U_{hip}, U_{max}$).

**Test unitaire à écrire (`test_quasi_static.py`) :**
- Si la barre est exactement au-dessus du genou ($X_{bar} = X_{knee}$), vérifier que le moment au genou $\tau_{knee} \approx 0$.
- Si l'athlète recule ses fesses de $10\text{ cm}$ supplémentaires vers l'arrière, vérifier que $\tau_{hip}$ augmente proportionnellement à $M_{bar} \cdot g \cdot 0.10$.

---

### Étape 4 : Cinématique Inverse et Solveur de Posture (`squat_optimizer.py`)

**Ce qu'il faut faire :**
Pour une hauteur de barre $Y_{bar}$ cible (ou une profondeur donnée $\delta_{depth}$) :
Trouver la posture angulaire $q = (\phi_{tibia}, \phi_{femur}, \phi_{torso})$ qui minimise une fonction de coût $J(q)$.

#### Définition de la fonction de coût $J(q)$
$$J(q) = w_{cop} (X_{CoP}(q) - X_{midfoot})^2 + w_{bottleneck} \cdot \max(U_{knee}, U_{hip})^2 + w_{trunk} (\phi_{torso} - \phi_{ref})^2$$

Sous les contraintes :
1. $Y_{bar}(q) = Y_{target}$ (la barre est à la hauteur voulue).
2. $X_{heel} \le X_{CoP}(q) \le X_{toe}$ (maintien impératif de l'équilibre).
3. Bornes articulaires anatomiques :
   - $50^\circ \le \theta_{knee} \le 180^\circ$
   - $45^\circ \le \theta_{hip} \le 180^\circ$
   - $30^\circ \le \phi_{torso} \le 85^\circ$

**Outil SciPy :**
Utiliser `scipy.optimize.minimize` avec la méthode `SLSQP` :
```python
res = minimize(
    fun=cost_function,
    x0=q_init,
    bounds=[(phi_tibia_min, phi_tibia_max), ...],
    constraints=[eq_constraint_y_bar, ineq_constraint_cop_foot],
    method='SLSQP'
)
```

---

### Étape 5 : Génération d'une Répétition Complète

**Ce qu'il faut faire :**
Discrétiser le mouvement de squat en $N$ étapes de hauteur de barre décroissante (descente) puis croissante (remontée) :
$$Y_{bar}(k) = Y_{standing} - \Delta Y \cdot \frac{1 - \cos(\pi k / N)}{2}, \quad k \in [0, N]$$
Pour chaque étape $k$, résoudre l'optimisation de posture pour obtenir la trajectoire $q(k)$.

Enregistrer dans une liste d'états :
- Trajectoire $(X_{bar}(k), Y_{bar}(k))$
- Évolution des angles $\theta_{knee}(k), \theta_{hip}(k), \theta_{trunk}(k)$
- Évolution des couples $\tau_{knee}(k), \tau_{hip}(k)$
- Évolution de $X_{CoP}(k)$ par rapport à la base d'appui

---

### Étape 6 : Batterie de Tests de Sensibilité Biomécanique (`test_sensitivity.py`)

Cette étape constitue l'évaluation décisive de la Phase 1. Il faut automatiser 4 tests de sensibilité :

#### 1. Sensibilité à la longueur du fémur (Fémur standard vs Fémur +10 cm)
- **Protocole** : Optimiser la posture au bottom ($\delta_{depth} = 0$, hanche au niveau du genou).
- **Résultat attendu** : Pour le fémur long, l'angle du tronc $\phi_{torso}$ doit être significativement plus faible (tronc plus couché, ex: $45^\circ$ vs $58^\circ$) et $\tau_{hip}$ doit être plus élevé.

#### 2. Sensibilité à la position de barre (High-Bar vs Low-Bar)
- **Protocole** : $\lambda_{bar} = 0.95$ (High-Bar) vs $\lambda_{bar} = 0.82$ (Low-Bar).
- **Résultat attendu** : En Low-Bar, le bras de levier genou $d_{knee}$ diminue et le tronc est plus incliné.

#### 3. Sensibilité aux capacités articulaires (Knee-weak vs Hip-weak)
- **Protocole A** : $\tau_{knee}^{max} = 250\text{ Nm}, \tau_{hip}^{max} = 500\text{ Nm}$ (genoux faibles).
- **Résultat attendu A** : Le solveur adopte une posture avec tibias plus verticaux et tronc penché pour décharger les genoux au profit de la hanche.
- **Protocole B** : $\tau_{knee}^{max} = 450\text{ Nm}, \tau_{hip}^{max} = 250\text{ Nm}$ (dos/hanche faible).
- **Résultat attendu B** : Le solveur avance davantage les genoux pour redresser le tronc et soulager la hanche.

---

## 6. Critères de Réussite & Validation de la Phase 1

Vous saurez que la Phase 1 est validée quand :
1. ✅ Tous les tests de `tests/synthetic/` s'exécutent avec `OK`.
2. ✅ La barre reste confinée au-dessus de la base d'appui ($X_{CoP} \in [X_{heel}, X_{toe}]$) tout au long de la simulation.
3. ✅ Les grandeurs calculées respectent les ordres de grandeur de la littérature :
   - Moment net à la hanche au bottom pour 180 kg : typiquement $300\text{ à }550\text{ Nm}$.
   - Moment net au genou : typiquement $150\text{ à }350\text{ Nm}$.
4. ✅ Les tests de sensibilité confirment que les stratégies de compensation émergent spontanément des équations de l'équilibre sans aucune règle codée en dur.

---

## 7. Script d'Exemple pour Visualisation Rapide (Matplotlib)

Pour vérifier visuellement vos calculs, vous pourrez implémenter un script minimal `experiments/phase1_exploration.py` qui trace le squelette en 2D :

```python
import matplotlib.pyplot as plt

def plot_squat_posture(points, cop_x, foot_range):
    plt.figure(figsize=(6, 8))
    # Segments
    plt.plot([points['heel'].x, points['toe'].x], [0, 0], 'k-', lw=4, label='Pied')
    plt.plot([points['ankle'].x, points['knee'].x], [points['ankle'].y, points['knee'].y], 'b-o', lw=3, label='Tibia')
    plt.plot([points['knee'].x, points['hip'].x], [points['knee'].y, points['hip'].y], 'r-o', lw=3, label='Fémur')
    plt.plot([points['hip'].x, points['shoulder'].x], [points['hip'].y, points['shoulder'].y], 'g-o', lw=3, label='Tronc')
    
    # Barre et CoP
    plt.plot(points['barbell'].x, points['barbell'].y, 'ko', markersize=14, label='Barre')
    plt.axvline(cop_x, color='m', linestyle='--', label='CoP')
    
    plt.xlim(-0.4, 0.6)
    plt.ylim(-0.1, 1.9)
    plt.gca().set_aspect('equal')
    plt.title("Posture Sagittale 2D Optimisée")
    plt.legend()
    plt.grid(True)
    plt.show()
```

Ce document vous donne l'intégralité des briques théoriques, mathématiques et méthodologiques pour coder vous-même la Phase 1 en toute autonomie.

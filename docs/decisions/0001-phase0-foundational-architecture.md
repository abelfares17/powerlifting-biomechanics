# ADR 0001 : Choix d'Architecture Fondamentale et Modèle Sagittal 2D (Phase 0)

- **Statut** : Accepté
- **Date** : 2026-09-20
- **Auteurs** : Équipe Powerlifting Biomechanics

---

## 1. Contexte

Le projet vise l'analyse cinématique et biomécanique automatisée des mouvements de force athlétique, avec une première étape axée sur le squat.  
Une tentation fréquente dans les projets récents de vision/IA est d'utiliser des modèles end-to-end ou des LLM multimodaux pour juger directement la technique. Une autre approche consiste à intégrer immédiatement des moteurs de simulation musculo-squelettique 3D complets (OpenSim, MuJoCo).

Cependant :
- Une caméra monoculaire standard ne fournit qu'une projection 2D bruitée.
- Les dérivées directes sans filtrage amplifient massivement le bruit numérique.
- Des forces internes et des moments musculaires ne sont pas identifiables sans hypothèses fortes ou capteurs d'efforts externes.
- OpenSim présente un coût d'intégration et une complexité de dépendances (C++/Java/Swig) prohibitifs pour un MVP cinématique.

---

## 2. Décisions Prises

### 2.1 Périmètre strict du MVP : Modèle Sagittal 2D et Cinématique Pure
- Nous adoptons un **modèle géométrique planaire à 4 segments rigides** (Pied, Tibia, Fémur, Tronc avec barre solidaire) orienté dans le plan sagittal ($X$ horizontal vers l'avant, $Y$ vertical ascendant).
- Le MVP est **exclusivement cinématique** : trajectoires, vitesses, accélérations, angles articulaires, détection des phases et de la sticking region.
- Aucune inférence cinétique spéculative (forces articulaires internes, moments de torsion 3D) n'est incluse dans les résultats présentés à l'utilisateur lors de cette phase.

### 2.2 Vocabulaire de Preuve Strict
Chaque valeur produite par le système doit obligatoirement être catégorisée selon 4 statuts :
1. **Mesuré** : grandeur directement observable et calibrée (ex: position brute de barre convertie via le diamètre d'un disque étalon de 450 mm).
2. **Estimé** : grandeur issue d'un filtrage / lissage avec intervalle de confiance quantifié (ex: vitesse de barre, angle du genou lissé).
3. **Inféré** : grandeur dépendante d'un modèle non directement mesuré (ex: estimation du centre de pression, bras de levier).
4. **Simulé** : résultat d'une optimisation contrefactuelle (mouvement alternatif suggéré).

### 2.3 Chaîne de Filtrage et Dérivation
- Les keypoints bruts ne sont jamais directement dérivés par différences finies sans lissage préalable.
- Le pipeline utilise un filtre de Butterworth passe-bas d'ordre 4 à phase nulle (`filtfilt`, $f_c \in [4, 6]\text{ Hz}$ pour un enregistrement $\ge 60\text{ fps}$) ou un lissage Savitzky-Golay.
- Chaque métrique dérivée inclut un intervalle d'incertitude propagé.

### 2.4 Modèle de Données Découplé (`domain`)
- Le module `domain` définit l'ensemble des structures de données (contrats d'entrée, observations de frames, états cinématiques, phases, métriques, rapports) sans dépendre d'une bibliothèque de vision spécifique (OpenCV, MMPose) ni d'un framework d'inférence particulier.

---

## 3. Conséquences

### Positives
- **Reproductibilité scientifique** : Chaque métrique est mathématiquement traçable et vérifiable par rapport à des données de référence (tests synthétiques).
- **Légèreté logicielle** : Zéro dépendance à des environnements 3D lourds ou des moteurs propriétaires pour le MVP.
- **Sécurité et transparence** : L'utilisateur ne reçoit pas de fausses certitudes déguisées en mesures directes.
- **Développement incrémental** : La couche cinématique validée servira de vérité d'entrée saine pour l'optimisation locale (Phase 6) et la cinétique ultérieure.

### Négatives / Limitations
- Les composantes 3D hors plan sagittal (écartement des pieds, rotation externe de hanche, valgus du genou) ne sont pas modélisées dans cette phase.
- Nécessite un protocole de capture rigoureux (caméra fixe, plan sagittal strict, disque olympique visible).

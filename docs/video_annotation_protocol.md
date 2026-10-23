# Protocole vidéo et annotation du squat

**Version :** 1.0 — 22 octobre 2026  
**Matériel actuel :** iPhone 13, 1080p HD, 30 images par seconde nominales  
**Périmètre :** squat filmé de profil, analyse cinématique 2D

Ce document décrit quelles vidéos conserver selon la question étudiée, comment
préparer les fichiers et comment produire des annotations exploitables. Les
structures logicielles attendues sont définies dans
[`data_contracts.md`](data_contracts.md), le partage des responsabilités dans
[`architecture.md`](architecture.md) et les métriques de contrôle dans
[`validation_protocol.md`](validation_protocol.md).

## 1. Principe de sélection

La qualité de mesure passe avant la qualité technique du squat. Une répétition
« parfaite » mais cadrée de travers, partiellement masquée ou sans horodatage
fiable est moins utile qu'une répétition ordinaire correctement filmée.

Pour initialiser le pipeline, choisir une répétition :

- réussie et représentative de la technique habituelle ;
- réalisée vers 80–87,5 % du 1RM, ou environ RPE 8 ;
- conforme à la profondeur visée en compétition, sans profondeur exagérée ;
- sans assistance, déplacement de pied ni incident exceptionnel ;
- précédée et suivie d'au moins une seconde d'immobilité ;
- dans laquelle le pied, la cheville, le genou, la hanche, l'épaule et la barre
  restent visibles.

Cette première vidéo sert au débogage et ne constitue pas, à elle seule, un jeu
de validation.

## 2. Types de vidéos à constituer

| Lot | Question ou tâche | Vidéos recherchées | Annotation nécessaire | Priorité |
| --- | --- | --- | --- | --- |
| **Référence initiale** | Le pipeline reconstruit-il correctement une répétition ? | 1 répétition propre à 80–87,5 %, vue latérale stable | Tous les points à chaque frame | Immédiate |
| **Répétabilité** | Quelle part de la variation vient de l'athlète ou de l'annotation ? | 3 à 5 répétitions comparables dans une même séance | Dense sur au moins 2 répétitions ; événements sur toutes | Haute |
| **Effet de la charge** | La stratégie et la vitesse changent-elles avec l'intensité ? | Paliers approximatifs 60–70 %, 75–85 %, 87,5–95 % | Barre et squelette sagittal | Haute après le pilote |
| **Sticking region** | Où et comment apparaît le ralentissement ? | Répétitions lourdes réussies, grinders et quelques échecs | Centre de barre à chaque frame, squelette dense pendant la montée | Haute |
| **Profondeur** | L'indicateur distingue-t-il valide, limite et trop haut ? | Répétitions clairement valides, proches de la limite et trop hautes | Pli de hanche et sommet du genou autour du bottom | Haute |
| **Robustesse vidéo** | Quand faut-il refuser une analyse ? | Variations de lumière, vêtements, cadrage, côté et occlusions | Sous-ensemble annoté, avec défauts explicitement étiquetés | Moyenne |
| **Mobilité du tronc** | Le torse rigide est-il une approximation acceptable ? | Profil net, idéalement avec repères bassin et thorax ; mieux, deux IMU | Repères supplémentaires bassin–thorax | Expérimentale |
| **Validation de vitesse** | La vitesse vidéo est-elle exacte ? | Même répétition filmée avec un transducteur de position ou autre référence | Barre à chaque frame et signal synchronisé | Future |
| **Dynamique inverse** | Quels sont les moments articulaires nets ? | Cinématique synchronisée avec plateforme(s) de force | Corps complet et événements de synchronisation | Future |
| **Erreur 2D/3D** | Que perd la projection sagittale ? | Deux vues synchronisées et calibrées, ou capture 3D | Repères homologues dans chaque vue | Future |

Les lots de charge doivent inclure les répétitions ratées et les mouvements
inhabituels, mais ceux-ci ne doivent pas être utilisés en premier pour régler le
pipeline. Les séparations entraînement/validation/test se font **par athlète**,
comme demandé dans [`validation_protocol.md`](validation_protocol.md).

## 3. Ce que permet le 1080p à 30 ips

Les vidéos existantes sont adaptées à :

- la position projetée de la barre ;
- les angles segmentaires projetés ;
- les phases générales du mouvement ;
- une vitesse lissée de la barre, avec incertitude ;
- une première comparaison au modèle quasi statique.

À 30 ips, deux images sont séparées d'environ 33,3 ms. Les accélérations et les
événements très brefs sont donc beaucoup plus sensibles à une erreur d'un pixel,
à l'horodatage et au lissage. Les accélérations issues de ces vidéos doivent être
qualifiées d'**exploratoires** tant qu'elles ne sont pas comparées à une mesure
indépendante. Les coordonnées brutes ne doivent jamais être dérivées directement ;
voir les limites détaillées dans
[`MODELE_BIOMECANIQUE.md`](../MODELE_BIOMECANIQUE.md).

L'iPhone 13 sait enregistrer en 1080p à 60 ips. Pour les nouvelles captures,
60 ips constitue le meilleur compromis pratique ; le ralenti 120/240 ips est à
réserver à une expérience spécifique, car il demande davantage de lumière et
un traitement temporel distinct. Voir les
[spécifications vidéo officielles de l'iPhone 13](https://support.apple.com/en-us/111872).

## 4. Protocole de capture avec l'iPhone 13

### Réglages recommandés

Pour les prochaines séances :

1. utiliser le mode **Vidéo** normal, en 1080p à 60 ips si l'espace de stockage
   et la lumière le permettent ;
2. désactiver **IPS auto** dans `Réglages > Appareil photo > Enregistrer une
   vidéo` : Apple indique que cette option peut réduire automatiquement une
   capture 30 ips à 24 ips en faible lumière
   ([documentation Apple](https://support.apple.com/fr-fr/guide/iphone/iphc1827d32f/ios)) ;
3. privilégier la caméra principale `1×`, sans zoom numérique et sans mode
   Cinématique ;
4. utiliser un trépied stable et ne plus toucher au téléphone entre le début et
   la fin de la série ;
5. assurer un éclairage suffisant afin de limiter le flou de mouvement ;
6. si possible, verrouiller l'exposition et la mise au point sur l'athlète avant
   l'enregistrement ;
7. éviter un recadrage ou une stabilisation supplémentaire après la capture.

Pour simplifier les échanges logiciels, le format `Le plus compatible`/H.264
peut être privilégié lors de futures captures. Les originaux HEVC restent
acceptables et ne doivent pas être remplacés par une copie compressée.

### Placement

- Placer la caméra du côté annoté, approximativement perpendiculaire au plan
  sagittal de l'athlète.
- Reculer plutôt que d'utiliser l'objectif ultra grand-angle `0,5×`.
- Centrer l'image près de la hanche au milieu du mouvement, tout en gardant le
  pied entier, le genou, la hanche, l'épaule et la barre dans le cadre.
- Garder le sol et des éléments fixes de l'arrière-plan visibles : ils servent à
  détecter un mouvement accidentel de caméra.
- Éviter que le rack, les spotters ou les disques masquent le côté annoté.
- Filmer toujours le même côté quand cela est possible et le consigner dans les
  métadonnées.

### Échelle et perspective

Installer une référence de longueur connue dans le même plan que l'athlète, par
exemple une règle verticale et horizontale ou un panneau de calibration. Le
diamètre de 450 mm d'un disque peut calibrer la barre s'il est visible, mais il
ne valide pas automatiquement l'échelle au niveau du pied et de la hanche si ces
objets ne sont pas au même plan de profondeur.

Une calibration doit être refaite quand la caméra, le rack ou la zone de squat
se déplace.

## 5. Outils retenus

### Outils principaux

| Outil | Rôle | Pourquoi |
| --- | --- | --- |
| **`ffprobe`** | Lire codec, résolution, cadence nominale et timestamps réels | Sortie structurée et scriptable ; ne modifie pas le fichier |
| **`ffmpeg`** | Extraire une séquence d'images ou produire une copie de travail | Décodage reproductible ; conservation possible d'une image par frame source |
| **CVAT** | Annoter squelettes, points, pistes, occlusions et événements | Travail image par image, interpolation révisable et exports standards |
| **COCO Keypoints** | Export interopérable du squelette | Compatible avec les outils de pose et pris en charge par CVAT |
| **Sauvegarde de tâche CVAT** | Sauvegarde native d'audit | Conserve la tâche, ses labels, ses données et ses annotations |
| **Python du projet** | Conversion vers les contrats `domain`, contrôles et statistiques | Garantit que les annotations entrent dans le pipeline sans logique cachée |

CVAT prend en charge les squelettes, l'occlusion et les pistes
([documentation des squelettes](https://docs.cvat.ai/docs/annotation/manual-annotation/shapes/skeletons/)).
Son mode piste interpole les frames intermédiaires
([documentation du mode Track](https://docs.cvat.ai/docs/annotation/tools/track-mode-advanced/)).
L'export COCO Keypoints conserve les squelettes, les attributs et un identifiant
de piste
([documentation de l'export](https://docs.cvat.ai/docs/manual/advanced/formats/coco-keypoints/)).

Pour des données personnelles, préférer une instance CVAT locale. Une instance
hébergée ne doit être utilisée qu'après vérification des conditions de stockage,
du consentement et des droits d'accès.

### Installation minimale sur macOS

- Installer une distribution FFmpeg contenant les commandes `ffmpeg` et
  `ffprobe`, puis conserver sa version dans le manifeste d'analyse.
- Pour un essai rapide sans donnée sensible, CVAT Online peut suffire.
- Pour conserver les vidéos localement, installer CVAT Community avec Docker en
  suivant le
  [guide d'installation officiel](https://docs.cvat.ai/docs/administration/community/basics/installation/).
- Utiliser un navigateur pris en charge par la version de CVAT installée et
  sauvegarder régulièrement la tâche entière, pas seulement le dernier export
  COCO.

CVAT et FFmpeg sont des outils externes : ils ne doivent pas devenir des
dépendances d'exécution implicites de la bibliothèque Python. Le pipeline doit
tester leur présence et enregistrer leur version lorsqu'une commande les
utilise.

### Ce que les outils ne doivent pas faire

- Un estimateur automatique de pose peut **pré-annoter**, mais sa sortie ne doit
  pas devenir la référence sans correction humaine.
- L'interpolation CVAT est un gain de temps, pas une vérité : chaque frame
  utilisée pour calculer une accélération doit être contrôlée.
- Un lecteur vidéo grand public ne doit pas servir à construire les timestamps.
- Un export CVAT ne doit pas être modifié manuellement sans garder l'original.

## 6. Ingestion et préservation des données

### 6.1 Original immuable

Copier l'original transmis par l'iPhone dans `data/raw/`, sans montage ni export
depuis une messagerie. Conserver :

- le fichier `.MOV` original ;
- son empreinte SHA-256 ;
- les métadonnées de séance ;
- la version des outils utilisés.

Exemple de contrôle :

```bash
shasum -a 256 data/raw/squat_001.MOV
```

### 6.2 Inspection technique

```bash
ffprobe -v error -select_streams v:0 \
  -show_entries stream=codec_name,width,height,r_frame_rate,avg_frame_rate,time_base,nb_frames,duration:format=format_name,duration \
  -of json data/raw/squat_001.MOV
```

Extraire aussi les timestamps de chaque frame :

```bash
ffprobe -v error -select_streams v:0 -show_frames \
  -show_entries frame=best_effort_timestamp_time,pkt_duration_time \
  -of csv=p=0 data/raw/squat_001.MOV
```

`ffprobe` peut exposer les informations par flux et par frame ; voir sa
[documentation officielle](https://www.ffmpeg.org/ffprobe.html). Le pipeline
doit utiliser ces timestamps plutôt que `frame_index / 30`.

### 6.3 Copie de travail pour l'annotation

Pour la première répétition de référence, importer dans CVAT une séquence
d'images décodées est plus facile à auditer qu'une vidéo potentiellement à
cadence variable :

```bash
mkdir -p data/interim/squat_001
```

```bash
ffmpeg -i data/raw/squat_001.MOV -map 0:v:0 \
  -fps_mode passthrough data/interim/squat_001/frame_%06d.png
```

Ne pas ajouter `-r 30`, car cela peut dupliquer ou supprimer des frames. Le
fichier de timestamps doit rester associé à la séquence dans l'ordre de
décodage. Une future commande du projet devra automatiser l'extraction du lift,
la table `frame_index ↔ timestamp_s` et le manifeste de provenance.

Deux modes de travail sont possibles :

- importer la vidéo vérifiée dans CVAT pour bénéficier du mode Track, puis
  confirmer que son nombre de frames correspond à celui fourni par `ffprobe` ;
- importer les PNG pour une annotation gold strictement indexée, quitte à
  placer les formes frame par frame si la tâche est ouverte en mode Annotation.

Dans les deux cas, les timestamps du manifeste restent la source temporelle du
projet ; la cadence affichée par l'interface d'annotation ne la remplace pas.

## 7. Schéma d'annotation

### 7.1 Squelette sagittal obligatoire

Créer dans CVAT un squelette versionné `sagittal_squat_v1` avec le côté visible :

| Point | Définition opérationnelle |
| --- | --- |
| `heel` | extrémité postérieure de la chaussure au contact du sol |
| `toe` | extrémité antérieure de la base d'appui visible |
| `ankle` | centre apparent de la malléole latérale |
| `knee_joint` | centre apparent de l'épicondyle latéral du genou |
| `hip_joint` | centre apparent du grand trochanter |
| `shoulder` | centre apparent de l'acromion |

La barre est une piste ponctuelle séparée :

| Point | Définition opérationnelle |
| --- | --- |
| `bar_center` | centre projeté de l'axe de la barre, pas le centre visuel d'un disque déformé par la perspective |

Les définitions doivent rester identiques entre annotateurs et entre séances.
Si un repère est caché, il doit être marqué `occluded` ; s'il est impossible à
placer raisonnablement, il doit être marqué absent plutôt qu'inventé.

### 7.2 Profondeur de compétition

Ajouter deux points distincts autour du bottom :

- `hip_crease` : pli visible au niveau de la hanche ;
- `knee_top` : sommet visible du genou.

Ces points ne remplacent ni `hip_joint` ni `knee_joint`. La différence et la
limite de l'actuel proxy de profondeur sont décrites dans
[`MODELE_BIOMECANIQUE.md`](../MODELE_BIOMECANIQUE.md) et observées dans
[`model_observations.md`](model_observations.md).

### 7.3 Extension expérimentale du tronc

Uniquement si les repères sont réellement visibles, ajouter une seconde couche
d'annotation :

- deux repères définissant l'orientation du bassin, idéalement placés avant la
  capture ;
- un repère thoracique inférieur ;
- un repère thoracique supérieur ou l'acromion.

Sur des vidéos d'entraînement sans marqueur, un pli de vêtement ou le bord de la
ceinture ne doit pas être traité comme un repère osseux certain. L'extension
bassin–thorax reste alors exploratoire.

### 7.4 Métadonnées de la répétition

Consigner au minimum :

- identifiants athlète, séance, vidéo, série et répétition ;
- masse corporelle, charge, 1RM de référence, pourcentage et RPE/RIR ;
- réussite, profondeur perçue et éventuelle décision d'arbitrage ;
- high-bar/low-bar, chaussures, ceinture, genouillères ou bandes ;
- largeur de stance et orientation approximative des pieds ;
- côté filmé, caméra fixe ou déplacée, hauteur et distance approximatives ;
- résolution, codec, cadence nominale, timestamps et réglage IPS auto connu ou
  inconnu ;
- plage exacte de frames de la répétition ;
- consentement, conditions d'utilisation et durée de conservation.

Le format cible doit prolonger `AnalysisInput` et `FrameObservation` de
[`data_contracts.md`](data_contracts.md), sans créer un second vocabulaire
incompatible.

### 7.5 Événements temporels

Créer des tags de frame séparés des points anatomiques :

| Tag | Définition d'annotation |
| --- | --- |
| `setup_completed` | dernière frame immobile avant l'initiation volontaire |
| `descent_start` | première frame d'une descente persistante de la barre |
| `bar_bottom` | frame où la hauteur de barre est minimale |
| `depth_bottom` | frame où le critère visuel de profondeur est maximal ; elle peut différer de `bar_bottom` |
| `ascent_start` | première frame d'une montée persistante après le bottom |
| `sticking_start` | événement cinématique calculé après lissage, non imposé par l'annotateur sauf référence indépendante |
| `sticking_min_velocity` | minimum local calculé de vitesse pendant la montée |
| `sticking_exit` | fin calculée de la zone de ralentissement |
| `lockout` | première frame de la position finale stable et verrouillée |

Les tags de sticking produits par le calcul doivent être distingués d'une
éventuelle annotation humaine. Avec 30 ips, conserver l'index de frame et son
timestamp plutôt qu'une heure arrondie saisie manuellement.

## 8. Procédure d'annotation dans CVAT

1. Créer un projet dont le schéma de labels est figé et versionné avant la
   première annotation.
2. Importer la séquence d'images de la répétition et son manifeste séparé.
3. Créer une piste pour `bar_center` et une piste squelette en mode Track ; pour
   une tâche PNG en mode Annotation, créer les formes homologues à chaque frame.
4. Annoter précisément le lockout initial, le début de descente, plusieurs
   frames de descente, le voisinage complet du bottom, la remontée et le lockout.
5. Utiliser l'interpolation uniquement pour initialiser les frames
   intermédiaires.
6. Revoir **chaque frame** de la barre et du squelette pour la répétition gold.
7. Annoter `hip_crease` et `knee_top` au minimum sur le bottom et les cinq frames
   de part et d'autre, davantage si le minimum est ambigu.
8. Marquer les points occultés et les frames non interprétables ; ne pas combler
   visuellement les trous avec une fausse précision.
9. Effectuer une seconde passe sans afficher les sorties de l'optimiseur afin
   d'éviter qu'elles influencent le placement manuel.
10. Sauvegarder la tâche CVAT complète, puis exporter le format CVAT natif
    correspondant au type de tâche et **COCO Keypoints** pour
    l'interopérabilité.

Pour les vidéos non gold, une annotation tous les deux ou trois frames avec
interpolation peut être utilisée pour les positions lentes, à condition de
contrôler chaque frame proche du bottom et du sticking point. La barre doit
rester annotée à chaque frame si l'on calcule vitesse ou accélération.

## 9. Contrôle qualité et estimation de l'erreur

### Double annotation

- Réannoter 10 à 20 % des frames après un délai, sans consulter la première
  passe, afin d'estimer la variabilité intra-annotateur.
- Faire annoter le même sous-ensemble par une seconde personne dès que possible.
- Inclure davantage de frames difficiles : bottom, occlusions, flou et sticking
  point.

### Contrôles automatiques attendus

- timestamps strictement croissants ;
- nombre de frames identique entre images, timestamps et export ;
- absence de saut de point non expliqué ;
- stabilité des longueurs projetées des segments, avec tolérance issue des
  doubles annotations ;
- continuité de la barre et absence de frames dupliquées ;
- stabilité du fond ou détection d'un déplacement de caméra ;
- présence et plan de la référence d'échelle ;
- proportion de points visibles/occultés par repère ;
- cohérence des événements avec le signe de la vitesse lissée.

Les seuils ne doivent pas être choisis après avoir vu les résultats finaux. Ils
doivent être dérivés de la variabilité d'annotation et de l'usage cible, comme
indiqué dans [`validation_protocol.md`](validation_protocol.md).

## 10. Livrables d'une répétition gold

Une répétition de référence est complète lorsque le dépôt local contient :

```text
data/raw/<video_originale>.MOV
data/annotations/<lift_id>/manifest.json
data/annotations/<lift_id>/timestamps.csv
data/annotations/<lift_id>/cvat_task_backup.zip
data/annotations/<lift_id>/cvat_native.zip
data/annotations/<lift_id>/coco_keypoints.zip
data/processed/<lift_id>/quality_report.json
data/processed/<lift_id>/overlay.mp4
```

Les fichiers volumineux et les données personnelles suivent les règles du
`.gitignore`. Seuls un petit jeu explicitement autorisé et anonymisé, ses
annotations et son manifeste peuvent devenir un jeu de référence versionné.


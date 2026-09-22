# Périmètre

## MVP inclus

- squat uniquement ;
- une répétition ou une série filmée de profil ;
- caméra fixe et protocole de capture contrôlé ;
- pose 2D, suivi de barre, calibration, filtrage et segmentation en phases ;
- cinématique et estimation explicite de l'incertitude ;
- export structuré, graphiques et vidéo annotée.

## Explicitement différé

- recommandation technique prescriptive ;
- estimation fiable des forces articulaires depuis une vidéo seule ;
- reconstruction 3D monoculaire généraliste ;
- deadlift, sumo et bench press ;
- LLM dans la boucle de mesure ;
- interface web et exécution temps réel.

## Critère de passage au modèle mécanique

Le projet passe à l'optimisation lorsque les erreurs de position de barre,
d'angles et de vitesse sont mesurées sur un jeu de validation représentatif,
que les intervalles d'incertitude sont calibrés, et que les cas hors domaine
sont détectés plutôt que silencieusement interprétés.


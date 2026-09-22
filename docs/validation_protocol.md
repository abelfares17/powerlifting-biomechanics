# Protocole de validation

## Jeux de données

Séparer par athlète, et non par vidéo, les ensembles de développement et de
test. Conserver un petit jeu de non-régression figé. Documenter consentement,
licence, anonymisation et durée de conservation.

## Mesures prioritaires

- erreur de trajectoire de barre en millimètres ;
- erreur de vitesse de barre et erreur au pic ;
- erreur angulaire hanche, genou et torse ;
- erreur temporelle des événements (bottom, début de remontée, lockout) ;
- taux de couverture des intervalles d'incertitude ;
- taux de rejet correct des captures hors protocole.

Les seuils d'acceptation devront être fixés à partir de l'usage visé et de
la variabilité inter-annotateurs, pas après observation des résultats finaux.

## Facteurs de robustesse

Tester séparément puis conjointement : angle et hauteur de caméra, framerate,
résolution, luminosité, vêtements, occlusions, charge, morphologie et appareil.


#!/usr/bin/env bash
# Script d'exécution des tests unitaires et synthétiques
# Utilisation :
#   ./unit_test.sh               -> Exécute tous les tests du projet
#   ./unit_test.sh <chemin_test> -> Exécute un test spécifique passé en argument

set -e

# Positionnement à la racine du dépôt quel que soit le dossier d'appel
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_ROOT"

# Si un argument est passé au script, on exécute ce test précis
if [ -n "$1" ]; then
    echo "Exécution du test ciblé : $1"
    PYTHONPATH=src python3 -m unittest "$1"
    exit 0
fi

# ==============================================================================
# 1. OPTION PAR DÉFAUT : Exécuter TOUS les tests du projet
# ==============================================================================
echo "Exécution de tous les tests du projet..."
PYTHONPATH=src python3 -m unittest discover -s tests -t . -p "test_*.py"

# ==============================================================================
# 2. EXEMPLES D'EXÉCUTION CIBLÉE
# ==============================================================================
# PYTHONPATH=src python3 -m unittest tests/synthetic/test_dempster.py
# PYTHONPATH=src python3 -m unittest tests/unit/test_domain_contracts.py

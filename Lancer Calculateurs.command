#!/bin/bash
# Double-cliquez sur ce fichier pour lancer les calculateurs (Mac).
cd "$(dirname "$0")" || exit 1
PATH="$PATH:/usr/local/bin:/opt/homebrew/bin"

attendre() {
  # Garde la fenêtre ouverte pour laisser lire le message.
  if [ -t 0 ]; then read -r -p "Appuyez sur Entrée pour fermer cette fenêtre."; fi
}

if ! command -v node >/dev/null 2>&1 || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 20 ]; then
  echo ""
  echo "Il manque Node.js, version 20 ou plus récente."
  echo "Téléchargez la version LTS sur https://nodejs.org/fr/download et installez-la."
  echo "Relancez ensuite ce fichier."
  [ -t 0 ] && open "https://nodejs.org/fr/download"
  attendre
  exit 1
fi

node lancer.mjs "$@"
code=$?
[ "$code" -ne 0 ] && attendre
exit "$code"

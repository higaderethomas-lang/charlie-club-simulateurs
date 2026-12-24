"use client";

import { useEffect } from "react";

/**
 * Un fichier lâché à côté de la zone de dépôt ouvrirait ce fichier à la place de la page, et une
 * saisie en cours serait perdue. Ce composant annule ce geste sur toutes les pages.
 */
export function DepotEgare() {
  useEffect(() => {
    function annuler(e: DragEvent) {
      // La zone de dépôt a déjà pris le fichier, ou c'est du texte que l'on glisse dans un champ.
      if (e.defaultPrevented || !e.dataTransfer?.types.includes("Files")) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "none";
    }
    window.addEventListener("dragover", annuler);
    window.addEventListener("drop", annuler);
    return () => {
      window.removeEventListener("dragover", annuler);
      window.removeEventListener("drop", annuler);
    };
  }, []);
  return null;
}

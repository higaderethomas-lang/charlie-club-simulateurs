"use client";

import { useCallback, useEffect, useState } from "react";
import { espacesVisibles } from "@/lib/format";

/** Charge une donnée à l'ouverture. Une réponse en retard, d'un autre client, ne s'affiche jamais. */
export function useChargement<T>(lire: () => Promise<T>, cle: string) {
  const [etat, setEtat] = useState<{ cle: string; donnees: T | null; erreur: unknown }>({ cle, donnees: null, erreur: null });
  const [essai, setEssai] = useState(0);
  useEffect(() => {
    let perimee = false;
    setEtat({ cle, donnees: null, erreur: null });
    lire().then(
      (donnees) => { if (!perimee) setEtat({ cle, donnees: espacesVisibles(donnees), erreur: null }); },
      (erreur: unknown) => { if (!perimee) setEtat({ cle, donnees: null, erreur }); },
    );
    return () => { perimee = true; };
    // `cle` résume ce que `lire` demande.
  }, [cle, essai]);
  return { ...etat, recharger: useCallback(() => setEssai((n) => n + 1), []) };
}

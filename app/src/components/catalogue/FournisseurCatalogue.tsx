"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { type Calculateur, catalogue } from "@/lib/api";

interface Catalogue {
  /** `null` tant que la liste n'est pas arrivée. */
  calculateurs: Calculateur[] | null;
  erreur: unknown;
  recharger: () => void;
}

const Contexte = createContext<Catalogue | null>(null);

/** Charge les calculateurs une fois, pour toutes les pages : passer de l'une à l'autre est immédiat. */
export function FournisseurCatalogue({ children }: { children: React.ReactNode }) {
  const [calculateurs, setCalculateurs] = useState<Calculateur[] | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);

  const recharger = useCallback(() => {
    setErreur(null);
    catalogue().then(setCalculateurs, setErreur);
  }, []);
  useEffect(recharger, [recharger]);

  const valeur = useMemo(() => ({ calculateurs, erreur, recharger }), [calculateurs, erreur, recharger]);
  return <Contexte value={valeur}>{children}</Contexte>;
}

export function useCatalogue(): Catalogue {
  const catalogue = useContext(Contexte);
  if (!catalogue) throw new Error("useCatalogue s'utilise sous FournisseurCatalogue.");
  return catalogue;
}

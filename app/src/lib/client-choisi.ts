"use client";

import { useSyncExternalStore } from "react";

// Le client avec lequel on travaille, d'un calculateur à l'autre. Seul son identifiant est gardé,
// jusqu'à la fermeture de l'onglet.
const CLE = "client-choisi";
const abonnes = new Set<() => void>();
// Sert seul si le navigateur refuse l'espace de session.
let enMemoire: string | null = null;

function lire(): string | null {
  try {
    return sessionStorage.getItem(CLE);
  } catch {
    return enMemoire;
  }
}

export function choisirClient(id: string | null) {
  enMemoire = id;
  try {
    if (id) sessionStorage.setItem(CLE, id);
    else sessionStorage.removeItem(CLE);
  } catch {
    // `enMemoire` prend le relais.
  }
  abonnes.forEach((prevenir) => prevenir());
}

export function oublierClient(id: string) {
  if (lire() === id) choisirClient(null);
}

function abonner(prevenir: () => void) {
  abonnes.add(prevenir);
  return () => { abonnes.delete(prevenir); };
}

export const useClientChoisi = () => useSyncExternalStore(abonner, lire, () => null);

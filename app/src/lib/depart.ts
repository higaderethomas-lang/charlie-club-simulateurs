// Ouvrir un calculateur déjà rempli, depuis une phrase, un exemple ou la vue d'ensemble d'un client.
// Rien ne passe par l'adresse de la page : elle reste dans l'historique du navigateur.

import type { Scalaire } from "@/lib/api";

export interface Depart {
  cle: string;
  parametres?: Record<string, Scalaire>;
  /** Le rang de la personne ou du bien de la fiche client. */
  objet?: number | null;
  /** Calculer dès l'ouverture. */
  lancer: boolean;
}

let enAttente: Depart | null = null;

export const preparerDepart = (depart: Depart) => { enAttente = depart; };
export const departPour = (cle: string) => (enAttente?.cle === cle ? enAttente : null);
export const oublierDepart = () => { enAttente = null; };

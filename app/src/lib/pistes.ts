// Les mots et les liens des pistes, partagés par la liste, les plans et la feuille de route.

import type { Etape, EtatDePiste, Piste, Suivi } from "@/lib/api";
import { ecrireMontant } from "@/lib/format";

export const dateLongue = (iso: string) => 
  new Date(`${iso}T12:00:00`).toLocaleDateString("fr-FR", { dateStyle: "long" }).replace(/^1 /, "1er ");

/** Le nombre de jours d'ici à cette date, d'après le calendrier du poste. */
export function joursAvant(iso: string, aujourdhui = new Date()): number {
  const midi = new Date(aujourdhui.getFullYear(), aujourdhui.getMonth(), aujourdhui.getDate(), 12);
  return Math.round((new Date(`${iso}T12:00:00`).getTime() - midi.getTime()) / 86_400_000);
}

/** « Aujourd'hui », « Dans 12 jours », « Dans 5 mois ». Au-delà de deux mois, le jour près n'aide plus. */
export function dansCombien(jours: number): string {
  if (jours < 0) return "Date passée";
  if (jours === 0) return "Aujourd'hui";
  if (jours === 1) return "Demain";
  return jours < 60 ? `Dans ${jours} jours` : `Dans ${Math.round(jours / 30.44)} mois`;
}

export const euros = (n: number) => `${ecrireMontant(Math.round(n))}\u00a0€`;

export const ETAPES: Record<Etape, string> = { maintenant: "Maintenant", annee: "Cette année", plus_tard: "Plus tard" };

export const ETATS: Record<EtatDePiste, string> = { a_etudier: "À étudier", retenue: "Retenue", ecartee: "Écartée", faite: "Faite" };

const MESURES: Record<Piste["mesure"], string> = { par_an: "par an", une_fois: "une fois", a_terme: "à terme", capital: "", aucune: "" };

/** « 1 397 € par an ». Vide si la solution ne se chiffre pas. */
export const gainEcrit = (gain: number, mesure: Piste["mesure"]) => (gain > 0 ? `${euros(gain)} ${MESURES[mesure]}`.trim() : "");

/** La décision déjà prise pour cette piste, avec ce que l'on change. */
export const decision = (suivi: Suivi | undefined, change: Partial<Suivi>): Suivi => ({
  etat: "a_etudier", raison: "", quand: null, epinglee: false, ...suivi, ...change,
});

/** Un champ de la fiche, ou la partie du détail où ajouter un élément. */
export const lienVersLaFiche = (client: string, champ: string) => `/clients/${client}#fiche-${champ}`;

// Mettre côte à côte plusieurs calculs du même calculateur : ce qui les distingue, et l'écart.

import type { Calculateur, Champ, Comparaison, Resultat, Scalaire } from "@/lib/api";
import { ecrireReponse } from "@/lib/synthese";

export interface Scenario {
  parametres: Record<string, Scalaire>;
  resultat: Resultat;
}

/** Les scénarios gardés, en plus de celui à l'écran : au-delà, le tableau ne se lit plus. */
export const GARDES_MAX = 3;

export const memesReponses = (a: Record<string, Scalaire>, b: Record<string, Scalaire>) => {
  const cles = new Set([...Object.keys(a), ...Object.keys(b)]);
  return [...cles].every((cle) => a[cle] === b[cle]);
};

/** Le dernier scénario est celui à l'écran. */
export function comparer(calculateur: Calculateur, scenarios: Scenario[]): Comparaison {
  const changes = calculateur.champs.filter((c) => new Set(scenarios.map((s) => s.parametres[c.cle])).size > 1);
  const libelles = new Set(scenarios.flatMap((s) => s.resultat.kpis.map((k) => k.libelle)));
  return {
    titre: "Vos scénarios",
    scenarios: scenarios.map((s, i) => ({
      nom: i === scenarios.length - 1 ? "À l'écran" : `Scénario ${i + 1}`,
      distinctions: changes.map((c) => `${nomDuChamp(calculateur, c)} : ${reponse(c, s.parametres[c.cle])}`),
    })),
    lignes: [...libelles].map((libelle) => {
      const kpis = scenarios.map((s) => s.resultat.kpis.find((k) => k.libelle === libelle));
      const valeurs = kpis.map((k) => k?.valeur ?? "-");
      const mesures = valeurs.map(lireMesure);
      return {
        indicateur: libelle,
        valeurs,
        ecart: mesures.length === 2 ? ecrireEcart(mesures[0], mesures[1]) : "",
        meilleur: meilleur(mesures, kpis.find(Boolean)?.sens ?? 0),
      };
    }),
    synthese: [],
  };
}

const reponse = (champ: Champ, valeur: Scalaire | undefined) =>
  valeur === undefined ? (champ.genre === "booleen" ? "Non" : "non renseigné") : ecrireReponse(champ, valeur);

/** Trois prêts ont chacun leur « Capital restant dû » : le nom de la section les départage. */
function nomDuChamp(calculateur: Calculateur, champ: Champ): string {
  const homonymes = calculateur.champs.filter((c) => c.libelle === champ.libelle);
  return homonymes.length > 1 && champ.groupe ? `${champ.groupe}, ${champ.libelle}` : champ.libelle;
}

interface Mesure {
  nombre: number;
  decimales: number;
  unite: string;
}

/** « 1 250,50 € » se compare. « 12 ans et 3 mois » ou « Option barème », non. */
export function lireMesure(texte: string): Mesure | null {
  const lu = /^([-+\u2212]?)\s*(\d[\d\s]*)(?:,(\d+))?\s*(\D*)$/.exec(texte.trim());
  if (!lu) return null;
  const [, signe, entier, decimales = "", unite] = lu;
  const nombre = Number(`${entier.replace(/\s/g, "")}.${decimales || "0"}`);
  return { nombre: signe && signe !== "+" ? -nombre : nombre, decimales: decimales.length, unite: unite.trim() };
}

function ecrireEcart(a: Mesure | null, b: Mesure | null): string {
  if (!a || !b || a.unite !== b.unite) return "";
  const decimales = Math.max(a.decimales, b.decimales);
  const ecart = Number((b.nombre - a.nombre).toFixed(decimales));
  if (ecart === 0) return "0";
  const nombre = Math.abs(ecart).toLocaleString("fr-FR", { minimumFractionDigits: decimales, maximumFractionDigits: decimales });
  // L'écart entre deux taux se dit en points.
  const unite = a.unite === "%" ? (Math.abs(ecart) >= 2 ? "points" : "point") : a.unite;
  return `${ecart > 0 ? "+" : "-"}${nombre}${unite && `\u00a0${unite}`}`.replaceAll("\u202f", "\u00a0");
}

function meilleur(mesures: (Mesure | null)[], sens: number): number | null {
  const lues = mesures.filter((m) => m !== null);
  if (sens === 0 || lues.length < mesures.length || new Set(lues.map((m) => m.unite)).size > 1) return null;
  const notes = lues.map((m) => m.nombre * sens);
  const haut = Math.max(...notes);
  // Une égalité n'a pas de gagnant.
  return notes.filter((n) => n === haut).length === 1 ? notes.indexOf(haut) : null;
}

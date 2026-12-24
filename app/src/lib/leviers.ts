// Les curseurs du mode rendez-vous : quelles réponses faire varier, et dans quelles bornes.

import type { Calculateur, Champ, Scalaire } from "@/lib/api";
import { ecrireMontant, ecrireNombre } from "@/lib/format";
import { champsVisibles, unite } from "@/lib/formulaire";

export interface Curseur {
  cle: string;
  libelle: string;
  minimum: number;
  maximum: number;
  pas: number;
  unite: string;
}

export const CURSEURS_MAX = 3;

/** Ce qui parle à un client, calculateur par calculateur. Ailleurs, les premiers nombres du formulaire. */
const CHOISIS: Record<string, string[]> = {
  per_deduction: ["versement"],
  succession: ["part_taxable", "abattement_consomme"],
  donation: ["montant", "abattement_consomme"],
  demembrement: ["valeur_pleine_propriete", "age_usufruitier"],
  diagnostic_prevoyance: ["ij_contrats_jour", "rente_invalidite_contrats", "capital_deces_contrats"],
  diagnostic_retraite: ["age_depart_envisage"],
  epargne: ["versement_mensuel", "duree_ans", "taux_annuel_pct"],
  credit: ["capital", "duree_ans", "taux_annuel_pct"],
  flat_tax_vs_bareme: ["montant", "revenu_imposable"],
};

/** Un calculateur à plusieurs sujets : seul ce qui touche au chiffre montré se fait varier. */
const PAR_CHIFFRE: Record<string, string[]> = {
  "Décès : capital à couvrir": ["capital_deces_contrats"],
  "Arrêt de travail : manque par mois au 4e mois": ["ij_contrats_jour"],
};

/** Le plus grand curseur d'un champ encore vide. */
const DEPART: Record<string, number> = {
  ij_contrats_jour: 300, rente_invalidite_contrats: 60_000, capital_deces_contrats: 1_000_000, abattement_consomme: 100_000,
};
const BORNES: Record<string, [number, number, number]> = {
  age_usufruitier: [40, 95, 1], age_depart_envisage: [60, 72, 1], taux_annuel_pct: [0, 8, 0.25],
};

/** 1 à 9 puis des zéros : des bornes faciles à lire. */
function arrondir(n: number): number {
  const puissance = 10 ** Math.floor(Math.log10(n));
  return [1, 2, 2.5, 5, 10].map((m) => m * puissance).find((p) => p >= n * 0.999)!;
}

// Une année, un code ou un âge de naissance ne se fait pas varier devant un client.
const reglable = (c: Champ) => (c.genre === "nombre" || c.genre === "entier") && !/annee|mois_|parts|insee|departement|enfants/.test(c.cle);

export function curseurs(calculateur: Calculateur, parametres: Record<string, Scalaire>, kpi = ""): Curseur[] {
  const visibles = champsVisibles(calculateur, parametres).filter(reglable);
  const choisis = PAR_CHIFFRE[kpi] ?? CHOISIS[calculateur.cle];
  const retenus = choisis
    ? choisis.flatMap((cle) => visibles.find((c) => c.cle === cle) ?? [])
    : visibles.filter((c) => typeof parametres[c.cle] === "number" && Number(parametres[c.cle]) > 0);
  return retenus.slice(0, CURSEURS_MAX).map((champ) => {
    const valeur = Number(parametres[champ.cle] ?? 0);
    const signe = unite(champ) ?? (/_ans$|^age_/.test(champ.cle) ? "ans" : "");
    const [minimum, maximum, pas] = BORNES[champ.cle] ?? bornes(champ, valeur, signe);
    return { cle: champ.cle, libelle: champ.libelle, minimum: Math.min(minimum, valeur), maximum: Math.max(maximum, valeur), pas, unite: signe };
  });
}

function bornes(champ: Champ, valeur: number, signe: string): [number, number, number] {
  if (signe === "%") return [0, Math.max(10, arrondir(Math.max(valeur, 1) * 2)), 0.25];
  if (champ.genre === "entier") return [1, Math.max(10, Math.ceil(valeur * 2)), 1];
  const maximum = valeur > 0 ? arrondir(valeur * 2) : DEPART[champ.cle] ?? 10_000;
  // Le pas divise la valeur de départ autant que possible : le curseur peut y revenir.
  return [0, maximum, maximum / 200];
}

export const ecrireAvecUnite = (n: number, signe: string) =>
  signe === "€" ? `${ecrireMontant(Math.round(n))}\u00a0€`
    : signe === "année" ? String(n)
      : ecrireNombre(Number(n.toFixed(2))) + (signe ? `\u00a0${signe}` : "");

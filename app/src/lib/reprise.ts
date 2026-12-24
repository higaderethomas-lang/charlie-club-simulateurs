// Reprendre les valeurs d'une fiche client dans un calculateur, sans toucher à ce qui a été tapé.

import type { Calculateur, Champ, Preremplissage, Scalaire, ValeurPreremplie } from "@/lib/api";
import { type Valeurs, nombreDuChamp, valeursParDefaut } from "@/lib/formulaire";

type Reprises = Record<string, ValeurPreremplie>;

export interface Saisie {
  valeurs: Valeurs;
  /** Les champs remplis par la fiche et pas encore modifiés. */
  reprises: Reprises;
  /** Les champs que le conseiller a tapés. */
  tapes: string[];
  /** Les champs dont la valeur vient de la fiche, même si le conseiller l'a retouchée depuis. */
  issus: string[];
  /** Les champs tapés avant le dernier changement de client ou de personne, et gardés : à montrer, ils peuvent dater. */
  gardees: string[];
  /** Les valeurs de la fiche laissées de côté, car le conseiller en a tapé une autre. */
  ecartees: Reprises;
}

export const saisieVierge = (calculateur: Calculateur): Saisie => ({
  valeurs: valeursParDefaut(calculateur), reprises: {}, tapes: [], issus: [], gardees: [], ecartees: {},
});

/** Les valeurs de la fiche, avec celles de la personne ou du bien choisi. */
export const valeursDeLaFiche = (p: Preremplissage | null, objet: number | null): Reprises => ({
  ...p?.valeurs,
  ...(objet === null ? {} : p?.objets?.[objet]?.valeurs),
});

/**
 * Le client change : tout ce qui vient de sa fiche s'en va, même retouché. Ce que le conseiller a tapé
 * de zéro reste, et se nomme à l'écran.
 */
export const quitterClient = (calculateur: Calculateur, saisie: Saisie): Saisie => quitter(calculateur, saisie, saisie.issus);

/**
 * La personne ou le bien change, pas le client : même règle, pour les seuls champs `cles` que cette
 * personne ou ce bien remplissait.
 */
export const quitterObjet = (calculateur: Calculateur, saisie: Saisie, cles: string[]): Saisie =>
  quitter(calculateur, saisie, saisie.issus.filter((cle) => cles.includes(cle)));

function quitter(calculateur: Calculateur, saisie: Saisie, parties: string[]): Saisie {
  const reste = (cle: string) => !parties.includes(cle);
  const valeurs = vider(calculateur, saisie.valeurs, parties);
  const tapes = saisie.tapes.filter(reste);
  const defauts = valeursParDefaut(calculateur);
  const gardees = tapes.filter(
    (cle) => !saisie.issus.includes(cle) && String(valeurs[cle] ?? "").trim() !== "" && valeurs[cle] !== defauts[cle],
  );
  return {
    valeurs, tapes, gardees,
    reprises: Object.fromEntries(Object.entries(saisie.reprises).filter(([cle]) => reste(cle))),
    issus: saisie.issus.filter(reste),
    ecartees: {},
  };
}

/** Le conseiller ne veut pas des valeurs tapées avant le changement. */
export function effacerGardees(calculateur: Calculateur, saisie: Saisie): Saisie {
  const reste = (cle: string) => !saisie.gardees.includes(cle);
  return { ...saisie, valeurs: vider(calculateur, saisie.valeurs, saisie.gardees), tapes: saisie.tapes.filter(reste), gardees: [] };
}

function vider(calculateur: Calculateur, valeurs: Valeurs, cles: string[]): Valeurs {
  const defauts = valeursParDefaut(calculateur);
  return { ...valeurs, ...Object.fromEntries(cles.map((cle) => [cle, defauts[cle]])) };
}

/** Remplace les valeurs encore telles que la fiche les a données. Pour changer de personne ou de bien. */
export function reprendre(calculateur: Calculateur, saisie: Saisie, fiche: Reprises): Saisie {
  const valeurs = vider(calculateur, saisie.valeurs, Object.keys(saisie.reprises));
  const reprises: Reprises = {};
  const ecartees: Reprises = {};
  for (const champ of calculateur.champs) {
    const v = fiche[champ.cle];
    if (!v || v.valeur === null || !convient(champ, v.valeur)) continue;
    const tapee = saisie.tapes.includes(champ.cle) && valeurs[champ.cle] !== "";
    if (!tapee) {
      valeurs[champ.cle] = v.valeur;
      reprises[champ.cle] = v;
    } else if (!pareilles(champ, valeurs[champ.cle], v.valeur)) {
      ecartees[champ.cle] = v;
    }
  }
  const horsReprises = (cles: string[]) => cles.filter((cle) => !(cle in reprises));
  return {
    valeurs, reprises, ecartees,
    tapes: horsReprises(saisie.tapes),
    gardees: horsReprises(saisie.gardees),
    issus: [...horsReprises(saisie.issus.filter((cle) => !(cle in saisie.reprises))), ...Object.keys(reprises)],
  };
}

/** Une frappe du conseiller. Le champ perd son origine, sauf si la valeur est la même, mieux écrite. */
export function taper(calculateur: Calculateur, saisie: Saisie, cle: string, valeur: Scalaire): Saisie {
  const champ = calculateur.champs.find((c) => c.cle === cle);
  const valeurs = { ...saisie.valeurs, [cle]: valeur };
  if (champ && pareilles(champ, saisie.valeurs[cle], valeur)) return { ...saisie, valeurs };
  const { [cle]: _, ...reprises } = saisie.reprises;
  return {
    ...saisie, valeurs, reprises,
    tapes: [...new Set([...saisie.tapes, cle])],
    gardees: saisie.gardees.filter((c) => c !== cle),
  };
}

/** Le conseiller préfère la fiche : ses valeurs remplacent celles qu'il avait tapées. */
export function preferer(calculateur: Calculateur, saisie: Saisie): Saisie {
  const tapes = saisie.tapes.filter((cle) => !(cle in saisie.ecartees));
  return reprendre(calculateur, { ...saisie, tapes }, { ...saisie.reprises, ...saisie.ecartees });
}

const convient = (champ: Champ, valeur: Scalaire) =>
  champ.genre === "choix" ? champ.choix.includes(String(valeur))
    : champ.genre === "booleen" ? typeof valeur === "boolean"
      : typeof valeur !== "boolean";

function pareilles(champ: Champ, a: Scalaire | undefined, b: Scalaire | undefined): boolean {
  if (champ.genre === "choix" || champ.genre === "booleen") return String(a ?? "") === String(b ?? "");
  // Un code comme « 01004 » n'est pas le nombre 1004.
  if (!champ.groupement && typeof a === "string" && typeof b === "string") return a === b;
  return Object.is(nombreDuChamp(champ, a), nombreDuChamp(champ, b)) && !Number.isNaN(nombreDuChamp(champ, a));
}

// Les règles de la fiche client : lire une saisie, l'écrire en français, décider d'une proposition.
// Aucun affichage ici : tout se teste sans navigateur.

import type { ChampClient, DocumentLu, FicheV1, Scalaire, ValeurFiche } from "@/lib/api";
import { ecrireMontant, ecrireNombre, lireNombre } from "@/lib/format";

/** Un montant s'écrit en euros. Le nombre de parts, qui va par quarts, n'en est pas un. */
export const estUnMontant = (champ: ChampClient) => champ.genre === "nombre" && champ.pas === null;

/** La valeur telle qu'elle se tape dans son champ : 30/08/1960, 120 000. */
export function ecrireSaisie(champ: ChampClient, valeur: Scalaire | null | undefined): string {
  if (valeur === null || valeur === undefined) return "";
  if (champ.genre === "date") return String(valeur).split("-").reverse().join("/");
  if (typeof valeur === "boolean") return valeur ? "oui" : "non";
  if (typeof valeur === "number") return estUnMontant(champ) ? ecrireMontant(valeur) : ecrireNombre(valeur, false);
  return valeur;
}

/** La valeur telle qu'elle se lit, avec son unité ou le libellé de son choix. */
export function afficherValeur(champ: ChampClient, valeur: Scalaire | null): string {
  if (typeof valeur === "boolean") return valeur ? "Oui" : "Non";
  if (champ.genre === "choix") return champ.choix.find((c) => c.valeur === valeur)?.libelle ?? String(valeur ?? "");
  const texte = ecrireSaisie(champ, valeur);
  return texte && estUnMontant(champ) ? `${texte}\u00a0€` : texte;
}

type Lue = { valeur: Scalaire | null } | { erreur: string };

/** Ce que le conseiller a tapé. `null` : le champ est vide. L'API vérifie ensuite les bornes. */
export function lireSaisie(champ: ChampClient, texte: string): Lue {
  const net = texte.trim();
  if (net === "") return { valeur: null };
  switch (champ.genre) {
    case "date":
      return lireDate(net);
    case "booleen":
      return { valeur: net === "oui" };
    case "texte":
      if (champ.motif && !new RegExp(`^(?:${champ.motif})$`).test(net)) {
        return { erreur: champ.cle === "code_postal" ? "Entrez les 5 chiffres du code postal." : "Ce texte n'a pas la forme attendue." };
      }
      return { valeur: net };
    case "nombre":
    case "entier": {
      const nombre = lireNombre(net, { milliers: estUnMontant(champ) });
      if (champ.genre === "entier" && !Number.isInteger(nombre)) return { erreur: "Entrez un nombre entier, sans virgule." };
      if (Number.isNaN(nombre)) return { erreur: `Entrez un nombre, par exemple ${estUnMontant(champ) ? "120 000 ou 1 250,50" : "2,5"}.` };
      return { valeur: nombre };
    }
    default:
      return { valeur: net };
  }
}

function lireDate(texte: string): Lue {
  const morceaux = /^(\d{1,2})[/.\s-](\d{1,2})[/.\s-](\d{4})$/.exec(texte) ?? /^(\d{2})(\d{2})(\d{4})$/.exec(texte);
  if (morceaux) {
    const [, jour, mois, annee] = morceaux;
    const iso = `${annee}-${mois.padStart(2, "0")}-${jour.padStart(2, "0")}`;
    const lue = new Date(`${iso}T00:00:00Z`);
    // Le 31/02 deviendrait le 3 mars : la date relue doit être celle qui a été tapée.
    if (!Number.isNaN(lue.getTime()) && lue.toISOString().startsWith(iso)) return { valeur: iso };
  }
  return { erreur: "Entrez une date existante, par exemple 30/08/1960." };
}

export function age(naissance: string, jour = new Date()): number {
  const [annee, mois, quantieme] = naissance.split("-").map(Number);
  const passe = jour.getMonth() + 1 > mois || (jour.getMonth() + 1 === mois && jour.getDate() >= quantieme);
  return jour.getFullYear() - annee - (passe ? 0 : 1);
}

const remplie = (v: ValeurFiche | undefined): v is ValeurFiche => v !== undefined && v.valeur !== null && v.valeur !== "";

export const aValider = (v: ValeurFiche | undefined): v is ValeurFiche => remplie(v) && v.statut === "proposee";

export const confirmee = (v: ValeurFiche | undefined): v is ValeurFiche => remplie(v) && v.statut !== "proposee";

export function compter(fiche: FicheV1) {
  const valeurs = Object.values(fiche.champs);
  return { confirmees: valeurs.filter(confirmee).length, aValider: valeurs.filter(aValider).length };
}

// --- Les changements d'une fiche. Chacun part de la fiche la plus récente, qui n'est pas toujours celle
// que le conseiller avait sous les yeux. `null` : elle a changé entre-temps, son geste ne vaut plus.

export type Changement = (fiche: FicheV1) => FicheV1 | null;

/** Une valeur tapée à la main, ou un champ vidé. */
export function saisir(fiche: FicheV1, cle: string, valeur: Scalaire | null): FicheV1 {
  const { [cle]: _, ...reste } = fiche.champs;
  return { ...fiche, champs: valeur === null ? reste : { ...reste, [cle]: { valeur, statut: "saisie" } } };
}

/** Une frappe dans la fiche. La même valeur ne change rien, et ne valide pas une proposition. */
export const modifier = (fiche: FicheV1, cle: string, valeur: Scalaire | null): FicheV1 | null =>
  (fiche.champs[cle]?.valeur ?? null) === valeur ? null : saisir(fiche, cle, valeur);

/** Valide une proposition vue à l'écran. L'extrait a servi à décider : il ne se garde pas. */
export function valider(fiche: FicheV1, cle: string, vue: ValeurFiche): FicheV1 | null {
  if (!aValider(fiche.champs[cle]) || !memes(fiche.champs[cle], vue)) return null;
  const { extrait: _, ...sansExtrait } = vue;
  return { ...fiche, champs: { ...fiche.champs, [cle]: { ...sansExtrait, statut: "validee" } } };
}

/** Retire une proposition vue à l'écran. */
export const rejeter = (fiche: FicheV1, cle: string, vue: ValeurFiche): FicheV1 | null =>
  aValider(fiche.champs[cle]) && memes(fiche.champs[cle], vue) ? saisir(fiche, cle, null) : null;

/** Entre plusieurs valeurs, retient celle que le conseiller a choisie. `vue` : celle que la fiche montrait. */
export function retenir(fiche: FicheV1, cle: string, choisie: ValeurFiche, vue: ValeurFiche): FicheV1 | null {
  if (!memes(fiche.champs[cle], vue)) return null;
  if (choisie.statut !== "proposee") return fiche;
  const { extrait: _, ...sansExtrait } = choisie;
  return { ...fiche, champs: { ...fiche.champs, [cle]: { ...sansExtrait, statut: "validee" } } };
}

const memes = (a: ValeurFiche | undefined, b: ValeurFiche) =>
  a !== undefined && a.valeur === b.valeur && a.statut === b.statut && (a.source ?? null) === (b.source ?? null);

// --- Ce qui a été lu depuis l'ouverture de la page, gardé jusqu'à la décision du conseiller

export interface ValeurLue {
  valeur: ValeurFiche;
  /** Le passage du document. La fiche le garde jusqu'à la décision. */
  extrait: string | null;
}

export type Lectures = Record<string, ValeurLue[]>;

/** Ajoute les valeurs d'un document à celles qui ont déjà été lues. */
export function ajouterLecture(lectures: Lectures, { lecture, conflits }: Pick<DocumentLu, "lecture" | "conflits">): Lectures {
  const suite = { ...lectures };
  for (const [cle, valeur] of Object.entries(lecture.valeurs)) {
    const connues = suite[cle] ?? [];
    const actuelle = conflits.find((c) => c.cle === cle)?.actuelle;
    // Une proposition d'une visite précédente, que l'API vient de remplacer : le choix reste ouvert.
    const remplacee = connues.length === 0 && aValider(actuelle) ? [{ valeur: actuelle, extrait: actuelle.extrait ?? null }] : [];
    suite[cle] = [
      ...[...remplacee, ...connues].filter((l) => l.valeur.valeur !== valeur.valeur),
      { valeur, extrait: lecture.extraits[cle] ?? null },
    ];
  }
  return suite;
}

/** Les valeurs entre lesquelles choisir, ou `null` s'il n'y en a qu'une. La valeur confirmée vient d'abord. */
export function desaccord(actuelle: ValeurFiche | undefined, lues: ValeurLue[] = []): ValeurLue[] | null {
  const autres = lues.filter((l) => l.valeur.valeur !== actuelle?.valeur);
  if (!remplie(actuelle) || autres.length === 0) return null;
  return [{ valeur: actuelle, extrait: actuelle.extrait ?? null }, ...autres];
}

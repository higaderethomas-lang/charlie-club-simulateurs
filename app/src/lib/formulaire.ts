// Les règles du formulaire : quels champs montrer, et quelles valeurs envoyer au calcul.
// Aucun affichage ici : tout se teste sans navigateur.

import type { Calculateur, Champ, Scalaire } from "@/lib/api";
import { lireNombre } from "@/lib/format";

/** Ce que contient chaque champ, tel que tapé. « 1 250, » reste un texte jusqu'à l'envoi. */
export type Valeurs = Record<string, Scalaire | undefined>;

export function valeursParDefaut(calculateur: Calculateur): Valeurs {
  return Object.fromEntries(
    calculateur.champs.filter((c) => c.defaut !== null).map((c) => [c.cle, c.defaut!]),
  );
}

/** Un champ peut dépendre de la réponse à un autre (`si`, `sauf`), lui-même parfois caché. */
export function champsVisibles(calculateur: Calculateur, valeurs: Valeurs): Champ[] {
  const parCle = new Map(calculateur.champs.map((c) => [c.cle, c]));
  const visible = (champ: Champ): boolean => {
    const reponse = (cle: string) => {
      const autre = parCle.get(cle);
      return autre && visible(autre) ? String(valeurs[cle] ?? "") : "";
    };
    if (champ.si && reponse(champ.si.champ) !== champ.si.valeur) return false;
    return !(champ.sauf && reponse(champ.sauf.champ) === champ.sauf.valeur);
  };
  return calculateur.champs.filter(visible);
}

/** L'état d'une case. Certaines se cochent d'office au-delà d'un seuil, tant qu'on n'y touche pas. */
export function caseCochee(champ: Champ, valeurs: Valeurs): boolean {
  const choisie = valeurs[champ.cle];
  if (choisie !== undefined) return choisie === true;
  const auto = champ.defaut_au_dela;
  return auto !== null && (lireNombre(String(valeurs[auto.champ] ?? "")) ?? 0) > auto.seuil;
}

/** Les champs visibles vidés alors qu'ils ont un défaut : l'écran le remontre, le calcul l'emploie. */
export function defautsEffaces(calculateur: Calculateur, valeurs: Valeurs): Record<string, Scalaire> {
  const effaces = champsVisibles(calculateur, valeurs).filter(
    (c) => c.genre !== "booleen" && c.defaut !== null && String(valeurs[c.cle] ?? "").trim() === "",
  );
  return Object.fromEntries(effaces.map((c) => [c.cle, c.defaut!]));
}

/** Les valeurs à envoyer, et l'erreur de chaque champ illisible. Un champ vide et sans défaut ne s'envoie pas. */
export function preparer(calculateur: Calculateur, valeurs: Valeurs) {
  const parametres: Record<string, Scalaire> = defautsEffaces(calculateur, valeurs);
  const erreurs: Record<string, string> = {};
  for (const champ of champsVisibles(calculateur, valeurs)) {
    const valeur = valeurs[champ.cle];
    if (champ.genre === "booleen") {
      const cochee = caseCochee(champ, valeurs);
      if (cochee || valeur !== undefined) parametres[champ.cle] = cochee;
    } else if (champ.genre === "choix") {
      if (valeur !== undefined && valeur !== "") parametres[champ.cle] = String(valeur);
    } else {
      const erreur = erreurDuNombre(champ, valeur);
      const nombre = nombreDuChamp(champ, valeur);
      if (erreur) erreurs[champ.cle] = erreur;
      else if (nombre !== null) parametres[champ.cle] = nombre;
    }
  }
  return { parametres, erreurs };
}

/** Le nombre d'un champ, qu'il vienne du catalogue, d'une fiche client ou du clavier. */
export function nombreDuChamp(champ: Champ, valeur: Scalaire | undefined): number | null {
  if (typeof valeur === "number") return valeur;
  // « 1.000 » vaut-il 1 ou 1000 ? Un entier n'a ni point ni virgule.
  if (champ.genre === "entier" && /[.,]/.test(String(valeur ?? ""))) return NaN;
  return lireNombre(String(valeur ?? ""), { milliers: champ.groupement });
}

export function erreurDuNombre(champ: Champ, valeur: Scalaire | undefined): string | null {
  const nombre = nombreDuChamp(champ, valeur);
  if (nombre === null) return null;
  if (champ.genre === "entier") {
    if (Number.isInteger(nombre)) return null;
    // Le moteur lit ces codes comme des nombres : « 2A » et « 2B » n'en sont pas.
    if (/^2[AB]/i.test(String(valeur).trim())) {
      if (champ.cle === "departement") return "Pour la Corse, entrez 20 : le taux est le même en 2A et en 2B.";
      if (champ.cle === "code_insee") return "Les communes de Corse ne sont pas prises en charge : laissez ce champ vide.";
    }
    return "Entrez un nombre entier, sans virgule.";
  }
  if (!Number.isNaN(nombre)) return null;
  return `Entrez un nombre, par exemple ${champ.groupement ? "120 000 ou 1 250,50" : "3,5"}.`;
}

/** Ce qu'il faut remplir avant de calculer : les champs obligatoires, et ceux dont un seul suffit. */
export function besoins(calculateur: Calculateur, valeurs: Valeurs) {
  const visibles = champsVisibles(calculateur, valeurs);
  const groupes = calculateur.requis
    .map((cles) => visibles.filter((c) => cles.includes(c.cle)))
    .filter((groupe) => groupe.length > 0);
  return {
    obligatoires: groupes.filter((g) => g.length === 1).map(([c]) => c.cle),
    auChoix: groupes.filter((g) => g.length > 1),
  };
}

/** L'unité écrite dans le champ : un taux est en %, un montant en €. */
export function unite(champ: Champ): "€" | "%" | null {
  if (champ.genre !== "nombre") return null;
  if (champ.cle.includes("_pct")) return champ.libelle.includes("%") ? null : "%";
  if (!champ.groupement || /^(points|nombre)_/.test(champ.cle)) return null;
  return "€";
}

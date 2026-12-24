// De petits accords, pour des phrases justes au singulier comme au pluriel.

/** « 1 valeur », « 3 valeurs ». */
export const compte = (n: number, nom: string) => `${n} ${nom}${n > 1 ? "s" : ""}`;

export const enTete = (texte: string) => texte.charAt(0).toUpperCase() + texte.slice(1);

/** La raison d'un échec, à montrer telle quelle. */
export const motifDe = (erreur: unknown) =>
  erreur instanceof Error && erreur.message ? erreur.message.replace(/\.?$/, ".") : "L'application a rencontré un problème.";

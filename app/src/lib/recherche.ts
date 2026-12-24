import type { Calculateur } from "@/lib/api";
import { sansAccents } from "@/lib/format";

/** Les calculateurs qui contiennent tous les mots tapés, dans leur nom, description ou exemple. */
export function chercher(calculateurs: Calculateur[], texte: string): Calculateur[] {
  const mots = sansAccents(texte).split(/\s+/).filter(Boolean);
  return calculateurs.filter((c) => {
    const contenu = sansAccents(`${c.nom} ${c.description} ${c.exemple}`);
    return mots.every((mot) => contenu.includes(mot));
  });
}

/** Les calculateurs groupés par famille, dans l'ordre du catalogue. */
export function parFamille(calculateurs: Calculateur[]): [string, Calculateur[]][] {
  const familles = new Map<string, Calculateur[]>();
  for (const c of calculateurs) {
    familles.set(c.famille, [...(familles.get(c.famille) ?? []), c]);
  }
  return [...familles];
}

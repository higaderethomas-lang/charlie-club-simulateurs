// Le résultat dans un fichier que le tableur ouvre d'un double-clic, avec de vrais nombres.

import type { Calculateur, Comparaison, Resultat, Scalaire } from "@/lib/api";
import { lireMesure } from "@/lib/comparaison";
import { donneesRetenues } from "@/lib/synthese";

/** Un montant perd son signe € : le tableur doit pouvoir l'additionner. Le reste ne change pas. */
function cellule(texte: string): string {
  const mesure = lireMesure(texte);
  const net = mesure && (mesure.unite === "€" || mesure.unite === "")
    ? mesure.nombre.toFixed(mesure.decimales).replace(".", ",")
    : texte.replace(/[\u00a0\u202f]/g, " ");
  return /[;"\n]/.test(net) ? `"${net.replaceAll('"', '""')}"` : net;
}

/** Le séparateur est le point-virgule, et le texte commence par la marque qui fait lire les accents. */
export function versTableur(
  calculateur: Calculateur, parametres: Record<string, Scalaire>, resultat: Resultat, comparatif: Comparaison | null,
): string {
  const blocs: string[][][] = [
    [[calculateur.nom]],
    [["Données retenues"], ...donneesRetenues(calculateur, parametres).flatMap((g) => g.lignes.map((l) => [g.nom ? `${g.nom}, ${l.libelle}` : l.libelle, l.valeur]))],
    [["Chiffres clés"], ...resultat.kpis.map((k) => [k.libelle, k.valeur])],
  ];
  for (const c of [comparatif, resultat.comparaison]) {
    if (c) blocs.push([[c.titre || "Scénarios"], ["Indicateur", ...c.scenarios.map((s) => s.nom)], ...c.lignes.map((l) => [l.indicateur, ...l.valeurs])]);
  }
  for (const t of [resultat.tableau, ...resultat.tableaux]) {
    if (t) blocs.push([[t.titre], t.colonnes, ...t.lignes]);
  }
  for (const g of resultat.graphiques) {
    blocs.push([[g.titre], ["", ...g.series.map((s) => s.libelle)], ...g.abscisses.map((a, i) => [a, ...g.series.map((s) => String(s.valeurs[i] ?? "").replace(".", ","))])]);
  }
  return `\ufeff${blocs.map((lignes) => lignes.map((l) => l.map(cellule).join(";")).join("\r\n")).join("\r\n\r\n")}\r\n`;
}

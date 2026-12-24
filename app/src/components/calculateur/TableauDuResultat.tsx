import { ScrollX } from "@/components/ui/ScrollX";
import type { Tableau } from "@/lib/api";

interface Props extends Tableau {
  /** Pour chaque ligne, la colonne à mettre en avant. */
  meilleurs?: (number | null)[];
}

/** Au-delà, une cellule est une phrase : elle passe à la ligne. */
const LONGUEUR_MAX = 24;

const estChiffre = (cellule: string) => /^[-+\u2212]?\s?\d/.test(cellule);

/** Une colonne de nombres peut contenir des mots : « couvert », « Référence », ou rien du tout. */
function colonneDeNombres(lignes: string[][], colonne: number): boolean {
  const remplies = lignes.map((l) => l[colonne]).filter((c) => c && c !== "-");
  return remplies.filter(estChiffre).length * 3 >= remplies.length;
}

/** Un tableau du résultat. Trop large, il défile dans sa carte et garde sa première colonne. */
export function TableauDuResultat({ titre, colonnes, lignes, meilleurs }: Props) {
  const nombres = colonnes.map((_, i) => i > 0 && colonneDeNombres(lignes, i));
  const cote = (i: number) => (nombres[i] ? "text-right tabular-nums" : "text-left");
  // Une colonne d'années tient en peu de place, une colonne de libellés non.
  const etroite = colonneDeNombres(lignes, 0);
  const figee = `sticky left-0 bg-paper max-w-[44vw] pr-3 ${etroite ? "" : "min-w-34"}`;
  return (
    <ScrollX nom={titre}>
      <table aria-label={titre} className="w-full text-body">
        <thead>
          <tr className="border-b border-line">
            {colonnes.map((colonne, i) => (
              <th
                key={i}
                scope="col"
                className={`py-2 align-bottom text-meta font-medium text-muted ${cote(i)} ${i === 0 ? figee : "min-w-24 px-3 last:pr-0"}`}
              >
                {colonne}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {lignes.map((ligne, n) => (
            <tr key={n} className="border-b border-line-soft last:border-0">
              {ligne.map((cellule, i) => {
                if (i === 0) {
                  return <th key={i} scope="row" className={`py-2 text-left font-normal text-ink-2 ${figee}`}>{cellule}</th>;
                }
                const meilleur = meilleurs?.[n] === i;
                return (
                  <td
                    key={i}
                    className={`px-3 py-2 last:pr-0 ${cote(i)} ${cellule.length > LONGUEUR_MAX ? "min-w-44" : estChiffre(cellule) ? "whitespace-nowrap" : ""} ${meilleur ? "font-semibold text-accent" : "text-ink"}`}
                  >
                    {cellule}
                    {meilleur && <> <span className="sr-only">(le plus favorable)</span></>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollX>
  );
}

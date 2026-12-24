import type { Champ } from "@/lib/api";
import type { Valeurs } from "@/lib/formulaire";
import { ecrireReponse } from "@/lib/synthese";
import type { Provenance } from "./Formulaire";

const BOUTON = "tap-32 shrink-0 cursor-pointer rounded-sm text-meta font-medium text-accent hover:text-accent-ink";

/** Les réponses que la fiche du client donne déjà : à relire d'un coup d'œil, et à rouvrir au besoin. */
export function RepriseDeLaFiche({ champs, valeurs, provenance, onModifier }: {
  champs: Champ[];
  valeurs: Valeurs;
  provenance: Provenance;
  onModifier: (champs: Champ[]) => void;
}) {
  // Trois prêts ont chacun leur « Capital restant dû » : le nom de la section les départage.
  const groupes = [...new Set(champs.map((c) => c.groupe))];
  return (
    <section aria-labelledby="titre-reprise" className="mt-3 rounded-lg bg-paper-2 px-4 py-3">
      <div className="flex items-baseline justify-between gap-4">
        <h2 id="titre-reprise" className="text-body font-medium text-ink">Repris de la fiche</h2>
        {champs.length > 1 && (
          <button type="button" onClick={() => onModifier(champs)} className={BOUTON}>Tout modifier</button>
        )}
      </div>
      {groupes.map((groupe) => (
        <div key={groupe} className="mt-1">
          {groupe && <h3 className="mt-3 text-meta font-medium text-ink-2">{groupe}</h3>}
          <ul className="grid gap-x-10 md:grid-cols-2">
            {champs.filter((c) => c.groupe === groupe).map((champ) => {
              const { origine, hypothese } = provenance[champ.cle];
              const nom = groupe ? `${groupe}, ${champ.libelle}` : champ.libelle;
              return (
                <li key={champ.cle} className="flex items-baseline justify-between gap-4 py-1.5">
                  <div className="min-w-0">
                    <p className="text-body text-ink-2">
                      {champ.libelle}&nbsp;: <span className="font-medium text-ink">{ecrireReponse(champ, valeurs[champ.cle] ?? "")}</span>
                    </p>
                    <p className="text-meta text-muted">Source : {origine}</p>
                    {hypothese && <p className="text-meta text-muted">Hypothèse : {hypothese}</p>}
                  </div>
                  <button type="button" onClick={() => onModifier([champ])} aria-label={`Modifier : ${nom}`} className={BOUTON}>Modifier</button>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </section>
  );
}

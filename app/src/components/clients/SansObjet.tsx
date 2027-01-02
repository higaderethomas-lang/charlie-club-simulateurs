"use client";

import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { Pli } from "@/components/ui/Pli";
import type { Examen } from "@/lib/api";
import { Source } from "./UnePiste";
import type { Suivre } from "./useExamen";

/** « Pourquoi pas celle-ci ? » : ce que le conseiller a écarté, et ce que l'outil n'a pas retenu. */
export function SansObjet({ examen, suivre }: { examen: Examen; suivre: Suivre }) {
  const ecartees = examen.pistes.filter((p) => p.etat === "ecartee");
  const themes = [...new Set(examen.sans_objet.map((s) => s.theme))];
  return (
    <div className="space-y-6">
      {ecartees.length > 0 && (
        <section>
          <h2 className="mb-2 text-title font-medium text-ink">Vous les avez écartées</h2>
          <Card>
            <ul className="divide-y divide-line-soft">
              {ecartees.map((p) => (
                <li key={p.cle} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                  <div className="min-w-0"><p className="text-body-lg text-ink">{p.titre}</p>{p.raison && <p className="text-body text-muted">{p.raison}</p>}</div>
                  <Btn onClick={() => void suivre(p.cle, { etat: "a_etudier", raison: "" })} aria-label={`Reprendre : ${p.titre}`}>Reprendre</Btn>
                </li>
              ))}
            </ul>
          </Card>
        </section>
      )}
      <section>
        <h2 className="text-title font-medium text-ink">L&apos;outil ne les propose pas</h2>
        <p className="mb-3 mt-1 max-w-[75ch] text-body-lg text-ink-2">Chaque sujet a été vérifié avec la fiche. Voici pourquoi il ne s&apos;applique pas à ce client.</p>
        <Card className="divide-y divide-line-soft">
          {themes.map((theme) => {
            const siens = examen.sans_objet.filter((s) => s.theme === theme);
            return (
              <details key={theme}>
                  <Pli large className="text-body-lg font-medium text-ink">{theme} <span className="font-normal text-muted">({siens.length})</span></Pli>
                  <ul className="divide-y divide-line-soft pb-3 pl-12 pr-5">
                    {siens.map((s) => (
                      <li key={s.cle} className="grid gap-x-6 gap-y-0.5 py-2.5 text-body sm:grid-cols-[1fr_1.3fr]">
                        <span className="text-ink">{s.titre}</span>
                        <span className="text-ink-2">{s.raison}<span className="block"><Source source={s.source} /></span></span>
                      </li>
                    ))}
                  </ul>
              </details>
            );
          })}
        </Card>
      </section>
    </div>
  );
}

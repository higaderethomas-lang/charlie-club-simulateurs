"use client";

import { CalendarClock, Check } from "lucide-react";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Select } from "@/components/ui/Select";
import type { Etape, Piste } from "@/lib/api";
import { ETAPES, dateLongue } from "@/lib/pistes";
import { enTete } from "@/lib/texte";
import type { Suivre } from "./useExamen";

/** Les pistes retenues, rangées dans le temps. Le conseiller les déplace. */
export function FeuilleDeRoute({ pistes, suivre, onProposer }: { pistes: Piste[]; suivre: Suivre; onProposer: () => void }) {
  const retenues = pistes.filter((p) => p.etat === "retenue");
  const faites = pistes.filter((p) => p.etat === "faite");
  if (retenues.length + faites.length === 0) {
    return (
      <Card>
        <EmptyState titre="Aucune piste retenue." action={<Btn onClick={onProposer}>Voir les pistes</Btn>}>
          Retenez celles que vous voulez traiter : elles se rangent ici dans le temps, et passent en tête du rendez-vous et du dossier PDF.
        </EmptyState>
      </Card>
    );
  }
  return (
    <>
      <div className="grid items-start gap-4 lg:grid-cols-3">
        {(Object.keys(ETAPES) as Etape[]).map((etape) => {
          const ici = retenues.filter((p) => p.etape === etape);
          return (
            <section key={etape} aria-label={ETAPES[etape]} className="rounded-xl bg-paper-2 p-2">
              <h2 className="flex items-baseline justify-between px-2 pt-1.5 text-body-lg font-medium text-ink">{ETAPES[etape]}<span className="text-meta text-muted">{ici.length}</span></h2>
              <ul className="mt-2.5 space-y-2">
                {ici.map((p) => (
                  <li key={p.cle}>
                    <Card className="p-3.5">
                      <p className="text-body-lg font-medium text-ink">{p.titre}</p>
                      <p className="mt-0.5 text-body text-ink-2"><span className="font-medium tabular-nums text-ink">{enTete(p.chiffre)}</span> {p.legende}</p>
                      {p.echeance && <p className="mt-2 inline-flex items-center gap-1.5 rounded-md bg-warn-soft px-2 py-0.5 text-meta font-medium text-ink"><CalendarClock aria-hidden size={13} />Avant le {dateLongue(p.echeance)}</p>}
                      <div className="mt-3 flex items-center gap-2">
                        <div className="min-w-0 flex-1">
                          <Select aria-label={`Quand : ${p.titre}`} value={p.etape} onChange={(e) => void suivre(p.cle, { quand: e.target.value as Etape })}>
                            {(Object.keys(ETAPES) as Etape[]).map((x) => <option key={x} value={x}>{ETAPES[x]}</option>)}
                          </Select>
                        </div>
                        <Btn onClick={() => void suivre(p.cle, { etat: "faite" })} aria-label={`Marquer comme faite : ${p.titre}`}><Check aria-hidden size={15} />Fait</Btn>
                      </div>
                    </Card>
                  </li>
                ))}
                {ici.length === 0 && <li className="px-2 pb-3 pt-1 text-body text-muted">Rien pour l&apos;instant.</li>}
              </ul>
            </section>
          );
        })}
      </div>
      {faites.length > 0 && (
        <section className="mt-6">
          <h2 className="text-body-lg font-medium text-ink">Déjà fait</h2>
          <ul className="mt-2 divide-y divide-line-soft">
            {faites.map((p) => (
              <li key={p.cle} className="flex flex-wrap items-center justify-between gap-3 py-2 text-body">
                <span className="text-ink">{p.titre}{p.decidee_le && <span className="text-muted">, le {dateLongue(p.decidee_le)}</span>}</span>
                <Btn variante="ghost" onClick={() => void suivre(p.cle, { etat: "retenue" })} aria-label={`Remettre à faire : ${p.titre}`}>Remettre à faire</Btn>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

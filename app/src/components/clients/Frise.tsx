"use client";

import Link from "next/link";
import { Graphique } from "@/components/calculateur/Graphique";
import { Liste } from "@/components/calculateur/Resultat";
import { Panne } from "@/components/Panne";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { Pli } from "@/components/ui/Pli";
import { Curseur } from "@/components/ui/Curseur";
import { EmptyState } from "@/components/ui/EmptyState";
import { Puce } from "@/components/ui/Puce";
import { Repliable } from "@/components/ui/Repliable";
import { type Frise, type Levier, client as lireClient } from "@/lib/api";
import { ecrireMontant } from "@/lib/format";
import { courbe, reperesDeLaFrise, useFrise } from "@/lib/frise";
import { useChargement } from "@/lib/useChargement";
import { EnTeteClient } from "./EnTeteClient";
import { ListeDeVie } from "./ListeDeVie";

/** Ce que l'on change le plus souvent. Les autres réglages se déplient. */
export const PRINCIPAUX = ["depart_client", "depart_conjoint", "depenses", "rendement_pct"];

/** Les grandes dates du foyer et son patrimoine, avec des curseurs pour changer la suite. */
export function EcranFrise({ id, plan = null }: { id: string; plan?: number | null }) {
  const { donnees: fiche } = useChargement(() => lireClient(id), id);
  const f = useFrise(id, plan);
  return (
    <>
      <EnTeteClient id={id} nom={fiche && `${fiche.prenom} ${fiche.nom}`} />
      {f.refus ? (
        <Card>
          <EmptyState titre={f.refus} action={<Link href={`/clients/${id}`} className="font-medium text-accent underline underline-offset-2 hover:text-accent-ink">Compléter la fiche</Link>}>
            La frise a besoin de l&apos;âge du client, des revenus et du patrimoine.
          </EmptyState>
        </Card>
      ) : f.erreur && !f.frise ? (
        <Panne erreur={f.erreur} onReessayer={f.recharger} />
      ) : !f.frise ? (
        <div role="status"><span className="sr-only">Calcul de la frise</span><div className="h-[32rem] animate-pulse rounded-xl bg-paper-3" /></div>
      ) : (
        <>
          <div className="grid items-start gap-4 lg:grid-cols-[1fr_20rem]">
            <div className="min-w-0 space-y-4 ">
            <Card className="p-5 sm:p-6">
              <Bilan frise={f.frise} reference={f.bouge ? f.reference : null} />
              <div className="mt-5"><ChoixDuPlan frise={f} /></div>
              {f.frise.plan && (
                <div className="mt-4 space-y-1 rounded-lg bg-accent-tint px-4 py-3 text-body-lg text-ink">
                  {f.frise.plan.lecture.map((x) => <p key={x}>{x}</p>)}
                </div>
              )}
              <div className="mt-5"><Graphique {...courbe(f.frise, f.reference, f.bouge)} reperes={reperesDeLaFrise(f.frise)} /></div>
              {f.frise.alertes.map((a) => <p key={a} role="status" className="mt-4 rounded-lg bg-warn-soft px-4 py-2.5 text-body text-ink">{a}</p>)}
              {f.motif && <p role="alert" className="mt-4 text-body text-danger">Le dernier réglage n&apos;a pas été calculé. {f.motif}</p>}
            </Card>
              <Card className="p-5 sm:p-6">
                <h2 className="mb-5 text-title font-medium text-ink">Les grandes dates</h2>
                <ListeDeVie frise={f.frise} />
              </Card>
              <Repliable titre="Hypothèses"><Liste phrases={[...f.frise.hypotheses, ...(f.frise.plan?.hypotheses ?? [])]} /></Repliable>
            </div>
            <Card className="p-5">
              <div className="mb-4 flex min-h-9 items-center justify-between gap-3">
                <h2 className="text-title font-medium text-ink">Et si…</h2>
                {f.bouge && <Btn variante="ghost" onClick={f.remettre}>Tout remettre</Btn>}
              </div>
              <Leviers leviers={f.frise.leviers.filter((l) => PRINCIPAUX.includes(l.cle))} frise={f} />
              <details className="mt-6 border-t border-line-soft pt-4">
                <Pli className="text-body font-medium text-ink-2">Autres réglages</Pli>
                <div className="mt-4"><Leviers leviers={f.frise.leviers.filter((l) => !PRINCIPAUX.includes(l.cle))} frise={f} /></div>
              </details>
              <p className="mt-5 text-meta text-muted">Les valeurs de départ sont des propositions&nbsp;: la fiche ne les donne pas. Vérifiez-les avec votre client.</p>
            </Card>
          </div>
        </>
      )}
    </>
  );
}

/** La courbe sans rien faire, seule ou à côté de celle d'un plan. */
export function ChoixDuPlan({ frise }: { frise: ReturnType<typeof useFrise> }) {
  return (
    <div role="group" aria-label="Comparer avec un plan" className="flex flex-wrap gap-1.5">
      {["Sans rien faire", "Plan prudent", "Plan équilibré", "Plan ambitieux"].map((nom, i) => (
        <Puce key={nom} active={frise.plan === i} onClick={() => frise.choisirPlan(i)}>{nom}</Puce>
      ))}
    </div>
  );
}

function Leviers({ leviers, frise }: { leviers: Levier[]; frise: ReturnType<typeof useFrise> }) {
  return (
    <div className="space-y-5">
      {leviers.map((l) => (
        <Curseur key={l.cle} {...l} valeur={Number(frise.hypotheses[l.cle] ?? l.valeur)} onChange={(v) => frise.regler(l.cle, v)} />
      ))}
    </div>
  );
}

/** Le patrimoine à la fin de la frise, et l'écart avec le point de départ. */
export function Bilan({ frise, reference, grand = false }: { frise: Frise; reference: Frise | null; grand?: boolean }) {
  const fin = frise.net.at(-1)!;
  const ecart = reference ? Math.round(fin - reference.net.at(-1)!) : 0;
  return (
    <div aria-live="polite">
      <p className="text-body text-muted">Patrimoine net en {frise.annees.at(-1)}, à {frise.ages.at(-1)} ans, en euros d&apos;aujourd&apos;hui</p>
      <p className={`mt-1 font-medium tabular-nums text-ink ${grand ? "text-[3.5rem] leading-none max-sm:text-[2.5rem]" : "text-display"}`}>{ecrireMontant(Math.round(fin))}&nbsp;€</p>
      <p className="mt-1.5 min-h-6 text-body-lg text-ink-2">
        {ecart !== 0 ? `${ecrireMontant(Math.abs(ecart))}\u00a0€ de ${ecart > 0 ? "plus" : "moins"} qu'au départ.` : frise.lecture[0]}
      </p>
    </div>
  );
}

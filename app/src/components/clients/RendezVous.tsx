"use client";

import { Presentation as Signe } from "lucide-react";
import { useState } from "react";
import { Graphique } from "@/components/calculateur/Graphique";
import { Panne } from "@/components/Panne";
import { EcranDeCalcul, EnGrand, Precisions } from "@/components/presentation/EcranDeCalcul";
import { type EcranMontre, Presentation } from "@/components/presentation/Presentation";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { Curseur } from "@/components/ui/Curseur";
import { EmptyState } from "@/components/ui/EmptyState";
import { patrimoine, pistesAMontrer, useDonneesClient } from "@/lib/etudes";
import { ecrireMontant } from "@/lib/format";
import { courbe, reperesDeLaFrise, useFrise } from "@/lib/frise";
import { compte } from "@/lib/texte";
import { useChargement } from "@/lib/useChargement";
import { frise as lireFrise } from "@/lib/api";
import { Choix } from "./Choix";
import { EnTeteClient } from "./EnTeteClient";
import { Bilan, ChoixDuPlan, PRINCIPAUX } from "./Frise";

/** Choisir ce que l'on montre, puis le montrer en plein écran. */
export function EcranRendezVous({ id }: { id: string }) {
  const { fiche, pistes, etudes, erreur, recharger } = useDonneesClient(id, { avecPistes: true });
  // Sans frise possible, son écran ne se propose pas.
  const { donnees: laFrise } = useChargement(() => lireFrise(id, {}), id);
  const [choix, setChoix] = useState<Record<string, boolean>>({});
  const [ouvert, setOuvert] = useState(false);
  if (erreur) return <Panne erreur={erreur} onReessayer={recharger} />;

  const montrees = new Set(pistesAMontrer(pistes ?? []).map((p) => p.cle));
  const biens = fiche && patrimoine(fiche);
  const ecrans: (EcranMontre & { groupe: string; detail?: string; parDefaut: boolean })[] = [
    ...(biens ? [{ id: "patrimoine", titre: "Votre patrimoine aujourd'hui", groupe: "Le foyer", parDefaut: true, contenu: <Patrimoine {...biens} /> }] : []),
    ...(laFrise && !("refus" in laFrise) ? [{ id: "frise", titre: "Votre patrimoine dans le temps", groupe: "Le foyer", parDefaut: true, contenu: <FriseMontree id={id} /> }] : []),
    ...(etudes ?? []).map(({ id: cle, titre, calculateur, parametres, piste }) => ({
      id: cle, titre, groupe: piste ? "Les pistes" : "Les autres calculs", parDefaut: piste !== null && montrees.has(piste.cle),
      detail: piste ? `${piste.chiffre} ${piste.legende}` : undefined,
      contenu: <EcranDeCalcul calculateur={calculateur} parametres={parametres} kpi={piste?.kpi} phrase={piste?.constat} suppose={piste?.suppose} />,
    })),
  ];
  const garde = (e: (typeof ecrans)[number]) => choix[e.id] ?? e.parDefaut;
  const montres = ecrans.filter(garde);
  return (
    <>
      <EnTeteClient id={id} nom={fiche && `${fiche.prenom} ${fiche.nom}`} />
      {!etudes ? (
        <div role="status"><span className="sr-only">Préparation des écrans</span><div className="h-96 animate-pulse rounded-xl bg-paper-3" /></div>
      ) : ecrans.length === 0 ? (
        <Card><EmptyState titre="Rien à montrer pour l'instant.">Complétez la fiche : les écrans du rendez-vous se préparent tout seuls.</EmptyState></Card>
      ) : (
        <>
          <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
            <p className="max-w-[65ch] text-body-lg text-ink-2">
              Un écran par sujet, en grand, avec des curseurs à bouger ensemble. Vos remarques de conseiller n&apos;y figurent pas. Flèches pour avancer, Échap pour quitter.
            </p>
            <Btn variante="primary" disabled={montres.length === 0} className="disabled:opacity-40" onClick={() => setOuvert(true)}>
              <Signe aria-hidden size={16} />
              Montrer {compte(montres.length, "écran")}
            </Btn>
          </div>
          <Choix lignes={ecrans.map((e) => ({ id: e.id, titre: e.titre, detail: e.detail, groupe: e.groupe, garde: garde(e) }))} onChange={(cle, oui) => setChoix((c) => ({ ...c, [cle]: oui }))} />
        </>
      )}
      {ouvert && pistes && <Presentation ecrans={montres} onFermer={() => setOuvert(false)} />}
    </>
  );
}

function Patrimoine({ net, dettes, graphique }: NonNullable<ReturnType<typeof patrimoine>>) {
  return (
    <div className="grid items-center gap-x-14 gap-y-10 lg:grid-cols-[1fr_1.3fr]">
      <div>
        <p className="text-subhead text-muted">{dettes > 0 ? "Patrimoine net, crédits déduits" : "Patrimoine"}</p>
        <p className="mt-1 text-[4rem] font-medium leading-none tabular-nums text-ink max-sm:text-[2.75rem]">{ecrireMontant(net)}&nbsp;€</p>
      </div>
      <EnGrand><Graphique {...graphique} /></EnGrand>
    </div>
  );
}

function FriseMontree({ id }: { id: string }) {
  const f = useFrise(id);
  if (!f.frise) return <div role="status" className="h-80 animate-pulse rounded-xl bg-paper-3"><span className="sr-only">Calcul en cours</span></div>;
  return (
    <>
      <div className="grid items-start gap-x-14 gap-y-10 lg:grid-cols-[1.8fr_1fr]">
        <div className="min-w-0">
          <Bilan frise={f.frise} reference={f.bouge ? f.reference : null} grand />
          <div className="mb-2 mt-5"><ChoixDuPlan frise={f} /></div>
          {f.frise.plan?.lecture.map((x) => <p key={x} className="text-subhead text-ink">{x}</p>)}
          <EnGrand><Graphique {...courbe(f.frise, f.reference, f.bouge)} reperes={reperesDeLaFrise(f.frise)} /></EnGrand>
          <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-body text-ink-2">
            {reperesDeLaFrise(f.frise).map((r) => <li key={r.numero}><span className="font-medium text-accent-ink">{r.numero}.</span> {r.libelle}</li>)}
          </ul>
        </div>
        <div className="rounded-xl bg-paper-2 p-6">
          <div className="mb-5 flex min-h-9 items-center justify-between gap-3">
            <h2 className="text-title font-medium text-ink">Et si…</h2>
            {f.bouge && <Btn variante="ghost" onClick={f.remettre}>Remettre</Btn>}
          </div>
          <div className="space-y-7">
            {f.frise.leviers.filter((l) => PRINCIPAUX.includes(l.cle)).map((l) => (
              <Curseur key={l.cle} {...l} aide="" grand valeur={Number(f.hypotheses[l.cle] ?? l.valeur)} onChange={(v) => f.regler(l.cle, v)} />
            ))}
          </div>
          {f.frise.alertes.map((a) => <p key={a} className="mt-6 rounded-lg bg-warn-soft px-4 py-2.5 text-body text-ink">{a}</p>)}
        </div>
      </div>
      <Precisions phrases={[...f.frise.hypotheses, ...(f.frise.plan?.hypotheses ?? [])]} />
    </>
  );
}

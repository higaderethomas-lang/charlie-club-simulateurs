"use client";

import { ArrowRight } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Panne } from "@/components/Panne";
import { Liste } from "@/components/calculateur/Resultat";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { Pli } from "@/components/ui/Pli";
import { EmptyState } from "@/components/ui/EmptyState";
import { choisirClient } from "@/lib/client-choisi";
import { preparerDepart } from "@/lib/depart";
import type { Entree } from "@/lib/ensemble";
import { type Etat, nomDeLEntree, tenter, useDonneesClient } from "@/lib/etudes";
import { compter } from "@/lib/fiche";
import { compte } from "@/lib/texte";
import { EnTeteClient } from "./EnTeteClient";

/** Au-delà, compléter revient à remplir tout le formulaire. */
const MANQUE_PEU = 3;
/** La liste s'arrête là d'abord : les plus proches du but suffisent. */
const PREMIERS = 6;

/** Tout ce que la fiche d'un client permet de calculer, sans rien ressaisir. */
export function VueEnsemble({ id }: { id: string }) {
  const { fiche, entrees, erreur, recharger } = useDonneesClient(id);
  const [etats, setEtats] = useState<Record<string, Etat>>({});
  const [tout, setTout] = useState(false);
  const router = useRouter();

  useEffect(() => {
    if (!entrees) return;
    const arret = new AbortController();
    for (const e of entrees.filter((x) => x.manquants.length === 0)) {
      tenter(e.calculateur.cle, e.parametres, arret.signal)
        .then((etat) => { if (!arret.signal.aborted) setEtats((s) => ({ ...s, [e.id]: etat })); });
    }
    return () => arret.abort();
  }, [entrees]);

  function ouvrir(e: Entree) {
    choisirClient(id);
    preparerDepart({ cle: e.calculateur.cle, objet: e.objet, lancer: e.manquants.length === 0 });
    router.push(`/calculateurs/${e.calculateur.cle}`);
  }

  if (erreur) return <Panne erreur={erreur} onReessayer={recharger} />;
  if (!entrees || !fiche) return <Attente />;

  const prets = entrees.filter((e) => e.manquants.length === 0);
  const refuse = (e: Entree) => { const s = etats[e.id]; return s && "sortie" in s && "refus" in s.sortie ? s.sortie.refus : null; };
  const affiches = prets.filter((e) => refuse(e) === null);
  const aCompleter = [
    ...prets.flatMap((e) => { const motif = refuse(e); return motif ? [{ entree: e, motif }] : []; }),
    ...entrees.filter((e) => e.manquants.length > 0 && e.manquants.length <= MANQUE_PEU)
      .sort((a, b) => a.manquants.length - b.manquants.length)
      .map((entree) => ({ entree, motif: `Il manque : ${[...new Set(entree.manquants.map((c) => c.libelle))].join(", ")}` })),
  ];
  const attendent = compter(fiche).aValider;
  return (
    <>
      <EnTeteClient id={id} nom={`${fiche.prenom} ${fiche.nom}`} />
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-[65ch]">
          <p className="text-body-lg text-ink-2">
          {affiches.length > 0 ? `${compte(affiches.length, "calcul")} ${affiches.length > 1 ? "faits" : "fait"} avec sa fiche, sans rien ressaisir.` : "Sa fiche ne suffit pas encore à lancer un calcul."}
        </p>
        {attendent > 0 && (
          <p className="mt-1 text-body text-muted">
            {compte(attendent, "valeur")} {attendent > 1 ? "attendent" : "attend"} votre validation et ne {attendent > 1 ? "comptent" : "compte"} pas ici.
          </p>
        )}
       </div>
       <Btn onClick={() => { choisirClient(id); router.push("/"); }}>Ouvrir un autre calculateur</Btn>
      </div>
      {affiches.length > 0 && (
        <ul className="grid gap-4 lg:grid-cols-2">
          {affiches.map((e) => (
            <Calcul
              key={e.id}
              entree={e}
              etat={etats[e.id]}
              onOuvrir={() => ouvrir(e)}
            />
          ))}
        </ul>
      )}
      {aCompleter.length > 0 && (
        <section aria-labelledby="a-completer" className="mt-10">
          <h2 id="a-completer" className="mb-3 text-title font-medium text-ink">Il manque peu</h2>
          <Card>
            <ul className="divide-y divide-line-soft">
              {(tout ? aCompleter : aCompleter.slice(0, PREMIERS)).map(({ entree, motif }) => (
                <li key={entree.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-5 py-3.5">
                  <div className="min-w-0 flex-1 basis-60">
                    <p className="text-body-lg font-medium text-ink">{nomDeLEntree(entree)}</p>
                    <p className="mt-0.5 text-body text-muted">{motif}</p>
                  </div>
                  <Btn aria-label={`Compléter : ${nomDeLEntree(entree)}`} onClick={() => ouvrir(entree)}>Compléter</Btn>
                </li>
              ))}
            </ul>
          </Card>
          {!tout && aCompleter.length > PREMIERS && (
            <Btn variante="ghost" className="mt-3" onClick={() => setTout(true)}>Voir les {aCompleter.length - PREMIERS} autres</Btn>
          )}
        </section>
      )}
      {entrees.length === 0 && (
        <Card>
          <EmptyState titre="Rien à calculer pour l'instant.">Remplissez la fiche, ou déposez un document : les calculs apparaîtront ici.</EmptyState>
        </Card>
      )}
    </>
  );
}

function Calcul({ entree, etat, onOuvrir }: {
  entree: Entree;
  etat: Etat | undefined;
  onOuvrir: () => void;
}) {
  const resultat = etat && "sortie" in etat && !("refus" in etat.sortie) ? etat.sortie : null;
  return (
    <li className="flex">
      <Card className="flex w-full flex-col p-5">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h2 className="text-body-lg font-medium text-ink">{entree.calculateur.nom}</h2>
            {entree.qui && <p className="mt-0.5 text-meta text-muted">{entree.qui}</p>}
          </div>
          {resultat && <Btn variante="ghost" className="-mr-3 -mt-2 shrink-0 px-3!" aria-label={`Ouvrir : ${nomDeLEntree(entree)}`} onClick={onOuvrir}>Ouvrir<ArrowRight aria-hidden size={14} className="text-muted" /></Btn>}
        </div>
        {resultat ? (
          <>
            <dl className="mt-1 divide-y divide-line-soft">
              {resultat.kpis.slice(0, 4).map((k, i) => (
                <div key={k.libelle} className="flex items-baseline justify-between gap-6 py-1.5">
                  <dt className="text-body text-ink-2">{k.libelle}</dt>
                  <dd className={`max-w-[60%] shrink-0 text-right text-ink tabular-nums ${i === 0 ? "text-title font-medium" : "text-body-lg"}`}>{k.valeur}</dd>
                </div>
              ))}
            </dl>
            {resultat.avertissements.length > 0 && (
              <details className="mt-2">
                <Pli className="text-meta font-medium text-ink-2">{compte(resultat.avertissements.length, "point")} à vérifier</Pli>
                <div className="mt-2"><Liste phrases={resultat.avertissements} /></div>
              </details>
            )}
          </>
        ) : etat && "panne" in etat ? (
          <p role="alert" className="mt-3 text-body text-danger">{etat.panne}</p>
        ) : (
          <div role="status" className="mt-3 h-24 animate-pulse rounded-lg bg-paper-3"><span className="sr-only">Calcul en cours</span></div>
        )}
      </Card>
    </li>
  );
}

function Attente() {
  return (
    <div role="status">
      <span className="sr-only">Chargement de la vue d&apos;ensemble</span>
      <div className="mb-8 h-10 w-72 max-w-full animate-pulse rounded-lg bg-paper-3" />
      <div className="grid gap-4 lg:grid-cols-2">{[0, 1, 2, 3].map((i) => <div key={i} className="h-48 animate-pulse rounded-xl bg-paper-3" />)}</div>
    </div>
  );
}

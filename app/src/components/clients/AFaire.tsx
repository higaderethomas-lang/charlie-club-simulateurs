"use client";

import { Check } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Panne } from "@/components/Panne";
import { Card } from "@/components/ui/Card";
import { Pli } from "@/components/ui/Pli";
import { EmptyState } from "@/components/ui/EmptyState";
import { Puce } from "@/components/ui/Puce";
import { type AFaire, type Etape, aFaire } from "@/lib/api";
import { sansCoupure } from "@/lib/format";
import { ETAPES, dansCombien, dateLongue, joursAvant } from "@/lib/pistes";
import { compte, enTete } from "@/lib/texte";
import { useChargement } from "@/lib/useChargement";

const lireAFaire = () => aFaire().then(sansCoupure);

/** Les dates qui approchent et les pistes retenues, chez tous les clients. */
export function EcranAFaire() {
  const { donnees, erreur, recharger } = useChargement(lireAFaire, "a-faire");
  const [retenues, setRetenues] = useState(false);
  if (erreur) return <Panne erreur={erreur} onReessayer={recharger} />;
  if (!donnees) return <div role="status"><span className="sr-only">Recherche chez tous les clients</span><div className="mt-6 h-96 animate-pulse rounded-xl bg-paper-3" /></div>;
  const actions = donnees.actions.filter((a) => !retenues || a.etat === "retenue");
  const nombre = donnees.actions.filter((a) => a.etat === "retenue").length;
  return (
    <>
      <p className="mb-6 max-w-[75ch] text-body-lg text-ink-2">Les dates des douze prochains mois et les pistes que vous avez retenues. Une piste faite ou écartée disparaît d&apos;ici.</p>
      {donnees.ignores.length > 0 && <p role="alert" className="mb-4 rounded-lg bg-warn-soft px-4 py-2.5 text-body text-ink">Pistes non calculées pour : {donnees.ignores.join(", ")}. Ouvrez leur fiche pour la vérifier.</p>}
      <div className="grid items-start gap-6 lg:grid-cols-[1.7fr_1fr]">
        <div className="min-w-0">
          {nombre > 0 && (
            <div role="group" aria-label="Filtrer" className="mb-4 flex flex-wrap gap-1.5">
              <Puce active={!retenues} onClick={() => setRetenues(false)}>Tout ({donnees.actions.length})</Puce>
              <Puce active={retenues} onClick={() => setRetenues(true)}>Pistes retenues ({nombre})</Puce>
            </div>
          )}
          {actions.length === 0 ? (
            <Card><EmptyState titre="Rien ne presse.">Ajoutez des clients, ou retenez des pistes dans leur fiche : elles se rangeront ici par date.</EmptyState></Card>
          ) : (Object.keys(ETAPES) as Etape[]).map((etape) => <Etapes key={etape} etape={etape} actions={actions.filter((a) => a.etape === etape)} />)}
        </div>
        <section>
          <h2 className="mb-3 text-title font-medium text-ink">Ce qui change dans les règles</h2>
          <Card><ul className="divide-y divide-line-soft">{donnees.nouveautes.map((n) => <Nouveaute key={n.cle} nouveaute={n} />)}</ul></Card>
        </section>
      </div>
    </>
  );
}

function Etapes({ etape, actions }: { etape: Etape; actions: AFaire["actions"] }) {
  if (actions.length === 0) return null;
  // Plusieurs pistes finissent le même jour : la date ne s'écrit qu'une fois.
  const jours = [...new Set(actions.map((a) => a.echeance))];
  return (
    <section className="mb-6">
      <h2 className="mb-3 text-title font-medium text-ink">{ETAPES[etape]} <span className="text-body text-muted">({actions.length})</span></h2>
      <Card className="divide-y divide-line-soft">
        {jours.map((jour) => (
          <div key={jour ?? ""} className="grid sm:grid-cols-[10.5rem_1fr]">
            <div className="px-5 pt-4 sm:pb-4 sm:pr-0">
              <h3 className="text-body font-medium text-ink">{jour ? dateLongue(jour) : "Sans date"}</h3>
              {jour && <Delai jour={jour} />}
            </div>
            <ul className="min-w-0 p-1.5">
              {actions.filter((a) => a.echeance === jour).map((a) => (
                <li key={`${a.client}-${a.cle}`}>
                  <Link href={`/clients/${a.client}/pistes`} className="grid gap-x-6 gap-y-1 rounded-lg px-3.5 py-2.5 transition-colors duration-150 hover:bg-paper-2 sm:grid-cols-[1fr_11rem]">
                    <span className="min-w-0">
                      <span className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                        <span className="break-words text-body-lg font-medium text-ink">{a.nom}</span>
                        {a.etat === "retenue" && <span className="inline-flex items-center gap-1 rounded-md bg-accent-soft px-2 py-0.5 text-meta font-medium text-accent-ink"><Check aria-hidden size={13} />Retenue</span>}
                      </span>
                      <span className="mt-0.5 block text-body text-ink-2">{a.titre}</span>
                    </span>
                    <span className="sm:text-right">
                      <span className="text-body-lg font-medium tabular-nums text-ink sm:block">{enTete(a.chiffre)}</span>{" "}
                      <span className="text-meta text-muted sm:block">{a.legende}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </Card>
    </section>
  );
}

/** « Dans 12 jours ». Sous un mois, un fond de couleur le fait remarquer. */
function Delai({ jour }: { jour: string }) {
  const reste = joursAvant(jour);
  return <p className={`mt-1 w-fit text-meta ${reste <= 31 ? "rounded-md bg-warn-soft px-2 py-0.5 font-medium text-ink" : "text-muted"}`}>{dansCombien(reste)}</p>;
}

function Nouveaute({ nouveaute: n }: { nouveaute: AFaire["nouveautes"][number] }) {
  return (
    <li className="p-5">
      <p className="text-meta text-muted">{n.effet > new Date().toISOString().slice(0, 10) ? "À partir du" : "Depuis le"} {dateLongue(n.effet)}</p>
      <h3 className="mt-1 text-body-lg font-medium text-ink">{n.titre}</h3>
      <p className="mt-1 text-body text-ink-2">{n.detail}</p>
      <p className="mt-1 text-meta text-muted">Source : {n.source}</p>
      {n.clients.length === 0 ? <p className="mt-3 text-body text-muted">Aucun de vos clients n&apos;est concerné.</p> : (
        <details className="mt-3">
          <Pli className="text-body font-medium text-accent hover:text-accent-ink">{compte(n.clients.length, "client")} à revoir</Pli>
          <ul className="mt-2 space-y-1.5 text-body">
            {n.clients.map((c) => (
              <li key={c.client}><Link href={`/clients/${c.client}/pistes`} className="font-medium text-ink underline underline-offset-2">{c.nom}</Link><span className="block text-meta text-muted">{c.pistes.join(", ")}</span></li>
            ))}
          </ul>
        </details>
      )}
    </li>
  );
}

"use client";

import { FileDown } from "lucide-react";
import Link from "next/link";
import { Panne } from "@/components/Panne";
import { Feuille, Partie, useImpression } from "@/components/calculateur/Feuille";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { type Preparation, client as lireClient, preparation as lirePreparation } from "@/lib/api";
import { useChargement } from "@/lib/useChargement";
import { EnTeteClient } from "./EnTeteClient";
import { dateLongue } from "./Pistes";

/** Ce qu'il faut demander, et ce que le client doit apporter. */
export function EcranPreparation({ id }: { id: string }) {
  const { donnees, erreur, recharger } = useChargement(() => Promise.all([lireClient(id), lirePreparation(id)]), id);
  const impression = useImpression(id);
  if (erreur) return <Panne erreur={erreur} onReessayer={recharger} />;
  const [fiche, p] = donnees ?? [null, null];
  return (
    <>
      <EnTeteClient id={id} nom={fiche && `${fiche.prenom} ${fiche.nom}`} />
      {!p ? (
        <div role="status"><span className="sr-only">Chargement de la préparation</span><div className="h-96 animate-pulse rounded-xl bg-paper-3" /></div>
      ) : (
        <>
          <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
            <div className="min-w-0 flex-1 basis-72">
              <p className="text-body-lg text-ink-2">
                {p.connus === p.attendus ? "La fiche contient tout ce que l'outil attend." : `La fiche contient ${p.connus} des ${p.attendus} informations utiles pour ce client.`}
              </p>
              <div aria-hidden className="mt-2 h-1.5 max-w-sm overflow-hidden rounded-full bg-paper-3">
                <div className="h-full rounded-full bg-accent" style={{ width: `${(100 * p.connus) / p.attendus}%` }} />
              </div>
              {p.a_valider.length > 0 && (
                <p className="mt-3 text-body text-ink-2">
                  À valider d&apos;abord sur la <Link href={`/clients/${id}`} className="font-medium text-accent underline underline-offset-2 hover:text-accent-ink">fiche</Link> : {p.a_valider.join(", ")}.
                </p>
              )}
            </div>
            <Btn onClick={() => void impression.imprimer()} attente={impression.enCours}>
              {!impression.enCours && <FileDown aria-hidden size={16} />}
              Imprimer ou enregistrer en PDF
            </Btn>
          </div>
          {impression.echec && <p role="alert" className="mb-4 text-body text-danger">La feuille n&apos;a pas pu être préparée. {impression.echec}</p>}
          <div className="grid items-start gap-4 lg:grid-cols-[1.6fr_1fr]">
            <Card className="p-5 sm:p-6">
              <h2 className="text-title font-medium text-ink">Les questions à poser</h2>
              <Questions preparation={p} />
            </Card>
            <Card className="p-5 sm:p-6">
              <h2 className="text-title font-medium text-ink">Les documents à demander</h2>
              <Documents preparation={p} />
            </Card>
          </div>
          {impression.enTete && (
            <Feuille titre="Préparation du rendez-vous" enTete={impression.enTete} onFini={impression.finir} note="Feuille de travail du conseiller.">
              {p.pistes.length > 0 && (
                <Partie titre="Les sujets à ouvrir">
                  <ul className="space-y-1.5">
                    {p.pistes.map((x) => (
                      <li key={x.cle}><span className="font-medium text-ink">{x.titre}</span> : {x.chiffre} {x.legende}{x.echeance && `, avant le ${dateLongue(x.echeance)}`}.</li>
                    ))}
                  </ul>
                </Partie>
              )}
              <Partie titre="Les questions à poser"><Questions preparation={p} imprime /></Partie>
              <Partie titre="Les documents à demander"><Documents preparation={p} /></Partie>
            </Feuille>
          )}
        </>
      )}
    </>
  );
}

function Questions({ preparation, imprime = false }: { preparation: Preparation; imprime?: boolean }) {
  return preparation.questions.map(({ theme, questions }) => (
    <section key={theme} className="mt-5">
      <h3 className="text-body font-medium text-accent">{theme}</h3>
      <ul className="mt-1.5 divide-y divide-line-soft">
        {questions.map((q) => (
          <li key={q} className={`text-body-lg text-ink ${imprime ? "pb-6 pt-1.5" : "py-2"}`}>{q}</li>
        ))}
      </ul>
    </section>
  ));
}

function Documents({ preparation }: { preparation: Preparation }) {
  return (
    <ul className="mt-3 space-y-3">
      {preparation.documents.map((d) => (
        <li key={d.nom} className="flex gap-3">
          <span aria-hidden className="mt-0.5 size-4 shrink-0 rounded border border-line-field" />
          <span><span className="block text-body-lg font-medium text-ink">{d.nom}</span><span className="block text-body text-muted">{d.pourquoi}</span></span>
        </li>
      ))}
    </ul>
  );
}

"use client";

import { CalendarClock } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Panne } from "@/components/Panne";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { type Piste, client as lireClient, pistes as lirePistes } from "@/lib/api";
import { choisirClient } from "@/lib/client-choisi";
import { preparerDepart } from "@/lib/depart";
import { compte, enTete } from "@/lib/texte";
import { useChargement } from "@/lib/useChargement";
import { EnTeteClient } from "./EnTeteClient";

export const dateLongue = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString("fr-FR", { dateStyle: "long" });

/** Ce que la fiche laisse voir, du plus pressé au plus gros enjeu. */
export function EcranPistes({ id }: { id: string }) {
  const { donnees, erreur, recharger } = useChargement(() => Promise.all([lireClient(id), lirePistes(id)]), id);
  const router = useRouter();
  const [theme, setTheme] = useState<string | null>(null);
  if (erreur) return <Panne erreur={erreur} onReessayer={recharger} />;
  const [fiche, pistes] = donnees ?? [null, null];

  function ouvrir(p: Piste) {
    choisirClient(id);
    preparerDepart({ cle: p.calculateur, objet: p.objet, parametres: p.ajouts, lancer: p.lancable });
    router.push(`/calculateurs/${p.calculateur}`);
  }

  const themes = [...new Set(pistes?.map((p) => p.theme))];
  const visibles = pistes?.filter((p) => theme === null || p.theme === theme) ?? [];
  return (
    <>
      <EnTeteClient id={id} nom={fiche && `${fiche.prenom} ${fiche.nom}`} />
      {pistes === null ? (
        <div role="status" className="space-y-3">
          <span className="sr-only">Recherche des pistes</span>
          {[0, 1, 2, 3].map((i) => <div key={i} className="h-36 animate-pulse rounded-xl bg-paper-3" />)}
        </div>
      ) : pistes.length === 0 ? (
        <Card>
          <EmptyState titre="Aucune piste pour l'instant.">Plus la fiche est remplie, plus l&apos;outil a de quoi chercher : âge, famille, revenus et patrimoine.</EmptyState>
        </Card>
      ) : (
        <>
          <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
            <p className="max-w-[70ch] text-body-lg text-ink-2">
              {compte(pistes.length, "piste")} à étudier avec ce client. Ce sont des sujets de discussion : le conseil reste le vôtre.
            </p>
            {themes.length > 1 && (
              <div role="group" aria-label="Filtrer par thème" className="flex flex-wrap gap-1.5">
                {[null, ...themes].map((t) => (
                  <button
                    key={t ?? "tout"} type="button" aria-pressed={theme === t} onClick={() => setTheme(t)}
                    className={`min-h-8 cursor-pointer rounded-full border px-3 text-meta font-medium transition-colors ${theme === t ? "border-accent bg-accent-soft text-accent-ink" : "border-line bg-paper text-ink-2 hover:bg-paper-2"}`}
                  >
                    {t ?? "Toutes"}
                  </button>
                ))}
              </div>
            )}
          </div>
          <ol className="space-y-3">
            {visibles.map((p) => <UnePiste key={p.cle} piste={p} onOuvrir={() => ouvrir(p)} />)}
          </ol>
        </>
      )}
    </>
  );
}

function UnePiste({ piste: p, onOuvrir }: { piste: Piste; onOuvrir: () => void }) {
  return (
    <li>
      <Card className="grid gap-x-8 gap-y-4 p-5 sm:grid-cols-[13rem_1fr] sm:p-6">
        <div>
          <p className={`font-medium tabular-nums text-ink ${p.chiffre.length > 14 ? "text-title" : "text-title-lg"}`}>{enTete(p.chiffre)}</p>
          <p className="mt-1 text-meta text-muted">{p.legende}</p>
        </div>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-meta">
            <span className="font-medium text-accent">{p.theme}</span>
            {p.echeance && (
              <span className="inline-flex items-center gap-1.5 rounded-md bg-warn-soft px-2 py-0.5 font-medium text-ink">
                <CalendarClock aria-hidden size={13} />
                Avant le {dateLongue(p.echeance)}
              </span>
            )}
          </div>
          <h2 className="mt-1 text-title font-medium text-ink">{p.titre}</h2>
          <p className="mt-1.5 max-w-[75ch] text-body-lg text-ink-2">{p.constat}</p>
          <div className="mt-4 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
            <details className="min-w-0 flex-1 basis-72">
              <summary className="tap-32 w-fit cursor-pointer rounded-sm text-body font-medium text-ink-2 hover:text-ink">
                {p.suppose.length > 0 ? "Hypothèses et questions à poser" : "Questions à poser"}
              </summary>
              <div className="mt-3 grid gap-4 text-body text-ink-2 lg:grid-cols-2">
                {p.suppose.length > 0 && <Points titre="Le chiffre suppose" phrases={p.suppose} />}
                <Points titre="À demander" phrases={p.questions} />
              </div>
            </details>
            <Btn onClick={onOuvrir} aria-label={`${p.lancable ? "Ouvrir le calcul" : "Compléter le calcul"} : ${p.titre}`}>
              {p.lancable ? "Ouvrir le calcul" : "Compléter le calcul"}
            </Btn>
          </div>
        </div>
      </Card>
    </li>
  );
}

function Points({ titre, phrases }: { titre: string; phrases: string[] }) {
  return (
    <div>
      <p className="font-medium text-ink">{titre}</p>
      <ul className="mt-1 list-disc space-y-1 pl-4 marker:text-muted">{phrases.map((x) => <li key={x}>{x}</li>)}</ul>
    </div>
  );
}

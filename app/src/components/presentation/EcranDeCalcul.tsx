"use client";

import { useEffect, useMemo, useState } from "react";
import { Graphique } from "@/components/calculateur/Graphique";
import { Liste } from "@/components/calculateur/Resultat";
import { Btn } from "@/components/ui/Btn";
import { Curseur } from "@/components/ui/Curseur";
import type { Calculateur, Resultat, Scalaire } from "@/lib/api";
import { tenter } from "@/lib/etudes";
import { curseurs } from "@/lib/leviers";
import { enTete } from "@/lib/texte";

const PAUSE_MS = 120;

/** Un seul calcul, en grand : son chiffre, son graphique, et les réponses à faire varier devant le client. */
export function EcranDeCalcul({ calculateur, parametres, kpi, phrase, suppose = [] }: {
  calculateur: Calculateur;
  parametres: Record<string, Scalaire>;
  /** Le chiffre clé à montrer. Vide : le premier. */
  kpi?: string;
  phrase?: string;
  suppose?: string[];
}) {
  const [regles, setRegles] = useState<Record<string, number>>({});
  const [resultat, setResultat] = useState<Resultat | null>(null);
  const [depart, setDepart] = useState<Resultat | null>(null);
  const [motif, setMotif] = useState<string | null>(null);
  const leviers = useMemo(() => curseurs(calculateur, parametres, kpi), [calculateur, parametres, kpi]);
  const bouge = Object.keys(regles).length > 0;

  useEffect(() => {
    const arret = new AbortController();
    const minuterie = setTimeout(() => {
      void tenter(calculateur.cle, { ...parametres, ...regles }, arret.signal).then((etat) => {
        if (arret.signal.aborted) return;
        if ("panne" in etat) return setMotif(etat.panne);
        const { sortie } = etat;
        if ("refus" in sortie) return setMotif(sortie.refus);
        setMotif(null);
        setResultat(sortie);
        setDepart((d) => d ?? sortie);
      });
    }, bouge ? PAUSE_MS : 0);
    return () => { clearTimeout(minuterie); arret.abort(); };
  }, [calculateur, parametres, regles, bouge]);

  if (!resultat) {
    return motif ? <p role="alert" className="text-subhead text-ink-2">{motif}</p>
      : <div role="status" className="h-80 animate-pulse rounded-xl bg-paper-3"><span className="sr-only">Calcul en cours</span></div>;
  }
  const chiffre = (r: Resultat) => r.kpis.find((k) => k.libelle === kpi) ?? r.kpis[0];
  const principal = chiffre(resultat);
  const avant = bouge && depart ? chiffre(depart) : null;
  // Le graphique et les autres chiffres de la prévoyance parlent de l'arrêt de travail, pas du décès.
  const seul = kpi?.startsWith("Décès") ?? false;
  const graphique = seul ? undefined : resultat.graphiques[0];
  const autres = seul ? [] : resultat.kpis.filter((k) => k !== principal).slice(0, 3);
  const hypotheses = [...suppose, ...resultat.hypotheses, ...resultat.avertissements.filter((a) => !resultat.internes.includes(a))];
  return (
    <>
      <div className={`grid items-start gap-x-14 gap-y-10 ${leviers.length > 0 ? "lg:grid-cols-[1.5fr_1fr]" : ""}`}>
        <div className="min-w-0">
          {principal && (
            <div aria-live="polite">
              <p className="text-subhead text-muted">{principal.libelle}</p>
              <p className={`mt-1 font-medium tabular-nums text-ink ${principal.valeur.length > 16 ? "text-[2rem] leading-tight" : "text-[4rem] leading-none max-sm:text-[2.75rem]"}`}>{enTete(principal.valeur)}</p>
              <p className="mt-2 min-h-7 text-subhead text-ink-2">{avant ? (avant.valeur !== principal.valeur && `Au départ : ${avant.valeur}`) : phrase}</p>
            </div>
          )}
          {graphique && <EnGrand><Graphique {...graphique} /></EnGrand>}
          {autres.length > 0 && (
            <dl className={`mt-8 grid gap-x-8 gap-y-5 border-t border-line pt-6 ${autres.length === 3 ? "sm:grid-cols-3" : "sm:grid-cols-2"}`}>
              {autres.map((k) => (
                <div key={k.libelle} className="flex flex-col justify-between gap-1">
                  <dt className="text-body text-muted">{k.libelle}</dt>
                  <dd className={`font-medium tabular-nums text-ink ${graphique ? "text-subhead" : "text-title-lg"}`}>{enTete(k.valeur)}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
        {leviers.length > 0 && (
          <div className="rounded-xl bg-paper-2 p-6">
            <div className="mb-5 flex min-h-9 items-center justify-between gap-3">
              <h2 className="text-title font-medium text-ink">Et si…</h2>
              {bouge && <Btn variante="ghost" onClick={() => setRegles({})}>Remettre</Btn>}
            </div>
            <div className="space-y-7">
              {leviers.map((l) => (
                <Curseur key={l.cle} {...l} grand valeur={regles[l.cle] ?? Number(parametres[l.cle] ?? 0)} onChange={(v) => setRegles((r) => ({ ...r, [l.cle]: v }))} />
              ))}
            </div>
            {motif && <p role="alert" className="mt-5 text-body text-danger">{motif}</p>}
          </div>
        )}
      </div>
      <Precisions phrases={hypotheses} />
    </>
  );
}

/** Un graphique lu à deux mètres : le même dessin, un quart plus grand. */
export function EnGrand({ children }: { children: React.ReactNode }) {
  return <div className="mt-6 sm:[zoom:1.25]">{children}</div>;
}

/** Les hypothèses restent à portée, sans occuper l'écran. */
export function Precisions({ phrases }: { phrases: string[] }) {
  if (phrases.length === 0) return null;
  return (
    <details className="mt-8">
      <summary className="tap-32 w-fit cursor-pointer rounded-sm text-body text-muted hover:text-ink">Hypothèses de calcul</summary>
      <div className="mt-3 max-w-[90ch]"><Liste phrases={phrases} /></div>
    </details>
  );
}

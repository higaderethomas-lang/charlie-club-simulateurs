"use client";

import { ArrowUp, Plus, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Card } from "@/components/ui/Card";
import { choixDuDetail } from "@/lib/api";
import { motifDe } from "@/lib/texte";
import { useAncre } from "./useAncre";
import type { useFiche } from "./useFiche";

/** Ce que veut le client, du plus au moins important. Les pistes se rangent d'après cet ordre. */
export function Objectifs({ choisis, changer }: { choisis: string[]; changer: ReturnType<typeof useFiche>["changer"] }) {
  const [noms, setNoms] = useState<Record<string, string> | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  useEffect(() => { choixDuDetail().then((c) => setNoms(c.objectifs), (e) => setErreur(motifDe(e))); }, []);
  useAncre(noms !== null);
  if (!noms) return erreur ? <p role="alert" className="text-body text-danger">Les objectifs n&apos;ont pas pu être lus. {erreur}</p> : null;

  const enregistrer = (faire: (avant: string[]) => string[]) => {
    setErreur(null);
    changer({ objectifs: (f) => ({ ...f, objectifs: faire(f.objectifs ?? []) }) }).catch((e) => setErreur(`Non enregistré : ${motifDe(e)}`));
  };
  const restants = Object.keys(noms).filter((o) => !choisis.includes(o));
  return (
    <Card className="p-5">
      <h2 id="fiche-objectifs" tabIndex={-1} className="text-body-lg font-semibold text-ink">Les objectifs du client</h2>
      <p className="mt-1 text-body text-ink-2">Le premier est le plus important. Les pistes se rangent d&apos;après cet ordre.</p>
      {choisis.length > 0 && (
        <ol className="mt-4 space-y-1.5">
          {choisis.map((o, i) => (
            <li key={o} className="flex items-center gap-3 rounded-lg bg-accent-tint px-3 py-1.5">
              <span className="w-4 text-body-lg font-medium tabular-nums text-accent">{i + 1}</span>
              <span className="flex-1 text-body-lg text-ink">{noms[o]}</span>
              {i > 0 && (
                <button type="button" aria-label={`Monter : ${noms[o]}`} className="grid size-8 cursor-pointer place-items-center rounded-md text-muted transition-colors duration-150 hover:bg-paper hover:text-ink"
                  onClick={() => enregistrer((a) => { const s = a.filter((x) => x !== o); s.splice(Math.max(0, a.indexOf(o) - 1), 0, o); return s; })}>
                  <ArrowUp aria-hidden size={15} />
                </button>
              )}
              <button type="button" aria-label={`Retirer : ${noms[o]}`} className="grid size-8 cursor-pointer place-items-center rounded-md text-muted transition-colors duration-150 hover:bg-paper hover:text-ink"
                onClick={() => enregistrer((a) => a.filter((x) => x !== o))}>
                <X aria-hidden size={15} />
              </button>
            </li>
          ))}
        </ol>
      )}
      {restants.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-1.5">
          {restants.map((o) => (
            <button key={o} type="button" onClick={() => enregistrer((a) => (a.includes(o) ? a : [...a, o]))}
              className="inline-flex min-h-8 cursor-pointer items-center gap-1.5 rounded-full border border-line bg-paper px-3 text-body text-ink-2 hover:bg-paper-2">
              <Plus aria-hidden size={13} />{noms[o]}
            </button>
          ))}
        </div>
      )}
      {erreur && <p role="alert" className="mt-3 text-body text-danger">{erreur}</p>}
    </Card>
  );
}

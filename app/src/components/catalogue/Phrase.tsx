"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { type Calculateur, type Compris, comprendre } from "@/lib/api";
import { preparerDepart } from "@/lib/depart";
import { ecrireReponse } from "@/lib/synthese";

const PAUSE_MS = 250;

/** Ce que la phrase désigne, ou `null`. Un mot seul est une recherche, pas une phrase. */
export function usePhrase(texte: string): Compris | null {
  const [lu, setLu] = useState<{ phrase: string; compris: Compris } | null>(null);
  const phrase = texte.trim();
  const lisible = phrase.length >= 8 && /\s/.test(phrase);

  useEffect(() => {
    if (!lisible) return;
    const arret = new AbortController();
    const minuterie = setTimeout(() => {
      // Sans réponse, la recherche par mots suffit : rien à signaler.
      comprendre(phrase, arret.signal).then((compris) => setLu({ phrase, compris }), () => {});
    }, PAUSE_MS);
    return () => { clearTimeout(minuterie); arret.abort(); };
  }, [phrase, lisible]);

  // Pendant la frappe, la dernière lecture reste à l'écran : elle ne clignote pas.
  return lisible && lu && (lu.compris.calculateur || lu.compris.candidats.length > 0) ? lu.compris : null;
}

export function useOuvrirPhrase() {
  const router = useRouter();
  return ({ calculateur, parametres, lancable }: Pick<Compris, "calculateur" | "parametres" | "lancable">) => {
    if (!calculateur) return;
    preparerDepart({ cle: calculateur, parametres, lancer: lancable });
    router.push(`/calculateurs/${calculateur}`);
  };
}

/** Le calcul reconnu, avec ses réponses à relire avant de l'ouvrir. */
export function PhraseComprise({ compris, calculateurs }: { compris: Compris; calculateurs: Calculateur[] }) {
  const lectures = (compris.calculateur ? [compris] : compris.candidats).flatMap((lecture) => {
    const calculateur = calculateurs.find((c) => c.cle === lecture.calculateur);
    return calculateur ? [{ lecture, calculateur }] : [];
  });
  return (
    <div aria-live="polite" className="mt-3 space-y-2">
      {lectures.length > 1 && <p className="text-body text-ink-2">Plusieurs calculateurs peuvent répondre :</p>}
      {lectures.map((l) => <Lecture key={l.calculateur.cle} {...l} seule={lectures.length === 1} />)}
    </div>
  );
}

function Lecture({ lecture, calculateur, seule }: { lecture: Compris; calculateur: Calculateur; seule: boolean }) {
  const ouvrir = useOuvrirPhrase();
  const lus = calculateur.champs.filter((c) => c.cle in lecture.parametres);
  const manquants = calculateur.champs.filter((c) => lecture.manquants.includes(c.cle));
  return (
    <Card className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-5 py-4">
      <div className="min-w-0 flex-1 basis-72">
        <p className="text-body-lg font-medium text-ink">{calculateur.nom}</p>
        {lus.length > 0 && (
          <ul className="mt-1 text-body text-ink-2">
            {lus.map((c) => <li key={c.cle}>{`${c.libelle} : ${ecrireReponse(c, lecture.parametres[c.cle])}`}</li>)}
          </ul>
        )}
        {lecture.remarque && <p className="mt-1 text-meta text-muted">{lecture.remarque}</p>}
        {manquants.length > 0 && <p className="mt-1 text-meta text-muted">À compléter : {manquants.map((c) => c.libelle).join(", ")}</p>}
      </div>
      <Btn variante={seule ? "primary" : "outline"} onClick={() => ouvrir(lecture)}>{lecture.lancable ? "Calculer" : "Compléter"}</Btn>
    </Card>
  );
}

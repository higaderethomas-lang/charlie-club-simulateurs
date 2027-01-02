"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { type Examen, type FicheV1, type Reglages, type Suivi, client as lireClient, examen as lireExamen, reglages, suivrePiste } from "@/lib/api";
import { sansCoupure } from "@/lib/format";
import { decision } from "@/lib/pistes";
import { motifDe } from "@/lib/texte";

/** Les pistes d'un client, et la seule façon d'en changer le suivi. L'écran ne se vide pas entre deux décisions. */
export function useExamen(id: string) {
  const [lu, setLu] = useState<{ fiche: FicheV1; examen: Examen } | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);
  const [motif, setMotif] = useState<string | null>(null);
  const [avecIa, setAvecIa] = useState(false);
  const [version, setVersion] = useState(0);
  const file = useRef<Promise<boolean>>(Promise.resolve(true));

  const recharger = useCallback(() => {
    setErreur(null);
    Promise.all([lireClient(id), lireExamen(id)]).then(([fiche, examen]) => setLu({ fiche, examen: sansCoupure(examen) }), setErreur);
  }, [id]);
  useEffect(recharger, [recharger]);
  useEffect(() => { reglages().then((r: Reglages) => setAvecIa(r.cle_posee), () => setAvecIa(false)); }, []);

  /** Une décision après l'autre : la suivante part de la fiche que la précédente a rendue. Rend `false` si rien n'a été enregistré. */
  const suivre = useCallback((piste: string, change: Partial<Suivi>) => {
    file.current = file.current.then(async () => {
      setMotif(null);
      try {
        const avant = await lireClient(id);
        const fiche = await suivrePiste(id, piste, decision(avant.suivi?.[piste], change));
        setLu({ fiche, examen: sansCoupure(await lireExamen(id)) });
        setVersion((n) => n + 1);
        return true;
      } catch (e) {
        setMotif(`La décision n'a pas été enregistrée. ${motifDe(e)}`);
        return false;
      }
    });
    return file.current;
  }, [id]);

  return { fiche: lu?.fiche ?? null, examen: lu?.examen ?? null, erreur, motif, avecIa, version, recharger, suivre };
}

export type Suivre = ReturnType<typeof useExamen>["suivre"];

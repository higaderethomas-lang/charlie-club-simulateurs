"use client";

import { useEffect, useRef, useState } from "react";
import { type Frise, type GenreDeVie, type Graphique, frise as lireFrise } from "@/lib/api";
import { espacesVisibles } from "@/lib/format";
import { motifDe } from "@/lib/texte";

/** Le temps d'un geste sur un curseur, avant de recalculer. */
const PAUSE_MS = 120;

/** La frise du client et ses curseurs. La première réponse reste la référence à laquelle on compare. */
export function useFrise(id: string) {
  const [hypotheses, setHypotheses] = useState<Record<string, number>>({});
  const [reference, setReference] = useState<Frise | null>(null);
  const [frise, setFrise] = useState<Frise | null>(null);
  const [refus, setRefus] = useState<string | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);
  const [essai, setEssai] = useState(0);
  const depart = useRef<Frise | null>(null);

  useEffect(() => {
    const arret = new AbortController();
    const minuterie = setTimeout(() => {
      lireFrise(id, hypotheses, arret.signal).then((lue) => {
        if (arret.signal.aborted) return;
        setErreur(null);
        if ("refus" in lue) return setRefus(lue.refus);
        const nette = espacesVisibles(lue);
        setRefus(null);
        if (!depart.current) { depart.current = nette; setReference(nette); }
        setFrise(nette);
      }, (e: unknown) => { if (!arret.signal.aborted) setErreur(e); });
    }, depart.current ? PAUSE_MS : 0);
    return () => { clearTimeout(minuterie); arret.abort(); };
  }, [id, hypotheses, essai]);

  return {
    frise, reference, refus, erreur, hypotheses,
    motif: erreur ? motifDe(erreur) : null,
    bouge: Object.keys(hypotheses).length > 0,
    regler: (cle: string, valeur: number) => setHypotheses((h) => ({ ...h, [cle]: valeur })),
    remettre: () => setHypotheses({}),
    recharger: () => setEssai((n) => n + 1),
  };
}

/** Un repère sous la courbe, avec le numéro qui le relie à la liste. */
export interface RepereDeDate { rang: number; numero: number; libelle: string }

const SUR_LA_COURBE: GenreDeVie[] = ["retraite", "credit", "famille"];

/** Les grandes dates, numérotées. Les seuils fiscaux restent dans la liste : ils encombreraient la courbe. */
export const evenementsNumerotes = (frise: Frise) => {
  let numero = 0;
  return frise.evenements.map((e) => ({ ...e, numero: SUR_LA_COURBE.includes(e.genre) ? ++numero : null }));
};

export const reperesDeLaFrise = (frise: Frise): RepereDeDate[] =>
  evenementsNumerotes(frise).flatMap((e) =>
    e.numero === null ? [] : [{ numero: e.numero, libelle: e.titre, rang: frise.annees.indexOf(Number(e.date.slice(0, 4))) }]);

/** Le patrimoine net et l'épargne. Dès qu'un curseur bouge, la courbe de départ reste en pointillés. */
export function courbe(frise: Frise, reference: Frise | null, bouge: boolean): Graphique {
  return {
    titre: "Le patrimoine net du foyer, année par année", nature: "courbe", unite: "eur", lecture: "", repere: null, repere_libelle: "",
    abscisses: frise.annees.map((a, i) => `${a} (${frise.ages[i]} ans)`),
    series: [
      { libelle: "Patrimoine net", valeurs: frise.net },
      { libelle: "Dont épargne", valeurs: frise.epargne },
      ...(bouge && reference ? [{ libelle: "Patrimoine net au départ", valeurs: reference.net }] : []),
    ],
  };
}

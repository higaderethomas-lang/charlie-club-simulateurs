"use client";

import { useEffect, useRef, useState } from "react";
import { Btn } from "@/components/ui/Btn";
import { motifDe } from "@/lib/texte";

interface Props {
  /** Le bouton de départ, et son nom complet s'il est répété dans la page. */
  libelle: string;
  nom?: string;
  /** La question, avec ce qui sera perdu. */
  question: string;
  /** Le bouton qui supprime pour de bon. */
  confirmer: string;
  onConfirmer: () => Promise<unknown>;
}

/** Une suppression en deux temps, dans la page. Un échec se dit sur place. */
export function Confirmation({ libelle, nom, question, confirmer, onConfirmer }: Props) {
  const [ouverte, setOuverte] = useState(false);
  const [enCours, setEnCours] = useState(false);
  const [echec, setEchec] = useState<string | null>(null);
  const depart = useRef<HTMLSpanElement>(null);
  const annuler = useRef<HTMLSpanElement>(null);
  const dejaOuverte = useRef(false);

  // Le curseur suit : sur « Annuler » à l'ouverture, sur le bouton de départ à la fermeture.
  useEffect(() => {
    if (ouverte) annuler.current?.querySelector("button")?.focus();
    else if (dejaOuverte.current) depart.current?.querySelector("button")?.focus();
    dejaOuverte.current = ouverte;
  }, [ouverte]);

  async function lancer() {
    setEnCours(true);
    setEchec(null);
    try {
      await onConfirmer();
      setOuverte(false);
    } catch (e) {
      setEchec(motifDe(e));
    }
    setEnCours(false);
  }

  if (!ouverte) {
    return <span ref={depart}><Btn aria-label={nom} onClick={() => setOuverte(true)}>{libelle}</Btn></span>;
  }
  return (
    <div role="group" aria-label={question} className="w-full rounded-lg border border-danger p-4">
      <p className="text-body-lg text-ink">{question}</p>
      {echec && <p role="alert" className="mt-2 text-body text-danger">{echec}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        <Btn className="!text-danger" attente={enCours} disabled={enCours} onClick={() => void lancer()}>{confirmer}</Btn>
        <span ref={annuler}><Btn variante="ghost" onClick={() => setOuverte(false)}>Annuler</Btn></span>
      </div>
    </div>
  );
}

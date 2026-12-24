"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { client as lireClient, reglages } from "@/lib/api";
import { motifDe } from "@/lib/texte";

interface EnTete {
  cabinet: string;
  /** Vide sans client choisi. */
  personne: string;
}

/** Lit l'en-tête, puis imprime. La feuille disparaît quand la fenêtre d'impression se ferme. */
export function useImpression(client: string | null) {
  const [enCours, setEnCours] = useState(false);
  const [echec, setEchec] = useState<string | null>(null);
  const [enTete, setEnTete] = useState<EnTete | null>(null);

  async function imprimer() {
    if (enCours) return;
    setEnCours(true);
    setEchec(null);
    try {
      const [{ cabinet }, fiche] = await Promise.all([reglages(), client ? lireClient(client) : null]);
      setEnTete({ cabinet, personne: fiche ? `${fiche.prenom} ${fiche.nom}` : "" });
    } catch (e) {
      setEchec(motifDe(e));
    }
    setEnCours(false);
  }

  return { enCours, echec, enTete, imprimer, finir: () => setEnTete(null) };
}

/** Les signes « : », « / » et « \ » sont interdits dans un nom de fichier. */
export const nomDeFichier = (nom: string) => nom.replace(/\s*[:/\\]\s*/g, " ");

/** Une page A4 cachée à l'écran. Elle ouvre la fenêtre d'impression, qui sait l'enregistrer en PDF. */
export function Feuille({ titre, enTete: { cabinet, personne }, onFini, note, garde, children }: {
  titre: string;
  /** La dernière ligne. Par défaut, celle d'un document remis au client. */
  note?: string;
  /** Une première page entière, à la place de l'en-tête : un dossier. */
  garde?: React.ReactNode;
  enTete: EnTete;
  onFini: () => void;
  children: React.ReactNode;
}) {
  const fini = useRef(onFini);
  fini.current = onFini;

  useEffect(() => {
    // Le navigateur propose le titre de la page comme nom de fichier.
    const avant = document.title;
    document.title = ["Synthèse", nomDeFichier(titre), personne].filter(Boolean).join(" - ");
    const finir = () => fini.current();
    window.addEventListener("afterprint", finir);
    window.print();
    return () => {
      window.removeEventListener("afterprint", finir);
      document.title = avant;
    };
  }, [titre, personne]);

  return createPortal(
    <div data-synthese="" className="hidden space-y-6 text-body text-ink-2 print:block">
      {garde ? (
        <section className="flex min-h-[250mm] flex-col break-after-page">
          {cabinet && <p className="border-b border-line pb-3 text-subhead font-semibold text-accent">{cabinet}</p>}
          <div className="mt-[45mm]">
            <h1 className="text-[2.25rem] font-medium leading-tight text-ink">{titre}</h1>
            {personne && <p className="mt-3 text-title">Préparé pour {personne}</p>}
            <p className="mt-1 text-body-lg text-muted">{new Date().toLocaleDateString("fr-FR", { dateStyle: "long" })}</p>
          </div>
          <div className="mt-auto pb-4">{garde}</div>
        </section>
      ) : (
        <header>
          <div className="flex items-baseline justify-between gap-6 border-b border-line pb-3">
            <p className="text-body-lg font-semibold text-accent">{cabinet}</p>
            <p className="shrink-0 text-meta text-muted">{new Date().toLocaleDateString("fr-FR", { dateStyle: "long" })}</p>
          </div>
          <h1 className="mt-5 text-title-lg text-ink">{titre}</h1>
          {personne && <p className="mt-1 text-body-lg">Préparé pour {personne}</p>}
        </header>
      )}
      {children}
      <p className="border-t border-line pt-3 text-meta text-muted">
        {note ?? "Document indicatif, calculé à partir des données retenues et des règles publiques. Il ne remplace pas une étude personnalisée."}
      </p>
    </div>,
    document.body,
  );
}

export function Partie({ titre, children }: { titre: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="mb-2 text-body-lg font-medium text-ink">{titre}</h2>
      {children}
    </section>
  );
}

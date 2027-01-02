"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Panne } from "@/components/Panne";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { Pli } from "@/components/ui/Pli";
import { CHAMP, contour } from "@/components/ui/champs";
import { type DocumentLu, ErreurApi, type Fournisseur, type Reglages, reglages } from "@/lib/api";
import { NOMS_DES_IA } from "@/lib/fournisseurs";
import { compte, enTete, motifDe } from "@/lib/texte";
import { Detail } from "./Detail";

const TAILLE_MAX = 20 * 1024 * 1024;

type Etat =
  | { etape: "attente" | "lecture" }
  | { etape: "lu"; lecture: DocumentLu["lecture"] }
  | { etape: "echec"; motif: string; cle: boolean };

interface Envoi {
  rang: number;
  fichier: File;
  /** L'IA que l'écran nommait au moment du dépôt. */
  annoncee: Fournisseur;
  etat: Etat;
}

/** Ce que l'API refuserait de toute façon : inutile de lui envoyer. */
function refusLocal(fichier: File): string | null {
  if (!/\.(pdf|txt)$/i.test(fichier.name)) return "Format non pris en charge : déposez un PDF ou un fichier .txt.";
  if (fichier.size > TAILLE_MAX) return "Document trop lourd : 20 Mo au plus.";
  return null;
}

export function Depot({ libelles, onDeposer }: {
  /** Le libellé de chaque champ, pour nommer les valeurs écartées. */
  libelles: Map<string, string>;
  onDeposer: (fichier: File, annoncee: Fournisseur) => Promise<DocumentLu["lecture"]>;
}) {
  const [choix, setChoix] = useState<Reglages | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);
  const [envois, setEnvois] = useState<Envoi[]>([]);
  const [survol, setSurvol] = useState(false);
  const entree = useRef<HTMLInputElement>(null);
  const file = useRef<Envoi[]>([]);
  const occupe = useRef(false);
  const rang = useRef(0);

  const charger = useCallback(() => {
    setErreur(null);
    reglages().then(setChoix, setErreur);
  }, []);
  useEffect(charger, [charger]);
  // Page quittée : les documents en attente ne partent plus. Celui qui est en lecture se termine.
  useEffect(() => () => { file.current = []; }, []);

  const marquer = (rangVise: number, etat: Etat) =>
    setEnvois((liste) => liste.map((e) => (e.rang === rangVise ? { ...e, etat } : e)));

  /** Lit les documents un par un, dans l'ordre du dépôt. */
  async function vider() {
    if (occupe.current) return;
    occupe.current = true;
    for (let envoi = file.current.shift(); envoi; envoi = file.current.shift()) {
      marquer(envoi.rang, { etape: "lecture" });
      try {
        marquer(envoi.rang, { etape: "lu", lecture: await onDeposer(envoi.fichier, envoi.annoncee) });
      } catch (e) {
        const cle = e instanceof ErreurApi && e.status === 409;
        const echec: Etat = { etape: "echec", motif: motifDe(e), cle };
        marquer(envoi.rang, echec);
        if (cle) {
          // Les suivants échoueraient pour la même raison.
          file.current.splice(0).forEach((suivant) => marquer(suivant.rang, echec));
          charger();
        }
      }
    }
    occupe.current = false;
  }

  function ajouter(fichiers: File[], annoncee: Fournisseur) {
    const nouveaux = fichiers.map((fichier): Envoi => {
      const motif = refusLocal(fichier);
      return { rang: rang.current++, fichier, annoncee, etat: motif ? { etape: "echec", motif, cle: false } : { etape: "attente" } };
    });
    setEnvois((liste) => [...liste, ...nouveaux]);
    file.current.push(...nouveaux.filter((e) => e.etat.etape === "attente"));
    void vider();
  }

  if (erreur) return <Panne erreur={erreur} onReessayer={charger} />;
  if (!choix) {
    return <div role="status" className="h-40 animate-pulse rounded-xl bg-paper-3"><span className="sr-only">Chargement du dépôt</span></div>;
  }
  const ia = NOMS_DES_IA[choix.fournisseur];
  const enCours = envois.some((e) => e.etat.etape === "lecture");
  return (
    <Card className="p-5">
      <h2 className="text-body-lg font-semibold text-ink">Documents</h2>
      {choix.cle_posee ? (
        <>
          <p className="mt-1.5 max-w-[80ch] text-body text-ink-2">
            Le texte du document est envoyé à {ia}, avec votre propre clé, pour y chercher les valeurs de la fiche.
            Cet outil ne garde pas le document, seulement de courts extraits, jusqu&apos;à votre décision.
          </p>
          <div
            data-testid="zone-de-depot"
            onDragOver={(e) => { e.preventDefault(); setSurvol(true); }}
            onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setSurvol(false); }}
            onDrop={(e) => { e.preventDefault(); setSurvol(false); ajouter([...e.dataTransfer.files], choix.fournisseur); }}
            className={`mt-4 flex flex-col items-center gap-2 rounded-lg border border-dashed px-4 py-6 text-center ${survol ? "border-accent bg-accent-tint" : "border-line-field"}`}
          >
            <Btn onClick={() => entree.current?.click()}>Déposer un document</Btn>
            <p className="text-meta text-muted">PDF avec du texte, ou .txt. Vous pouvez aussi glisser les fichiers ici.</p>
            <input
              ref={entree}
              type="file"
              multiple
              hidden
              accept=".pdf,.txt"
              aria-label="Documents à déposer"
              // Vidé après chaque choix : le même fichier peut être déposé de nouveau.
              onChange={(e) => { ajouter([...(e.target.files ?? [])], choix.fournisseur); e.target.value = ""; }}
            />
          </div>
          <Notes onLire={(texte) => ajouter([new File([texte], "notes-de-rendez-vous.txt", { type: "text/plain" })], choix.fournisseur)} />
        </>
      ) : (
        <p className="mt-1.5 text-body text-ink-2">
          Pour lire un document, il faut une clé {ia}.{" "}
          <Link href="/reglages" className="font-medium text-accent underline underline-offset-2 hover:text-accent-ink">Ajouter la clé dans Réglages</Link>
        </p>
      )}
      <div aria-live="polite">
        {enCours && (
          <p className="mt-4 text-body text-ink-2">
            La lecture peut prendre une à deux minutes par document. Restez sur cette page, vous pouvez continuer à remplir la fiche.
          </p>
        )}
        {envois.length > 0 && (
          <ul className="mt-4 divide-y divide-line-soft border-t border-line-soft">
            {envois.map((e) => <LigneEnvoi key={e.rang} envoi={e} libelles={libelles} />)}
          </ul>
        )}
      </div>
    </Card>
  );
}

/** Les notes d'un rendez-vous se lisent comme un document : chaque valeur trouvée reste à valider. */
function Notes({ onLire }: { onLire: (texte: string) => void }) {
  const [texte, setTexte] = useState("");
  return (
    <details className="mt-4">
      <Pli className="text-body font-medium text-ink-2">Coller des notes de rendez-vous</Pli>
      <label htmlFor="notes" className="mt-3 block text-body text-ink-2">Vos notes, telles quelles. L&apos;IA y cherche les valeurs de la fiche, et vous les validez ensuite.</label>
      <textarea
        id="notes" rows={5} value={texte} onChange={(e) => setTexte(e.target.value)}
        className={`${CHAMP} ${contour(false)} mt-2 h-auto py-2`}
      />
      <Btn className="mt-2 disabled:opacity-40" disabled={texte.trim().length < 10} onClick={() => { onLire(texte); setTexte(""); }}>Lire ces notes</Btn>
    </details>
  );
}

function LigneEnvoi({ envoi: { fichier, etat }, libelles }: { envoi: Envoi; libelles: Map<string, string> }) {
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="min-w-0 break-all text-body font-medium text-ink">{fichier.name}</span>
        {etat.etape === "attente" && <span className="text-body text-muted">En attente</span>}
        {etat.etape === "lecture" && (
          <span className="flex items-center gap-2 text-body text-ink-2">
            <span aria-hidden className="size-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" />
            Lecture en cours
          </span>
        )}
        {etat.etape === "lu" && <span className="text-body text-ink-2">{bilan(etat.lecture)}</span>}
      </div>
      {etat.etape === "echec" && (
        <p className="mt-1 text-body text-danger">
          {etat.motif}{" "}
          {etat.cle && <Link href="/reglages" className="font-medium underline underline-offset-2">Ouvrir Réglages</Link>}
        </p>
      )}
      {etat.etape === "lu" && <Ecartees lecture={etat.lecture} libelles={libelles} />}
    </li>
  );
}

function bilan({ valeurs }: DocumentLu["lecture"]): string {
  const lues = Object.keys(valeurs).length;
  return lues === 0 ? "Aucune valeur trouvée" : `${compte(lues, "valeur")} ${lues > 1 ? "trouvées" : "trouvée"}`;
}

function Ecartees({ lecture: { ecartees, avertissements }, libelles }: { lecture: DocumentLu["lecture"]; libelles: Map<string, string> }) {
  return (
    <>
      {avertissements.map((a) => <p key={a} className="mt-1 text-body text-ink-2">{motifDe(new Error(a))}</p>)}
      {ecartees.length > 0 && (
        <Detail className="mt-1.5 text-body" titre={`les valeurs écartées (${ecartees.length})`}>
          <ul className="mt-2 space-y-2 text-body text-ink-2">
            {ecartees.map((e, i) => (
              <li key={i} className="break-words">
                <span className="text-ink">{libelles.get(e.cle) ?? e.libelle} : {e.valeur}</span>
                <span className="block text-meta text-muted">{enTete(e.motif)}</span>
              </li>
            ))}
          </ul>
        </Detail>
      )}
    </>
  );
}

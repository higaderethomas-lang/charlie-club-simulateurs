"use client";

import { ArrowLeft, Check, ExternalLink } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Panne } from "@/components/Panne";
import { useCatalogue } from "@/components/catalogue/FournisseurCatalogue";
import { Card } from "@/components/ui/Card";
import { type ExempleVerifie, verifications } from "@/lib/api";
import { choisirClient } from "@/lib/client-choisi";
import { preparerDepart } from "@/lib/depart";
import { espacesVisibles } from "@/lib/format";
import { compte } from "@/lib/texte";

const LIEN = "tap-32 inline-flex cursor-pointer items-center gap-1 rounded-sm text-meta font-medium text-accent hover:text-accent-ink";
const juste = (e: ExempleVerifie) => e.chiffres.every((c) => c.accord);

/** Les exemples chiffrés de sources publiques, refaits à l'ouverture de la page. */
export function EcranVerifications() {
  const { calculateurs } = useCatalogue();
  const [exemples, setExemples] = useState<ExempleVerifie[] | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);
  const charger = useCallback(() => {
    setErreur(null);
    verifications().then((e) => setExemples(espacesVisibles(e)), setErreur);
  }, []);
  useEffect(charger, [charger]);

  const ecarts = exemples?.filter((e) => !juste(e)).length ?? 0;
  const parCalculateur = (calculateurs ?? []).flatMap((c) => {
    const liste = exemples?.filter((e) => e.calculateur === c.cle) ?? [];
    return liste.length > 0 ? [{ calculateur: c, liste }] : [];
  });
  return (
    <>
      <Link href="/" className="tap-32 mb-4 inline-flex items-center gap-1.5 rounded-sm text-body text-muted hover:text-ink">
        <ArrowLeft aria-hidden size={15} />
        Calculateurs
      </Link>
      <h1 className="text-display text-ink">Vérifications</h1>
      <p className="mt-2 max-w-[75ch] text-body-lg text-ink-2">
        L&apos;administration, les notaires et les banques publient des exemples chiffrés. L&apos;outil les refait à chaque ouverture de cette page et compare.
      </p>
      {erreur ? <div className="mt-8"><Panne erreur={erreur} onReessayer={charger} /></div> : !exemples || !calculateurs ? (
        <div role="status" className="mt-8 space-y-4">
          <span className="sr-only">Vérification en cours</span>
          {[0, 1, 2].map((i) => <div key={i} className="h-40 animate-pulse rounded-xl bg-paper-3" />)}
        </div>
      ) : (
        <>
          <p className="mt-6 flex items-center gap-2 text-title font-medium text-ink">
            <Check aria-hidden size={20} className="text-accent" />
            {exemples.length - ecarts} exemples sur {exemples.length} donnent le chiffre publié
          </p>
          {ecarts > 0 && <p className="mt-1 text-body text-muted">{compte(ecarts, "écart")} : la raison est écrite sous l&apos;exemple.</p>}
          <div className="mt-8 space-y-8">
            {parCalculateur.map(({ calculateur, liste }) => (
              <section key={calculateur.cle} aria-labelledby={`verif-${calculateur.cle}`}>
                <h2 id={`verif-${calculateur.cle}`} className="mb-3 text-body-lg font-semibold text-ink">{calculateur.nom}</h2>
                <Card className="divide-y divide-line-soft">
                  {liste.map((e) => <Exemple key={e.titre} exemple={e} />)}
                </Card>
              </section>
            ))}
          </div>
        </>
      )}
    </>
  );
}

function Exemple({ exemple: e }: { exemple: ExempleVerifie }) {
  const router = useRouter();

  function ouvrir() {
    // La fiche d'un client compléterait l'exemple avec ses propres chiffres.
    choisirClient(null);
    preparerDepart({ cle: e.calculateur, parametres: e.parametres, lancer: true });
    router.push(`/calculateurs/${e.calculateur}`);
  }

  return (
    <article className="grid gap-x-10 gap-y-3 px-5 py-4 md:grid-cols-2">
      <div>
        <h3 className="text-body-lg font-medium text-ink">{e.titre}</h3>
        <p className="mt-1 text-body text-ink-2">{e.enonce}</p>
        <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2">
          <a href={e.url} target="_blank" rel="noreferrer" className="tap-32 text-meta font-medium text-accent hover:text-accent-ink">{e.source}<ExternalLink aria-hidden size={12} className="ml-1 inline" /></a>
          <button type="button" onClick={ouvrir} aria-label={`Ouvrir ce calcul : ${e.titre}`} className={LIEN}>Ouvrir ce calcul</button>
        </div>
      </div>
      <div>
        <table className="w-full text-body">
          <thead>
            <tr className="text-meta text-muted">
              <th scope="col" className="pb-1 text-left font-medium">Chiffre</th>
              <th scope="col" className="w-24 pb-1 pl-3 text-right font-medium">Publié</th>
              <th scope="col" className="w-24 pb-1 pl-3 text-right font-medium">Calculé ici</th>
              <th scope="col" className="w-7"><span className="sr-only">Accord</span></th>
            </tr>
          </thead>
          <tbody>
            {e.chiffres.map((c) => (
              <tr key={c.libelle} className="border-t border-line-soft">
                <th scope="row" className="py-1.5 text-left font-normal text-ink-2">{c.libelle}</th>
                <td className="whitespace-nowrap py-1.5 pl-3 text-right text-ink tabular-nums">{c.publie}</td>
                <td className="whitespace-nowrap py-1.5 pl-3 text-right font-medium text-ink tabular-nums">{c.obtenu}</td>
                <td className="py-1.5 pl-3 text-right">
                  {c.accord ? <Check aria-label="Identique" size={15} className="inline text-accent" /> : <span className="rounded-sm bg-warn-soft px-1 text-meta">Écart</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {e.note && <p className="mt-2 text-meta text-muted">{e.note}</p>}
      </div>
    </article>
  );
}

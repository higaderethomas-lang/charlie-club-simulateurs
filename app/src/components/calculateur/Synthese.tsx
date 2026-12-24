"use client";

import { FileDown, Table2 } from "lucide-react";
import { useMemo, useState } from "react";
import { Btn } from "@/components/ui/Btn";
import type { Calculateur, Comparaison, Resultat, Scalaire } from "@/lib/api";
import { espacesVisibles } from "@/lib/format";
import { donneesRetenues } from "@/lib/synthese";
import { versTableur } from "@/lib/tableur";
import { compte } from "@/lib/texte";
import { Feuille, Partie, nomDeFichier, useImpression } from "./Feuille";
import { Graphique } from "./Graphique";
import { Kpis, Liste, Scenarios } from "./Resultat";
import { TableauDuResultat } from "./TableauDuResultat";

/** La largeur utile d'une feuille A4, en pixels. */
export const LARGEUR = 680;

interface Calcul {
  calculateur: Calculateur;
  parametres: Record<string, Scalaire>;
  resultat: Resultat;
  /** Les scénarios que le conseiller a gardés, à côté de celui-ci. */
  comparatif: Comparaison | null;
}

/** Prépare la feuille, puis ouvre la fenêtre d'impression du navigateur, qui sait l'enregistrer en PDF. */
export function BoutonSynthese({ client, ...calcul }: Calcul & { client: string | null }) {
  const { tableaux, internes } = calcul.resultat;
  const [detail, setDetail] = useState(false);
  const { enCours, echec, enTete, imprimer, finir } = useImpression(client);

  function telecharger() {
    const { calculateur, parametres, resultat, comparatif } = calcul;
    const lien = document.createElement("a");
    lien.href = URL.createObjectURL(new Blob([versTableur(calculateur, parametres, resultat, comparatif)], { type: "text/csv;charset=utf-8" }));
    lien.download = `${nomDeFichier(calculateur.nom)}.csv`;
    lien.click();
    setTimeout(() => URL.revokeObjectURL(lien.href), 1000);
  }

  return (
    <div className="mt-6">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
        <Btn onClick={() => void imprimer()} attente={enCours} aria-describedby="synthese-note">
          {!enCours && <FileDown aria-hidden size={16} />}
          Synthèse PDF
        </Btn>
        <Btn onClick={telecharger}>
          <Table2 aria-hidden size={16} />
          Chiffres pour Excel
        </Btn>
        {tableaux.length > 0 && (
          <label className="flex min-h-8 cursor-pointer items-center gap-2 text-body text-ink-2">
            <input type="checkbox" checked={detail} onChange={(e) => setDetail(e.target.checked)} className="size-4 accent-accent" />
            Ajouter les tableaux détaillés
          </label>
        )}
      </div>
      <p id="synthese-note" className="mt-2 max-w-[75ch] text-meta text-muted">
        Dans la fenêtre qui s&apos;ouvre, choisissez «&nbsp;Enregistrer au format PDF&nbsp;».
        {internes.length > 0 && ` ${compte(internes.length, "remarque")} de la partie « À vérifier » ${internes.length > 1 ? "s'adressent" : "s'adresse"} à vous seul : la synthèse ne ${internes.length > 1 ? "les" : "la"} reprend pas.`}
      </p>
      {echec && <p role="alert" className="mt-2 text-body text-danger">La synthèse n&apos;a pas pu être préparée. {echec}</p>}
      {enTete && (
        <Feuille titre={calcul.calculateur.nom} enTete={enTete} onFini={finir}>
          <Contenu {...calcul} detail={detail} />
        </Feuille>
      )}
    </div>
  );
}

/** Le contenu imprimé : le résultat, les données qui l'ont produit, et rien de ce qui s'adresse au conseiller. */
export function Contenu({ calculateur, parametres, comparatif, detail, donnees: avecDonnees = true, ...props }: Calcul & { detail: boolean; donnees?: boolean }) {
  const resultat = useMemo(() => espacesVisibles(props.resultat), [props.resultat]);
  const { kpis, lecture, graphiques, tableau, comparaison, tableaux, hypotheses } = resultat;
  const attention = resultat.avertissements.filter((a) => !resultat.internes.includes(a));
  const donnees = avecDonnees ? donneesRetenues(calculateur, parametres) : [];
  return (
    <>
      {kpis.length > 0 && <Kpis kpis={kpis} />}
      {lecture.length > 0 && <div className="space-y-2">{lecture.map((phrase) => <p key={phrase}>{phrase}</p>)}</div>}
      {graphiques.map((g, i) => <Graphique key={i} {...g} largeurFixe={LARGEUR} />)}
      {tableau && <Partie titre={tableau.titre}><TableauDuResultat {...tableau} /></Partie>}
      {comparatif && <Scenarios comparaison={comparatif} />}
      {comparaison && <Scenarios comparaison={comparaison} />}
      {donnees.length > 0 && (
        <Partie titre="Données retenues">
          <div className="space-y-3">
            {donnees.map(({ nom, lignes }) => (
              <div key={nom}>
                {nom && <h3 className="mb-1 text-meta font-medium text-muted">{nom}</h3>}
                <dl>
                  {lignes.map((l) => (
                    <div key={l.cle} className="flex justify-between gap-6 border-b border-line-soft py-1 text-meta">
                      <dt>{l.libelle}</dt>
                      <dd className="text-right font-medium text-ink tabular-nums">{l.valeur}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            ))}
          </div>
        </Partie>
      )}
      {hypotheses.length > 0 && <Partie titre="Hypothèses"><Liste phrases={hypotheses} /></Partie>}
      {attention.length > 0 && <Partie titre="Points d'attention"><Liste phrases={attention} /></Partie>}
      {detail && tableaux.map((t, i) => <Partie key={i} titre={t.titre}><TableauDuResultat {...t} /></Partie>)}
    </>
  );
}

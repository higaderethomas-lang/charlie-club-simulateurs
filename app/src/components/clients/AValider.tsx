"use client";

import { useState } from "react";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import type { ChampClient, Scalaire, ValeurFiche } from "@/lib/api";
import { type ValeurLue, afficherValeur, ecrireSaisie, lireSaisie } from "@/lib/fiche";
import { compte, motifDe } from "@/lib/texte";
import { SaisieFiche } from "./SaisieFiche";
import { type Marquer, useMarque, useMarques } from "./useMarques";

interface Proposition extends ValeurLue {
  champ: ChampClient;
}

interface Props {
  propositions: Proposition[];
  /** Les champs en cours de frappe plus bas, dans la fiche. */
  enSaisie: string[];
  /** Les champs pour lesquels un document contredit la fiche ou un autre document. */
  desaccords: { champ: ChampClient; valeurs: ValeurLue[] }[];
  onValider: (vues: Record<string, ValeurFiche>) => Promise<unknown>;
  onCorriger: (cle: string, valeur: Scalaire) => Promise<unknown>;
  onRejeter: (cle: string, vue: ValeurFiche) => Promise<unknown>;
  onRetenir: (cle: string, choisie: ValeurFiche, vue: ValeurFiche) => Promise<unknown>;
}

/** Ce que les documents proposent. Rien n'entre dans un calcul sans un clic d'ici. */
export function AValider({ propositions, enSaisie, desaccords, onValider, onCorriger, onRejeter, onRetenir }: Props) {
  const [echec, setEchec] = useState<string | null>(null);
  const [enCorrection, marquer] = useMarques();
  if (propositions.length + desaccords.length === 0) return null;

  // Une ligne que le conseiller est en train de corriger n'est pas d'accord avec la lecture.
  const pretes = propositions.filter((p) => !enCorrection.includes(p.champ.cle) && !enSaisie.includes(p.champ.cle));
  const laissees = propositions.length - pretes.length;

  const tout = () => {
    setEchec(null);
    onValider(Object.fromEntries(pretes.map((p) => [p.champ.cle, p.valeur]))).catch((e) => setEchec(motifDe(e)));
  };
  return (
    <Card id="a-valider" className="scroll-mt-20 border-line-field">
      <section aria-labelledby="titre-a-valider">
        <div className="px-5 pb-4 pt-5">
          <h2 id="titre-a-valider" className="text-title font-medium text-ink">Valeurs à valider</h2>
          <p className="mt-1.5 max-w-[80ch] text-body text-ink-2">
            L&apos;outil vérifie que chaque valeur est écrite dans le document. Il ne vérifie pas de qui elle parle :
            le client, son conjoint ou une autre personne.
          </p>
        </div>
        <ul className="divide-y divide-line-soft border-t border-line-soft">
          {desaccords.map((d) => <Desaccord key={d.champ.cle} {...d} onRetenir={onRetenir} onRejeter={onRejeter} />)}
          {propositions.map((p) => (
            // Une autre valeur pour le même champ repart d'une ligne neuve.
            <Ligne key={`${p.champ.cle} ${p.valeur.valeur}`} {...p} marquer={marquer} onValider={onValider} onCorriger={onCorriger} onRejeter={onRejeter} />
          ))}
        </ul>
        {propositions.length > 1 && (
          <div className="border-t border-line-soft px-5 py-4">
            {pretes.length > 0 && <Btn onClick={tout}>Tout valider ({compte(pretes.length, "valeur")})</Btn>}
            {laissees > 0 && (
              <p className={`text-body text-ink-2 ${pretes.length > 0 ? "mt-2" : ""}`}>
                {compte(laissees, "valeur")} en cours de correction : « Tout valider » {laissees > 1 ? "les" : "la"} laisse de côté.
              </p>
            )}
            {echec && <p role="alert" className="mt-2 text-body text-danger">Non enregistré : {echec}</p>}
          </div>
        )}
      </section>
    </Card>
  );
}

function Preuve({ valeur, extrait }: ValeurLue) {
  return (
    <>
      {extrait && <p className="mt-1.5 break-words text-body text-ink-2">« {extrait.replace(/\s+/g, " ").trim()} »</p>}
      <p className="mt-1 break-words text-meta text-muted">
        {valeur.statut === "saisie" ? "Saisie à la main" : (valeur.source ?? "Document non précisé")}
      </p>
    </>
  );
}

function Ligne({ champ, valeur, extrait, marquer, onValider, onCorriger, onRejeter }: Proposition & { marquer: Marquer } & Pick<Props, "onValider" | "onCorriger" | "onRejeter">) {
  // `null` : la ligne se lit, sinon elle se corrige.
  const [texte, setTexte] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const id = `corriger-${champ.cle}`;
  useMarque(marquer, champ.cle, texte !== null);

  const agir = (action: () => Promise<unknown>) => {
    setErreur(null);
    action().catch((e) => setErreur(`Non enregistré : ${motifDe(e)}`));
  };
  function corriger() {
    const lue = lireSaisie(champ, texte ?? "");
    if ("erreur" in lue) return setErreur(lue.erreur);
    const { valeur: corrigee } = lue;
    if (corrigee === null) return setErreur("Entrez une valeur, ou annulez puis rejetez la proposition.");
    agir(() => onCorriger(champ.cle, corrigee));
  }

  return (
    <li aria-label={champ.libelle} className="flex flex-wrap items-start gap-x-6 gap-y-3 px-5 py-4">
      <div className="min-w-0 flex-1 basis-72">
        <p className="text-body text-muted">{champ.libelle}</p>
        <p className="mt-0.5 break-words text-subhead font-medium tabular-nums text-ink">{afficherValeur(champ, valeur.valeur)}</p>
        <Preuve valeur={valeur} extrait={extrait} />
      </div>
      {texte === null ? (
        <div className="flex flex-wrap gap-2">
          <Btn aria-label={`Valider : ${champ.libelle}`} onClick={() => agir(() => onValider({ [champ.cle]: valeur }))}>Valider</Btn>
          <Btn variante="ghost" aria-label={`Corriger : ${champ.libelle}`} onClick={() => setTexte(ecrireSaisie(champ, valeur.valeur))}>Corriger</Btn>
          <Btn variante="ghost" aria-label={`Rejeter : ${champ.libelle}`} onClick={() => agir(() => onRejeter(champ.cle, valeur))}>Rejeter</Btn>
        </div>
      ) : (
        <form noValidate className="w-full sm:w-72" onSubmit={(e) => { e.preventDefault(); corriger(); }}>
          <label htmlFor={id} className="mb-1.5 block text-body text-ink-2">Valeur corrigée</label>
          <SaisieFiche
            id={id}
            champ={champ}
            texte={texte}
            onChange={(t) => { setTexte(t); setErreur(null); }}
            enErreur={erreur !== null}
            describedBy={erreur ? `${id}-erreur` : undefined}
          />
          <div className="mt-2 flex gap-2">
            <Btn type="submit">Enregistrer</Btn>
            <Btn variante="ghost" onClick={() => { setTexte(null); setErreur(null); }}>Annuler</Btn>
          </div>
        </form>
      )}
      {erreur && <p id={`${id}-erreur`} role="alert" className="w-full text-body text-danger">{erreur}</p>}
    </li>
  );
}

function Desaccord({ champ, valeurs, onRetenir, onRejeter }: Props["desaccords"][number] & Pick<Props, "onRetenir" | "onRejeter">) {
  const [erreur, setErreur] = useState<string | null>(null);
  const [actuelle] = valeurs;
  const confirmee = actuelle.valeur.statut !== "proposee";
  const agir = (action: () => Promise<unknown>) => {
    setErreur(null);
    action().catch((e) => setErreur(`Non enregistré : ${motifDe(e)}`));
  };
  return (
    <li aria-label={champ.libelle} className="px-5 py-4">
      <p className="text-body text-muted">{champ.libelle}</p>
      <p className="mt-0.5 text-body-lg font-medium text-ink">
        {confirmee ? "Le document ne dit pas la même chose que la fiche." : "Les documents ne disent pas la même chose."}
      </p>
      <p className="mt-0.5 text-body text-ink-2">
        {confirmee
          ? "Choisissez avant de quitter la page. Sans choix, la fiche garde sa valeur."
          : "Choisissez avant de quitter la page. Ensuite, seule la dernière valeur lue restera proposée."}
      </p>
      <ul className="mt-3 grid gap-3 sm:grid-cols-2">
        {valeurs.map((v, i) => {
          const texte = afficherValeur(champ, v.valeur.valeur);
          const garder = i === 0 && confirmee;
          return (
            <li key={String(v.valeur.valeur)} className="flex flex-col rounded-lg border border-line p-4">
              <p className="text-meta text-muted">{garder ? "Dans la fiche" : "Dans le document"}</p>
              <p className="mt-0.5 break-words text-subhead font-medium tabular-nums text-ink">{texte}</p>
              <Preuve {...v} />
              <div className="mt-auto pt-3">
                <Btn aria-label={`${garder ? "Garder" : "Retenir"} ${texte} : ${champ.libelle}`} onClick={() => agir(() => onRetenir(champ.cle, v.valeur, actuelle.valeur))}>
                  {garder ? "Garder" : "Retenir"}
                </Btn>
              </div>
            </li>
          );
        })}
      </ul>
      {!confirmee && (
        <Btn variante="ghost" className="mt-2" aria-label={`Rejeter toutes les valeurs : ${champ.libelle}`} onClick={() => agir(() => onRejeter(champ.cle, actuelle.valeur))}>
          Rejeter toutes les valeurs
        </Btn>
      )}
      {erreur && <p role="alert" className="mt-2 text-body text-danger">{erreur}</p>}
    </li>
  );
}

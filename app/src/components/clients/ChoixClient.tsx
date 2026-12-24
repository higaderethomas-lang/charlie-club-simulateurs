"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Select } from "@/components/ui/Select";
import { type Calculateur, type FicheV1, type Preremplissage, type ValeurPreremplie, clients } from "@/lib/api";
import { choisirClient, useClientChoisi } from "@/lib/client-choisi";
import { compter, confirmee, ecrireSaisie } from "@/lib/fiche";
import { noteVeufAvecEnfant } from "@/lib/libelles-choix";
import type { Saisie } from "@/lib/reprise";
import { compte, enTete, motifDe } from "@/lib/texte";
import { Detail } from "./Detail";

const LIEN = "font-medium text-accent underline underline-offset-2 hover:text-accent-ink";
const DATE = { genre: "date" } as Parameters<typeof ecrireSaisie>[0];

/** Le nom, et la date de naissance qui départage deux homonymes. */
function nomComplet(fiche: FicheV1): string {
  const naissance = fiche.champs.date_naissance;
  const nom = `${fiche.prenom} ${fiche.nom}`;
  return confirmee(naissance) ? `${nom}, ${ecrireSaisie(DATE, naissance.valeur)}` : nom;
}

/** Le client avec lequel on travaille. Aucun au départ. */
export function ChoixClient({ avecEnsemble = false }: { avecEnsemble?: boolean }) {
  const choisi = useClientChoisi();
  const [liste, setListe] = useState<FicheV1[] | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);

  const charger = useCallback(() => {
    setErreur(null);
    clients().then((l) => setListe(l.clients), setErreur);
  }, []);
  useEffect(charger, [charger]);

  const fiche = liste?.find((c) => c.id === choisi);
  // Un client supprimé entre-temps ne reste pas choisi.
  useEffect(() => {
    if (liste && choisi && !fiche) choisirClient(null);
  }, [liste, choisi, fiche]);

  const attendent = fiche ? compter(fiche).aValider : 0;
  return (
    <div>
      <label htmlFor="choix-client" className="mb-1.5 block text-body text-ink-2">Client</label>
      {erreur ? (
        <p className="text-body text-danger">
          La liste des clients ne s&apos;affiche pas. {motifDe(erreur)}{" "}
          <button type="button" onClick={charger} className="cursor-pointer font-medium underline">Réessayer</button>
        </p>
      ) : liste?.length === 0 ? (
        <p className="text-body text-muted">Aucun client enregistré. <Link href="/clients" className={LIEN}>Ajouter un client</Link></p>
      ) : (
        <Select id="choix-client" disabled={!liste} value={fiche?.id ?? ""} onChange={(e) => choisirClient(e.target.value || null)}>
          <option value="">{liste ? "Aucun client" : "Chargement"}</option>
          {liste?.map((c) => <option key={c.id} value={c.id}>{nomComplet(c)}</option>)}
        </Select>
      )}
      {avecEnsemble && fiche && (
        <Link href={`/clients/${fiche.id}/ensemble`} className="tap-32 mt-2 inline-block text-body font-medium text-accent hover:text-accent-ink">
          Voir tout ce que sa fiche permet de calculer
        </Link>
      )}
      {fiche && attendent > 0 && (
        <p className="mt-1.5 text-meta text-muted">
          {compte(attendent, "valeur")} de la fiche {attendent > 1 ? "attendent" : "attend"} votre validation et ne {attendent > 1 ? "sont" : "est"} pas {attendent > 1 ? "reprises" : "reprise"}.{" "}
          <Link href={`/clients/${fiche.id}`} className={LIEN}>Ouvrir la fiche</Link>
        </p>
      )}
    </div>
  );
}

const ALERTE = "rounded-lg bg-warn-soft px-3 py-2.5 text-body text-ink";
const nommer = (calculateur: Calculateur) => (cle: string) =>
  calculateur.champs.find((c) => c.cle === cle)?.libelle ?? cle.replaceAll("_", " ");

/** Les valeurs tapées qui ne viennent pas du client choisi : le conseiller doit savoir qu'elles sont là. */
export function ValeursGardees({ calculateur, saisie, onPreferer, onEffacer }: {
  calculateur: Calculateur;
  saisie: Saisie;
  /** Remplace les valeurs tapées par celles de la fiche. */
  onPreferer: () => void;
  /** Retire les valeurs tapées avant le changement de client ou de personne. */
  onEffacer: () => void;
}) {
  const ecartees = Object.keys(saisie.ecartees);
  if (saisie.gardees.length + ecartees.length === 0) return null;
  const liste = (cles: string[]) => cles.map(nommer(calculateur)).join(", ");
  const bouton = "mt-1 cursor-pointer font-medium underline underline-offset-2";
  return (
    <div role="alert" className={`mt-3 space-y-3 ${ALERTE}`}>
      {saisie.gardees.length > 0 && (
        <div>
          <p>Valeurs tapées avant ce changement, toujours dans le formulaire : {liste(saisie.gardees)}.</p>
          <button type="button" onClick={onEffacer} className={bouton}>Effacer ces valeurs</button>
        </div>
      )}
      {ecartees.length > 0 && (
        <div>
          <p>La fiche donne une autre valeur pour : {liste(ecartees)}. Votre saisie est gardée.</p>
          <button type="button" onClick={onPreferer} className={bouton}>Remplacer par la fiche</button>
        </div>
      )}
    </div>
  );
}

/** Ce que la fiche a rempli, ce qu'elle n'a pas pu remplir, et ce qui demande un choix. */
export function BilanDeReprise({ calculateur, preremplissage, objet, onObjet, saisie }: {
  calculateur: Calculateur;
  preremplissage: Preremplissage;
  objet: number | null;
  onObjet: (objet: number | null) => void;
  saisie: Saisie;
}) {
  const { objets = [], objet_libelle } = preremplissage;
  const choisi = objet === null ? undefined : objets[objet];
  // La personne choisie répond pour les champs qu'elle remplit, et dit ce qui lui manque.
  const non_repris = {
    ...Object.fromEntries(Object.entries(preremplissage.non_repris ?? {}).filter(([cle]) => !(cle in (choisi?.valeurs ?? {})))),
    ...choisi?.non_repris,
  };
  const libelle = nommer(calculateur);
  const situation = calculateur.champs.find((c) => c.cle === "situation");
  const veuvage = situation && non_repris.situation?.startsWith("veuvage") ? noteVeufAvecEnfant(situation) : null;
  const posees: ValeurPreremplie[] = [...Object.values(saisie.reprises), ...Object.values(saisie.ecartees)];
  const alertes = [...new Set(posees.flatMap((v) => (v.alerte ? [v.alerte] : [])))];
  const reprises = Object.keys(saisie.reprises).length;
  const ecartees = Object.keys(saisie.ecartees);
  const absents = Object.entries(non_repris).filter(([cle]) => !(cle in saisie.reprises));
  return (
    <div className="mt-3 space-y-3 text-meta text-muted">
      {objets.length > 1 && (
        <div>
          <label htmlFor="choix-objet" className="mb-1.5 block text-body text-ink-2">{objet_libelle ?? "À reprendre de la fiche"}</label>
          <Select id="choix-objet" value={objet ?? ""} onChange={(e) => onObjet(e.target.value === "" ? null : Number(e.target.value))}>
            <option value="">À choisir</option>
            {objets.map((o, i) => <option key={i} value={i}>{o.libelle}</option>)}
          </Select>
        </div>
      )}
      <p aria-live="polite">
        {reprises > 0
          ? `${compte(reprises, "champ")} ${reprises > 1 ? "remplis" : "rempli"} avec la fiche. Vous pouvez tout modifier.`
          : objets.length > 1 && objet === null ? "" : ecartees.length === 0 && "La fiche ne remplit aucun champ de ce calculateur."}
      </p>
      {veuvage && <p role="alert" className={ALERTE}>{veuvage}</p>}
      {alertes.map((a) => <p key={a} className="text-ink-2">{enTete(a)}.</p>)}
      {absents.length > 0 && (
        <Detail titre={`ce que la fiche ne remplit pas (${absents.length})`}>
          <ul className="mt-2 space-y-1.5">
            {absents.map(([cle, motif]) => <li key={cle}><span className="text-ink-2">{libelle(cle)}</span> : {motif}.</li>)}
          </ul>
        </Detail>
      )}
    </div>
  );
}

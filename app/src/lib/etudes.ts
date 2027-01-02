"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useCatalogue } from "@/components/catalogue/FournisseurCatalogue";
import { type Calculateur, type FicheV1, type Graphique, type Piste, type Preremplissage, type Scalaire, type Sortie, calculer, client as lireClient, pistes as lirePistes, toutPreremplir } from "@/lib/api";
import { type Entree, entreesDuClient } from "@/lib/ensemble";
import { espacesVisibles } from "@/lib/format";
import { confirmee } from "@/lib/fiche";
import { motifDe } from "@/lib/texte";

/** Un calcul prêt à montrer ou à imprimer : celui d'une piste, ou celui que la fiche remplit seule. */
export interface Etude {
  id: string;
  titre: string;
  /** La personne ou le bien, quand le calcul en concerne plusieurs. */
  qui: string | null;
  calculateur: Calculateur;
  parametres: Record<string, Scalaire>;
  piste: Piste | null;
}

export const nomDeLEntree = (e: Entree) => (e.qui ? `${e.calculateur.nom}, ${e.qui}` : e.calculateur.nom);

/** Celles qui restent à traiter. */
export const pistesOuvertes = (pistes: Piste[]) => pistes.filter((p) => p.etat === "a_etudier" || p.etat === "retenue");

/** Ce que l'on montre au client : les pistes retenues, ou les mieux notées si aucune ne l'est encore. */
export function pistesAMontrer(pistes: Piste[], sinon = 6): Piste[] {
  const retenues = pistes.filter((p) => p.etat === "retenue");
  return retenues.length > 0 ? retenues : pistesOuvertes(pistes).filter((p) => p.theme !== "Pièges").slice(0, sinon);
}

/** Les pistes d'abord, puis les autres calculs que la fiche suffit à lancer. */
export function etudes(calculateurs: Calculateur[], entrees: Entree[], pistes: Piste[]): Etude[] {
  const desPistes = pistesOuvertes(pistes).filter((p) => p.lancable).flatMap((piste): Etude[] => {
    const calculateur = calculateurs.find((c) => c.cle === piste.calculateur);
    const qui = entrees.find((e) => e.calculateur === calculateur && (e.objet ?? 0) === (piste.objet ?? 0))?.qui ?? null;
    return calculateur ? [{ id: `piste-${piste.cle}`, titre: piste.titre, qui, calculateur, parametres: piste.parametres, piste }] : [];
  });
  const vues = new Set(desPistes.map((e) => `${e.calculateur.cle}-${e.piste!.objet ?? 0}`));
  const autres = entrees
    .filter((e) => e.manquants.length === 0 && !vues.has(`${e.calculateur.cle}-${e.objet ?? 0}`))
    .map((e): Etude => ({ id: e.id, titre: nomDeLEntree(e), qui: e.qui, calculateur: e.calculateur, parametres: e.parametres, piste: null }));
  return [...desPistes, ...autres];
}

/** La fiche, ce qu'elle remplit et, si on les demande, ses pistes. */
export function useDonneesClient(id: string, { avecPistes = false } = {}) {
  const { calculateurs, erreur: erreurCatalogue, recharger } = useCatalogue();
  const [lu, setLu] = useState<{ fiche: FicheV1; contenu: Record<string, Preremplissage>; pistes: Piste[] } | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);
  const charger = useCallback(() => {
    setErreur(null);
    Promise.all([lireClient(id), toutPreremplir(id), avecPistes ? lirePistes(id) : []])
      .then(([fiche, contenu, pistes]) => setLu({ fiche, contenu, pistes: espacesVisibles(pistes) }), setErreur);
  }, [id, avecPistes]);
  useEffect(charger, [charger]);
  const entrees = useMemo(() => (calculateurs && lu ? entreesDuClient(calculateurs, lu.contenu) : null), [calculateurs, lu]);
  const liste = useMemo(() => (calculateurs && entrees && lu ? etudes(calculateurs, entrees, lu.pistes) : null), [calculateurs, entrees, lu]);
  return {
    fiche: lu?.fiche ?? null, pistes: lu?.pistes ?? null, entrees, etudes: liste,
    erreur: erreur ?? erreurCatalogue, recharger: () => { charger(); recharger(); },
  };
}

export type Etat = { sortie: Sortie } | { panne: string };

/** Un calcul qui ne lève jamais : son échec se montre à sa place, sans gêner les autres. */
export const tenter = (cle: string, parametres: Record<string, Scalaire>, signal?: AbortSignal): Promise<Etat> =>
  calculer(cle, parametres, signal).then((sortie) => ({ sortie: espacesVisibles(sortie) }), (e: unknown) => ({ panne: motifDe(e) }));

/** Le patrimoine de la fiche, valeurs confirmées seulement. `null` : la fiche n'en dit rien. */
export function patrimoine(fiche: FicheV1): { net: number; dettes: number; graphique: Graphique } | null {
  const montant = (cle: string) => (confirmee(fiche.champs[cle]) ? Number(fiche.champs[cle].valeur) : 0);
  const postes = [
    ["Immobilier", montant("patrimoine_immobilier")],
    ["Épargne et placements", montant("patrimoine_financier")],
    ["Entreprise", montant("patrimoine_professionnel")],
  ].filter((p): p is [string, number] => Number(p[1]) > 0);
  if (postes.length === 0) return null;
  const dettes = montant("dettes");
  if (dettes > 0) postes.push(["Crédits restant dus", -dettes]);
  return {
    net: postes.reduce((s, [, v]) => s + v, 0), dettes,
    graphique: {
      titre: "Ce qui le compose", nature: "barres", abscisses: postes.map(([nom]) => nom),
      series: [{ libelle: "Montant", valeurs: postes.map(([, v]) => v) }], unite: "eur", lecture: "", repere: null, repere_libelle: "",
    },
  };
}

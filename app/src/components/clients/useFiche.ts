"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { type DocumentLu, ErreurApi, type FicheV1, type Fournisseur, client, deposerDocument, enregistrerClient } from "@/lib/api";
import { type Changement, type Lectures, ajouterLecture } from "@/lib/fiche";

/**
 * Les lectures parties et pas encore finies, par client. Elles survivent à la page : on peut la quitter
 * pendant une lecture et y revenir.
 */
const enLecture = new Map<string, Set<Promise<DocumentLu>>>();

function suivre(id: string, lecture: Promise<DocumentLu>) {
  const duClient = enLecture.get(id) ?? new Set();
  enLecture.set(id, duClient.add(lecture));
  const finir = () => {
    duClient.delete(lecture);
    if (duClient.size === 0) enLecture.delete(id);
  };
  lecture.then(finir, finir);
}

/** Au-delà, quelque chose écrit sans arrêt dans la fiche : mieux vaut le dire. */
const ESSAIS = 4;

/**
 * La fiche d'un client, et les seules façons de la changer.
 *
 * L'API remplace toute la fiche à chaque enregistrement. Les changements passent donc un par un, et
 * chacun part de la dernière fiche rendue par l'API : deux clics rapides ne se perdent pas.
 */
export function useFiche(id: string) {
  const [fiche, setFiche] = useState<FicheV1 | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);
  const [lectures, setLectures] = useState<Lectures>({});
  const derniere = useRef<FicheV1 | null>(null);
  const file = useRef<Promise<unknown>>(Promise.resolve());
  /** Faux une fois la page quittée : c'est alors à la suivante de lire la fiche. */
  const presente = useRef(true);

  const aLaSuite = useCallback(<T,>(tache: () => Promise<T>): Promise<T> => {
    const suite = file.current.then(tache);
    file.current = suite.catch(() => undefined);
    return suite;
  }, []);

  const garder = useCallback((recue: FicheV1) => {
    derniere.current = recue;
    setFiche(recue);
  }, []);

  const recharger = useCallback(() => {
    setErreur(null);
    aLaSuite(async () => garder(await client(id))).catch(setErreur);
  }, [aLaSuite, garder, id]);
  useEffect(recharger, [recharger]);

  /**
   * Enregistre les changements demandés, un par champ. Si la fiche a changé ailleurs (un autre onglet,
   * la fin d'une lecture), on la relit et on refait ces changements sur la nouvelle.
   */
  const changer = useCallback(
    (changements: Record<string, Changement>) =>
      aLaSuite(async () => {
        for (let essai = 1; ; essai++) {
          const avant = derniere.current!;
          let apres = avant;
          const appliques: string[] = [];
          for (const [cle, changement] of Object.entries(changements)) {
            const suite = changement(apres);
            if (suite === null) continue;
            apres = suite;
            appliques.push(cle);
          }
          try {
            if (apres !== avant) garder(await enregistrerClient(apres));
          } catch (e) {
            if (!(e instanceof ErreurApi && e.status === 409) || essai === ESSAIS) throw e;
            garder(await client(id));
            continue;
          }
          // Une valeur lue reste à l'écran tant que le conseiller n'a pas vraiment tranché.
          setLectures((l) => Object.fromEntries(Object.entries(l).filter(([cle]) => !appliques.includes(cle))));
          return;
        }
      }),
    [aLaSuite, garder, id],
  );

  /** L'API a déjà ajouté les propositions. On relit la fiche : un enregistrement a pu passer depuis. */
  const recevoir = useCallback(
    (lu: DocumentLu) =>
      aLaSuite(async () => {
        if (!presente.current) return;
        garder(await client(id));
        setLectures((l) => ajouterLecture(l, lu));
      }),
    [aLaSuite, garder, id],
  );

  // De retour sur la page pendant une lecture : ses propositions s'affichent dès qu'elle se termine.
  useEffect(() => {
    presente.current = true;
    for (const lecture of enLecture.get(id) ?? []) {
      // Un échec ne change pas la fiche : rien à relire.
      lecture.then(recevoir).catch(() => undefined);
    }
    return () => { presente.current = false; };
  }, [id, recevoir]);

  /** La lecture est longue : elle ne retient pas les enregistrements faits pendant ce temps. */
  const deposer = useCallback(
    async (fichier: File, annoncee: Fournisseur) => {
      const lecture = deposerDocument(id, fichier, annoncee);
      suivre(id, lecture);
      const lu = await lecture;
      await recevoir(lu);
      return lu.lecture;
    },
    [id, recevoir],
  );

  return { fiche, erreur, recharger, lectures, changer, deposer };
}

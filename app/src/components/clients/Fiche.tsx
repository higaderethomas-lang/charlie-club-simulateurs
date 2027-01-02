"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Panne } from "@/components/Panne";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { type ChampClient, ErreurApi, type FicheV1, type Scalaire, type ValeurFiche, champsClient, supprimerClient } from "@/lib/api";
import { oublierClient } from "@/lib/client-choisi";
import { aValider, age, confirmee, desaccord, ecrireSaisie, lireSaisie, modifier, rejeter, retenir, saisir, valider } from "@/lib/fiche";
import { motifDe } from "@/lib/texte";
import { AValider } from "./AValider";
import { Confirmation } from "./Confirmation";
import { Depot } from "./Depot";
import { Objectifs } from "./Objectifs";
import { PatrimoineDetaille } from "./PatrimoineDetaille";
import { useAncre } from "./useAncre";
import { EnTeteClient } from "./EnTeteClient";
import { SaisieFiche } from "./SaisieFiche";
import { useFiche } from "./useFiche";
import { type Marquer, useMarque, useMarques } from "./useMarques";

export function EcranClient({ id }: { id: string }) {
  const router = useRouter();
  const { fiche, erreur, recharger, lectures, changer, deposer } = useFiche(id);
  const [champs, setChamps] = useState<ChampClient[] | null>(null);
  const [erreurChamps, setErreurChamps] = useState<unknown>(null);
  const [enSaisie, marquer] = useMarques();

  const chargerChamps = useCallback(() => {
    setErreurChamps(null);
    champsClient().then(setChamps, setErreurChamps);
  }, []);
  useEffect(chargerChamps, [chargerChamps]);

  useAncre(fiche !== null && champs !== null);

  const panne = (fiche ? null : erreur) ?? erreurChamps;
  return (
    <>
      {!(panne instanceof ErreurApi && panne.status === 404) && (
        <EnTeteClient
          id={id}
          nom={fiche && `${fiche.prenom} ${fiche.nom}`}
          sousTitre={fiche && confirmee(fiche.champs.date_naissance) && `${age(String(fiche.champs.date_naissance.valeur))} ans`}
        />
      )}
      {panne instanceof ErreurApi && panne.status === 404 ? (
        <Card><EmptyState titre="Ce client n'existe pas.">Il a peut-être été supprimé. Revenez à la liste des clients.</EmptyState></Card>
      ) : panne ? (
        <Panne erreur={panne} onReessayer={() => { recharger(); chargerChamps(); }} />
      ) : !fiche || !champs ? (
        <div role="status" className="space-y-4">
          <span className="sr-only">Chargement de la fiche</span>
          <div className="h-32 animate-pulse rounded-xl bg-paper-3" />
          <div className="h-64 animate-pulse rounded-xl bg-paper-3" />
        </div>
      ) : (
        <>
          <div className="space-y-5">
            <AValider
              propositions={propositions(champs, fiche, lectures)}
              enSaisie={enSaisie}
              desaccords={champs.flatMap((champ) => {
                const valeurs = desaccord(fiche.champs[champ.cle], lectures[champ.cle]);
                return valeurs ? [{ champ, valeurs }] : [];
              })}
              onValider={(vues) => changer(Object.fromEntries(Object.entries(vues).map(([cle, vue]) => [cle, (f) => valider(f, cle, vue)])))}
              onCorriger={(cle, valeur) => changer({ [cle]: (f) => saisir(f, cle, valeur) })}
              onRejeter={(cle, vue) => changer({ [cle]: (f) => rejeter(f, cle, vue) })}
              onRetenir={(cle, choisie, vue) => changer({ [cle]: (f) => retenir(f, cle, choisie, vue) })}
            />
            <Depot libelles={new Map(champs.map((c) => [c.cle, c.libelle]))} onDeposer={deposer} />
            <Objectifs choisis={fiche.objectifs ?? []} changer={changer} />
            <Groupes champs={champs} fiche={fiche} changer={changer} marquer={marquer} />
            <PatrimoineDetaille id={id} elements={fiche.elements ?? []} changer={changer} />
          </div>
          <div className="mt-10 flex">
            <Confirmation
              libelle="Supprimer le client"
              question={`Supprimer la fiche de ${fiche.prenom} ${fiche.nom} ? Cette action est définitive.`}
              confirmer="Supprimer la fiche"
              onConfirmer={async () => {
                await supprimerClient(id);
                oublierClient(id);
                router.push("/clients");
              }}
            />
          </div>
        </>
      )}
    </>
  );
}

/** Les valeurs à valider, sauf celles qui attendent d'abord un choix entre deux documents. */
function propositions(champs: ChampClient[], fiche: FicheV1, lectures: ReturnType<typeof useFiche>["lectures"]) {
  return champs.flatMap((champ) => {
    const valeur = fiche.champs[champ.cle];
    if (!aValider(valeur) || desaccord(valeur, lectures[champ.cle])) return [];
    return [{ champ, valeur, extrait: valeur.extrait ?? null }];
  });
}

const IDENTITE = "Identité";
const nomPropre = (cle: string, libelle: string): ChampClient => ({
  cle, libelle, genre: "texte", groupe: IDENTITE, alimente: true, aide: "", choix: [], pas: null, motif: null,
});

function Groupes({ champs, fiche, changer, marquer }: {
  champs: ChampClient[];
  fiche: FicheV1;
  changer: ReturnType<typeof useFiche>["changer"];
  marquer: Marquer;
}) {
  const enfants = Number(fiche.champs.enfants_a_charge?.valeur ?? 0);
  const groupes = new Map<string, ChampClient[]>();
  for (const champ of champs) {
    // Une date par enfant à charge : les suivantes n'apparaissent que si elles sont remplies.
    const rang = /^enfant_(\d+)_/.exec(champ.cle)?.[1];
    if (rang && Number(rang) > enfants && !fiche.champs[champ.cle]) continue;
    groupes.set(champ.groupe, [...(groupes.get(champ.groupe) ?? []), champ]);
  }
  return [...groupes].map(([groupe, liste]) => (
    <Card key={groupe} className="p-5">
      <fieldset className="min-w-0">
        <legend className="mb-4 text-body-lg font-semibold text-ink">{groupe}</legend>
        <div className="grid items-start gap-x-6 gap-y-5 sm:grid-cols-2 lg:grid-cols-3">
          {groupe === IDENTITE && (["nom", "prenom"] as const).map((cle) => (
            <ChampFiche
              key={cle}
              champ={nomPropre(cle, cle === "nom" ? "Nom" : "Prénom")}
              valeur={{ valeur: fiche[cle], statut: "saisie" }}
              obligatoire
              marquer={marquer}
              onEnregistrer={(valeur) => changer({ [cle]: (f) => (f[cle] === valeur ? null : { ...f, [cle]: String(valeur) }) })}
            />
          ))}
          {liste.map((champ, i) => (
            <ChampFiche
              key={champ.cle}
              champ={champ}
              // La même aide ne se répète pas d'un enfant à l'autre.
              aide={champ.aide === liste[i - 1]?.aide ? "" : champ.aide}
              valeur={fiche.champs[champ.cle]}
              marquer={marquer}
              onEnregistrer={(valeur) => changer({ [champ.cle]: (f) => modifier(f, champ.cle, valeur) })}
            />
          ))}
        </div>
      </fieldset>
    </Card>
  ));
}

const ETATS = { proposee: "À valider", validee: "Validée", saisie: "Saisie à la main" };

function ChampFiche({ champ, valeur, aide = "", obligatoire = false, marquer, onEnregistrer }: {
  champ: ChampClient;
  valeur: ValeurFiche | undefined;
  aide?: string;
  obligatoire?: boolean;
  marquer: Marquer;
  onEnregistrer: (valeur: Scalaire | null) => Promise<unknown>;
}) {
  // `null` : rien n'est en cours de frappe, le champ montre la fiche.
  const [texte, setTexte] = useState<string | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [aReessayer, setAReessayer] = useState(false);
  const id = `fiche-${champ.cle}`;
  const enregistree = valeur?.valeur ?? null;
  useMarque(marquer, champ.cle, texte !== null);

  async function enregistrer(tape: string | null) {
    if (tape === null) return;
    setAReessayer(false);
    const lue = lireSaisie(champ, tape);
    if ("erreur" in lue) return setErreur(lue.erreur);
    if (obligatoire && lue.valeur === null) return setErreur("Ce champ est obligatoire.");
    setErreur(null);
    try {
      // La comparaison avec la fiche se fait à l'enregistrement : celle de l'écran peut dater.
      await onEnregistrer(lue.valeur);
      // Une frappe plus récente reste à l'écran.
      setTexte((t) => (t === tape ? null : t));
    } catch (e) {
      setErreur(`Non enregistré : ${motifDe(e)}`);
      setAReessayer(true);
    }
  }

  const notes = [
    !champ.alimente && "Pour information, ne remplit aucun calculateur.",
    // L'aide de l'API commence elle aussi par « Pour information » pour ces champs.
    aide && (champ.alimente ? aide : aide.replace(/^Pour information : (.)/, (_, lettre: string) => lettre.toUpperCase())),
    valeur && valeur.statut !== "saisie" && valeur.source && `Source : ${valeur.source}`,
  ].filter((n): n is string => Boolean(n));
  const description = [erreur && `${id}-erreur`, `${id}-etat`, notes.length > 0 && `${id}-notes`].filter(Boolean).join(" ");
  const etat = !obligatoire && valeur && enregistree !== null ? valeur.statut : null;
  return (
    <div onKeyDown={(e) => { if (e.key === "Enter" && e.target instanceof HTMLInputElement) void enregistrer(texte); }}>
      <div className="mb-1.5 flex items-start justify-between gap-3">
        <label htmlFor={id} className="text-body text-ink-2">{champ.libelle}</label>
        <span id={`${id}-etat`} className={`shrink-0 text-meta ${etat === "proposee" ? "rounded-md bg-warn-soft px-1.5 font-medium text-ink" : etat === "validee" ? "text-accent" : "text-muted"}`}>
          {etat && ETATS[etat]}
        </span>
      </div>
      <SaisieFiche
        id={id}
        champ={champ}
        texte={texte ?? ecrireSaisie(champ, enregistree)}
        onChange={(t, termine) => { setTexte(t); if (termine) void enregistrer(t); }}
        onBlur={() => void enregistrer(texte)}
        enErreur={erreur !== null}
        describedBy={description}
      />
      {erreur && (
        <p id={`${id}-erreur`} role="alert" className="mt-1.5 text-meta text-danger">
          {erreur}{" "}
          {aReessayer && (
            <button type="button" className="cursor-pointer font-medium underline" onClick={() => void enregistrer(texte)}>Réessayer</button>
          )}
        </p>
      )}
      {notes.length > 0 && (
        <div id={`${id}-notes`} className="mt-1.5 space-y-0.5 break-words text-meta text-muted">
          {notes.map((note) => <p key={note}>{note}</p>)}
        </div>
      )}
    </div>
  );
}

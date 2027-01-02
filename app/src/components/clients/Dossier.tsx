"use client";

import { FileDown } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Feuille, Partie, useImpression } from "@/components/calculateur/Feuille";
import { Graphique } from "@/components/calculateur/Graphique";
import { Liste } from "@/components/calculateur/Resultat";
import { Contenu, LARGEUR } from "@/components/calculateur/Synthese";
import { Panne } from "@/components/Panne";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { type ChampClient, type FicheV1, type Frise, type Piste, type Resultat, champsClient, frise as lireFrise, reglages } from "@/lib/api";
import { type Etude, patrimoine, pistesAMontrer, tenter, useDonneesClient } from "@/lib/etudes";
import { afficherValeur, confirmee } from "@/lib/fiche";
import { ecrireMontant, espacesVisibles } from "@/lib/format";
import { courbe, reperesDeLaFrise } from "@/lib/frise";
import { ecrireAvecUnite } from "@/lib/leviers";
import { compte, enTete } from "@/lib/texte";
import { useChargement } from "@/lib/useChargement";
import { Choix } from "./Choix";
import { EnTeteClient } from "./EnTeteClient";
import { ListeDeVie } from "./ListeDeVie";
import { dateLongue } from "./Pistes";

interface Section { id: string; titre: string; contenu: React.ReactNode }

/** Un seul document pour le client : sa situation, les points à étudier, la frise et les calculs choisis. */
export function EcranDossier({ id }: { id: string }) {
  const { fiche, pistes, etudes: toutes, erreur, recharger } = useDonneesClient(id, { avecPistes: true });
  const annexes = useChargement(() => Promise.all([champsClient(), lireFrise(id, {}), reglages()]), id);
  const [choix, setChoix] = useState<Record<string, boolean>>({});
  const [detail, setDetail] = useState(false);
  const [enCours, setEnCours] = useState(false);
  const [sections, setSections] = useState<Section[]>([]);
  const [oublies, setOublies] = useState<string[]>([]);
  const impression = useImpression(id);
  const panne = erreur ?? annexes.erreur;
  if (panne) return <Panne erreur={panne} onReessayer={() => { recharger(); annexes.recharger(); }} />;

  const [champs, laFrise] = annexes.donnees ?? [null, null];
  const cabinet = annexes.donnees?.[2].cabinet;
  const pret = fiche !== null && toutes !== null && champs !== null;
  // Deux pistes peuvent venir du même calcul : il ne s'imprime qu'une fois.
  const points = pistesAMontrer(pistes ?? [], 10);
  const auMenu = new Set(pistesAMontrer(pistes ?? []).map((p) => p.cle));
  const calculs = (toutes ?? []).filter((e, i, liste) => liste.findIndex((x) => memeCalcul(x, e)) === i);
  const lignes = [
    { id: "situation", titre: "Votre situation", groupe: "Le foyer", parDefaut: true, detail: "Les informations confirmées de la fiche" },
    ...(laFrise && !("refus" in laFrise) ? [{ id: "frise", titre: "Votre frise de vie", groupe: "Le foyer", parDefaut: true, detail: "Avec les hypothèses proposées" }] : []),
    ...(points.length > 0 ? [{ id: "pistes", titre: "Les points à étudier", groupe: "Le foyer", parDefaut: true, detail: compte(points.length, "point") }] : []),
    ...calculs.map((e) => ({ id: e.id, titre: titreDuCalcul(e, calculs), groupe: "Les calculs", parDefaut: e.piste !== null && auMenu.has(e.piste.cle), detail: undefined as string | undefined })),
  ];
  const garde = (l: { id: string; parDefaut: boolean }) => choix[l.id] ?? l.parDefaut;
  const gardes = lignes.filter(garde);

  async function preparer() {
    if (enCours || !fiche || !champs) return;
    setEnCours(true);
    const garder = new Set(gardes.map((l) => l.id));
    const voulus = calculs.filter((e) => garder.has(e.id));
    const etats = await Promise.all(voulus.map((e) => tenter(e.calculateur.cle, e.parametres)));
    const faits = voulus.flatMap((etude, i) => {
      const etat = etats[i];
      return "sortie" in etat && !("refus" in etat.sortie) ? [{ etude, resultat: etat.sortie }] : [];
    });
    setOublies(voulus.filter((e) => !faits.some((x) => x.etude === e)).map((e) => titreDuCalcul(e, calculs)));
    setSections([
      ...(garder.has("situation") ? [{ id: "situation", titre: "Votre situation", contenu: <Situation fiche={fiche} champs={champs} /> }] : []),
      ...(garder.has("frise") && laFrise && !("refus" in laFrise) ? [{ id: "frise", titre: "Votre frise de vie", contenu: <FriseImprimee frise={laFrise} /> }] : []),
      ...(garder.has("pistes") && points.length > 0 ? [{ id: "pistes", titre: "Les points à étudier", contenu: <PistesImprimees pistes={points} /> }] : []),
      ...faits.map(({ etude, resultat }) => ({ id: etude.id, titre: titreDuCalcul(etude, calculs), contenu: <Calcul etude={etude} resultat={resultat} detail={detail} /> })),
    ]);
    await impression.imprimer();
    setEnCours(false);
  }

  const vide = pret && calculs.length === 0 && !Object.values(fiche.champs).some(confirmee);
  return (
    <>
      <EnTeteClient id={id} nom={fiche && `${fiche.prenom} ${fiche.nom}`} />
      {!pret ? (
        <div role="status"><span className="sr-only">Préparation du dossier</span><div className="h-96 animate-pulse rounded-xl bg-paper-3" /></div>
      ) : vide ? (
        <Card><EmptyState titre="La fiche est vide.">Remplissez-la, ou déposez un document : le dossier se compose à partir d&apos;elle.</EmptyState></Card>
      ) : (
        <>
          <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
            <div className="max-w-[65ch]">
              <p className="text-body-lg text-ink-2">Cochez ce que le client doit recevoir. Le document porte le nom de votre cabinet, avec une page de garde et un sommaire.</p>
              <p className="mt-1 text-body text-muted">Dans la fenêtre qui s&apos;ouvre, choisissez «&nbsp;Enregistrer au format PDF&nbsp;».</p>
            </div>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
              <label className="flex min-h-8 cursor-pointer items-center gap-2 text-body text-ink-2">
                <input type="checkbox" checked={detail} onChange={(e) => setDetail(e.target.checked)} className="size-4 accent-accent" />
                Ajouter les données et les tableaux détaillés
              </label>
              <Btn variante="primary" attente={enCours} disabled={gardes.length === 0} className="disabled:opacity-40" onClick={() => void preparer()}>
                {!enCours && <FileDown aria-hidden size={16} />}
                Créer le dossier
              </Btn>
            </div>
          </div>
          {cabinet === "" && (
            <p className="mb-4 text-body text-muted">
              Votre cabinet n&apos;a pas encore de nom : la page de garde n&apos;en portera pas. <Link href="/reglages" className="font-medium text-accent underline underline-offset-2 hover:text-accent-ink">L&apos;indiquer dans les réglages</Link>
            </p>
          )}
          {impression.echec && <p role="alert" className="mb-4 text-body text-danger">Le dossier n&apos;a pas pu être préparé. {impression.echec}</p>}
          {oublies.length > 0 && <p role="alert" className="mb-4 rounded-lg bg-warn-soft px-4 py-2.5 text-body text-ink">Absent du dossier, car le calcul n&apos;a pas abouti : {oublies.join(", ")}.</p>}
          <Choix lignes={lignes.map((l) => ({ ...l, garde: garde(l) }))} onChange={(cle, oui) => setChoix((c) => ({ ...c, [cle]: oui }))} />
        </>
      )}
      {impression.enTete && (
        <Feuille titre="Votre dossier patrimonial" enTete={impression.enTete} onFini={impression.finir} garde={<Sommaire sections={sections} />}>
          {sections.map((s, i) => (
            <section key={s.id} id={`dossier-${s.id}`} className={`space-y-5 ${i > 0 ? "break-before-page" : ""}`}>
              <h1 className="border-b border-line pb-3 text-title-lg text-ink"><span className="mr-3 text-accent">{i + 1}</span>{s.titre}</h1>
              {s.contenu}
            </section>
          ))}
        </Feuille>
      )}
    </>
  );
}

const memeCalcul = (a: Etude, b: Etude) =>
  a.calculateur.cle === b.calculateur.cle && JSON.stringify(a.parametres) === JSON.stringify(b.parametres);

/** Le calcul complet dépasse souvent la piste : il porte le nom du calculateur. */
const titreDuCalcul = (e: Etude, tous: Etude[]): string => {
  // « Conjoint (conjoint) » : le rôle entre parenthèses sert au conseiller, pas au client.
  const qui = e.qui?.replace(/ \((titulaire|conjoint)\)$/, "");
  const nom = qui ? `${e.calculateur.nom}, ${qui}` : e.calculateur.nom;
  const homonymes = tous.filter((x) => x.calculateur === e.calculateur && x.qui === e.qui).length > 1;
  return homonymes && e.piste ? `${nom} : ${e.titre.charAt(0).toLowerCase()}${e.titre.slice(1)}` : nom;
};

function Sommaire({ sections }: { sections: Section[] }) {
  return (
    <nav aria-label="Sommaire">
      <h2 className="mb-3 text-title font-medium text-ink">Sommaire</h2>
      <ol>
        {sections.map((s, i) => (
          <li key={s.id} className="border-b border-line-soft py-1.5 text-body-lg">
            <a href={`#dossier-${s.id}`} className="text-ink"><span className="mr-3 inline-block w-5 text-right tabular-nums text-accent">{i + 1}</span>{s.titre}</a>
          </li>
        ))}
      </ol>
    </nav>
  );
}

function Situation({ fiche, champs }: { fiche: FicheV1; champs: ChampClient[] }) {
  const biens = patrimoine(fiche);
  const connus = champs.filter((c) => confirmee(fiche.champs[c.cle]));
  return (
    <>
      {biens && (
        <>
          <p className="text-body-lg">Le patrimoine net du foyer est de <strong className="font-medium text-ink">{ecrireMontant(biens.net)}&nbsp;€</strong>{biens.dettes > 0 && ", crédits déduits"}.</p>
          <Graphique {...biens.graphique} largeurFixe={LARGEUR} />
        </>
      )}
      <div className="columns-2 gap-10 [&>section]:mb-4 [&>section]:break-inside-avoid">
      {[...new Set(connus.map((c) => c.groupe))].map((groupe) => (
        <Partie key={groupe} titre={groupe}>
          <dl>
            {connus.filter((c) => c.groupe === groupe).map((c) => (
              <div key={c.cle} className="flex justify-between gap-6 border-b border-line-soft py-1 text-meta">
                <dt>{c.libelle}</dt>
                <dd className="text-right font-medium tabular-nums text-ink">{afficherValeur(c, fiche.champs[c.cle].valeur)}</dd>
              </div>
            ))}
          </dl>
        </Partie>
      ))}
      </div>
    </>
  );
}

function FriseImprimee({ frise: lue }: { frise: Frise }) {
  const frise = espacesVisibles(lue);
  return (
    <>
      <div className="space-y-2 text-body-lg">{[...frise.lecture, ...frise.alertes].map((p) => <p key={p}>{p}</p>)}</div>
      <Graphique {...courbe(frise, null, false)} reperes={reperesDeLaFrise(frise)} largeurFixe={LARGEUR} />
      <Partie titre="Les grandes dates"><ListeDeVie frise={frise} /></Partie>
      <Partie titre="Hypothèses"><Liste phrases={[...frise.leviers.map((l) => `${l.libelle} : ${ecrireAvecUnite(l.valeur, l.unite)}.`), ...frise.hypotheses]} /></Partie>
    </>
  );
}

function PistesImprimees({ pistes }: { pistes: Piste[] }) {
  return (
    <>
      <p>Ces points méritent une étude avec votre conseiller. Ils ne sont pas encore des recommandations.</p>
      <ul className="space-y-4">
        {pistes.map((p) => (
          <li key={p.cle} className="grid grid-cols-[10rem_1fr] gap-x-6 border-b border-line-soft pb-4">
            <div>
              <p className="text-title font-medium tabular-nums text-ink">{enTete(p.chiffre)}</p>
              <p className="text-meta text-muted">{p.legende}</p>
            </div>
            <div>
              <h2 className="text-body-lg font-medium text-ink">{p.titre}</h2>
              {p.echeance && <p className="text-meta font-medium text-accent">Avant le {dateLongue(p.echeance)}</p>}
              <p className="mt-0.5">{p.constat}</p>
              {p.suppose.length > 0 && <p className="mt-1 text-meta text-muted">Hypothèses : {p.suppose.join(" ")}</p>}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

function Calcul({ etude, resultat, detail }: { etude: Etude; resultat: Resultat; detail: boolean }) {
  return <Contenu calculateur={etude.calculateur} parametres={etude.parametres} resultat={resultat} comparatif={null} detail={detail} donnees={detail} />;
}

"use client";

import { ArrowLeft, Presentation as Signe } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Panne } from "@/components/Panne";
import { useCatalogue } from "@/components/catalogue/FournisseurCatalogue";
import { BilanDeReprise, ChoixClient, ValeursGardees } from "@/components/clients/ChoixClient";
import { EcranDeCalcul } from "@/components/presentation/EcranDeCalcul";
import { Presentation } from "@/components/presentation/Presentation";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { type Calculateur, type Preremplissage, type Scalaire, type Sortie, calculer, preremplissage } from "@/lib/api";
import { useClientChoisi } from "@/lib/client-choisi";
import { GARDES_MAX, type Scenario, comparer, memesReponses } from "@/lib/comparaison";
import { departPour, oublierDepart } from "@/lib/depart";
import { espacesVisibles } from "@/lib/format";
import { defautsEffaces, preparer } from "@/lib/formulaire";
import { effacerGardees, preferer, quitterClient, quitterObjet, reprendre, saisieVierge, taper, valeursDeLaFiche } from "@/lib/reprise";
import { motifDe } from "@/lib/texte";
import { Comparatif } from "./Comparatif";
import { Formulaire } from "./Formulaire";
import { Resultat } from "./Resultat";
import { BoutonSynthese } from "./Synthese";

export function EcranCalculateur({ cle }: { cle: string }) {
  const { calculateurs, erreur, recharger } = useCatalogue();
  const calculateur = calculateurs?.find((c) => c.cle === cle);

  useEffect(() => {
    if (calculateur) document.title = `${calculateur.nom} | Calculateurs du Club`;
  }, [calculateur]);

  return (
    <>
      <Link href="/" className="tap-32 mb-4 inline-flex items-center gap-1.5 rounded-sm text-body text-muted hover:text-ink">
        <ArrowLeft aria-hidden size={15} />
        Calculateurs
      </Link>
      {erreur ? (
        <Panne erreur={erreur} onReessayer={recharger} />
      ) : !calculateurs ? (
        <div role="status">
          <span className="sr-only">Chargement du calculateur</span>
          <div className="mb-8 h-8 w-72 max-w-full animate-pulse rounded-lg bg-paper-3" />
          <div className="h-96 animate-pulse rounded-xl bg-paper-3" />
        </div>
      ) : calculateur ? (
        <Calcul key={cle} calculateur={calculateur} />
      ) : (
        <Card>
          <EmptyState titre="Ce calculateur n'existe pas.">Revenez à la liste pour en choisir un autre.</EmptyState>
        </Card>
      )}
    </>
  );
}

/** Ce qui s'affiche sous les questions, avec les valeurs qui l'ont produit. */
type Affiche = { empreinte: string; parametres: Record<string, Scalaire> } & ({ sortie: Sortie } | { panne: unknown });

/** Le temps de finir de taper un nombre. */
const PAUSE_MS = 400;
/** Au-delà, un calcul ne suit pas la frappe : le conseiller le lance lui-même. */
const LENT_MS = 800;

function Calcul({ calculateur }: { calculateur: Calculateur }) {
  const [ouverture] = useState(() => departPour(calculateur.cle));
  const [saisie, setSaisie] = useState(() => saisieDeDepart(calculateur, ouverture?.parametres));
  const { valeurs } = saisie;
  const fiche = useFicheReprise(calculateur.cle, ouverture?.objet ?? null);
  const { client, reprise } = fiche;
  const laFiche = valeursDeLaFiche(reprise?.contenu ?? null, reprise?.objet ?? null);
  const [affiche, setAffiche] = useState<Affiche | null>(null);
  const [enCours, setEnCours] = useState(false);
  const [envoisRefuses, setEnvoisRefuses] = useState(0);
  // Un autre client, une autre personne ou une remise à zéro : le formulaire se replie de nouveau.
  const [depart, setDepart] = useState(0);
  const [gardes, setGardes] = useState<Scenario[]>([]);
  /** La mise à jour en direct n'a pas abouti pour ces réponses, et pourquoi. */
  const [arret, setArret] = useState<{ empreinte: string; motif: string } | null>(null);
  const [lent, setLent] = useState(false);
  const [montre, setMontre] = useState<Scenario | null>(null);
  const envoi = useRef<AbortController | null>(null);
  const defiler = useRef(false);
  const zoneResultat = useRef<HTMLDivElement>(null);

  const { parametres, erreurs } = preparer(calculateur, valeurs);
  const empreinte = JSON.stringify([parametres, erreurs]);
  const depasse = affiche !== null && "sortie" in affiche && affiche.empreinte !== empreinte;
  // Le résultat suit les réponses, sauf si elles sont illisibles, refusées, ou si le calcul est lent.
  const enDirect = depasse && !lent && Object.keys(erreurs).length === 0 && arret?.empreinte !== empreinte;

  // Vrai quand la fiche est arrivée : le calcul demandé à l'ouverture peut partir.
  const [pret, setPret] = useState(false);
  const clientPrecedent = useRef(client);

  useEffect(() => {
    oublierDepart();
    return () => envoi.current?.abort();
  }, []);

  /** Un résultat appartient à celui pour qui il a été calculé, même si les paramètres sont les mêmes. */
  function retirerResultat() {
    envoi.current?.abort();
    setEnCours(false);
    setAffiche(null);
    setEnvoisRefuses(0);
    setArret(null);
    setGardes([]);
  }

  useEffect(() => {
    if (clientPrecedent.current === client) return;
    clientPrecedent.current = client;
    retirerResultat();
    setSaisie((s) => quitterClient(calculateur, s));
  }, [calculateur, client]);

  // La fiche arrive, ou le conseiller choisit une autre personne ou un autre bien.
  useEffect(() => {
    setSaisie((s) => reprendre(calculateur, s, valeursDeLaFiche(reprise?.contenu ?? null, reprise?.objet ?? null)));
    if (!client || reprise) setPret(true);
  }, [calculateur, client, reprise]);

  useEffect(() => {
    if (pret && ouverture?.lancer) void lancer();
  }, [pret, ouverture]);

  const montrerResultat = () => zoneResultat.current?.scrollIntoView?.({ block: "start" });

  // Le résultat est sous les questions : dès qu'il arrive, on y va. Une mise à jour en direct laisse la page en place.
  useEffect(() => {
    if (affiche && defiler.current) montrerResultat();
    defiler.current = false;
  }, [affiche]);

  useEffect(() => {
    if (!enDirect || enCours) return;
    const minuterie = setTimeout(() => void mettreAJour(), PAUSE_MS);
    return () => clearTimeout(minuterie);
    // `empreinte` résume les réponses : tout le reste en découle.
  }, [enDirect, enCours, empreinte]);

  /** Un nouveau calcul annule le précédent : une réponse en retard ne s'affiche jamais (`null`). */
  async function demander(): Promise<Affiche | null> {
    envoi.current?.abort();
    const celuiCi = new AbortController();
    envoi.current = celuiCi;
    const debut = performance.now();
    let suite: Affiche;
    try {
      suite = { empreinte, parametres, sortie: await calculer(calculateur.cle, parametres, celuiCi.signal) };
    } catch (panne) {
      suite = { empreinte, parametres, panne };
    }
    if (celuiCi.signal.aborted) return null;
    if (performance.now() - debut > LENT_MS) setLent(true);
    return suite;
  }

  async function mettreAJour() {
    const suite = await demander();
    if (!suite) return;
    if ("panne" in suite) return setArret({ empreinte, motif: motifDe(suite.panne) });
    // Une réponse encore incomplète ne remplace pas un résultat : on garde le dernier, et on dit pourquoi.
    if ("refus" in suite.sortie && affiche && "sortie" in affiche && !("refus" in affiche.sortie)) {
      return setArret({ empreinte, motif: suite.sortie.refus });
    }
    setAffiche(suite);
  }

  async function lancer() {
    if (Object.keys(erreurs).length > 0) return setEnvoisRefuses((n) => n + 1);
    setEnvoisRefuses(0);
    // Entrée dans un champ vidé : son défaut part au calcul, il se remontre donc à l'écran.
    setSaisie((s) => Object.entries(defautsEffaces(calculateur, s.valeurs)).reduce((suite, [c, v]) => taper(calculateur, suite, c, v), s));
    setArret(null);
    setEnCours(true);
    const suite = await demander();
    if (!suite) return;
    setEnCours(false);
    defiler.current = true;
    setAffiche(suite);
  }

  /** Une autre personne, ou un autre bien, de la même fiche. */
  function choisirObjet(objet: number | null) {
    const precedent = reprise?.objet ?? null;
    const cles = precedent === null ? [] : Object.keys(reprise?.contenu.objets?.[precedent]?.valeurs ?? {});
    retirerResultat();
    setDepart((n) => n + 1);
    setSaisie((s) => quitterObjet(calculateur, s, cles));
    fiche.choisirObjet(objet);
  }

  function reinitialiser() {
    retirerResultat();
    setDepart((n) => n + 1);
    setSaisie(reprendre(calculateur, saisieVierge(calculateur), laFiche));
  }

  const actuel: Scenario | null = affiche && "sortie" in affiche && !("refus" in affiche.sortie)
    ? { parametres: affiche.parametres, resultat: affiche.sortie } : null;
  const dejaGarde = actuel !== null && gardes.some((g) => memesReponses(g.parametres, actuel.parametres));
  const comparatif = actuel && gardes.length > 0 && !(dejaGarde && gardes.length === 1) ? comparer(calculateur, [...gardes, actuel]) : null;
  const premier = actuel?.resultat.kpis[0];

  return (
    <>
      <header className="mb-6 max-w-[90ch]">
        <h1 className="text-title-lg text-ink">{calculateur.nom}</h1>
        <p className="mt-2 text-body text-ink-2">{calculateur.description}</p>
        {calculateur.exemple && <p className="mt-2 text-body text-muted">Exemple : {calculateur.exemple}</p>}
      </header>
      <div className="space-y-8">
        <Card>
          <form noValidate onSubmit={(e) => { e.preventDefault(); void lancer(); }}>
            <div className="border-b border-line-soft px-5 py-4 sm:px-6">
              <ChoixClient />
              {fiche.enCours && <p className="mt-3 text-meta text-muted">Lecture de la fiche en cours</p>}
              {fiche.erreur !== null && (
                <p role="alert" className="mt-3 text-body text-danger">
                  La fiche n&apos;a pas pu être reprise. {motifDe(fiche.erreur)}{" "}
                  <button type="button" onClick={fiche.recharger} className="cursor-pointer font-medium underline">Réessayer</button>
                </p>
              )}
              {reprise && (
                <BilanDeReprise
                  calculateur={calculateur}
                  preremplissage={reprise.contenu}
                  objet={reprise.objet}
                  onObjet={choisirObjet}
                  saisie={saisie}
                />
              )}
              <ValeursGardees
                calculateur={calculateur}
                saisie={saisie}
                onPreferer={() => setSaisie((s) => preferer(calculateur, s))}
                onEffacer={() => setSaisie((s) => reprendre(calculateur, effacerGardees(calculateur, s), laFiche))}
              />
            </div>
            <div className="px-5 pb-4 pt-2 sm:px-6">
              <Formulaire
                key={`${client}-${depart}`}
                calculateur={calculateur}
                valeurs={valeurs}
                onChange={(cle, valeur) => setSaisie((s) => taper(calculateur, s, cle, valeur))}
                provenance={saisie.reprises}
                envoisRefuses={envoisRefuses}
              />
            </div>
            <div className="sticky z-10 bottom-[calc(3.5rem+env(safe-area-inset-bottom))] flex flex-wrap items-center gap-x-2 gap-y-2.5 rounded-b-xl border-t border-line-soft bg-paper px-5 py-3 sm:px-6 md:bottom-0">
              <Btn type="submit" variante="primary" attente={enCours} className="flex-1 sm:max-w-56">
                {enCours ? "Calcul en cours" : "Calculer"}
              </Btn>
              <Btn variante="ghost" onClick={reinitialiser}>Réinitialiser</Btn>
              {premier && (
                <button
                  type="button"
                  onClick={montrerResultat}
                  className={`flex min-h-9 min-w-0 cursor-pointer items-center gap-2 rounded-lg text-left max-sm:order-first max-sm:w-full max-sm:justify-between sm:ml-auto sm:px-2 ${depasse ? "opacity-50" : ""}`}
                >
                  <span className="truncate text-meta text-muted">{premier.libelle}</span>
                  <span className="shrink-0 text-subhead font-medium text-ink tabular-nums">{espacesVisibles(premier.valeur)}</span>
                  <span className="sr-only">Voir le résultat</span>
                </button>
              )}
            </div>
          </form>
        </Card>
        {montre && (
          <Presentation
            ecrans={[{ id: "calcul", titre: calculateur.nom, contenu: <EcranDeCalcul calculateur={calculateur} parametres={montre.parametres} phrase={espacesVisibles(montre.resultat).lecture[0]} /> }]}
            onFermer={() => setMontre(null)}
          />
        )}
        <div ref={zoneResultat} className="min-w-0">
          {affiche && (
            <div className="mb-3 flex min-h-9 flex-wrap items-center justify-between gap-3">
              <h2 className="text-title font-medium text-ink">Résultat</h2>
              {actuel && (
                <div className="flex flex-wrap gap-2">
                  {!dejaGarde && gardes.length < GARDES_MAX && (
                    <Btn disabled={depasse} onClick={() => setGardes((g) => [...g, actuel])}>Garder pour comparer</Btn>
                  )}
                  <Btn disabled={depasse} onClick={() => setMontre(actuel)}>
                    <Signe aria-hidden size={16} />
                    Montrer au client
                  </Btn>
                </div>
              )}
            </div>
          )}
          <p role="status" className="sr-only">{annonce(enCours, affiche)}</p>
          {depasse && !enDirect && (
            <p className="sticky top-16 z-10 mb-4 rounded-lg bg-warn-soft px-4 py-2.5 text-body text-ink">
              {enCours
                ? "Calcul en cours avec les nouveaux paramètres."
                : <>Ce résultat ne correspond plus aux paramètres. {arret?.empreinte === empreinte && `${arret.motif} `}
                  <button type="button" onClick={() => void lancer()} className="cursor-pointer font-medium underline underline-offset-2">Mettre à jour</button></>}
            </p>
          )}
          {affiche === null ? (
            enCours ? <Attente /> : <Card><EmptyState titre="Le résultat s'affichera ici." /></Card>
          ) : "panne" in affiche ? (
            <Panne erreur={affiche.panne} onReessayer={() => void lancer()} />
          ) : (
            <div className={`transition-opacity duration-150 ${enDirect ? "opacity-60" : ""}`}>
              {actuel && gardes.length > 0 && (
                <Comparatif comparaison={comparatif} gardes={gardes.length} onRetirer={(rang) => setGardes((g) => g.filter((_, i) => i !== rang))} />
              )}
              <Resultat sortie={affiche.sortie} />
              {/* Une synthèse ne mélange jamais un ancien résultat et de nouvelles réponses. */}
              {!depasse && actuel && <BoutonSynthese calculateur={calculateur} {...actuel} comparatif={comparatif} client={client} />}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

interface Reprise {
  contenu: Preremplissage;
  /** Le rang de la personne ou du bien choisi, quand la fiche en propose plusieurs. */
  objet: number | null;
}

/** Ce que la fiche du client choisi sait remplir ici. */
function useFicheReprise(cle: string, objetVoulu: number | null) {
  const client = useClientChoisi();
  const [reprise, setReprise] = useState<Reprise | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);
  const [essai, setEssai] = useState(0);

  // La personne demandée à l'ouverture ne vaut que pour le client d'alors.
  const [clientVoulu] = useState(client);
  const objetDeDepart = (contenu: Preremplissage) =>
    client === clientVoulu && objetVoulu !== null && contenu.objets?.[objetVoulu] ? objetVoulu : null;

  useEffect(() => {
    // Les valeurs du client précédent partent tout de suite, sans attendre celles du suivant.
    setReprise(null);
    setErreur(null);
    if (!client) return;
    let perimee = false;
    preremplissage(client, cle).then(
      (contenu) => { if (!perimee) setReprise({ contenu, objet: contenu.objets?.length === 1 ? 0 : objetDeDepart(contenu) }); },
      (e: unknown) => { if (!perimee) setErreur(e); },
    );
    return () => { perimee = true; };
  }, [client, cle, essai]);

  return {
    client,
    reprise,
    erreur,
    enCours: client !== null && reprise === null && erreur === null,
    recharger: () => setEssai((n) => n + 1),
    choisirObjet: (objet: number | null) => setReprise((r) => r && { ...r, objet }),
  };
}

/** Les réponses données par une phrase ou un exemple comptent comme tapées par le conseiller. */
const saisieDeDepart = (calculateur: Calculateur, parametres: Record<string, Scalaire> = {}) =>
  calculateur.champs.filter((c) => c.cle in parametres)
    .reduce((s, c) => taper(calculateur, s, c.cle, parametres[c.cle]), saisieVierge(calculateur));

/** La phrase lue par un lecteur d'écran : l'essentiel, pas tout le résultat. */
function annonce(enCours: boolean, affiche: Affiche | null): string {
  if (enCours) return "Calcul en cours";
  if (!affiche) return "";
  if ("panne" in affiche) return affiche.panne instanceof Error ? affiche.panne.message : "Le calcul a échoué.";
  if ("refus" in affiche.sortie) return affiche.sortie.refus;
  const [premier] = affiche.sortie.kpis;
  return premier ? `Résultat : ${premier.libelle}, ${premier.valeur}` : "Résultat affiché";
}

function Attente() {
  return (
    <div aria-hidden className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {[0, 1, 2].map((i) => <div key={i} className="h-20 animate-pulse rounded-xl bg-paper-3 max-sm:last:hidden" />)}
      </div>
      <div className="h-32 animate-pulse rounded-xl bg-paper-3" />
      <div className="h-56 animate-pulse rounded-xl bg-paper-3" />
    </div>
  );
}

"use client";

import { ArrowRight, Lightbulb } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Panne } from "@/components/Panne";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Avis, type Message } from "@/components/ui/Avis";
import { Onglets } from "@/components/ui/Onglets";
import { Puce } from "@/components/ui/Puce";
import type { Examen, Piste, Suivi } from "@/lib/api";
import { choisirClient } from "@/lib/client-choisi";
import { preparerDepart } from "@/lib/depart";
import { pistesOuvertes } from "@/lib/etudes";
import { lienVersLaFiche } from "@/lib/pistes";
import { compte } from "@/lib/texte";
import { EnTeteClient } from "./EnTeteClient";
import { FeuilleDeRoute } from "./FeuilleDeRoute";
import { EcranPlans } from "./Plans";
import { SansObjet } from "./SansObjet";
import { UnePiste } from "./UnePiste";
import { useExamen } from "./useExamen";

export { dateLongue } from "@/lib/pistes";

/** Le nombre de pistes montrées d'abord. Les autres sont à un clic. */
const PREMIERES = 8;

const VUES = { liste: "Les pistes", plans: "Les trois plans", route: "Feuille de route", autres: "Écartées et sans objet" };
type Vue = keyof typeof VUES;

const DITS = {
  retenue: "Piste retenue, rangée dans la feuille de route.",
  ecartee: "Piste écartée.",
  faite: "Piste marquée comme faite.",
};

/** Tout ce que la fiche laisse voir : les pistes, les plans qu'elles forment, et ce que l'on en décide. */
export function EcranPistes({ id }: { id: string }) {
  const { fiche, examen, erreur, motif, avecIa, version, recharger, suivre } = useExamen(id);
  const router = useRouter();
  const [vue, setVue] = useState<Vue>("liste");
  const [message, setMessage] = useState<Message | null>(null);
  if (erreur && !examen) return <Panne erreur={erreur} onReessayer={recharger} />;

  function ouvrir(p: Piste) {
    if (!p.calculateur) return;
    choisirClient(id);
    preparerDepart({ cle: p.calculateur, objet: p.objet, parametres: p.ajouts, lancer: p.lancable });
    router.push(`/calculateurs/${p.calculateur}`);
  }

  /** Enregistre la décision, dit où la piste est partie, et propose de revenir en arrière. */
  async function decider(cle: string, change: Partial<Suivi>) {
    const avant = examen?.pistes.find((p) => p.cle === cle);
    setMessage(null);
    const enregistree = await suivre(cle, change);
    if (enregistree && avant && change.etat && change.etat in DITS) {
      setMessage({
        texte: DITS[change.etat as keyof typeof DITS],
        action: { nom: "Annuler", faire: () => { setMessage(null); void suivre(cle, { etat: avant.etat, raison: avant.raison }); } },
      });
    }
    return enregistree;
  }

  const retenues = examen?.pistes.filter((p) => p.etat === "retenue").length ?? 0;
  const rienAFaire = examen !== null && examen.pistes.length === 0;
  return (
    <>
      <EnTeteClient id={id} nom={fiche && `${fiche.prenom} ${fiche.nom}`} />
      {!examen ? (
        <div role="status" className="space-y-3">
          <span className="sr-only">Recherche des pistes</span>
          {[0, 1, 2, 3].map((i) => <div key={i} className="h-36 animate-pulse rounded-xl bg-paper-3" />)}
        </div>
      ) : rienAFaire ? (
        <>
          <Card className="mb-4">
            <EmptyState titre="Aucune piste pour l'instant.">Plus la fiche est remplie, plus l&apos;outil a de quoi chercher : âge, famille, revenus et patrimoine.</EmptyState>
          </Card>
          <QuestionsUtiles id={id} questions={examen.questions} />
        </>
      ) : (
        <>
          <Onglets
            nom="Choisir la vue" choisie={vue} onChoisir={(v) => { setVue(v); setMessage(null); }}
            vues={(Object.keys(VUES) as Vue[]).map((cle) => ({ cle, nom: VUES[cle], nombre: cle === "route" ? retenues : undefined }))}
          />
          {motif && <p role="alert" className="mb-4 text-body text-danger">{motif}</p>}
          {vue === "liste" && <Liste id={id} examen={examen} avecIa={avecIa} suivre={decider} onOuvrir={ouvrir} />}
          {vue === "plans" && <EcranPlans id={id} version={version} retenues={retenues} />}
          {vue === "route" && <FeuilleDeRoute pistes={examen.pistes} suivre={decider} onProposer={() => setVue("liste")} />}
          {vue === "autres" && <SansObjet examen={examen} suivre={decider} />}
          <Avis message={message} onFermer={() => setMessage(null)} />
        </>
      )}
    </>
  );
}

function Liste({ id, examen, avecIa, suivre, onOuvrir }: {
  id: string; examen: Examen; avecIa: boolean; suivre: ReturnType<typeof useExamen>["suivre"]; onOuvrir: (p: Piste) => void;
}) {
  const [theme, setTheme] = useState<string | null>(null);
  const [toutes, setToutes] = useState(false);
  const ouvertes = pistesOuvertes(examen.pistes);
  const themes = [...new Set(ouvertes.map((p) => p.theme))];
  const duTheme = ouvertes.filter((p) => theme === null || p.theme === theme);
  const visibles = toutes || theme !== null ? duTheme : duTheme.slice(0, PREMIERES);
  return (
    <>
      <p className="mb-4 max-w-[75ch] text-body-lg text-ink-2">
        {compte(ouvertes.length, "piste")} à étudier avec ce client, sur {examen.regles} sujets passés en revue. Ce sont des sujets de discussion : le conseil reste le vôtre.
      </p>
      {themes.length > 1 && (
        <div role="group" aria-label="Filtrer par thème" className="mb-5 flex flex-wrap gap-1.5">
          <Puce active={theme === null} onClick={() => setTheme(null)}>Toutes</Puce>
          {themes.map((t) => <Puce key={t} active={theme === t} onClick={() => setTheme(t)}>{t}</Puce>)}
        </div>
      )}
      {theme === null && <QuestionsUtiles id={id} questions={examen.questions} />}
      <ol className="space-y-3">
        {visibles.map((p) => <UnePiste key={p.cle} client={id} piste={p} avecIa={avecIa} suivre={suivre} onOuvrir={() => onOuvrir(p)} />)}
      </ol>
      {visibles.length < duTheme.length && (
        <div className="mt-4 text-center"><Btn onClick={() => setToutes(true)}>Afficher les {duTheme.length - visibles.length} autres pistes</Btn></div>
      )}
    </>
  );
}

/** Les réponses qui ouvriraient d'autres pistes : le plus court chemin vers une étude plus riche. */
function QuestionsUtiles({ id, questions }: { id: string; questions: Examen["questions"] }) {
  if (questions.length === 0) return null;
  return (
    <Card ton="aide" className="mb-4 p-5">
      <h2 className="flex items-center gap-2 text-body-lg font-medium text-ink">
        <Lightbulb aria-hidden size={16} className="shrink-0 text-accent" />
        {questions.length > 1 ? "Les questions qui ouvrent le plus de pistes" : "La question qui ouvre une autre piste"}
      </h2>
      <ul className="mt-3 grid gap-x-8 gap-y-4 sm:mt-4 lg:grid-cols-3">
        {questions.slice(0, 3).map((q) => (
          <li key={q.champ} className="flex flex-col items-start">
            <p className="text-body-lg text-ink">{q.question}</p>
            <p className="mb-1.5 mt-0.5 text-meta text-muted">
              {compte(q.debloque.length, "sujet")} à la clé&nbsp;: {q.debloque.slice(0, 3).join(", ")}{q.debloque.length > 3 && "…"}
            </p>
            <Link href={lienVersLaFiche(id, q.champ)} aria-label={`Répondre : ${q.libelle}`} className="tap-32 mt-auto inline-flex items-center gap-1 rounded-sm text-body font-medium text-accent hover:text-accent-ink">
              Répondre <ArrowRight aria-hidden size={14} />
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}

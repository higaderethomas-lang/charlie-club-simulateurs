"use client";

import { ArrowRight, Check, LineChart } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Liste } from "@/components/calculateur/Resultat";
import { Panne } from "@/components/Panne";
import { classesBtn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { Pli } from "@/components/ui/Pli";
import { Puce } from "@/components/ui/Puce";
import { Repliable } from "@/components/ui/Repliable";
import { type Plan, type Plans, plans as lirePlans } from "@/lib/api";
import { sansCoupure } from "@/lib/format";
import { dateLongue, euros } from "@/lib/pistes";
import { compte } from "@/lib/texte";

/** Trois façons de combiner les pistes, recalculées en entier. `version` change à chaque décision. */
export function EcranPlans({ id, version, retenues }: { id: string; version: number; retenues: number }) {
  const [seules, setSeules] = useState(false);
  const [lus, setLus] = useState<Plans | null>(null);
  const [erreur, setErreur] = useState<unknown>(null);
  const [essai, setEssai] = useState(0);
  useEffect(() => {
    let perimee = false;
    lirePlans(id, seules && retenues > 0).then(
      (p) => { if (!perimee) { setErreur(null); setLus(sansCoupure(p)); } },
      (e: unknown) => { if (!perimee) setErreur(e); });
    return () => { perimee = true; };
  }, [id, seules, version, retenues, essai]);
  if (erreur) return <Panne erreur={erreur} onReessayer={() => setEssai((n) => n + 1)} />;
  if (!lus) return <div role="status"><span className="sr-only">Calcul des plans</span><div className="h-96 animate-pulse rounded-xl bg-paper-3" /></div>;
  // Une barre ne compare que des montants de même nature.
  const titres = lus.plans.map(titre);
  const memeMesure = titres.every((t) => t.legende === titres[0].legende);
  const plusGrand = Math.max(...titres.map((t) => t.montant));
  return (
    <>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4">
        <p className="max-w-[70ch] text-body-lg text-ink-2">
          Les économies ne s&apos;ajoutent pas toujours. Chaque plan recalcule l&apos;impôt et les droits une seule fois, sans dépasser l&apos;épargne disponible.
        </p>
        {retenues > 0 && (
          <div role="group" aria-label="Les pistes prises en compte" className="flex flex-wrap gap-1.5">
            <Puce active={!seules} onClick={() => setSeules(false)}>Toutes les pistes</Puce>
            <Puce active={seules} onClick={() => setSeules(true)}>{retenues > 1 ? `Les ${retenues} retenues` : "La piste retenue"}</Puce>
          </div>
        )}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        {lus.plans.map((p) => <UnPlan key={p.niveau} id={id} plan={p} part={memeMesure && plusGrand > 0 ? titre(p).montant / plusGrand : null} />)}
      </div>
      <Attente attente={lus.attente} />
      <Repliable titre="Ce que ces plans supposent"><Liste phrases={lus.suppose} /></Repliable>
    </>
  );
}

const droitsEvites = (plan: Plan) => (plan.droits_avant !== null && plan.droits_apres !== null && plan.droits_avant > 0 ? plan.droits_avant - plan.droits_apres : 0);

/** Le chiffre en tête d'un plan. Si vingt ans de gains pèsent moins que les droits évités, il sert surtout à transmettre. */
function titre(plan: Plan) {
  const droits = droitsEvites(plan);
  return droits > 20 * plan.gain_an
    ? { montant: droits, legende: "de droits de succession en moins, à terme" }
    : { montant: plan.gain_an, legende: "de gain par an, impôt et revenus réunis" };
}

function UnPlan({ id, plan, part }: { id: string; plan: Plan; part: number | null }) {
  const droits = droitsEvites(plan);
  const { montant, legende } = titre(plan);
  const autres = plan.gain_an - (plan.impot_avant !== null && plan.impot_apres !== null ? plan.impot_avant - plan.impot_apres : 0);
  return (
    <Card className="flex flex-col p-5 sm:p-6">
      <h2 className="text-title font-medium text-ink">{plan.nom}</h2>
      <p className="mt-0.5 text-body text-muted">{plan.esprit}</p>
      <p className="mt-5 text-display tabular-nums text-ink">{euros(montant)}</p>
      <p className="text-meta text-muted">{legende}</p>
      {part !== null && <div aria-hidden className="mt-3 h-1.5 overflow-hidden rounded-full bg-paper-3"><div className="h-full rounded-full bg-accent" style={{ width: `${Math.round(part * 100)}%` }} /></div>}
      <dl className="mt-4 divide-y divide-line-soft border-y border-line-soft text-body">
        {plan.gain_unique > 0 && <Ligne nom="Gain une seule fois" valeur={euros(plan.gain_unique)} />}
        {plan.impot_avant !== null && plan.impot_apres !== null && (
          <Ligne nom="Impôt sur le revenu" valeur={plan.impot_apres < plan.impot_avant ? <><span className="text-muted">{euros(plan.impot_avant)}</span> <Vers /> {euros(plan.impot_apres)}</> : `${euros(plan.impot_avant)}, inchangé`} />
        )}
        {autres >= 1 && <Ligne nom="Autres gains par an" valeur={euros(autres)} />}
        {plan.droits_avant !== null && plan.droits_apres !== null && plan.droits_avant > 0 && (
          <Ligne nom="Droits de succession" valeur={droits > 0 ? <><span className="text-muted">{euros(plan.droits_avant)}</span> <Vers /> {euros(plan.droits_apres)}</> : `${euros(plan.droits_avant)}, inchangés`} />
        )}
        <Ligne nom="Épargne utilisée" valeur={`${euros(plan.mobilise)} sur ${euros(plan.disponible)}`} />
        {plan.en_immobilier > 0 && <Ligne nom="À donner en immobilier" valeur={euros(plan.en_immobilier)} />}
      </dl>
      {plan.retenues.length > 0 ? (
        <ul className="mt-4 space-y-2.5">
          {plan.retenues.map((x) => (
            <li key={x.cle} className="flex gap-2.5 text-body">
              <Check aria-hidden size={15} className="mt-0.5 shrink-0 text-accent" />
              <span className="min-w-0"><span className="block font-medium text-ink">{x.titre}</span><span className="block text-ink-2">{x.solution.nom}</span></span>
            </li>
          ))}
        </ul>
      ) : <p className="mt-4 text-body text-ink-2">Aucune piste chiffrée n&apos;entre dans ce plan.</p>}
      {plan.de_cote.length > 0 && (
        <details className="mt-4 text-body">
          <Pli className="font-medium text-ink-2">{compte(plan.de_cote.length, "piste")} de côté</Pli>
          <ul className="mt-2 space-y-2 text-ink-2">
            {plan.de_cote.map((x) => <li key={x.titre}><span className="text-ink">{x.titre}.</span> {x.raison}</li>)}
          </ul>
        </details>
      )}
      <div className="mt-auto pt-5">
        <Link href={`/clients/${id}/frise?plan=${plan.niveau}`} className={`${classesBtn()} w-full`}>
          <LineChart aria-hidden size={15} className="text-accent" />
          Voir ce plan sur la frise
        </Link>
      </div>
    </Card>
  );
}

const Vers = () => <><ArrowRight aria-hidden size={12} className="inline text-muted" /><span className="sr-only">puis</span></>;

function Ligne({ nom, valeur }: { nom: string; valeur: React.ReactNode }) {
  return <div className="flex items-baseline justify-between gap-4 py-2"><dt className="text-muted">{nom}</dt><dd className="text-right tabular-nums text-ink">{valeur}</dd></div>;
}

function Attente({ attente }: { attente: Plans["attente"] }) {
  if (attente.gain_perdu <= 0 && attente.echeances.length === 0) return null;
  return (
    <Card className="my-4 grid gap-x-10 gap-y-5 p-5 sm:p-6 lg:grid-cols-[1fr_2fr]">
      <div>
        <h2 className="text-title font-medium text-ink">Attendre un an</h2>
        {attente.gain_perdu > 0 && (
          <>
            <p className="mt-3 text-title-lg tabular-nums text-ink">{euros(attente.gain_perdu)}</p>
            <p className="text-meta text-muted">de gains annuels perdus, avec le plan équilibré</p>
          </>
        )}
      </div>
      {attente.echeances.length > 0 && (
        <div>
          <p className="text-body font-medium text-ink">Les dates qui passent dans les douze mois</p>
          <ul className="mt-2 divide-y divide-line-soft">
            {attente.echeances.map((e) => (
              <li key={e.cle} className="grid gap-x-4 py-2 text-body sm:grid-cols-[10rem_1fr]">
                <span className="text-muted">{dateLongue(e.le)}</span>
                <span className="text-ink">{e.titre}<span className="block text-meta text-muted">{e.chiffre} {e.legende}</span></span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

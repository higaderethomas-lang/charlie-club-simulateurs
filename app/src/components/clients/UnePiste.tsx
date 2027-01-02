"use client";

import { ArrowRight, CalendarClock, Check, ChevronDown, ExternalLink, Pin } from "lucide-react";
import { useId, useState } from "react";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { Pli } from "@/components/ui/Pli";
import { ScrollX } from "@/components/ui/ScrollX";
import { CHAMP, contour } from "@/components/ui/champs";
import { type Explication, type Piste, type Source as Texte, expliquerPiste } from "@/lib/api";
import { espacesVisibles } from "@/lib/format";
import { dateLongue, euros, gainEcrit } from "@/lib/pistes";
import { enTete, motifDe } from "@/lib/texte";
import type { Suivre } from "./useExamen";

const RAISONS = ["Le client n'en veut pas", "Déjà fait ailleurs", "Pas adapté à sa situation", "À revoir l'an prochain"];

export function UnePiste({ client, piste: p, avecIa, suivre, onOuvrir }: {
  client: string; piste: Piste; avecIa: boolean; suivre: Suivre; onOuvrir: () => void;
}) {
  const [ecarte, setEcarte] = useState(false);
  const [ouverte, setOuverte] = useState(false);
  const detail = useId();
  const comparer = p.solutions.length > 1 ? `Comparer les ${p.solutions.length} solutions` : "Pourquoi cette piste";
  const retenue = p.etat === "retenue";
  const ouvrir = p.lancable ? "Ouvrir le calcul" : "Compléter le calcul";
  return (
    <li>
      <Card ton={retenue ? "choisi" : "neutre"} className="grid gap-x-8 gap-y-3 p-5 sm:grid-cols-[12rem_1fr]">
        <div>
          <p className={`font-medium tabular-nums text-ink ${p.chiffre.length > 14 ? "text-title" : "text-title-lg"}`}>{enTete(p.chiffre)}</p>
          <p className="mt-0.5 text-meta text-muted">{p.legende}</p>
          <Priorite piste={p} />
        </div>
        <div className="min-w-0">
          <div className="flex items-start justify-between gap-3">
            <div className="flex min-h-6 flex-wrap items-center gap-x-3 gap-y-1.5 text-meta">
              <span className="font-medium text-muted">{p.theme}</span>
              {retenue && <span className="inline-flex animate-apparait items-center gap-1 rounded-md bg-accent-soft px-2 py-0.5 font-medium text-accent-ink"><Check aria-hidden size={13} />Retenue</span>}
              {p.echeance && (
                <span className="inline-flex items-center gap-1.5 rounded-md bg-warn-soft px-2 py-0.5 font-medium text-ink">
                  <CalendarClock aria-hidden size={13} />
                  Avant le {dateLongue(p.echeance)}
                </span>
              )}
            </div>
            <button
              type="button" aria-pressed={p.epinglee} aria-label={`Garder en tête de liste : ${p.titre}`} title="Garder en tête de liste"
              onClick={() => void suivre(p.cle, { epinglee: !p.epinglee })}
              className={`-mr-2 -mt-1.5 grid size-9 shrink-0 cursor-pointer place-items-center rounded-lg transition-[background-color,color,scale] duration-150 ease-out active:scale-[0.97] ${p.epinglee ? "text-accent" : "text-muted hover:bg-paper-2 hover:text-ink"}`}
            >
              <Pin aria-hidden size={16} fill={p.epinglee ? "currentColor" : "none"} />
            </button>
          </div>
          <h2 className="max-sm:mt-1.5 text-title font-medium text-ink">{p.titre}</h2>
          <p className="mt-1 max-w-[75ch] text-body-lg text-ink-2">{p.constat}</p>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            {retenue ? (
              <>
                <Btn onClick={() => void suivre(p.cle, { etat: "faite" })} aria-label={`Marquer comme faite : ${p.titre}`}>C&apos;est fait</Btn>
                <Btn variante="ghost" onClick={() => void suivre(p.cle, { etat: "a_etudier" })} aria-label={`Ne plus retenir : ${p.titre}`}>Ne plus retenir</Btn>
              </>
            ) : (
              <>
                <Btn onClick={() => void suivre(p.cle, { etat: "retenue", raison: "" })} aria-label={`Retenir : ${p.titre}`}>Retenir</Btn>
                <Btn variante="ghost" aria-expanded={ecarte} onClick={() => setEcarte(!ecarte)} aria-label={`Écarter : ${p.titre}`}>Écarter</Btn>
              </>
            )}
            <span className="flex flex-wrap gap-x-4 max-sm:w-full sm:ml-auto sm:gap-x-2">
              <Btn variante="ghost" className="max-sm:px-0!" aria-expanded={ouverte} aria-controls={detail} onClick={() => setOuverte(!ouverte)} aria-label={`${comparer} : ${p.titre}`}>
                {comparer}
                <ChevronDown aria-hidden size={14} className={`text-muted transition-transform duration-200 ease-vif ${ouverte ? "rotate-180" : ""}`} />
              </Btn>
              {p.calculateur && (
                <Btn variante="ghost" className="max-sm:px-0!" onClick={onOuvrir} aria-label={`${ouvrir} : ${p.titre}`}>{ouvrir}<ArrowRight aria-hidden size={14} className="text-muted" /></Btn>
              )}
            </span>
          </div>
          {ecarte && !retenue && <Ecarter onChoisir={(raison) => void suivre(p.cle, { etat: "ecartee", raison })} />}
          <div id={detail} hidden={!ouverte} className="mt-4 animate-apparait space-y-5 border-t border-line-soft pt-4">
            {p.solutions.length > 0 && <Solutions piste={p} />}
            <div className="grid gap-5 text-body text-ink-2 lg:grid-cols-2">
              <Points titre="À demander" phrases={p.questions} />
              {p.suppose.length > 0 && <Points titre="Le chiffre suppose" phrases={p.suppose} />}
            </div>
            <div className="max-w-[80ch] text-body text-ink-2">
              <p className="font-medium text-ink">La règle</p>
              <p className="mt-1">{p.regle}</p>
              <Source source={p.source} />
            </div>
            {avecIa && <PourLeClient client={client} piste={p} />}
          </div>
        </div>
      </Card>
    </li>
  );
}

const PARTS = [["gain", "Montant en jeu", 40], ["urgence", "Urgence", 25], ["objectifs", "Objectifs du client", 20], ["facilite", "Facilité", 15]] as const;

/** La note, avec ce qui la compose : le conseiller doit pouvoir la contredire. */
function Priorite({ piste: { note } }: { piste: Piste }) {
  return (
    <details className="mt-2.5 text-meta text-muted">
      <Pli>
        <span className="flex items-center gap-2">
          Priorité {note.total} sur 100
          <span aria-hidden className="h-1 w-10 overflow-hidden rounded-full bg-line"><span className="block h-full rounded-full bg-muted" style={{ width: `${note.total}%` }} /></span>
        </span>
      </Pli>
      <dl className="mt-2 max-w-52 space-y-1">
        {PARTS.map(([cle, nom, sur]) => (
          <div key={cle} className="flex justify-between gap-3"><dt>{nom}</dt><dd className="tabular-nums text-ink-2">{note[cle]} / {sur}</dd></div>
        ))}
      </dl>
    </details>
  );
}

const LIGNES: [string, (s: Piste["solutions"][number], p: Piste) => string][] = [
  ["Gain", (s, p) => gainEcrit(s.gain, p.mesure) || "Sans montant"],
  ["Argent à prévoir", (s) => (s.mobilise > 0 ? euros(s.mobilise) : "Rien")],
  ["Argent bloqué", (s) => s.bloque],
  ["Risque", (s) => s.risque],
  ["Retour en arrière", (s) => (s.reversible ? "Possible" : "Non")],
  ["Délai", (s) => s.delai],
  ["À savoir", (s) => s.attention || "Rien de particulier"],
];

function Solutions({ piste }: { piste: Piste }) {
  return (
    <ScrollX nom={`Solutions : ${piste.titre}`}>
      <table className="w-full min-w-[34rem] border-collapse text-left text-body">
        <thead>
          <tr className="border-b border-line">
            <th className="w-32 py-2 pr-4 font-normal text-muted"><span className="sr-only">Critère</span></th>
            {piste.solutions.map((s) => <th key={s.nom} scope="col" className="py-2 pr-4 align-bottom font-medium text-ink">{s.nom}</th>)}
          </tr>
        </thead>
        <tbody>
          {LIGNES.map(([nom, lire]) => (
            <tr key={nom} className="border-b border-line-soft">
              <th scope="row" className="py-2 pr-4 align-top font-normal text-muted">{nom}</th>
              {piste.solutions.map((s) => <td key={s.nom} className="py-2 pr-4 align-top tabular-nums text-ink-2">{lire(s, piste)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollX>
  );
}

export function Source({ source }: { source: Texte }) {
  return (
    <a href={source.url} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1.5 rounded-sm text-meta text-muted underline underline-offset-2 hover:text-ink">
      {enTete(source.texte)}, relu pour {source.annee}
      <ExternalLink aria-hidden size={12} className="shrink-0" />
      <span className="sr-only">, dans un nouvel onglet</span>
    </a>
  );
}

function Ecarter({ onChoisir }: { onChoisir: (raison: string) => void }) {
  const [autre, setAutre] = useState("");
  const id = useId();
  return (
    <form className="mt-3 rounded-lg bg-paper-2 p-4" onSubmit={(e) => { e.preventDefault(); onChoisir(autre.trim()); }}>
      <p className="text-body font-medium text-ink">Pourquoi l&apos;écarter ?</p>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {RAISONS.map((r) => <Btn key={r} onClick={() => onChoisir(r)}>{r}</Btn>)}
      </div>
      <label htmlFor={id} className="mt-3 block text-meta text-muted">Autre raison</label>
      <div className="mt-1 flex gap-2">
        <input id={id} maxLength={300} autoComplete="off" value={autre} onChange={(e) => setAutre(e.target.value)} className={`${CHAMP} ${contour(false)} max-w-md`} />
        <Btn type="submit">Écarter</Btn>
      </div>
    </form>
  );
}

/** Le texte de l'IA. Elle ne reçoit que la piste, sans le nom, et ne calcule rien. */
function PourLeClient({ client, piste }: { client: string; piste: Piste }) {
  const [etat, setEtat] = useState<{ texte?: Explication; motif?: string; enCours?: boolean }>({});
  async function demander() {
    if (etat.enCours) return;
    setEtat({ enCours: true });
    try {
      setEtat({ texte: espacesVisibles(await expliquerPiste(client, piste.cle)) });
    } catch (e) {
      setEtat({ motif: motifDe(e) });
    }
  }
  return (
    <div aria-live="polite" className="max-w-[80ch] text-body text-ink-2">
      {!etat.texte && <Btn onClick={() => void demander()} attente={etat.enCours}>Préparer les mots pour le client</Btn>}
      {!etat.texte && <p className="mt-1.5 text-meta text-muted">Le texte de cette piste part chez l&apos;IA choisie, sans le nom du client.</p>}
      {etat.motif && <p className="mt-2 text-danger">{etat.motif}</p>}
      {etat.texte && (
        <div className="rounded-lg bg-paper-2 p-4">
          <p className="font-medium text-ink">Avec des mots simples</p>
          <p className="mt-1">{etat.texte.simple}</p>
          {etat.texte.image && <p className="mt-2">{etat.texte.image}</p>}
          <p className="mt-4 font-medium text-ink">S&apos;il hésite</p>
          <dl className="mt-1 space-y-2">
            {etat.texte.objections.map((o) => <div key={o.objection}><dt className="text-ink">« {o.objection} »</dt><dd>{o.reponse}</dd></div>)}
          </dl>
          <p className="mt-3 text-meta text-muted">Écrit par l&apos;IA, à relire avant de s&apos;en servir.</p>
        </div>
      )}
    </div>
  );
}

function Points({ titre, phrases }: { titre: string; phrases: string[] }) {
  return (
    <div>
      <p className="font-medium text-ink">{titre}</p>
      <ul className="mt-1 list-disc space-y-1 pl-4 marker:text-muted">{phrases.map((x) => <li key={x}>{x}</li>)}</ul>
    </div>
  );
}

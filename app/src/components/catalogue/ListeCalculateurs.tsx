"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Panne } from "@/components/Panne";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { CHAMP, contour } from "@/components/ui/champs";
import type { Calculateur } from "@/lib/api";
import { chercher, parFamille } from "@/lib/recherche";
import { useCatalogue } from "./FournisseurCatalogue";
import { PhraseComprise, useOuvrirPhrase, usePhrase } from "./Phrase";

const EXEMPLE = "Crédit de 300 000 € sur 20 ans à 3,4 %";
const GRILLE = "grid gap-3 sm:grid-cols-2 lg:grid-cols-3";

export function ListeCalculateurs() {
  const { calculateurs, erreur, recharger } = useCatalogue();
  const [texte, setTexte] = useState("");
  const compris = usePhrase(texte);
  const ouvrir = useOuvrirPhrase();

  if (erreur) return <Panne erreur={erreur} onReessayer={recharger} />;
  if (!calculateurs) return <Attente />;

  const trouves = chercher(calculateurs, texte);
  return (
    <>
      <form
        role="search"
        className="mb-10 max-w-2xl"
        onSubmit={(e) => {
          e.preventDefault();
          if (compris?.calculateur) ouvrir(compris);
          else if (trouves.length === 1) ouvrir({ calculateur: trouves[0].cle, parametres: {}, lancable: false });
        }}
      >
        <div className="relative">
          <Search aria-hidden size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input
            type="search"
            value={texte}
            maxLength={500}
            onChange={(e) => setTexte(e.target.value)}
            aria-label="Rechercher un calculateur, ou décrire un calcul"
            aria-describedby="exemple-phrase"
            placeholder="Rechercher ou décrire un calcul"
            className={`${CHAMP} ${contour(false)} pl-9`}
          />
        </div>
        <p id="exemple-phrase" className="mt-2 text-meta text-muted">
          Exemple :{" "}
          <button type="button" onClick={() => setTexte(EXEMPLE)} className="tap-32 cursor-pointer rounded-sm text-left font-medium text-accent hover:text-accent-ink">{EXEMPLE}</button>
        </p>
        {compris && <PhraseComprise compris={compris} calculateurs={calculateurs} />}
      </form>
      {trouves.length === 0 ? (
        !compris && (
          <Card>
            <EmptyState
              titre="Aucun calculateur ne correspond à cette recherche."
              action={<Btn onClick={() => setTexte("")}>Effacer la recherche</Btn>}
            />
          </Card>
        )
      ) : (
        <div className="space-y-10">
          {parFamille(trouves).map(([famille, liste]) => (
            <section key={famille}>
              <h2 className="mb-3 text-body-lg font-semibold text-ink">{famille}</h2>
              <ul className={GRILLE}>
                {liste.map((c) => <Carte key={c.cle} calculateur={c} />)}
              </ul>
            </section>
          ))}
        </div>
      )}
    </>
  );
}

function Carte({ calculateur: c }: { calculateur: Calculateur }) {
  return (
    <li>
      <Link
        href={`/calculateurs/${c.cle}`}
        className="block h-full rounded-xl border border-transparent bg-paper p-4 shadow-carte transition-colors hover:border-accent"
      >
        <h3 className="text-body-lg font-medium text-ink">{c.nom}</h3>
        <p className="mt-1.5 line-clamp-2 text-meta text-muted">{c.description}</p>
      </Link>
    </li>
  );
}

function Attente() {
  return (
    <div role="status">
      <span className="sr-only">Chargement des calculateurs</span>
      <div className="mb-10 h-10 max-w-md animate-pulse rounded-lg bg-paper-3" />
      <div className={GRILLE}>
        {Array.from({ length: 9 }, (_, i) => <div key={i} className="h-[92px] animate-pulse rounded-xl bg-paper-3" />)}
      </div>
    </div>
  );
}

"use client";

import { Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { type DetailLu, type Element, type GenreElement, type Reglages, choixDuDetail, lireLeDetail, reglages } from "@/lib/api";
import { afficherValeur, ecrireSaisie, lireSaisie } from "@/lib/fiche";
import { NOMS_DES_IA } from "@/lib/fournisseurs";
import { euros } from "@/lib/pistes";
import { motifDe } from "@/lib/texte";
import { SaisieFiche } from "./SaisieFiche";
import { useAncre } from "./useAncre";
import type { useFiche } from "./useFiche";

type Changer = ReturnType<typeof useFiche>["changer"];

/** Chaque bien, crédit et contrat avec ses dates : c'est ce qui rend les pistes précises. */
export function PatrimoineDetaille({ id, elements, changer }: { id: string; elements: Element[]; changer: Changer }) {
  const [genres, setGenres] = useState<GenreElement[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  /** L'élément ouvert : son `id`, ou son genre pour un nouveau. */
  const [ouvert, setOuvert] = useState<string | null>(null);
  useEffect(() => { choixDuDetail().then((c) => setGenres(c.genres), (e) => setErreur(motifDe(e))); }, []);
  useAncre(genres !== null);
  if (!genres) return erreur ? <p role="alert" className="text-body text-danger">Le détail n&apos;a pas pu être lu. {erreur}</p> : null;

  const ajouter = (nouveaux: Element[]) => changer({ elements: (f) => ({ ...f, elements: [...(f.elements ?? []), ...nouveaux] }) });
  return (
    <Card className="p-5">
      <h2 className="text-body-lg font-semibold text-ink">Le patrimoine en détail</h2>
      <p className="mt-1 max-w-[80ch] text-body text-ink-2">
        Décrivez chaque bien, crédit et contrat. Les dates ouvrent des pistes qu&apos;un total ne montre pas, et le détail remplit seul les totaux restés vides.
      </p>
      <LireUnReleve id={id} genres={genres} onAjouter={(e) => ajouter([e])} />
      <div className="mt-5 divide-y divide-line-soft border-t border-line-soft">
        {genres.map((g) => (
          <section key={g.cle} aria-label={g.pluriel} className="py-4 last:pb-0">
            <div className="flex min-h-9 items-center justify-between gap-3">
              <h3 id={`fiche-${g.cle}`} tabIndex={-1} className="text-body-lg text-ink">{g.pluriel}</h3>
              {ouvert !== g.cle && <Btn variante="ghost" onClick={() => setOuvert(g.cle)}><Plus aria-hidden size={14} />{g.ajouter}</Btn>}
            </div>
            <ul className="space-y-1.5">
              {elements.filter((e) => e.genre === g.cle).map((e) => (
                <li key={e.id}>
                  {ouvert === e.id ? (
                    <Formulaire
                      genre={g} element={e} onFermer={() => setOuvert(null)}
                      onEnregistrer={(valeurs) => changer({ elements: (f) => ({ ...f, elements: (f.elements ?? []).map((x) => (x.id === e.id ? { ...x, valeurs } : x)) }) })}
                      onSupprimer={() => changer({ elements: (f) => ({ ...f, elements: (f.elements ?? []).filter((x) => x.id !== e.id) }) })}
                    />
                  ) : (
                    <button type="button" onClick={() => setOuvert(e.id!)} className="flex w-full cursor-pointer flex-wrap items-baseline justify-between gap-x-6 gap-y-0.5 rounded-lg bg-paper-2 px-4 py-2.5 text-left hover:bg-paper-3">
                      <Resume genre={g} element={e} />
                    </button>
                  )}
                </li>
              ))}
            </ul>
            {ouvert === g.cle && <Formulaire genre={g} element={{ genre: g.cle, valeurs: {} }} onFermer={() => setOuvert(null)} onEnregistrer={(valeurs) => ajouter([{ genre: g.cle, valeurs }])} />}
          </section>
        ))}
      </div>
    </Card>
  );
}

/** Le nom de l'élément, son montant, et les autres réponses en petit. */
function Resume({ genre, element: { valeurs } }: { genre: GenreElement; element: Element }) {
  const dits = genre.champs.filter((c) => valeurs[c.cle] !== undefined && valeurs[c.cle] !== null && valeurs[c.cle] !== "");
  const lire = (cle: string) => { const c = dits.find((x) => x.cle === cle); return c ? afficherValeur(c, valeurs[cle]) : ""; };
  const montant = genre.champs.find((c) => c.cle === genre.essentiel)?.genre === "nombre" ? Number(valeurs[genre.essentiel]) : NaN;
  const titre = [...new Set([lire(genre.titre), lire("nom")])].filter(Boolean).join(", ") || genre.nom;
  const reste = dits.filter((c) => ![genre.titre, genre.essentiel, "nom"].includes(c.cle)).slice(0, 4);
  return (
    <>
      <span className="min-w-0 flex-1 basis-60">
        <span className="block break-words text-body-lg text-ink">{titre}</span>
        {reste.length > 0 && <span className="block text-meta text-muted">{reste.map((c) => `${c.libelle} : ${afficherValeur(c, valeurs[c.cle])}`).join(", ")}</span>}
      </span>
      {!Number.isNaN(montant) && <span className="text-body-lg font-medium tabular-nums text-ink">{euros(montant)}</span>}
    </>
  );
}

function Formulaire({ genre, element, onEnregistrer, onSupprimer, onFermer }: {
  genre: GenreElement;
  element: Element;
  onEnregistrer: (valeurs: Element["valeurs"]) => Promise<unknown>;
  onSupprimer?: () => Promise<unknown>;
  onFermer: () => void;
}) {
  const [textes, setTextes] = useState<Record<string, string>>(() => Object.fromEntries(genre.champs.map((c) => [c.cle, ecrireSaisie(c, element.valeurs[c.cle])])));
  const [erreurs, setErreurs] = useState<Record<string, string>>({});
  const [motif, setMotif] = useState<string | null>(null);
  const base = `detail-${element.id ?? genre.cle}`;
  const premier = useRef<HTMLFormElement>(null);
  useEffect(() => { premier.current?.querySelector<HTMLElement>("input, select")?.focus(); }, []);

  async function tenter(faire: () => Promise<unknown>) {
    setMotif(null);
    try {
      await faire();
      onFermer();
    } catch (e) {
      setMotif(`Non enregistré : ${motifDe(e)}`);
    }
  }
  function enregistrer() {
    const fautes: Record<string, string> = {};
    const valeurs: Element["valeurs"] = {};
    for (const c of genre.champs) {
      const lue = lireSaisie(c, textes[c.cle]);
      if ("erreur" in lue) fautes[c.cle] = lue.erreur;
      else if (lue.valeur !== null) valeurs[c.cle] = lue.valeur;
    }
    if (valeurs[genre.essentiel] === undefined && !fautes[genre.essentiel]) fautes[genre.essentiel] = "Cette réponse est nécessaire.";
    setErreurs(fautes);
    if (Object.keys(fautes).length === 0) void tenter(() => onEnregistrer(valeurs));
  }
  return (
    <form ref={premier} noValidate className="mt-1.5 rounded-lg border border-line bg-paper p-4" onSubmit={(e) => { e.preventDefault(); enregistrer(); }}>
      <div className="grid items-start gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
        {genre.champs.map((c) => (
          <div key={c.cle}>
            <label htmlFor={`${base}-${c.cle}`} className="mb-1.5 block text-body text-ink-2">{c.libelle}</label>
            <SaisieFiche
              id={`${base}-${c.cle}`} champ={c} texte={textes[c.cle]} enErreur={c.cle in erreurs} describedBy={`${base}-${c.cle}-note`}
              onChange={(t) => setTextes((x) => ({ ...x, [c.cle]: t }))}
            />
            <p id={`${base}-${c.cle}-note`} className={`mt-1 text-meta ${erreurs[c.cle] ? "text-danger" : "text-muted"}`}>{erreurs[c.cle] ?? c.aide}</p>
          </div>
        ))}
      </div>
      {motif && <p role="alert" className="mt-3 text-body text-danger">{motif}</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        <Btn type="submit" variante="primary">Enregistrer</Btn>
        <Btn variante="ghost" onClick={onFermer}>Annuler</Btn>
        {onSupprimer && <Btn variante="ghost" className="ml-auto" onClick={() => void tenter(onSupprimer)}>Supprimer</Btn>}
      </div>
    </form>
  );
}

/** Un relevé, un tableau de prêt ou un acte, lu par l'IA. Le conseiller ajoute ce qu'il garde. */
function LireUnReleve({ id, genres, onAjouter }: { id: string; genres: GenreElement[]; onAjouter: (e: Element) => Promise<unknown> }) {
  const [choix, setChoix] = useState<Reglages | null>(null);
  const [enCours, setEnCours] = useState(false);
  const [lu, setLu] = useState<DetailLu | null>(null);
  const [motif, setMotif] = useState<string | null>(null);
  const entree = useRef<HTMLInputElement>(null);
  useEffect(() => { reglages().then(setChoix, () => setChoix(null)); }, []);
  if (!choix?.cle_posee) return null;

  async function lire(fichier: File | undefined) {
    if (!fichier || enCours) return;
    setEnCours(true); setMotif(null); setLu(null);
    try {
      setLu(await lireLeDetail(id, fichier, choix!.fournisseur));
    } catch (e) {
      setMotif(motifDe(e));
    }
    setEnCours(false);
  }
  const retirer = (rang: number) => setLu((l) => l && { ...l, elements: l.elements.filter((_, i) => i !== rang) });
  return (
    <div className="mt-3" aria-live="polite">
      <Btn attente={enCours} onClick={() => entree.current?.click()}>{enCours ? "Lecture en cours" : "Lire un relevé ou un tableau de prêt"}</Btn>
      <input ref={entree} type="file" hidden accept=".pdf,.txt" aria-label="Relevé à lire" onChange={(e) => { void lire(e.target.files?.[0]); e.target.value = ""; }} />
      <p className="mt-1.5 text-meta text-muted">Le texte du document part chez {NOMS_DES_IA[choix.fournisseur]}. Rien n&apos;entre dans la fiche sans votre accord.</p>
      {motif && <p className="mt-2 text-body text-danger">{motif}</p>}
      {lu && lu.elements.length === 0 && <p className="mt-2 text-body text-ink-2">Aucun élément à ajouter dans ce document.</p>}
      {lu?.avertissements.map((a) => <p key={a} className="mt-2 text-body text-ink-2">{motifDe(new Error(a))}</p>)}
      {lu && lu.elements.length > 0 && (
        <ul className="mt-3 space-y-2">
          {lu.elements.map(({ element, page, retires }, i) => {
            const genre = genres.find((g) => g.cle === element.genre)!;
            return (
              <li key={element.id ?? i} className="rounded-lg bg-warn-soft px-4 py-3">
                <div className="flex flex-wrap items-baseline justify-between gap-x-6"><Resume genre={genre} element={element} /></div>
                <p className="mt-1 text-meta text-ink-2">
                  {genre.nom}{page && `, page ${page}`}.{retires.length > 0 && ` Introuvable dans le document, donc retiré : ${retires.join(", ").toLowerCase()}.`}
                </p>
                <div className="mt-2 flex gap-2">
                  <Btn onClick={() => { onAjouter(element).then(() => retirer(i), (e) => setMotif(motifDe(e))); }}>Ajouter à la fiche</Btn>
                  <Btn variante="ghost" onClick={() => retirer(i)}>Ignorer</Btn>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

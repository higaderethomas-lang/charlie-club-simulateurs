"use client";

import { ChevronDown, ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import { NombreField } from "@/components/ui/NombreField";
import { Select } from "@/components/ui/Select";
import type { Calculateur, Champ, Scalaire, ValeurPreremplie } from "@/lib/api";
import { ecrireMontant, ecrireNombre } from "@/lib/format";
import {
  type Valeurs,
  besoins,
  caseCochee,
  champsVisibles,
  defautsEffaces,
  erreurDuNombre,
  nombreDuChamp,
  preparer,
  unite,
} from "@/lib/formulaire";
import { libelleDuChoix, noteVeufAvecEnfant, noteVeufSansEnfant } from "@/lib/libelles-choix";
import { RepriseDeLaFiche } from "./RepriseDeLaFiche";

/** D'où vient une valeur reprise de la fiche client, par clé de champ. */
export type Provenance = Record<string, Pick<ValeurPreremplie, "origine" | "hypothese">>;

interface Props {
  calculateur: Calculateur;
  valeurs: Valeurs;
  onChange: (cle: string, valeur: Scalaire) => void;
  provenance?: Provenance;
  /** Le nombre d'envois bloqués par une erreur. À chaque hausse, le curseur va au champ fautif. */
  envoisRefuses?: number;
}

const idDuChamp = (cle: string) => `champ-${cle}`;

export function Formulaire({ calculateur, valeurs, onChange, provenance = {}, envoisRefuses = 0 }: Props) {
  // `null` : le conseiller n'a encore rien choisi.
  const [ouvert, setOuvert] = useState<boolean | null>(null);
  // Les réponses de la fiche que le conseiller a rouvertes : elles restent des questions, même retouchées.
  const [rouverts, setRouverts] = useState<string[]>([]);
  const [aRejoindre, setARejoindre] = useState<string | null>(null);
  const { erreurs } = preparer(calculateur, valeurs);
  const visibles = champsVisibles(calculateur, valeurs);
  const { obligatoires, auChoix } = besoins(calculateur, valeurs);
  const aRetablir = defautsEffaces(calculateur, valeurs);
  const { essentiels } = calculateur;
  const essentiel = (c: Champ) => essentiels.length === 0 || essentiels.includes(c.cle);
  // La fiche a déjà répondu : la question ne se repose pas. Une valeur illisible reste à corriger.
  const repondus = visibles.filter((c) => c.cle in provenance && !rouverts.includes(c.cle) && !(c.cle in erreurs));
  const questions = visibles.filter((c) => !repondus.includes(c));
  const dabord = questions.filter(essentiel);
  const reste = questions.filter((c) => !essentiel(c));

  // Une réponse rouverte ne reste pas cachée, une erreur qui bloque le calcul non plus.
  const resteOuvert =
    (ouvert ?? reste.some((c) => c.cle in provenance)) ||
    (envoisRefuses > 0 && reste.some((c) => c.cle in erreurs));

  useEffect(() => {
    if (envoisRefuses === 0) return;
    const fautif = [...dabord, ...reste].find((c) => c.cle in erreurs);
    if (fautif) document.getElementById(idDuChamp(fautif.cle))?.focus();
    // Seul un nouvel envoi refusé déplace le curseur, pas la frappe.
  }, [envoisRefuses]);

  // Le bouton « Modifier » disparaît avec sa ligne : le curseur va au champ qui la remplace.
  useEffect(() => {
    if (aRejoindre === null) return;
    document.getElementById(idDuChamp(aRejoindre))?.focus();
    setARejoindre(null);
  }, [aRejoindre]);

  function rouvrir(champs: Champ[]) {
    setRouverts((r) => [...r, ...champs.map((c) => c.cle)]);
    if (champs.some((c) => !essentiel(c))) setOuvert(true);
    setARejoindre((champs.find(essentiel) ?? champs[0]).cle);
  }

  // La fiche remplit déjà un des champs au choix : il n'y a plus rien à réclamer.
  const aReclamer = auChoix.filter((groupe) => !groupe.some((c) => repondus.includes(c)));

  const groupes = (champs: Champ[]) => (
    <Groupes champs={champs}>
      {(champ) => (
        <ChampDuFormulaire
          key={champ.cle}
          champ={champ}
          valeurs={valeurs}
          onChange={(valeur) => onChange(champ.cle, valeur)}
          provenance={provenance[champ.cle]}
          montrerErreur={envoisRefuses > 0}
          obligatoire={obligatoires.includes(champ.cle)}
          aRetablir={aRetablir[champ.cle]}
        />
      )}
    </Groupes>
  );
  const Fleche = resteOuvert ? ChevronDown : ChevronRight;
  return (
    <div className="space-y-6">
      {repondus.length > 0 && <RepriseDeLaFiche champs={repondus} valeurs={valeurs} provenance={provenance} onModifier={rouvrir} />}
      {repondus.length > 0 && dabord.length === 0 && (
        <p className="text-body-lg text-ink">
          {reste.length > 0 ? "La fiche répond à toutes les questions principales." : "La fiche répond à toutes les questions."} Vous pouvez calculer.
        </p>
      )}
      {aReclamer.length > 0 && (
        <div className="space-y-1 text-body text-muted">
          {aReclamer.map((groupe) => <p key={groupe[0].cle}>{phraseAuChoix(groupe, obligatoires.length > 0)}</p>)}
        </div>
      )}
      {groupes(dabord)}
      {reste.length > 0 && (
        <button
          type="button"
          aria-expanded={resteOuvert}
          onClick={() => setOuvert(!resteOuvert)}
          className="tap-32 flex cursor-pointer items-center gap-1.5 rounded-sm text-body font-medium text-accent hover:text-accent-ink"
        >
          <Fleche aria-hidden size={16} />
          {resteOuvert ? "Masquer les autres paramètres" : "Afficher plus de paramètres"}
        </button>
      )}
      {resteOuvert && groupes(reste)}
    </div>
  );
}

/** « Remplissez au moins un de ces champs : A, B ou C. » Une longue liste s'arrête au troisième. */
function phraseAuChoix(groupe: Champ[], aussi: boolean): string {
  const noms = groupe.map((c) => c.libelle);
  const liste = noms.length > 4 ? `${noms.slice(0, 3).join(", ")} ou un des ${noms.length - 3} autres possibles` : `${noms.slice(0, -1).join(", ")} ou ${noms.at(-1)}`;
  return `Remplissez ${aussi ? "aussi " : ""}au moins un de ces champs : ${liste}.`;
}

/** Les champs rangés par section, dans l'ordre du catalogue. */
function Groupes({ champs, children }: { champs: Champ[]; children: (champ: Champ) => React.ReactNode }) {
  const groupes = new Map<string, Champ[]>();
  for (const champ of champs) groupes.set(champ.groupe, [...(groupes.get(champ.groupe) ?? []), champ]);
  return [...groupes].map(([nom, liste]) => (
    <fieldset key={nom} className="min-w-0">
      {nom && <legend className="mb-1 text-subhead font-medium text-ink">{nom}</legend>}
      <div className="divide-y divide-line-soft">{liste.map(children)}</div>
    </fieldset>
  ));
}

interface PropsDuChamp {
  champ: Champ;
  valeurs: Valeurs;
  onChange: (valeur: Scalaire) => void;
  provenance?: Provenance[string];
  montrerErreur: boolean;
  obligatoire: boolean;
  /** Le défaut à remettre quand on quitte ce champ vide. */
  aRetablir?: Scalaire;
}

function ChampDuFormulaire({ champ, valeurs, onChange, provenance, montrerErreur, obligatoire, aRetablir }: PropsDuChamp) {
  // L'erreur attend qu'on quitte le champ : « 1 250, » n'est pas encore une faute.
  const [quitte, setQuitte] = useState(false);
  const id = idDuChamp(champ.cle);
  const valeur = valeurs[champ.cle];
  const estNombre = champ.genre === "nombre" || champ.genre === "entier";
  const erreur = estNombre && (quitte || montrerErreur) ? erreurDuNombre(champ, valeur) : null;
  const notes = [
    // Une liste sans réponse affiche « Non précisé » : l'aide emploie le même mot.
    champ.genre === "choix" ? champ.aide.replace(/\bVide(?= :|,)/, "Non précisé") : champ.aide,
    noteVeufSansEnfant(champ),
    noteVeufAvecEnfant(champ),
    champ.note_defaut && valeur === champ.defaut && !provenance && `Valeur proposée : ${champ.note_defaut}.`,
    provenance && `Source : ${provenance.origine}`,
    provenance?.hypothese && `Hypothèse : ${provenance.hypothese}`,
  ].filter((note): note is string => Boolean(note));

  const description = [erreur && `${id}-erreur`, notes.length > 0 && `${id}-notes`].filter(Boolean).join(" ") || undefined;
  const aide = notes.length > 0 && (
    <div id={`${id}-notes`} className="mt-1 max-w-[75ch] space-y-0.5 text-meta text-muted">
      {notes.map((note) => <p key={note}>{note}</p>)}
    </div>
  );

  if (champ.genre === "booleen") {
    return (
      // Toute la ligne coche la case, pas seulement le petit carré.
      <div className="relative grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-10 py-3.5 md:grid-cols-2">
        <div>
          <label htmlFor={id} className="block cursor-pointer text-body-lg text-ink after:absolute after:inset-0">{champ.libelle}</label>
          {aide}
        </div>
        <input
          id={id}
          type="checkbox"
          checked={caseCochee(champ, valeurs)}
          onChange={(e) => onChange(e.target.checked)}
          aria-describedby={description}
          className="relative z-1 size-5 cursor-pointer accent-accent"
        />
      </div>
    );
  }

  const ecrire = (n: number) => (unite(champ) === "€" ? ecrireMontant(n) : ecrireNombre(n, champ.groupement));

  /**
   * Au départ du champ, le nombre se réécrit tel qu'il part au calcul : « 120000 » devient
   * « 120 000 » et « 3.50 » devient « 3,5 ». Un code comme « 01004 » reste intact.
   */
  function quitter() {
    setQuitte(true);
    if (aRetablir !== undefined) return onChange(aRetablir);
    const nombre = nombreDuChamp(champ, valeur);
    if ((champ.genre === "nombre" || champ.groupement) && nombre !== null && !Number.isNaN(nombre)) onChange(ecrire(nombre));
  }

  return (
    <div className="grid items-start gap-x-10 gap-y-2 py-3.5 md:grid-cols-2">
      <div className="md:pt-2.5">
        <div className="flex items-baseline justify-between gap-4">
          <label htmlFor={id} className="text-body-lg text-ink">{champ.libelle}</label>
          {/* Le lecteur d'écran l'apprend par aria-required. */}
          {obligatoire && <span aria-hidden className="shrink-0 text-meta text-muted">Obligatoire</span>}
        </div>
        {aide}
      </div>
      <div className="min-w-0">
        {champ.genre === "choix" ? (
          <Select id={id} value={String(aRetablir ?? valeur ?? "")} onChange={(e) => onChange(e.target.value)} aria-describedby={description} aria-required={obligatoire || undefined}>
            {champ.defaut === null && <option value="">Non précisé</option>}
            {champ.choix.map((code) => <option key={code} value={code}>{libelleDuChoix(champ.cle, code, champ.choix)}</option>)}
          </Select>
        ) : (
          <NombreField
            id={id}
            value={typeof valeur === "number" ? ecrire(valeur) : String(valeur ?? "")}
            onChange={onChange}
            onBlur={quitter}
            unite={unite(champ)}
            enErreur={erreur !== null}
            obligatoire={obligatoire}
            describedBy={description}
          />
        )}
        {erreur && <p id={`${id}-erreur`} className="mt-1.5 text-meta text-danger">{erreur}</p>}
      </div>
    </div>
  );
}

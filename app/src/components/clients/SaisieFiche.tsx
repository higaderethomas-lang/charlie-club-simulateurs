"use client";

import { NombreField } from "@/components/ui/NombreField";
import { Select } from "@/components/ui/Select";
import { CHAMP, contour } from "@/components/ui/champs";
import type { ChampClient } from "@/lib/api";
import { estUnMontant } from "@/lib/fiche";

interface Props {
  id: string;
  champ: ChampClient;
  texte: string;
  /** `termine` : un choix dans une liste est complet dès le clic, une frappe ne l'est pas. */
  onChange: (texte: string, termine: boolean) => void;
  onBlur?: () => void;
  enErreur?: boolean;
  describedBy?: string;
}

/** Le bon contrôle pour chaque genre de champ. Il ne connaît que du texte. */
export function SaisieFiche({ id, champ, texte, onChange, onBlur = () => {}, enErreur = false, describedBy }: Props) {
  if (champ.genre === "choix" || champ.genre === "booleen") {
    const choix = champ.genre === "choix" ? champ.choix : [{ valeur: "oui", libelle: "Oui" }, { valeur: "non", libelle: "Non" }];
    return (
      <Select id={id} value={texte} onChange={(e) => onChange(e.target.value, true)} aria-describedby={describedBy}>
        <option value="">Non précisé</option>
        {choix.map((c) => <option key={c.valeur} value={c.valeur}>{c.libelle}</option>)}
      </Select>
    );
  }
  if (champ.genre === "nombre" || champ.genre === "entier") {
    return (
      <NombreField
        id={id}
        value={texte}
        onChange={(t) => onChange(t, false)}
        onBlur={onBlur}
        unite={estUnMontant(champ) ? "€" : null}
        enErreur={enErreur}
        describedBy={describedBy}
      />
    );
  }
  return (
    <input
      id={id}
      type="text"
      inputMode={champ.genre === "date" || champ.cle === "code_postal" ? "numeric" : undefined}
      autoComplete="off"
      placeholder={champ.genre === "date" ? "JJ/MM/AAAA" : undefined}
      value={texte}
      onChange={(e) => onChange(e.target.value, false)}
      onBlur={onBlur}
      aria-invalid={enErreur || undefined}
      aria-describedby={describedBy}
      className={`${CHAMP} ${contour(enErreur)}`}
    />
  );
}

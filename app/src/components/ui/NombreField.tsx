"use client";

import { CHAMP, contour } from "./champs";

interface Props {
  id: string;
  /** Le texte du champ, exactement comme il a été tapé. */
  value: string;
  onChange: (texte: string) => void;
  onBlur: () => void;
  unite?: "€" | "%" | null;
  enErreur?: boolean;
  obligatoire?: boolean;
  describedBy?: string;
}

/**
 * Un nombre écrit à la française. Le champ est un texte : un champ `number` du navigateur
 * refuserait « 120 000 » et la virgule. La mise en forme attend qu'on quitte le champ, pour ne pas
 * déplacer le curseur pendant la frappe.
 */
export function NombreField({ id, value, onChange, onBlur, unite, enErreur = false, obligatoire = false, describedBy }: Props) {
  return (
    <span className="relative block">
      <input
        id={id}
        type="text"
        inputMode="decimal"
        autoComplete="off"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onBlur={onBlur}
        aria-invalid={enErreur || undefined}
        aria-required={obligatoire || undefined}
        aria-describedby={describedBy}
        className={`${CHAMP} ${contour(enErreur)} ${unite ? "pr-8" : ""}`}
      />
      {unite && (
        <span aria-hidden className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-body-lg text-muted">
          {unite}
        </span>
      )}
    </span>
  );
}

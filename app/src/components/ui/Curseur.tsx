"use client";

import { useId } from "react";
import { ecrireAvecUnite } from "@/lib/leviers";

/** Un réglage à faire glisser, avec sa valeur écrite en grand. Les flèches du clavier l'avancent d'un pas. */
export function Curseur({ libelle, valeur, minimum, maximum, pas, unite, aide, onChange, grand = false }: {
  libelle: string;
  valeur: number;
  minimum: number;
  maximum: number;
  pas: number;
  unite: string;
  aide?: string;
  onChange: (valeur: number) => void;
  /** Pour un écran montré au client. */
  grand?: boolean;
}) {
  const id = useId();
  const part = maximum > minimum ? ((valeur - minimum) / (maximum - minimum)) * 100 : 0;
  return (
    <div>
      <div className="flex items-baseline justify-between gap-4">
        <label htmlFor={id} className={grand ? "text-subhead text-ink-2" : "text-body text-ink-2"}>{libelle}</label>
        <output htmlFor={id} className={`shrink-0 font-medium tabular-nums text-ink ${grand ? "text-title-lg" : "text-body-lg"}`}>{ecrireAvecUnite(valeur, unite)}</output>
      </div>
      <input
        id={id}
        type="range"
        min={minimum}
        max={maximum}
        // `any` laisse la valeur de départ exacte ; l'arrondi se fait au premier geste.
        step="any"
        value={valeur}
        aria-valuetext={ecrireAvecUnite(valeur, unite)}
        aria-describedby={aide ? `${id}-aide` : undefined}
        onChange={(e) => onChange(auPas(Number(e.target.value), minimum, maximum, pas))}
        onKeyDown={(e) => {
          const sens = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
          if (!sens) return;
          e.preventDefault();
          e.stopPropagation();
          onChange(auPas(valeur + sens * pas, minimum, maximum, pas));
        }}
        style={{ "--part": `${part}%` } as React.CSSProperties}
        className="curseur mt-2 block w-full"
      />
      {aide && (
        <p id={`${id}-aide`} className="mt-1 text-meta text-muted">{aide}</p>
      )}
    </div>
  );
}

/** La graduation la plus proche, sans traîner 0,30000000000000004. */
export function auPas(valeur: number, minimum: number, maximum: number, pas: number): number {
  return Math.min(maximum, Math.max(minimum, Number((Math.round(valeur / pas) * pas).toFixed(6))));
}

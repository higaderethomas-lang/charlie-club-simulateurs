import { Banknote, GraduationCap, Landmark, Sunset } from "lucide-react";
import type { Frise, GenreDeVie } from "@/lib/api";
import { evenementsNumerotes } from "@/lib/frise";

const SIGNES: Record<GenreDeVie, typeof Sunset> = { famille: GraduationCap, retraite: Sunset, credit: Banknote, transmission: Landmark };
const NOMS: Record<GenreDeVie, string> = { famille: "Famille", retraite: "Retraite", credit: "Crédit", transmission: "Transmission" };

/** Les grandes dates du foyer. Le numéro est celui de la courbe. */
export function ListeDeVie({ frise }: { frise: Frise }) {
  return (
    <ol className="space-y-0">
      {evenementsNumerotes(frise).map((e, i) => {
        const Signe = SIGNES[e.genre];
        return (
          <li key={`${e.date}-${e.titre}-${i}`} className="relative grid grid-cols-[3.25rem_1.75rem_1fr] gap-x-3 pb-5 print:pb-2.5 last:pb-0">
            <span className="pt-0.5 text-right">
              <span className="block text-body-lg font-medium tabular-nums text-ink">{e.date.slice(0, 4)}</span>
              {e.age !== null && <span className="block text-meta text-muted">{e.age} ans</span>}
            </span>
            <span className="relative flex justify-center">
              <span aria-hidden className="absolute bottom-[-1.25rem] print:bottom-[-0.625rem] top-7 w-px bg-line" />
              {e.numero !== null
                ? <span aria-hidden className="flex size-7 items-center justify-center rounded-full bg-accent-soft text-meta font-medium tabular-nums text-accent-ink">{e.numero}</span>
                : <span aria-hidden className="mt-2 size-2.5 rounded-full border-2 border-line-field bg-paper" />}
            </span>
            <span className="min-w-0 pt-0.5">
              <span className="block text-body-lg font-medium text-ink">{e.titre}</span>
              <span className="block max-w-[70ch] text-body text-ink-2">{e.detail}</span>
              <span className="mt-0.5 flex items-center gap-1.5 text-meta text-muted print:hidden"><Signe aria-hidden size={13} />{NOMS[e.genre]}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}

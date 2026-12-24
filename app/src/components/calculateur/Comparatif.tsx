import { Card } from "@/components/ui/Card";
import type { Comparaison } from "@/lib/api";
import { Scenarios } from "./Resultat";

const BOUTON = "tap-32 cursor-pointer rounded-sm text-meta font-medium text-accent hover:text-accent-ink";

/** Les scénarios gardés et celui à l'écran. Tant que rien n'a changé, une phrase dit quoi faire. */
export function Comparatif({ comparaison, gardes, onRetirer }: {
  comparaison: Comparaison | null;
  gardes: number;
  onRetirer: (rang: number) => void;
}) {
  return (
    <div className="mb-4">
      {comparaison ? <Scenarios comparaison={comparaison} /> : (
        <Card className="px-5 py-4 text-body text-ink-2">
          Ce scénario est gardé. Changez une réponse : les deux résultats se compareront ici.
        </Card>
      )}
      <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2 px-1">
        {Array.from({ length: gardes }, (_, i) => (
          <button key={i} type="button" onClick={() => onRetirer(i)} className={BOUTON}>Retirer le scénario {i + 1}</button>
        ))}
      </div>
    </div>
  );
}

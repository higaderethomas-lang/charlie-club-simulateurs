import { Btn } from "@/components/ui/Btn";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErreurApi } from "@/lib/api";

/** Ce qui s'affiche quand l'API ne répond pas, ou répond par une erreur. */
export function Panne({ erreur, onReessayer }: { erreur: unknown; onReessayer: () => void }) {
  const connue = erreur instanceof ErreurApi ? erreur : null;
  return (
    <Card>
      <EmptyState
        titre={connue?.message ?? "L'application a rencontré un problème."}
        action={<Btn onClick={onReessayer}>Réessayer</Btn>}
      >
        {connue?.injoignable && "Relancez l'outil avec « Lancer Calculateurs », attendez quelques secondes, puis réessayez."}
      </EmptyState>
    </Card>
  );
}

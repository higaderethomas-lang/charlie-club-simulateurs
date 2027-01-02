import { Pli } from "@/components/ui/Pli";

/** Un complément replié, à l'intérieur d'une carte. `titre` suit le verbe : « les valeurs écartées ». */
export function Detail({ titre, className = "", children }: { titre: string; className?: string; children: React.ReactNode }) {
  return (
    <details className={`group/detail ${className}`}>
      <Pli className="text-accent">
        <span className="group-open/detail:hidden">Afficher {titre}</span>
        <span className="hidden group-open/detail:inline">Masquer {titre}</span>
      </Pli>
      {children}
    </details>
  );
}
